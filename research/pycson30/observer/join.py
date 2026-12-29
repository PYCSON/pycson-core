"""Read-only A/B support bounds for one BUFF window. No positive qualification."""
from contextlib import closing
from fractions import Fraction as F
from itertools import pairwise
from pathlib import Path
import json,sqlite3,struct,sys,zlib,time
import exposure
from exposure import v,check,PR

TRADE=('instant','regular')
BAD={'connecting','subscribed','lost','invalid','stream_disabled','disconnected','clock_gap','http_error','cooldown'}
SPECS={}
for family,k in enumerate(PR[2]):
    for name,l,h in v.CAT[k]['inputs']:
        for j,grade in enumerate(v.GRADES):
            SPECS[PR[3]+name+' ('+grade+')']=(family,F(str(l))/100,F(str(h))/100,j)

def read_frame(kind,size,packed):
    dec=zlib.decompressobj()
    data=json.loads(dec.decompress(packed,2000000),object_pairs_hook=v.uniq)
    check(dec.eof and not dec.unused_data)
    rows=data['rows' if kind=='asks' else 'orders']
    check(type(rows) is list and len(rows)==size)
    out={}
    for r in rows:
        check(type(r)is list and len(r) in ((7,) if kind=='asks' else (4,5))
              and v.number(r[0]) and v.alias(r[1]) and r[1] not in out and v.number(r[2]) and r[2]<10**9)
        if kind=='asks':
            check(type(r[3]) in (float,int) and 0<=r[3]<=1)
        out[r[1]]=r
    return out

def shape(r,names):
    name=names.get(r[0])
    if name not in SPECS or r[6] not in TRADE:return None
    group,lo,hi,k=SPECS[name]
    f=F(str(r[3]))
    if not (lo<=f<=hi and v.EDGES[k]<=f and (f<v.EDGES[k+1] or k==4 and f==1)):return None
    return (group,(f-lo)/(hi-lo),name.split(' (')[0],struct.pack('f',float(f)))

def pool(names,A,B,events,ae,be,first,last):
    # This test is restricted to B-verified rows, with no new listings inferred from the tape.
    # The first BUFF request fixes the face price. Later improvements cannot save a row.
    seen={};weak=set();invalid=set();prices={k:r[2] for k,r in B.items()}
    for t,k,n,kind,p,w,deliv,paint in events:
        if k not in B:continue
        r=B[k]
        if t<=ae:continue
        bad=(kind not in ('new','update') or n!=r[0] or deliv not in TRADE or not v.number(p)
             or w is not None and struct.pack('f',w)!=struct.pack('f',r[3])
             or paint is not None and r[4] is not None and paint!=r[4])
        if t<=be:
            if bad or kind=='new':weak.add(k)
            continue
        if bad or kind=='new' or t>first and p>prices[k]:
            invalid.add(k)
        elif t<=first:prices[k]=p
    for key,r in B.items():
        if key in invalid:continue
        attrs=shape(r,names)
        if not attrs:continue
        fam,wear,name,bits=attrs
        a=A.get(key)
        stable=bool(a and key not in weak and a[0]==r[0] and a[3:6]==r[3:6] and a[6] in TRADE)
        # Same skin/float is one physical bucket. Use the cheapest observed quote
        # and permit a support role if any alias in the bucket persisted (relaxation).
        k=(name,bits)
        if k in seen:
            prior=seen[k]
            if wear!=prior[1]:raise ValueError('float precision collision')
            seen[k]=(fam,wear,min(prices[key],prior[2]),stable or prior[3])
        else:seen[k]=(fam,wear,prices[key],stable)
    return list(seen.values())

def min_weighted(rows,counts,support,mult,only_base):
    # For each family choose the support count explicitly. Unrestricted slots are
    # assigned by how many additional persistent vs other tickets they consume.
    by=[[[],[]],[[],[]]]
    for group,w,p,held in rows:
        by[group][int(held)].append(p+mult*w)
    def subtotal(a,k):
        return sum(sorted(a)[:k]) if 0<=k<=len(a) else None
    vals=[]
    for left in range(support+1):
        base=[left,support-left]
        if any(t>n for t,n in zip(base,counts)):continue
        price=F(0)
        for i,n in enumerate(counts):
            total=base[i] if only_base else n
            possibilities=[]
            for used in range(base[i],total+1):
                a=subtotal(by[i][1],used);b=subtotal(by[i][0],total-used)
                if a is not None and b is not None:possibilities.append(a+b)
            if not possibilities:break
            price+=min(possibilities)
        else:vals.append(price)
    return min(vals,default=None)

def bound(rows,seg,cap,support):
    counts=[cap['gallery'],cap['cs20']]
    lo,hi=F(seg['x_ge'])*10,F(seg['x_lt'])*10
    ceiling=cap['max_face_mills']
    m=min_weighted(rows,counts,support,0,True)
    out=dict(base=support,remaining=10-support,**cap)
    if m is None:return dict(out,result='insufficient_AB_base')
    out['support_face_floor_mills']=int(m)
    if m>ceiling:return dict(out,result='base_alone_too_costly')
    # Increasing the set of admissible fillers to every eligible B row gives
    # a necessary cost bound. For any ten-item selection with sum wear w in
    # [lo,hi), cost >= min(cost+lambda*w)-lambda*(hi if lambda>=0 else lo).
    # No positive match is inferred from the relaxed optimum.
    floor=None
    for mult in (0,1000,-1000,5000,-5000,10000,-10000,30000,-30000,100000,-100000):
        m=min_weighted(rows,counts,support,mult,False)
        if m is None:return dict(out,result='insufficient_B_rows')
        val=m-mult*(hi if mult>=0 else lo)
        if floor is None or val>floor:floor=val
    out['ten_face_floor_mills']=-(-floor.numerator//floor.denominator)
    return dict(out,result='B_pool_too_costly' if floor>ceiling else 'unresolved')

def link(db,view):
    if db.execute('PRAGMA user_version').fetchone()!=(316,):return dict(status='wrong_schema')
    low,high=view['material_end_inclusive_ms']
    first,last=view['start_ms'],view['last_ms']
    check(low==last-30000 and high==first and low<=high)
    hit=db.execute("SELECT seq,sid,end_ms FROM scan WHERE kind='asks' AND end_ms BETWEEN ? AND ? LIMIT 2",(low,high)).fetchall()
    if not hit:
        before=db.execute("SELECT max(end_ms) FROM scan WHERE kind='asks' AND end_ms<?",(low,)).fetchone()[0]
        after=db.execute("SELECT min(end_ms) FROM scan WHERE kind='asks' AND end_ms>?",(high,)).fetchone()[0]
        return dict(status='no_B_in_window',earlier_gap_ms=low-before if before else None,
                    later_gap_ms=after-high if after else None)
    if len(hit)!=1:return dict(status='ambiguous_B')
    seq,sid,end=hit[0]
    status=dict(ms_first_after_B=first-end,ms_last_after_B=last-end)
    ss=db.execute('SELECT seq,sid,start_ms,end_ms,kind,size,packed FROM scan WHERE seq BETWEEN ? AND ? ORDER BY seq',(seq-2,seq+1)).fetchall()
    if len(ss)!=4:return dict(status,status='missing_AB')
    frames=[]
    for i,(index,session,a,z,kind,size,packed) in enumerate(ss):
        if (index!=seq-2+i or session!=sid or a>z or kind!=('asks','bids')[i%2]
            or i and ss[i-1][3]>a):return dict(status,status='nonconsecutive_AB')
        frames.append(read_frame(kind,size,packed))
    start=ss[0][2];finish=max(ss[-1][3],last)
    if finish-start>180000 or db.execute("SELECT 1 FROM scan WHERE seq>? AND start_ms<=? LIMIT 1",(seq+1,last)).fetchone():
        return dict(status,status='overlap_or_delay')
    if not frames[0] or not frames[2]:return dict(status,status='empty_AB')
    span=(sid,start,finish);times=[start]
    for t,kind,val in db.execute('SELECT ms,kind,value FROM health WHERE sid=? AND ms BETWEEN ? AND ? ORDER BY ms',span):
        if kind in BAD:return dict(status,status='health_gap')
        if kind=='traffic':
            if not val:return dict(status,status='traffic_gap')
            times.append(t)
    times.append(finish)
    if len(times)<3 or any(y-x>8000 for x,y in pairwise(times)):return dict(status,status='traffic_gap')
    names=dict(db.execute('SELECT n,name FROM instrument'))
    check(all(r[0] in names for f in frames for r in f.values()))
    ev=db.execute('SELECT ms,lower(hex(item)),n,kind,mills,wear,delivery,paint FROM tape WHERE sid=? AND ms BETWEEN ? AND ? ORDER BY ms,seq LIMIT 5001',(sid,start,last)).fetchall()
    if len(ev)>5000:return dict(status,status='event_budget')
    rows=pool(names,frames[0],frames[2],ev,ss[0][3],end,first,last)
    status.update(status='AB_clock_only',B_eligible_by_family=[sum(r[0]==i for r in rows) for i in range(2)],
        persistent_by_family=[sum(r[0]==i and r[3] for r in rows) for i in range(2)])
    # Price floors from the current material window only. No exit price required.
    status['support_only']=[]
    for k in (8,9):
        for left in range(1,10):
            floor=min_weighted(rows,(left,10-left),k,0,True)
            if floor is not None:
                status['support_only'].append(dict(base=k,gallery=left,cs20=10-left,minimum_mills=int(floor)))
    tests=[]
    for ix,s in enumerate(view['segments']):
        for cap in s.get('ceiling_mills',[]):
            for k in (8,9):
                tests.append(dict(wear_band_index=ix,**bound(rows,s,cap,k)))
    status['screen']=tests
    status['unresolved']=sum(t['result']=='unresolved' for t in tests) if tests else None
    return status

def report(path,src):
    view=exposure.study(src)
    local=dict(status='no_local_db')
    if path.is_file():
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=3)) as db:
            db.execute('PRAGMA query_only=ON');db.execute('PRAGMA trusted_schema=OFF');db.execute('BEGIN')
            local=link(db,view)
    return dict(format='pycson.same_window.1',exit_observation=view,material_check=local,
                confirmed_furnaces=0,ev_usd=None,execution_verified=False)

def save(data,folder):
    # No overwrite and no append to a prior measurement.
    raw=(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode()
    for i in range(100):
        suffix='' if not i else '_'+str(i)
        p=folder/('match_'+data['exit_observation']['window_key'][:12]+suffix+'.json')
        try:
            with p.open('xb') as f:f.write(raw)
            return p
        except FileExistsError:
            if p.is_file() and p.stat().st_size==len(raw) and p.read_bytes()==raw:return p
    raise ValueError('output slots')

