"""Read one BUFF 1.1 diagnostic. No network, no transaction, no executable quotes."""
import hashlib, json, sys
from pathlib import Path
from fractions import Fraction as F
from itertools import chain, pairwise
from collections import Counter
import verify as v
from verify import check

def bounds(pr):
    return tuple(map(F,v.profile_info(pr)[1]))

def mapping(pr):
    out=chain.from_iterable(v.CAT[f]['outputs'] for f in pr[2])
    return {g:(F(str(a))/100,(F(str(b))-F(str(a)))/100)
            for g,(_,a,b) in zip(pr[1],out,strict=True)}

def intersection(cond, transform, base):
    check(type(cond) is list and len(cond)==2)
    kind,ab=cond
    if kind=='none':
        check(ab is None)
        return base
    if kind!='wear' or ab is None:
        return None
    check(type(ab) is list and len(ab)==2 and all(type(t) in (float,int) for t in ab))
    l,h=map(lambda z:F(str(z)),ab)
    check(0<=l<h<=1 and all((x*10**9).denominator==1 for x in (l,h)))
    a,m=transform
    lo=max(base[0],(l+v.GUARD-a)/m)
    hi=min(base[1],(h-v.GUARD-a)/m)
    return (lo,hi) if lo<hi else None

def exposure(row,*,require_user=True):
    # Only for ranking visible offers. Never project num into deliverable quantity.
    num,real,fr=(row[k][1] for k in ('num','real','frozen'))
    return ((row['user'] or not require_user) and row['oid'] and row['fen']>0 and row['active']
            and row['order_type'] in ('text','integer','prefixed')
            and num and real is not None and real<=num and fr==0
            and row['created'][2]=='past'
            and (row['expiry'][2]=='future' or row['expiry']==['null','unknown','unknown']))

def book(rows,x,strict=False):
    orders=[]
    for (lo,hi),r in rows:
        if lo<=x<hi and (not strict or r['cond'][0]=='none' and r['qty_ok']
                         and r['time_ok'] and r['link']=='linked'):
            # 1 is a single presence flag, never a filled/remaining volume.
            orders.append([r['user'],r['oid'],r['fen'],1])
    return orders

def rank(orders):
    bids={}
    for u,_,price,_ in orders:
        bids[u]=max(bids.get(u,0),price)
    return sorted(bids.values(),reverse=True)

def held_after_removal(books):
    # Freeze the B leader even if it disappears or bids again in a new order.
    best={}
    for u,o,price,_ in books[0]:
        if u not in best or price>best[u][1]:best[u]=(o,price)
    ordered=sorted(best,key=lambda u:-best[u][1])
    if len(ordered)<5:return None
    survivors=ordered[1:5]
    states=[]
    for b in books[1:]:
        prices={(u,o):p for u,o,p,_ in b}
        states.append([prices.get((u,best[u][0]),0)>=best[u][1] for u in survivors])
    return dict(held_by_round=[sum(a) for a in states],
                held_both=sum(all(a) for a in zip(*states,strict=True)),
                visible_other_ids=[len({u for u,_,_,_ in b if u!=ordered[0]}) for b in books])

def interval(lo,hi):
    return dict(x_ge=str(lo),x_lt=str(hi),approx=[round(float(x),10) for x in (lo,hi)])

def scan(d,db=None,fixed_x=None):
    old=v.analyze(d,db)
    triple=d['format']=='pycson.buff.bcd.1'
    if triple:
        check(old.get('rounds_observed')==3)
    else:
        check(old['status'] in ('single_page_only','conditional_only','below_five'))
    pr=next(p for p in v.PROFILES if p[0]==old['group'])
    full=old['status']!='single_page_only'
    base=bounds(pr)
    check(fixed_x is None or type(fixed_x) is F and base[0]<=fixed_x<base[1])
    transforms=mapping(pr)
    ids=pr[1] if full else [d['pages'][0]['goods']]
    tables=[];edges=set(base);owners={};summary=[];stamps=[]
    for frame in d['rounds'] if triple else [d]:
        table={};seen=set();counts=[]
        stamps.append(sorted((p['goods'],p['stamp']) for p in frame['pages']))
        for p in frame['pages']:
            g=p['goods'];rows=p['diagnostic']['rows'];table[g]=[]
            checks=Counter();blocked=Counter()
            checks['raw_rows']=len(rows)
            checks['unique_ids']=len({r['user'] for r in rows if r['user']})
            checks['sum_display_num']=sum(r['num'][1] or 0 for r in rows)
            for r in rows:
                oid=r['oid']
                if oid is not None:
                    check(oid not in seen and owners.setdefault(oid,(g,r['user']))==(g,r['user']))
                    seen.add(oid)
                for k,bad in [('quantity',not r['qty_ok']),('time',not r['time_ok']),
                              ('profile',r['link']!='linked'),('condition',r['cond'][0]!='none')]:
                    if bad:blocked[k]+=1
                span=intersection(r['cond'],transforms[g],base)
                if span is None:
                    if r['cond'][0]=='wear' and r['cond'][1] is not None:
                        checks['wear_disjoint']+=1
                    else:checks['unparsed']+=1
                elif exposure(r):
                    table[g].append((span,r))
                    edges.update(span)
                    checks['visible_'+r['cond'][0]]+=1
            counts.append(dict(goods=g,counts=checks,strict_blocks_overlap=blocked))
        check(set(table)==set(ids))
        tables.append(table);summary.append(counts)
    key=hashlib.sha256(json.dumps(stamps,separators=(',',':')).encode()).hexdigest()
    if triple:check(key==old['window_key'])
    result=dict(kind='visible_only',window_key=key,synthetic=old['synthetic'],
                complete_four_pages=full,rounds_in_file=len(tables),goods=ids,
                input_audit=summary,base_guard=interval(*base),fixed_x=str(fixed_x) if fixed_x is not None else None,
                matched_materials=False,buyer_confirmation=False,execution_verified=False,
                settled_fees=False,confirmed_furnaces=0,ev_usd=None,source_check=old,segments=[])
    for lo,hi in pairwise(sorted(edges)):
        if fixed_x is not None and not lo<=fixed_x<hi:continue
        x=lo if fixed_x is None else fixed_x
        seg=interval(lo,hi)
        seg['titles']=[]
        for g in ids:
            a,m=transforms[g]
            books=[book(t[g],x) for t in tables]
            strict=[len(rank(book(t[g],x,True))) for t in tables]
            generic=[rank(book([(span,r) for span,r in t[g] if r['cond'][0]=='none'],x)) for t in tables]
            levels=[rank(b) for b in books]
            row=dict(goods=g,wear_ge=str(a+lo*m),wear_lt=str(a+hi*m),
                    visible_ids=[len(b) for b in levels],unrestricted_ids=list(map(len,generic)),
                    strict_unrestricted_ids=strict,
                    visible_B_fen=levels[0][:6],unrestricted_B_fen=generic[0][:6],
                    visible_after_top_ranks_234_B_fen=levels[0][2:5] if len(levels[0])>=5 else None)
            if triple:
                z=v.track_books(books)
                row['same_id_and_order_all']=z['common_accounts_same_order']
                row['B_leader_removed']=held_after_removal(books)
                row['B_top5_kept_price_both']=z['original_top5_held_both']
            seg['titles'].append(row)
        seg['all_four_visible_five_every_round']=full and all(min(r['visible_ids'])>=5 for r in seg['titles'])
        seg['all_four_B_top5_still_visible_CD']=triple and all(r['B_top5_kept_price_both']==5 for r in seg['titles'])
        seg['all_four_visible_B_followers_held_CD']=triple and all(
            (r['B_leader_removed'] or {}).get('held_both')==4 for r in seg['titles'])
        result['segments'].append(seg)
    return result

def run(path,x=None,db=None):
    check(path.stat().st_size<1500000)
    raw=path.read_bytes()
    out=scan(json.loads(raw,object_pairs_hook=v.uniq),db,x)
    out['file_sha256']=hashlib.sha256(raw).hexdigest()
    return out

if __name__=='__main__':
    try:
        check(len(sys.argv) in (2,3))
        print(json.dumps(run(Path(sys.argv[1]), F(sys.argv[2]) if len(sys.argv)==3 else None,v.DB),
                         ensure_ascii=False,indent=2))
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,OSError,ArithmeticError,
            v.sqlite3.Error,v.zlib.error,RecursionError):
        raise SystemExit('未通过核验。请使用单份完整的 1.1 诊断文件及可选的归一化磨损。')
