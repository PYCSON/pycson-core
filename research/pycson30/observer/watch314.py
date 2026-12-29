"""3.14.8 · One read-only observation of a fixed mixed-wear target.
Never send credentials to any origin except its own fixed collector endpoint.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import time

import collector as wx
import observe314 as obs
import market314 as market
import speed314 as speed
import target314 as model
from core314 import check, real

TITLES={
    'weave':'受限 ST · Shattered Web 6 + Fracture 4（低回款诊断）',
    'spectrum':'受限 ST · Spectrum 6 + Wildfire 4',
    'gallery':'保密 ST · Gallery 6 + Danger Zone 4',
    'prisma':'保密 ST · Prisma 2 6 + Gallery 4',
    'normal':'普通保密 · Snakebite 6 + Revolution 3 + Falchion 1'
}


def discover(key,p):
    groups=speed.mass_info(key,{str(i):n for i,n in enumerate(p['inputs'])})
    refs={}
    for name,group in groups.items():
        check(name in p['inputs'] and type(group) is dict)
        offers=group.get('listings')
        if offers is None:
            continue
        check(type(offers) is list and len(offers)<=50)
        for item in offers:
            check(item.get('name')==name)
            i=str(item.get('item_id',''))
            if obs.numeric(i) and not item.get('unlock_at') and not item.get('send_until'):
                check(i not in refs)
                refs[i]=name
    return refs


def listed(p,refs,records):
    candidates={}
    for row in records:
        i=str(row.get('item_id',''))
        if i not in refs or row.get('name')!=refs[i]:
            continue
        w=row.get('float')
        if not real(w,0.,1.) or type(row.get('price')) is not int:
            continue
        candidates[i]=dict(name=refs[i],w=w,paint=row.get('paint_index'),seed=row.get('paint_seed'))
    out={}
    for i,price in wx.screen(records,candidates,candidates).items():
        a=candidates[i]
        try:
            x=model.material(p,a['name'],a['w'],'W',price/1000)
            out[i,x[1],a['paint'],a['seed']]=x
        except (TypeError,ValueError,OverflowError):
            continue
    return out


def parallel_book(key,p):
    start=time.time()
    data=market.parse(market.fetch(key,p['inputs']),p)
    return start,time.time(),{k:model.material(p,n,w,'Market',v/1000)
                             for k,(n,w,v) in data.items()}


def stable(first,last):
    return [max((v,last[k]),key=lambda x:x[3]) for k,v in first.items() if k in last]


def depth(p,a,b,own,limit=3):
    books,distinct={},{}
    for rows in [a,b]:
        if len({x['id'] for x in rows})!=len(rows):
            raise wx.Problem('ORDER_DUPLICATE')
    for name in p['outputs']:
        known,anon=wx.partition([r for r in a if r['name']==name],
                                [r for r in b if r['name']==name],own,{})
        known=[x for x in known if x['filters'] is None]
        anon=[x for x in anon if x['filters'] is None]
        books[name]=sorted((x['price']/1000 for x in known+anon),reverse=True)[:limit]
        buyers={}
        for x in known:
            buyers.setdefault(x['buyer'],x['price']/1000)
        distinct[name]=sorted(buyers.values(),reverse=True)[:limit]
    return books,distinct


def aligned(clock,stamps):
    obs.validate(clock)
    check(len(stamps) in (0,2))
    for j,(a,b,m,n) in enumerate(stamps):
        check(all(real(t,clock[j*2],clock[j*2+1]) for t in (a,b,m,n)))
        check(a<=b and m<=n and abs(a-m)<=5 and max(b,n)-min(a,m)<=30)


def evaluate(name,rows,books,distinct,extra):
    p=model.PROFILES[name]
    bounds=model.limits(p)
    def solve(pool):
        result=model.plan(pool,p['allocation'],*bounds,extra)
        chosen=result.pop('chosen')
        if chosen:
            result.update(model.mark(p,chosen,books,extra),
                          known_buyers=model.mark(p,chosen,distinct,extra),
                          venues=dict(Counter(x[2] for x in chosen)),
                          half_savings=model.stress(chosen,extra),
                          picks=[[x[5],x[2],x[3],x[4]] for x in chosen])
        return result
    result=solve(rows)
    if any(x[2]=='Market' for x in rows):
        result['single_site']={}
        for site in ('W','Market'):
            single=solve([x for x in rows if x[2]==site])
            result['single_site'][site]={k:single[k] for k in ('cost','complete')}
    result['status']=('no_basket' if result['cost'] is None else
                      'missing_depth' if result['missing'] else
                      'model_pass' if result['passed'] else 'below_gate')
    if not result['complete']:
        result['status']='budget_limit'
        result['passed']=False
    result['depth_complete']=all(len(books.get(n,[]))==3 for n in p['outputs'])
    if result['depth_complete']:
        result['below_floor']=[n for n in p['outputs'] if books[n][2]*.9506*.98<12]
    if result.get('net') and result['depth_complete']:
        _,q2,q3=result['net']
        result['gap_usd']=max(0.,1-q2,-q3)
        result['exit_checks']=(result['minimum']>=12 and result['peak']<=.45)
        result['half_trial']={k:dict(second=q2+v,third=q3+v)
                              for k,v in result['half_savings'].items()}
    return result


def run(key,other,name,extra,notify,stop,dynamic=False,diagnostic=False):
    import flex314 as flex
    modes=set(flex.TITLES) if dynamic else set(TITLES)
    if diagnostic:
        check(dynamic)
        modes.update(('normal_alt','sw11','outers11','bravo11'))
    check(key and key!=other and name in modes and real(extra,0,10000))
    p=flex.profile(name) if dynamic else model.PROFILES[name]
    pace=obs.Spaced(notify,stop)
    pace.restart_availability=diagnostic and not other
    pace.check()
    notify('预搜八种挂牌')
    refs=discover(key,p)
    if not refs and other:
        raise wx.Problem('NO_LISTINGS')
    if not refs:
        notify('未发现 Waxpeer 材料，本轮仅核对出口深度')
    pace.pause(4)
    names=list(p['outputs'])
    def read_bids(own,stage):
        # Keep the same per-request name cap as the six-series reader.
        return [r for i in range(0,len(names),12)
                for r in wx.read(key,names[i:i+12],own,pace,stage)]
    base=time.monotonic()
    pace.deadline=base+180
    clock,asks,bids,stamps,parallel=[],[],[],[],[]
    with ThreadPoolExecutor(max_workers=1) as thread:
        for j in range(2):
            pace.check()
            stage=f'同步 {j+1}/2'
            clock.append(time.time())
            if other:
                job=thread.submit(parallel_book,other,p)
            start=time.time()
            from connect314 import availability
            offers=availability(pace,key,stage+' · 逐件复核',list(refs)) if refs else []
            end=time.time()
            if other:
                m,n,rows=job.result()
                parallel.append(rows)
                stamps.append([start,end,m,n])
            asks.append(listed(p,refs,offers))
            bids.append(read_bids(False,stage+' · 买单'))
            if j==0:
                clock.append(time.time())
                pace.pause(25,'等待第二次复核')
        own={r['id'] for r in read_bids(True,'排除本人买单')}
    clock.append(time.time())
    pace.check()
    check(abs(clock[-1]-clock[0]-(time.monotonic()-base))<2)
    try:
        aligned(clock,stamps)
    except ValueError:
        raise wx.Problem('CLOCK') from None
    pool=stable(*asks)+(stable(*parallel) if other else [])
    books,distinct=depth(p,*bids,own,5 if dynamic else 3)
    if dynamic:
        notify('核对产物磨损、第三笔及跨系列件数')
        result=flex.evaluate(name,pool,books,distinct,extra,stop)
    else:
        result=evaluate(name,pool,books,distinct,extra)
    data=dict(format='depth3149' if dynamic else 'focus3148',profile=name,extra_usd=extra,stamps=stamps,
                bjt=list(map(obs.label,clock)),clock=clock,
                gross_asks=[[x[5],x[2],x[3],x[4]] for x in pool],
                unique=len({x[1] for x in pool}),seen_w=list(map(len,asks)),
                seen_market=list(map(len,parallel)),orders=books,
                known_buyer_orders=distinct,result=result)
    if diagnostic:
        import margin314
        notify('反算一件与两件降价，核对第三笔缺口')
        data['diagnostic']=margin314.diagnose(name,pool,books,result,extra,stop)
        data['format']='depth31410_sample'
        if name in ('sw11','outers11','bravo11'):
            from spectrum314 import examine
            data['routes']=examine(name,pool,books,extra,stop)
            data['format']='depth31411'
    return data


def summary(data):
    r=data['result']
    flags={'no_basket':'未配齐十件','missing_depth':'买单不足','model_pass':'模型通过，需复核',
           'below_gate':'未通过','budget_limit':'搜索未完成'}
    fmt=lambda x:'缺' if x is None else f'{x:+.3f}'
    return ' · '.join((flags[r['status']],('出口齐全' if r['depth_complete'] else '出口不足'),'第三笔净期望 '+fmt(r.get('net',[None]*3)[2])+' 美元',
                      str(data['unique'])+' 件去重挂牌'))


def main(dynamic=False,rotation=None,spectrum=False):
    import flex314 as flex
    titles=rotation[0] if rotation else (flex.TITLES if dynamic else TITLES)
    import tkinter as tk
    from tkinter import ttk
    from queue import Queue,Empty
    from threading import Thread,Event
    from datetime import datetime
    import os
    root=tk.Tk()
    root.title('PYCSON 3.14.9 · 跨系列动态配平' if dynamic else 'PYCSON 3.14.8 · 混合磨损档')
    if rotation:
        root.title('PYCSON 3.14.10 · 买单深度与降价反算')
    if spectrum:
        root.title('PYCSON 3.14.11 · Spectrum 与 Wildfire')
    pad=ttk.Frame(root,padding=20)
    pad.pack(fill='both',expand=True)
    pad.columnconfigure(1,weight=1)
    heading='十系列分组双读   /   约十分钟启动一组' if rotation else '无 Falak 定向复核   /   单轮双读'
    if spectrum:
        heading='Spectrum + Wildfire　/　单组双读'
    ttk.Label(pad,text=heading,font=('Microsoft YaHei UI',15,'bold')).grid(
        row=0,column=0,columnspan=3,sticky='w')
    ttk.Label(pad,text='仅读 api.waxpeer.com。选填 Market 后另读 market.csgo.com。无交易。\n'
                       '请先结束其他采集。密钥仅本次使用。保留每个产物 12 美元回款门槛。').grid(
        row=1,column=0,columnspan=3,pady=9,sticky='w')
    combo=ttk.Combobox(pad,width=64,values=list(titles.values()),state='readonly')
    combo.current(0)
    combo.grid(row=2,column=0,columnspan=3,sticky='ew')
    fields=[]
    for i,label in enumerate(('Waxpeer API Key','Market Key（可选）','每炉额外成本（美元）')):
        ttk.Label(pad,text=label).grid(row=i+3,column=0,pady=6,sticky='w')
        ent=ttk.Entry(pad,show='*' if i<2 else '')
        ent.grid(row=i+3,column=1,columnspan=2,sticky='ew')
        fields.append(ent)
    fields[-1].insert(0,'0')
    message=tk.StringVar(value='等待开始。缺少深度时不会用第一笔代替。')
    ttk.Label(pad,textvariable=message,wraplength=600,foreground='#075e56').grid(
        row=7,column=0,columnspan=3,sticky='w',pady=12)
    q,stop=Queue(),Event()
    folder=wx.root/'Reports'
    def worker(key,other,name,extra):
        try:
            folder.mkdir(exist_ok=True)
            if rotation:
                msg=rotation[1](key,other,name,extra,folder,lambda t:q.put((False,t)),stop)
            else:
                data=run(key,other,name,extra,lambda t:q.put((False,t)),stop,dynamic)
                prefix='depth3149_' if dynamic else 'focus3148_'
                path=folder/(prefix+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json')
                payload=json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2)
                with path.open('x',encoding='utf8') as f:
                    f.write(payload)
                msg=(flex.summary(data) if dynamic else summary(data))+'\n已保存 '+path.name
        except wx.Limited as exc:
            msg=f'遇到限流，至少等待 {max(260,exc.seconds+2)} 秒。未自动重试。'
        except (ConnectionError,TimeoutError):
            msg='连接失败。先用 '+('Start31410' if rotation else 'Start3149')+' 的第 8 项检查连接。'
        except wx.Problem as exc:
            msg={'STOPPED':'已停止。','CLOCK':'跨站采集超时，已丢弃。','NO_LISTINGS':'未取得可复核挂牌。'
                 }.get(str(exc),'接口或数据不完整，本轮未计入。')
        except Exception:
            msg='未完成。请检查连接、授权、数据格式和 Reports 写权限。'
        if rotation and not spectrum and '已保存' not in msg:
            msg+=' 已完成的组会保留在 Reports。'
        q.put((True,msg))
    def start():
        try:
            k,m,v=(x.get().strip() for x in fields)
            for x in fields[:2]:
                x.delete(0,'end')
            check(0<len(k)<=512 and len(m)<=512 and m!=k and real(float(v),0.,10000.))
        except ValueError:
            message.set('请填写有效且分开的密钥，额外成本须为非负数。')
            return
        combo.config(state='disabled')
        for x in fields:
            x.config(state='disabled')
        go.config(state='disabled')
        cancel.config(state='normal')
        stop.clear()
        Thread(target=worker,args=(k,m,list(titles)[combo.current()],float(v)),daemon=True).start()
    def poll():
        try:
            while True:
                done,msg=q.get_nowait()
                message.set(msg)
                if done:
                    combo.config(state='readonly')
                    for x in fields:
                        x.config(state='normal')
                    go.config(state='normal')
                    cancel.config(state='disabled')
        except Empty:
            pass
        root.after(160,poll)
    go=ttk.Button(pad,text='开始只读核验',command=start)
    go.grid(row=6,column=0,sticky='w',pady=12)
    def show():
        try:
            folder.mkdir(exist_ok=True)
            os.startfile(str(folder))
        except (AttributeError,OSError):
            message.set('请手动打开程序旁的 Reports 文件夹。')
    ttk.Button(pad,text='打开 Reports',command=show).grid(row=6,column=1,sticky='w')
    cancel=ttk.Button(pad,text='停止后续请求',command=stop.set,state='disabled')
    cancel.grid(row=6,column=2,sticky='e')
    root.protocol('WM_DELETE_WINDOW',lambda:(stop.set(),root.destroy()))
    poll()
    root.mainloop()


if __name__=='__main__':
    main()
