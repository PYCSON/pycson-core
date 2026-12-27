"""One read-only screen, optional synchronized confirmation, no persisted IDs."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone,timedelta
from pathlib import Path
import json
import os
import struct
import tempfile
import time
import collector as wx
import engine315 as e
import observe314 as obs
import watch314 as w

ZONE=timezone(timedelta(hours=8))


class Meter(obs.Spaced):
    def call(self,*args,**kw):
        self.count+=1
        return super().call(*args,**kw)


def clean(pool):
    return [[r[5],r[2],struct.unpack('>f',bytes.fromhex(r[1].rsplit('#',1)[1]))[0],r[3]] for r in pool]


def save(folder,d):
    folder=Path(folder)
    folder.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile('w',dir=folder,encoding='utf-8',delete=False) as f:
        src=Path(f.name)
        try:
            json.dump(d,f,allow_nan=False,ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            dest=folder/('check315_'+d['code']+'_'+datetime.now(ZONE).strftime('%Y%m%d_%H%M%S_%f')+'.json')
            src.replace(dest)
            return dest
        finally:
            f.close()
            src.unlink(missing_ok=True)


def capture(code,key,other,extra,notify,stop,full=False,widen=False,confirm_all=False):
    if widen and (code!="fowl" or not full):raise ValueError("B full only")
    pulse_mode=code=='pulse'
    if pulse_mode:
        import pulse315 as pulse
        p=pulse.P
        full=True
    else:p=e.profile(code)
    if not key or other==key or len(key)>512 or len(other)>512:raise ValueError('credentials')
    e.amount(extra)
    pace=Meter(notify,stop)
    pace.check()
    base=time.monotonic()
    pace.deadline=base+180
    notify('一次预搜本组全部品名')
    refs=w.discover(key,p)
    pace.count+=1
    pace.pause(4)
    coverage={}
    if widen:
        from width315 import discover
        refs,coverage=discover(key,refs,pace)
    if not refs and not other and not (pulse_mode and confirm_all):raise wx.Problem('NO_LISTINGS')
    clock,stamps,offers,orders=[],[],[],[]
    syncbase=time.monotonic()
    engine=None
    def result(kind,rows,book,known,reason):
        pace.check()
        return dict(**({'first':first} if pulse_mode else {}),**({'width':coverage} if coverage else {}),format='check315',kind=kind,code=code,rows=rows,book=book,known=known,
                    extra=extra,reason=reason,wx_calls=pace.count,market_calls=len(stamps),
                    started=datetime.fromtimestamp(clock[0],ZONE).isoformat(timespec='seconds'),
                    elapsed=round(time.monotonic()-base,3),pass_seconds=[round(t-clock[0],3) for t in clock])

    with ThreadPoolExecutor(max_workers=1) as thread:
        for i in (1,2):
            pace.check()
            clock.append(time.time())
            stage=f'同步 {i}/2'
            if other:job=thread.submit(w.parallel_book,other,p)
            a=time.time()
            raw=pace.call(key,stage+' · 逐件挂牌',ids=list(refs)) if refs else []
            b=time.time()
            pool=w.listed(p,refs,raw)
            if other:
                m,n,parallel=job.result()
                if abs(a-m)>5 or max(b,n)-min(a,m)>30:raise wx.Problem('CLOCK')
                stamps.append([a,b,m,n])
                pool.update({('Market',k):v for k,v in parallel.items()})
            offers.append(pool)
            if i==1 and not full:
                rows=clean(pool.values())
                engine=e.Engine(code,rows)
                if not engine.quote({},extra=extra)['feasible']:
                    clock.append(time.time())
                    return result('prefilter',rows,{},{},'unfilled')
            orders.append(wx.read(key,list(p['outputs']),False,pace,stage+' · 买单'))
            clock.append(time.time())
            if i==1:
                if pulse_mode:
                    first=clean(pool.values())
                    typed=pulse.prices(first)
                    bids,_=w.depth(p,orders[0],orders[0],set(),5)
                    upper=pulse.optimistic(typed,bids,extra)
                    hits=len(pulse.flags(typed,pulse.references(typed)))
                    notify(f'第一批可见 {len(e.merge(typed))} 件，候选低价 {hits} 件')
                    if not confirm_all and (upper is None or (not hits and upper < -1.)):
                        return result('prefilter',[],bids,{},'no_depth' if upper is None else 'far')
                if not full:
                    # Common two-pass assets form a subset, with asks only increasing.
                    # Excluding own bids and taking the lower of both prices can only
                    # lower this optimistic quote. Never promote it to confirmed depth.
                    top,_=w.depth(p,orders[0],orders[0],set(),1)
                    upper=engine.quote(top,extra=extra)['q1_upper']
                    if upper is None or upper<=0.:
                        return result('prefilter',rows,top,{},'incomplete' if upper is None else 'nonpositive')
                pace.pause(25,'保留两次报价之间的观察间隔')
        own={r['id'] for r in wx.read(key,list(p['outputs']),True,pace,'排除本人买单')}
        clock[-1]=time.time()
    w.aligned(clock,stamps)
    if abs(clock[-1]-clock[0]-(time.monotonic()-syncbase))>2:
        raise wx.Problem('CLOCK')
    book,known=w.depth(p,*orders,own,5)
    rows=clean(w.stable(*offers))
    return result('double',rows,book,known,'checked')


def evaluate(d,focus=None,quotes=(),extra=None,previous=None,cut=None):
    if d['format']!='check315' or d['kind'] not in ('archive','prefilter','double'):
        raise ValueError('file type')
    code=d['code']
    if extra is None:extra=d['extra']
    e.amount(extra)
    focus=focus or next(iter(e.profile(code)['inputs']))
    if previous and previous.code==code and previous.core==focus:
        engine=previous
        engine.refresh(d['rows'])
    else:engine=e.Engine(code,d['rows'],focus=focus)
    book=e.ladder(engine.p,d['book'])
    known=e.ladder(engine.p,d['known'])
    if d['kind']!='double' and any(len(v)>1 for v in book.values()):
        raise ValueError('single pass depth')
    baseline=engine.quote(book,extra=extra,known=known)
    if cut is not None:
        if quotes or type(cut)!=int or not 0<=cut<=99:raise ValueError('rate')
        quotes=[[n,s,w,((round(v*1000)*(100-cut)+99)//100)/1000] for n,s,w,v in baseline['pair']]
    event=engine.quote(book,quotes,extra,known) if quotes else None
    caps={}
    if quotes and len({r[1] for r in quotes})==1:
        caps=engine.inverse(book,[r[2] for r in quotes],quotes[0][1],extra)
    elif quotes:
        for key in ('q1','risk'):
            z=event[key]
            if not z:continue
            limits=z['caps']
            values=[limits['first_one']] if key=='q1' else [limits['second_one'],limits['third_even']]
            if None not in values:caps[key]=dict(mix=z['mix'],cap=min(values),optimal=False,split=True)
    return engine,dict(quotes=quotes,baseline=baseline,event=event,inverse=caps,
                       review=d['kind']=='double' and baseline['diverse_pass'])


NEW=('djinn','xiang','fowl')


def exits(key,notify,stop):
    """One common exit snapshot. No joining with older listings, by design."""
    if not key or len(key)>512:raise ValueError('credential')
    pace=Meter(notify,stop)
    pace.check()
    base=time.monotonic()
    pace.deadline=base+180
    titles=list(dict.fromkeys(n for code in NEW for n in e.profile(code)['outputs']))
    def pages(own,stage):
        return [x for i in range(0,len(titles),12)
                for x in wx.read(key,titles[i:i+12],own,pace,stage)]
    start=time.time()
    first=pages(False,'产物买单 1/2')
    mid=time.time()
    pace.pause(25,'等待第二次买单')
    again=time.time()
    second=pages(False,'产物买单 2/2')
    own={x['id'] for x in pages(True,'排除本人买单')}
    clock=[start,mid,again,time.time()]
    w.aligned(clock,[])
    if abs(clock[-1]-clock[0]-(time.monotonic()-base))>2:raise wx.Problem('CLOCK')
    book,known=w.depth(dict(outputs=titles),first,second,own,5)
    pace.check()
    return dict(format='check315',kind='exits',code='depth',book=book,known=known,
                started=datetime.fromtimestamp(start,ZONE).isoformat(timespec='seconds'),
                elapsed=round(time.monotonic()-base,3),wx_calls=pace.count,market_calls=0,
                pass_seconds=[round(v-start,3) for v in clock])


def exit_metrics(d):
    if d['kind']!='exits' or d['format']!='check315':raise ValueError('not a depth report')
    report={}
    for code in NEW:
        p=e.profile(code)
        titles=p['outputs']
        def read(k):return e.ladder(p,{n:d[k][n] for n in titles})
        book=read('book')
        known=read('known')
        if any(len(known[n])>len(book[n]) or any(v>u for u,v in zip(book[n],known[n])) for n in book):
            raise ValueError('bad buyer counts')
        mix=p['allocation']
        seq=e.gross(p,mix,book)
        price=[v*e.SELL if v is not None else None for v in seq]
        cap=min(price[1]-1,price[2]) if price[2] is not None else None
        peak=max(wt*book[n][2] for n,wt in e.weight(p,mix).items())/seq[2] if seq[2] else None
        report[code]=dict(cap=cap,peak=peak,passed=bool(cap and cap>0 and peak<=.45 and
                          min(book[n][2] for n in book)*.9506*.98>=12),
                          returns=price[:3],size=len(book),missing=[n for n in book if len(book[n])<3],
                          named=sum(len(v)>=3 for v in known.values()))
    return report
