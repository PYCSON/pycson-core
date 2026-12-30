"""PYCSON 3.4. Three read-only paths. Fixed HTTPS origin, no redirects, logs or raw response export."""
import json,datetime,time,ssl,http.client,urllib.parse
from pathlib import Path
from diagnostic import faults
from collections import Counter
root=Path(__file__).resolve().parent

class Problem(Exception):pass
def require(ok):
    if not ok:raise Problem('SCHEMA')
def now():return datetime.datetime.now(datetime.timezone.utc)
import math
from email.utils import parsedate_to_datetime

class Limited(Problem):
    """Expose only a local stage label and a duration, never remote text."""
    def __init__(self,seconds=0,stage=''):
        super().__init__('HTTP_429')
        self.seconds=seconds
        self.stage=stage

def wait_hint(r):
    # Retry-After is either delay-seconds or an absolute HTTP date.
    raw=str(r.getheader('Retry-After') or '').strip()
    def date(v):
        d=parsedate_to_datetime(v)
        if d.tzinfo is None:d=d.replace(tzinfo=datetime.timezone.utc)
        return d
    try:
        if raw.isascii() and raw.isdecimal():
            return int(raw) if len(raw)<10 else 10**9
        if raw:
            when=date(raw)
            try:base=date(r.getheader('Date') or '')
            except (ValueError,TypeError,OverflowError,IndexError):base=now()
            return max(0,math.ceil((when-base).total_seconds()))
    except (ValueError,TypeError,OverflowError,IndexError):
        pass
    return 0

class Stale(Problem):
    pass

class Pace:
    # A single bounded retry budget per round for all three read-only routes.
    def __init__(self,notify,stop):
        self.notify=notify;self.stop=stop;self.ready=0.;self.retries=0
        self.deadline=None;self.count=0
    def check(self):
        if self.stop.is_set():raise Problem('STOPPED')
        if self.deadline is not None and time.monotonic()>=self.deadline:raise Stale('TOO_SLOW')
    def pause(self,seconds,reason=None):
        if not reason:
            if seconds>0 and self.stop.wait(seconds):raise Problem('STOPPED')
        else:
            for left in range(seconds,0,-1):
                if self.stop.is_set():raise Problem('STOPPED')
                self.notify(f'{reason} · 还需等待 {left} 秒，请保持窗口打开')
                if self.stop.wait(1):raise Problem('STOPPED')
        self.check()
    def call(self,key,stage,params=None,ids=None,lookup=None):
        import socket
        errors=0
        while True:
            self.check()
            self.pause(max(0.,self.ready-time.monotonic()))
            self.notify(stage)
            self.count+=1
            try:
                try:
                    return request_once(key,params,ids,lookup)
                finally:
                    # Space from response completion, including failed attempts.
                    self.ready=time.monotonic()+(5 if lookup is not None else 2)
            except Limited as exc:
                wait=max((65,130,260)[self.retries],exc.seconds+2)
                if self.retries>=2 or wait>600:
                    raise Limited(wait,stage) from None
                self.retries+=1
                self.pause(wait,f'{stage} · HTTP 429，自动重试 {self.retries}/2')
                continue
            except ssl.SSLError:
                raise
            except Problem as exc:
                if str(exc) not in ('HTTP_502','HTTP_503','HTTP_504') or errors>=2:raise
            except (TimeoutError,ConnectionError,socket.gaierror,http.client.IncompleteRead):
                if errors>=2:raise
            errors+=1
            self.pause((5,15)[errors-1],f'{stage} · 暂时连接失败，重试 {errors}/2')

from contextlib import contextmanager
from contextvars import ContextVar

_window=ContextVar('read_window',default=None)


@contextmanager
def read_window():
    """One synchronous group of reads. No cached rows, retries or cross-round socket."""
    require(_window.get() is None)
    state={'conn':None,'opens':0,'reads':0}
    token=_window.set(state)
    try:
        yield state
    finally:
        _window.reset(token)
        if state['conn'] is not None:state['conn'].close()


class TimedPage(list):
    """Request clock and two freshness fields only. Never retain request headers."""
    __slots__=('stamp',)

def request_once(key,params=None,ids=None,lookup=None):
    if (root/"OFFLINE_ONLY").is_file():
        raise Problem("OFFLINE_FIXTURE")
    body=None
    if lookup is not None:
        method,path='GET','/v2/search-items-by-name'
        query={'api':key,'game':'csgo','name':lookup,'minified':1}
    elif ids is None:
        method,path='GET','/v2/buy-orders'
        query={'api':key,'game':'csgo',**params}
    else:
        require(0<len(ids)<=1000 and all(isinstance(x,str) and x.isdigit() for x in ids))
        method,path='POST','/v1/check-availability'
        query={'api':key};body=json.dumps({'item_ids':ids}).encode('ascii')
    window=_window.get() if lookup is None else None
    c=None
    if window is not None:
        window['reads']+=1
        c,window['conn']=window['conn'],None
    if c is None:
        c=http.client.HTTPSConnection('api.waxpeer.com',context=ssl.create_default_context(),timeout=35)
        if window is not None:window['opens']+=1
    keep=False
    try:
        started,ticks=time.time_ns(),time.monotonic_ns()
        c.request(method,path+'?'+urllib.parse.urlencode(query,doseq=True),body=body,
                  headers={'Accept':'application/json','Content-Type':'application/json'})
        r=c.getresponse()
        if r.status==429:raise Limited(wait_hint(r))
        if r.status!=200:raise Problem('HTTP_'+str(int(r.status)))
        data=r.read(8000001)
        require(len(data)<=8000000)
        try:v=json.loads(data)
        except ValueError:raise Problem('SCHEMA') from None
        require(isinstance(v,dict))
        if v.get('success') is not True:raise Problem('REFUSED')
        if lookup is not None:
            result=v.get('items')
            if isinstance(result,dict):result=result.get(lookup,[] if not result else None)
            require(type(result)==list and len(result)<=50 and all(isinstance(t,dict) and t.get('name')==lookup for t in result))
            return result
        rows=v.get('items' if ids is not None else 'orders')
        require(type(rows)==list and all(type(r)==dict for r in rows))
        if window is not None:
            # Never carry an incomplete response over to another request.
            require(r.isclosed() and r.length in (None,0))
            if not r.will_close and c.sock is not None:
                window['conn']=c
                keep=True
        if path in ('/v2/buy-orders','/v1/check-availability'):
            last,spent=time.time_ns(),time.monotonic_ns()-ticks
            result=TimedPage(rows)
            result.stamp=None
            try:
                d=parsedate_to_datetime(r.getheader('Date',''))
                if (d.tzinfo is not None and r.getheader('Age') in (None,'0')
                    and last>=started and abs(last-started-spent)<=50000000):
                    result.stamp=[started//1000000,(last+999999)//1000000,int(d.timestamp())*1000]
            except (ValueError,TypeError,OverflowError,OSError):
                pass
            return result
        return rows
    finally:
        if not keep:c.close()
def read(key,names,own,pace,stage,*,first_page=None):
    rows=[]
    for offset in range(0,10001 if own else 2001,100):
        p=dict(name=names,skip=offset)
        if own:p['own']=1
        # A metered first page may already have been acquired before self exclusion.
        page=(first_page if offset==0 and first_page is not None and not own
              else pace.call(key,stage+f' · 第 {offset//100+1} 页',params=p))
        require(len(page)<=100)
        for r in page:require(r.get('name') in names and r.get('game')=='csgo' and type(r.get('id'))==int and r['id']>0)
        rows+=page
        if len(page)<100:
            if own and len({x['id'] for x in rows})!=len(rows):raise Problem('OWN_INCOMPLETE')
            return rows
    if not own and len(names)>1:
        middle=len(names)//2
        return read(key,names[:middle],False,pace,stage)+read(key,names[middle:],False,pace,stage)
    raise Problem('OWN_INCOMPLETE' if own else 'BOOK_LIMIT')
def eligible(x):return not faults(x)
def partition(a,b,own,index,alias=None):
    def clean(rows):
        count=Counter(x['id'] for x in rows)
        return {x['id']:x for x in rows if x['id'] not in own and count[x['id']]==1 and eligible(x)}
    a,b=clean(a),clean(b)
    out=[];unknown=[]
    for i,x in a.items():
        y=b.get(i)
        if y is None or y['by']!=x['by'] or x['filters']!=y['filters']:continue
        quote=dict(price=min(x['price'],y['price']),remaining=min(r['amount']-r['filled'] for r in [x,y]),filters=x['filters'])
        if alias is not None:quote['tag']=alias.setdefault(i,len(alias)+1)
        if x['by'] is None:
            unknown.append(quote)
        else:
            quote['buyer']=index.setdefault(x['by'],len(index)+1)
            out.append(quote)
    return tuple(sorted(rows,key=lambda row:-row['price']) for rows in (out,unknown))

def screen(data,ids,assets):
    good={};counts=Counter(str(r.get('item_id','')) for r in data)
    for r in data:
        k=str(r.get('item_id',''))
        if counts[k]!=1 or k not in ids:continue
        a=assets[k];f=r.get('float')
        if r.get('name')!=a['name'] or r.get('delivery') not in ('instant','regular') or r.get('unlock_at') or r.get('send_until'):continue
        if type(f) not in (int,float) or not abs(f-float(a['w']))<=1e-7:continue
        if a['seed'] is not None and any(r.get(z) is not None and r[z]!=a['seed'] for z in ['paint_seed']):continue
        if a['paint'] is not None and r.get('paint_index') is not None and r['paint_index']!=a['paint']:continue
        if type(r.get('price'))!=int or not 0<r['price']<10**9:continue
        good[k]=r['price']
    return good
def acquire(key,reserve,names,notify,stop,alias=None,pace=None):
    pace=pace or Pace(notify,stop)
    for epoch in range(2):
        try:
            pace.deadline=time.monotonic()+420
            return _measure(key,reserve,names,notify,stop,alias,pace)
        except Stale:
            if epoch or not pace.retries:raise
            notify('本轮等待过长，已舍弃旧报价，重新核验材料和买单一次')
        finally:pace.deadline=None

def _measure(key,reserve,names,progress,stop,alias,pace):
    assets={i:dict(name=v[1],w=v[2],paint=v[4],seed=v[3]) for i,v in reserve.items()}
    def check():
        if stop.is_set():raise Problem('STOPPED')
    def availability(turn):
        check()
        if not reserve:return {}
        ans={}
        for start in range(0,len(reserve),900):
            check()
            batch=list(reserve)[start:start+900]
            stage=f'材料核验 {turn}/2 · 第 {start//900+1} 批'
            ans.update(screen(pace.call(key,stage,ids=batch),batch,assets))
        return ans
    start=now().isoformat()
    if reserve:progress('第 1 轮材料核验')
    a=availability(1)
    passes=[];own=set()
    groups=[names[j:j+14] for j in range(0,len(names),14)]
    for j in range(3):
        if j==1:
            progress('两次买单查询间隔 12 秒')
            if stop.wait(12):raise Problem('STOPPED')
        rows={n:[] for n in names}
        for i,group in enumerate(groups):
            check();stage=['买单 1/2','买单 2/2','排除本人订单'][j]+f'   {i+1}/{len(groups)}'
            for o in read(key,group,j==2,pace,stage):
                if j==2:own.add(o['id'])
                else:rows[o['name']].append(o)
        if j<2:passes.append(rows)
    if reserve:progress('第 2 轮材料核验')
    b=availability(2)
    pace.check()
    books={};index={}
    for n in names:
        z,u=partition(passes[0][n],passes[1][n],own,index,alias)
        books[n]=dict(orders=z,unknown_quotes=u)
    live={i:[max(a[i],b[i]),*reserve[i][1:]] for i in a.keys()&b.keys()}
    return dict(format="PYCSON32",utc=start,end=now().isoformat(),frame=dict(d=live),books=books)
