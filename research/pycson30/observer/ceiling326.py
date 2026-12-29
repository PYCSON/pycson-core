"""Read-only observation bound, for the 2026-12-28 offline review and matching research export."""
from collections import Counter, defaultdict
from itertools import combinations_with_replacement
from pathlib import Path
import json, sqlite3, sys, zipfile
import pair316 as pair
import fit317 as f
from fit317 import e

def window(archive,review):
    meta=json.loads(Path(review).read_text(encoding='utf-8-sig'))
    audit=meta['offline_audit']
    seq,=[x['seq'] for x in audit['paired_windows'] if x['gap'] is False]
    with zipfile.ZipFile(archive) as z:
        names={int(k):v for k,v in json.loads(z.read('manifest.json'))['names'].items()}
        scans=[json.loads(l) for l in z.open('scans.jsonl')]
        a,b,c,d=[x for x in scans if seq-3<=x[0]<=seq]
        span=(d[1],a[2],d[3])
        if ([x[4] for x in (a,b,c,d)]!=['asks','bids']*2 or
            any(x[1]!=d[1] or x[0]!=seq-3+i for i,x in enumerate([a,b,c,d])) or
            not a[2]<=a[3]<=b[2]<=b[3]<=c[2]<=c[3]<=d[2]<=d[3]<=a[2]+180000):
            raise ValueError('scan ordering')
        def data(x,k):
            r=x[7][k]
            if len(r)!=x[6] or len(set(t[1] for t in r))!=len(r): raise ValueError('rows')
            return {t[1]:t for t in r}
        def events():
            for line in z.open('events.jsonl'):
                _,sid,ms,n,key,kind,mills,wear,delivery,paint,_=json.loads(line)
                if sid==span[0] and span[1]<=ms<=span[2]:
                    yield sid,ms,bytes.fromhex(key),n,kind,mills,wear,delivery,paint
        db=sqlite3.connect(':memory:')
        db.execute('CREATE TABLE health(seq,sid,ms,kind,reason,value)')
        db.executemany('INSERT INTO health VALUES (?,?,?,?,?,?)',map(json.loads,z.open('health.jsonl')))
        if pair._health(db,span) is not False: raise ValueError('gap')
        db.execute('CREATE TABLE tape(sid,ms,item,n,kind,mills,wear,delivery,paint)')
        db.executemany('INSERT INTO tape VALUES (?,?,?,?,?,?,?,?,?)',events())
        rows,_=pair._materials(db,span,names,data(a,'rows'),data(c,'rows'),f.ST['inputs'])
        db.close()
        book,known=pair._depth(names,data(b,'orders'),data(d,'orders'),f.ST['outputs'])
        orders=[r for x in scans if x[4]=='bids' for r in x[7]['orders']]
        ids=[r[3] for r in orders if r[3] is not None]
        counts=Counter((x[0],r[0]) for x in scans if x[4]=='bids' for r in x[7]['orders'] if r[3] is not None)
        stats=dict(seq=seq,orders=len(orders),identified=len(ids),aliases=len(set(ids)),
                   max_identified_rows_per_title_scan=max(counts.values(),default=0),
                   paired_titles5=sum(len(v)==5 for v in book.values()),
                   known_titles5=sum(len(v)==5 for v in known.values()))
        ref=audit['clean_plan']
        val=f.recompute(ref['mix'],ref['outputs'],f.proceeds(f.ST,book),ref['cost'])
        if not val or any(abs(x-y)>1e-7 for x,y in zip(ref['net'],val['net'])): raise ValueError('wrong exit')
        return rows,book,known,stats

def search(rows,book,known,k,floor_mills=0):
    # Each short-lived ticket may choose ANY normalized wear in [0,1].
    # No anchor quote or availability is inferred.
    if k not in (1,2) or not 0<=floor_mills<=1000*k: raise ValueError('k')
    cash=f.proceeds(f.ST,book)
    decks=defaultdict(list)
    for x in e.merge(e.item(f.ST,r) for r in rows):
        decks[f.ST['inputs'][x.skin][0]].append(x)
    proj={(g,n):v for g in decks for n,v in enumerate(zip(*f.p.projections(decks[g])))}
    work=e.Work(100000000)
    layers={}
    best={}
    groups={v[0] for v in f.ST['inputs'].values()}
    for zone in f.zones(f.ST,cash,groups):
        # Partition by full common grade interval. Omitted groups impose no constraints.
        fourth={g:sum(cash[t][2] for t in line[2])/20 for g,line in zone.items()}
        gs=sorted(zone.keys() & decks.keys(),key=lambda g:(-fourth[g]+decks[g][0].price*e.BUY/1000,g))
        for anchors in combinations_with_replacement(sorted(zone),k):
            start=sum(fourth[g] for g in anchors)
            def visit(i,left,jobs,gross,face):
                # Optimistic fourth receipt minus site fee and procurement.
                # Relax remaining base tickets to repeated cheapest per group.
                if left and i==len(gs): return
                def beaten(tag,m):
                    gain=max((fourth[g]/m-e.BUY*decks[g][0].price/1000 for g in gs[i:]),default=0)
                    ub=((gross/m-e.SITE+left*gain)/e.BUY)*1000-face
                    return ub<best.get(tag,{}).get('mills',0)-1e-5
                if beaten('base',1) and beaten('stress',1.01):return
                if left:
                    g=gs[i]
                    for n in range(min(left,len(decks[g])), -1,-1):
                        visit(i+1,left-n,jobs+(((g,n),) if n else ()),gross+n*fourth[g],
                              face+sum(x.price for x in decks[g][:n]))
                    return
                mix=Counter(dict(jobs));mix.update(anchors)
                titles={g:zone[g][2] for g in mix}
                pay=f.recompute(mix,titles,cash,0)
                if not pay:return
                lo=max(zone[g][0] for g in mix)
                hi=min(zone[g][1] for g in mix)
                upper=hi-(floor_mills*e.UNIT+999)//1000
                if upper<=max(0,lo-k*e.UNIT):return
                result=f.old._cheapest(jobs,max(0,lo-k*e.UNIT),upper,decks,proj,layers,work)
                if not result:return
                paid,picks=result
                wear=sum(x.norm for x in picks)
                caps=f.caps(paid,pay)
                for tag,m,key in [('base',1,'joint_cap'),('stress',1.01,'stress_cap')]:
                    if caps[key] is None:continue
                    mills=round(1000*caps[key])
                    if mills<=best.get(tag,{}).get('mills',-1):continue
                    def net(price):return [v-m*f.old._bill(paid+price) for v in pay['net']]
                    if f.old._margin(net(mills))< -1e-9 or f.old._margin(net(mills+1))>=0:raise ArithmeticError()
                    best[tag]=dict(mills=mills,anchors=anchors,support=dict(jobs),face=paid/1000,
                        mix=dict(mix),wear_sum_min=max(floor_mills/1000,(lo-wear)/e.UNIT),
                        wear_sum_exclusive=(hi-wear)/e.UNIT,net=net(mills),
                        next_margin=f.old._margin(net(mills+1)),
                        visible=[len(known[t]) for ts in titles.values() for t in ts],
                        outputs=titles)
            visit(0,10-k,(),start,0)
    return dict(pool=sum(map(len,decks.values())),**best)

if __name__=='__main__':
    rows,book,known,stats=window(*sys.argv[1:])
    print(json.dumps(dict(stats=stats,order_only={str(low):{k:search(rows,book,known,k,low) for k in (1,2)} for low in (0,10,50,100,200)}),
                     ensure_ascii=False,indent=2))
