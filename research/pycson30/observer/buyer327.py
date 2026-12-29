"""3.27 read-only depth audit. Input identifiers never appear in the report."""
from collections import Counter, deque
import json, zlib, sqlite3
from contextlib import closing
from pathlib import Path
import time

SHAPES=('missing','null','blank','string','integer','other')
RAW_KEYS=frozenset(('public','own_excluded','invalid','conditional','eligible','trimmed','stored','identified','symbols')+
                   tuple(prefix+s for prefix in ('by_','eligible_') for s in SHAPES))


def shape(r):
    if 'by' not in r:return 'missing'
    v=r['by']
    if v is None:return 'null'
    if type(v)==str:return 'string' if v.strip() else 'blank'
    return 'integer' if type(v)==int else 'other'


def trace(public,excluded,orders,eligible):
    """Apply the same exclusion precedence as feed316, and check conservation."""
    c=Counter({n:0 for n in RAW_KEYS})
    for row in public:
        c['public']+=1
        tag=shape(row)
        c['by_'+tag]+=1
        if row['id'] in excluded:c['own_excluded']+=1
        elif not eligible(row):c['invalid']+=1
        elif row['filters'] is not None:c['conditional']+=1
        else:
            c['eligible']+=1
            c['eligible_'+tag]+=1
    c['stored']=len(orders)
    c['trimmed']=c['eligible']-len(orders)
    c['identified']=sum(x['buyer'] is not None for x in orders)
    c['symbols']=len({x['buyer'] for x in orders if x['buyer'] is not None})
    if (c['trimmed']<0 or not 0<=c['eligible_string']-c['identified']<=c['trimmed']
        or c['eligible_null']+c['eligible_string']!=c['eligible']):
        raise ValueError('buyer accounting')
    return dict(sorted(c.items()))


def checked(data,orders):
    # Counter keys are local constants, not arbitrary input copied into exports.
    if set(data)!=RAW_KEYS or any(type(v)!=int or v<0 for v in data.values()):
        raise ValueError('trace shape')
    if (sum(data['by_'+k] for k in SHAPES)!=data['public'] or
        sum(data[k] for k in ('own_excluded','conditional','invalid','eligible'))!=data['public'] or
        data['stored']+data['trimmed']!=data['eligible'] or
        data['stored']!=len(orders) or
        data['identified']!=sum(x[3] is not None for x in orders) or
        data['symbols']!=len({x[3] for x in orders if x[3] is not None})):
        raise ValueError('trace mismatch')
    return data


def audit(db,start,end):
    import fit317 as f
    import pair316 as pair
    names=dict(db.execute('select n,name from instrument'))
    counts=Counter(dict(bids=0,raw_scans=0,legacy_scans=0,order_rows=0,identified_rows=0,
                      title_scans=0,five_orders=0,five_buyers=0,max_known=0,
                      pairs=0,gapped=0,clean=0,order_compatible=0,buyer_compatible=0,
                      stored_ladder_mismatch=0,invalid_scan=0))
    seen=set();buyers=set();titles=Counter();total=Counter();recent=deque(maxlen=4)
    last=None; last_clean=None
    for seq,sid,t0,t1,kind,size,packed in db.execute(
        'select seq,sid,start_ms,end_ms,kind,size,packed from scan where end_ms between ? and ? order by seq',(start,end)):
        rows=pair._decode(kind,size,packed)
        if rows is None:
            counts['invalid_scan']+=1; recent.clear();continue
        recent.append((seq,sid,t0,t1,kind,rows))
        if kind!='bids':continue
        counts['bids']+=1
        dat=json.loads(zlib.decompress(packed))
        if 'buyer_trace327' in dat:
            counts['raw_scans']+=1
            total.update(checked(dat['buyer_trace327'],dat['orders']))
        else:counts['legacy_scans']+=1
        counts['order_rows']+=len(rows)
        seen.update(rows)
        visible=[r[3] for r in rows.values() if r[3] is not None]
        counts['identified_rows']+=len(visible); buyers.update(visible)
        book,known=pair._depth(names,rows,rows,outputs=[names[int(n)] for n in dat['book']])
        for key,prices in dat['book'].items():
            title=names[int(key)]; n=len(known[title])
            counts['title_scans']+=1;counts['max_known']=max(counts['max_known'],n)
            counts['five_orders']+=int(len(book[title])>=5)
            counts['five_buyers']+=int(n>=5)
            if n>=5: titles[title]+=1
            if ([round(x*1000) for x in book[title]]!=prices or
                [round(x*1000) for x in known[title]]!=dat.get('known',{}).get(key,[])):
                counts['stored_ladder_mismatch']+=1
        if len(recent)<4:continue
        a,b,c,d=recent
        if (a[0]+3!=seq or a[2]<start or
            any(x[1]!=sid or x[4]!=k for x,k in zip(recent,('asks','bids','asks','bids'))) or
            not a[2]<=a[3]<=b[2]<=b[3]<=c[2]<=c[3]<=d[2]<=d[3]<=a[2]+pair._SPAN):continue
        gap=pair._health(db,(sid,a[2],t1))
        if gap is None:continue
        counts['pairs']+=1
        if gap:counts['gapped']+=1;continue
        counts['clean']+=1
        orders,distinct=pair._depth(names,b[5],d[5],f.ST['outputs'])
        def breadth(ladder):
            cash=f.proceeds(f.ST,ladder)
            groups={f.ST['outputs'][t][0] for t in cash}
            return max((len(z) for z in f.zones(f.ST,cash,groups)),default=0)
        x,y=breadth(orders),breadth(distinct)
        counts['order_compatible']+=int(x>=2)
        counts['buyer_compatible']+=int(y>=2)
        last_clean=dict(end_ms=t1,order_series=x,buyer_series=y,
                        eligible_outputs=sum(len(v)==5 for v in orders.values()),
                        identified_outputs=sum(len(v)==5 for v in distinct.values()))
        if y>=2:last=last_clean
    counts.update(unique_orders=len(seen),unique_visible_buyers=len(buyers))
    return dict(format='buyer327',counts=counts,raw_public_trace=dict(sorted(total.items())),
                titles5=dict(titles),latest_clean=last_clean,latest_compatible=last,
                note='Buyer depth is a necessary screen only. Raw fields cover instrumented scans only. No purchase or profit inferred.')


def read(path,end=None):
    end=int(time.time()*1000)-12000 if end is None else end
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('BEGIN')
        if db.execute('PRAGMA user_version').fetchone()[0]!=316:raise ValueError('version')
        return audit(db,end-86400000,end)
