"""Windows and offline report support. No transaction methods."""
from mix import *
import collector,time,os,ssl,socket,http.client
from copy import deepcopy
from html import escape
from datetime import timedelta
CONFIG={'scout':load(ROOT/'scout.gz'),**load(ROOT/'sample.gz'),'wide':load(ROOT/'watch.gz'),'pilot':load(ROOT/'pilot.gz')}
FORM={'scout':'PYCSON35','mil':'PYCSON32','con':'PYCSON32','wide':'PYCSON33','pilot':'PYCSON34'}
CONFIG.update(radar=CONFIG['scout'],route=CONFIG['wide'])
CONFIG['zone']=dict(d={},ref={},search=sorted(PFX+n+' ('+b+')' for n in ('Desert Eagle | Mecha Industries','MP5-SD | Phosphor','UMP-45 | Momentum')for b in ('Factory New','Minimal Wear','Field-Tested','Well-Worn','Battle-Scarred')),
    books=[PFX+'AK-47 | Asiimov (Well-Worn)',PFX+'AWP | Neo-Noir (Field-Tested)'])
FORM.update(radar='PYCSON36',route='PYCSON36',zone='PYCSON36')
def kind36(mode):
    if mode in CONFIG and "tier" in CONFIG[mode]:return CONFIG[mode]["tier"]
    if mode=='zone':return 'Cla'
    return 'Mil' if mode in ('mil','wide','route') else 'Con'
def note(exc):
    if isinstance(exc,collector.Limited):
        hint=f'至少等 {exc.seconds} 秒再试' if exc.seconds<86400 else '请按服务端限制稍后再试'
        return f'HTTP_429 · {exc.stage} 仍受限，已停止。{hint}'
    if isinstance(exc,collector.Problem):
        v=str(exc)
        if re.fullmatch('HTTP_[0-9]{3}',v):return v+{'HTTP_429':' 触发频率限制，已停止。','HTTP_403':' 访问被拒，请核对账户 API 权限。'}.get(v,'')
        if v=='SEVEN_DAYS':return '两次核验间隔不足 168 小时，请检查文件顺序。'
        if v in ('SCHEMA','REFUSED','STOPPED','TOO_SLOW','OWN_INCOMPLETE','BOOK_LIMIT','DISCOVERY','EMPTY'):return v
    if isinstance(exc,ssl.SSLError):return 'TLS 验证失败'
    if isinstance(exc,TimeoutError):return '网络超时'
    if isinstance(exc,(ConnectionError,http.client.HTTPException,socket.gaierror)):return '网络连接错误'
    if isinstance(exc,PermissionError):return '文件夹不可写，或报告被占用'
    if isinstance(exc,OSError):return '系统或文件错误'
    if isinstance(exc,(ValueError,KeyError,TypeError)):return '数据无法核对，请选用完整的 check37 或 check38 实验 JSON'
    return '计算未完成 '+type(exc).__name__
def discover(key,conf,cache,notify,stop,pace):
    good={};seen=set();skips=0
    for j,name in enumerate(conf['search']):
        rows=pace.call(key,f'搜索新挂牌 {j+1}/{len(conf["search"])}',lookup=name)
        for r in rows:
            i=str(r.get('item_id',''));p=r.get('price');w=r.get('float')
            if i in seen or not re.fullmatch(r'[1-9][0-9]{0,23}',i) or type(p)!=int or not 0<p<10**9 or type(w)not in (int,float) or not 0<=w<=1 or r.get('unlock_at')or r.get('send_until'):
                skips+=1;continue
            seen.add(i)
            raw=format(Decimal(str(w)),'f')
            try:x=item('waxpeer',i,i,name,raw,p)
            except (KeyError,ValueError):skips+=1;continue
            old=conf['d'].get(i) or cache.get(i)
            if old and (old[1]!=name or abs(float(old[2])-w)>1e-7):raise collector.Problem('SCHEMA')
            good[i]=old or [p,name,raw,None,None,None]
    if not good:raise collector.Problem('DISCOVERY')
    return good,skips
def collect(key,mode,cache,labels,orderids,notify,stop,fixed_only=False):
    conf=CONFIG[mode];start=collector.now().isoformat()
    pace=collector.Pace(notify,stop)
    if fixed_only:added,skips={},0
    else:added,skips=discover(key,conf,cache,notify,stop,pace)
    # Carry forward earlier discoveries for this run even if no longer in the cheapest 50.
    cache.update(added);reserve={**cache,**conf['d']}
    s=collector.acquire(key,reserve,conf['books'],notify,stop,orderids,pace)
    def ref(i):return labels.setdefault(i,str(len(labels)+1))
    s['frame']['d']={ref(i):v[:3]for i,v in sorted(s['frame']['d'].items())}
    s['fixed']={k:[ref(i)for i in ids]for k,ids in conf['ref'].items()}
    s['discovery']={'start':start,'valid':len(added),'ignored':skips,'watch':len(reserve),'fixed_only':fixed_only,'retries429':pace.retries,'requests':pace.count}
    s['mode']=mode
    s['format']=FORM[mode]
    return s
def parse(s):
    mode=s['mode'];conf=CONFIG[mode]
    require(s['format']==FORM[mode] and set(s['books'])==set(conf['books']),'books')
    require(0<=(stamp(s['end'])-stamp(s['utc'])).total_seconds()<=430,'length')
    tags=set()
    for n,d in s['books'].items():
        for r in d['orders']+d['unknown_quotes']:
            require(type(r['price'])==int and 0<r['price']<=10**9 and type(r['remaining'])==int and r['remaining']>0,'price')
            require(type(r['tag'])==int and r['tag']>0 and r['tag'] not in tags,'identity');tags.add(r['tag'])
            f=r['filters']
            require(f is None or (isinstance(f,dict) and set(f)<={'float_min','float_max'} and all(type(v) in (float,int)for v in f.values()) and 0<=f.get('float_min',0)<f.get('float_max',1)<=1),'filters')
    d=s['frame']['d']
    require(len(d)<20000 and set(s['fixed'])==set(conf['ref']),'material')
    active={}
    for i,(p,n,w)in d.items():
        require(type(p)==int and 0<p<1e9 and type(w)==str,'price')
        x=item('manual',i,i,n,w,p)
        require(x.st==conf.get('st',mode=='zone') and x.tier==kind36(mode) and ((mode!='zone' and 'tier' not in conf) or n in conf['search']),'tier')
        active[i]=x
    for k,ids in s['fixed'].items():
        require(len(ids)==len(set(ids))==10,'fixed')
        for ident,orig in zip(ids,conf['ref'][k]):
            if ident in active:require(d[ident][1:]==conf['d'][orig][1:3],'fixed material')
    return active
def atomic(path,content):
    temp=path.with_suffix(path.suffix+'.part')
    with temp.open('w',encoding='utf8')as f:f.write(content);f.flush();os.fsync(f.fileno())
    os.replace(temp,path)
