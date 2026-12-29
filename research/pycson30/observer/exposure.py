"""One real passive four-page observation. No unknown order enters an executable book."""
from collections import Counter
from itertools import product, combinations
from math import comb,prod
from pathlib import Path
from fractions import Fraction as F
import json,hashlib
import bands as b
import verify as v
from verify import check

PR=v.PROFILES[0]
G=PR[1]

def scenarios(books,options=None):
    # Every possible top five of a subset after hypothetical filtering.
    # Different product books may lose different IDs. This loosens the bound.
    if options is None:options=[{u:{p} for u,p in r.items()} for r in books]
    count=prod(comb(len(r),5) for r in books)
    if not count:return dict(status='under_five',subsets=0)
    if count>4096:return dict(status='over_budget',subsets=count)
    # If one alias has overlapping offers, only one may be used. Include
    # a lower bid as a possibility when its better sibling fails validation.
    levels=[]
    count=1
    for opts in options:
        cases=[]
        for group in combinations(opts.values(),5):
            if (len(cases)+prod(map(len,group)))*count>4096:
                return dict(status='over_budget',subsets=None)
            cases.extend(sorted(r,reverse=True) for r in product(*group))
        count*=len(cases)
        levels.append(cases)
    best={}
    for ranks in product(*levels):
        for candidate in v.caps(ranks):
            left=candidate['collection_counts'][0]
            best[left]=max(best.get(left,0),candidate['face_cap_mills'])
    return dict(status='visible_quotes_scenario_only',subsets=count,
                ceiling_mills=[dict(gallery=k,cs20=10-k,max_face_mills=best[k]) for k in sorted(best)])

def describe(books,options=None):
    all_ids=set.union(*(set(r) for r in books))
    tops=[{u for u,p in r.items() if p==max(r.values())} for r in books]
    common=set.intersection(*tops)
    minus=[len(set(r)-common) for r in books] if len(common)==1 else None
    pivotal=set.union(*(set(r) if len(r)==5 else set() for r in books))
    hist=Counter(sum(u in r for r in books) for u in all_ids)
    # Remove only one leader per book. If the target appears in any tie,
    # there exists a simultaneous removal of that leader from all four.
    return dict(depth=[len(r) for r in books],distinct_page_ids=len(all_ids),
                ids_by_number_of_products={str(k):hist[k] for k in sorted(hist)},
                ids_among_top_on_all_four=len(common),ties=[len(s) for s in tops],
                left_if_one_shared_top_removed=minus,
                ids_whose_removal_breaks_five=len(pivotal) if all(len(r)>=5 for r in books) else None,
                visible_post_removal_234_fen=[sorted(t.values(),reverse=True)[2:5] for t in books],
                **scenarios(books,options))

def study(path):
    check(path.stat().st_size<1500000)
    raw=path.read_bytes()
    return analyze_body(raw)

def analyze_body(raw):
    digest=hashlib.sha256(raw).hexdigest()
    d=json.loads(raw,object_pairs_hook=v.uniq)
    check(d['reason']=='complete' and d['format']=='pycson.buff.passive.1' and not d.get('synthetic',False))
    diag=b.scan(d)
    check(diag['complete_four_pages'] and diag['goods']==G)
    pp={p['goods']:p for p in d['pages']}
    start=min(p['stamp'][0] for p in pp.values())
    stop=max(p['stamp'][1] for p in pp.values())
    check(stop-start<=30000)
    rows=[r for p in pp.values() for r in p['diagnostic']['rows']]
    stats=Counter()
    for p in pp.values():stats.update(p['stats'])
    view=dict(window_key=diag['window_key'],source_sha256=digest,
        goods=G,start_ms=start,last_ms=stop,span_ms=stop-start,
        material_end_inclusive_ms=[stop-30000,start],rows=len(rows),
        distinct_raw_ids=len({r['user'] for r in rows if r['user']}),
        all_rows_by_fields={k:stats[k] for k in ('uid_missing','uid_null','uid_blank','uid_type','uid_invalid','uid_valid',
          'conditioned','unknown_condition','invalid_quantity','expired_or_unknown','price_invalid','inactive_or_unknown','profile_linked')},
        pages_timing=[dict(goods=g,request_ms=pp[g]['stamp'][0],response_ms=pp[g]['stamp'][1],
                     server_rounded_ms=pp[g]['stamp'][2])for g in G],
        per_title_stages=diag['source_check']['stage_counts'],
        per_title_conditions=diag['input_audit'][0],
        real_zero=sum(r['real'][1]==0 for r in rows),
        frozen_zero=sum(r['frozen'][1]==0 for r in rows),
        expiry_null=sum(r['expiry'][0]=='null' for r in rows),
        profile_mismatch=sum(r['link']=='mismatch' for r in rows),
        num_sum=sum(r['num'][1] or 0 for r in rows),
        strict_ids=diag['source_check']['accounts_per_title'],
        unrestricted_ids=[pp[g]['diagnostic']['visible'] for g in G],
        buyer_confirmed=False,remaining_verified=False,fees_settled=False,executable=False,
        locked_ten=False,confirmed_furnaces=0,ev_usd=None,segments=[])
    base=b.bounds(PR);maps=b.mapping(PR)
    for seg in diag['segments']:
        x=F(seg['x_ge']);books=[];options=[]
        for g,title in zip(G,seg['titles'],strict=True):
            rmap={};opts={}
            for r in pp[g]['diagnostic']['rows']:
                span=b.intersection(r['cond'],maps[g],base)
                if span and span[0]<=x<span[1] and b.exposure(r):
                    opts.setdefault(r['user'],set()).add(r['fen'])
                    rmap[r['user']]=max(rmap.get(r['user'],0),r['fen'])
            check(len(rmap)==title['visible_ids'][0])
            books.append(rmap);options.append(opts)
        view['segments'].append(dict(x_ge=seg['x_ge'],x_lt=seg['x_lt'],**describe(books,options)))
    return view

