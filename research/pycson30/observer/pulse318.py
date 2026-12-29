"""Reprice one or two changed listings using only the last closed book.
The later scan can invalidate a signal, never improve its score.
"""
from collections import Counter, defaultdict
from contextlib import closing
from itertools import combinations
from pathlib import Path
import sqlite3

import fit317 as f
from fit317 import ST, coverage, repair
import pair316 as pair

CACHE='study318.sqlite3'
SAVE='review318.json'
TTL=60_000
LIMIT=120_000


def remember(state,frame):
    if state.get('locked') and not state['gap']:
        state['prior_book']=frame['book']


def quote(name,wear,mills,delivery):
    if (name not in ST['inputs'] or delivery not in pair._DELIVERY or
            type(mills) is not int or not 10<=mills<=100_000_000 or
            type(wear) not in (float,int) or not 0<=wear<=1):
        return None
    try:
        return f.e.item(ST,[name,'W',wear,mills/1000])
    except ValueError:
        return None


def read(path,prior,frame):
    uri=Path(path).resolve().as_uri()+'?mode=ro'
    with closing(sqlite3.connect(uri,uri=True,timeout=4)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        names=dict(db.execute('SELECT n,name FROM instrument'))
        sql=('SELECT ms,kind,lower(hex(item)),n,wear,mills,delivery FROM tape '
             'WHERE sid=? AND ms>? AND ms<=? ORDER BY ms,seq LIMIT 4001')
        raw=db.execute(sql,(prior['sid'],prior['end_ms'],frame['end_ms'])).fetchall()
        events=[(t,k,key,quote(names.get(n),w,p,d) if k in ('new','update') else None)
                for t,k,key,n,w,p,d in raw]
        scan=db.execute("SELECT start_ms,size,packed FROM scan WHERE seq=? AND sid=? AND kind='asks'",
                        (frame['seq']-1,frame['sid'])).fetchone()
        if not scan:
            return events,0,{}
        asks=pair._decode('asks',scan[1],scan[2]) or {}
        current={key:quote(names.get(a[0]),a[3],a[2],a[6]) for key,a in asks.items()}
        return events,scan[0],current


def replay(prior,frame,events,ask_start,current,limit=LIMIT,*,matcher=None):
    if len(events)>4000:
        return dict(status='limit')
    cash=f.proceeds(ST,prior['prior_book'])
    areas=defaultdict(set)
    for region in f.zones(ST,cash,{v[0] for v in ST['outputs'].values()}):
        for g,band in region.items():
            areas[g].add(band)
    base={key:f.e.item(ST,[name,'W',raw,p/1000]) for key,name,raw,p in prior.get('locked',())}
    if (base or matcher is None) and (len(base)!=10 or len({x.key for x in base.values()})!=10):
        return dict(status='identity')
    reference=prior['result']['best']['margin'] if base else None
    c=Counter()
    live={}
    selected={}
    for i,(t,kind,key,x) in enumerate(events):
        live={k:v for k,v in live.items() if t-v[0]<=TTL and k!=key}
        # Retire any touched base quote, even if the update lacks a float.
        old=base.pop(key,None)
        if matcher is not None and not matcher.retire(key,x):
            x=None
        if kind=='removed':
            c['removed']+=1
            continue
        if x is None or (old and x.key!=old.key):
            c['invalid_or_outside']+=1
            continue
        c['complete']+=1
        group=ST['inputs'][x.skin][0]
        if not areas[group]:
            c['depth_missing']+=1
            continue
        local=None
        candidates=[((key,x),)]+[((key,x),(k,v)) for k,(_,v) in live.items() if v.key!=x.key]
        live[key]=(t,x)
        for changes in candidates:
            if matcher is not None:
                c['tried']+=1
                if c['tried']>limit:
                    return dict(status='limit')
                found=matcher.find(changes,cash)
                if found:
                    c['feasible']+=1
                    basket,entry=found
                    if local is None or entry['margin']>local['margin']:
                        local=entry
                        local.update(age_ms=t-prior['end_ms'],
                                     gain=None if reference is None else entry['margin']-reference)
                        picked=(i,t,basket,local)
                continue
            for keep in combinations(base.items(),10-len(changes)):
                c['tried']+=1
                if c['tried']>limit:
                    return dict(status='limit')
                basket=keep+changes
                if len({v.key for k,v in basket})!=10:
                    continue
                wear=sum(v.norm for k,v in basket)
                mix=dict(Counter(ST['inputs'][v.skin][0] for k,v in basket))
                if len(mix)<2:
                    continue
                titles={}
                for g in mix:
                    names=next((ns for l,h,ns in areas[g] if l<=wear<h),None)
                    if not names:
                        break
                    titles[g]=names
                if len(titles)!=len(mix):
                    continue
                cost=f.old._bill(sum(v.price for k,v in basket))
                outcome=f.recompute(mix,titles,cash,cost)
                if not outcome:
                    continue
                c['feasible']+=1
                margin=outcome['margin']
                if local is None or margin>local['margin']:
                    local=dict(mix=mix,outputs=titles,cost=cost,**outcome,changed=len(changes),
                               targets=dict(Counter(v.skin for k,v in changes)),
                               anchor_face=sum(v.price for k,v in changes)/1000,
                               gain=margin-reference,age_ms=t-prior['end_ms'])
                    picked=(i,t,basket,local)
        if local is None:
            continue
        c['fit_events']+=1
        if local['gain'] is None:
            c['new_fit_events']+=1
        elif local['gain']<=1e-7:
            continue
        else:
            c['better_events']+=1
        if local.get('outside_lock'):
            c['expanded_events']+=1
        if 'peak' not in selected or selected['peak'][-1]['margin']<local['margin']:
            selected['peak']=picked
        if local['margin']>=0:
            c['pass_events']+=1
            selected.setdefault('first',picked)
    result=dict(status='ok',counts=dict(c))
    for name,(idx,t,basket,entry) in selected.items():
        # The first qualifying hypothesis is frozen even if a later one wins.
        held=dict(basket)
        check=dict(entry)
        result[name]=check
        for stamp,kind,key,v in events[idx+1:]:
            if key in held and (not v or v.key!=held[key].key or v.price>held[key].price):
                check.update(outcome='withdrawn' if kind=='removed' else 'changed',after_ms=stamp-t)
                break
        else:
            if t>=ask_start:
                check['outcome']='late'
            elif not all(current.get(k) and current[k].key==v.key and current[k].price<=v.price
                         for k,v in basket):
                check['outcome']='unseen'
            else:
                def assess(label):
                    return f.recompute(entry['mix'],entry['outputs'],f.proceeds(ST,frame[label]),entry['cost'])
                later=assess('book')
                buyers=assess('known')
                if 'stress_margin' in entry:
                    check['stress_reseen']=bool(later and entry['stress_margin']>=0 and
                                                later['margin']>=.01*entry['cost'])
                check.update(outcome='depth' if not later else 'reseen' if later['margin']>=0 else 'shortfall',
                             next_net=later['net'] if later else None,
                             next_buyers_pass=bool(buyers and buyers['margin']>=0))
    return result


def between(path,prior,frame,*,driver=replay):
    if (not prior or prior['sid']!=frame['sid'] or prior['seq']!=frame['prev_seq'] or
            not 0<frame['end_ms']-prior['end_ms']<=120_000):
        return dict(status='unpaired')
    if prior['gap'] or frame['gap']:
        return dict(status='gap')
    if not prior.get('prior_book') or not (prior.get('locked') or prior.get('reserve')):
        return dict(status='no_base')
    return driver(prior,frame,*read(path,prior,frame))


def preview(path,state,now,*,driver=replay):
    """Provisional screen between bid and next ask. Read committed rows only.
    Never persist a preview in the reviewed sample or replace an old decision.
    """
    if (not state or state.get('gap') or not state.get('prior_book') or
            not 0<now-state['end_ms']<=TTL):
        return None
    span=(state['sid'],state['end_ms'],now)
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=.5)) as db:
        db.execute('BEGIN')
        if db.execute("SELECT sid FROM session WHERE state='running'").fetchall()!=[(state['sid'],)]:
            return None
        if db.execute('SELECT max(seq) FROM scan').fetchone()[0]!=state['seq']:
            return None
        if pair._health(db,span) is not False:
            return None
        rows=db.execute('SELECT ms,kind,lower(hex(item)),name,wear,mills,delivery FROM tape '
                        'JOIN instrument USING(n) WHERE sid=? AND ms>? AND ms<=? ORDER BY ms,seq LIMIT 4001',
                        span).fetchall()
    if not rows:
        return None
    events=[(t,k,key,quote(n,w,m,d) if k in ('new','update') else None)
            for t,k,key,n,w,m,d in rows]
    best=driver(state,{},events,0,{}).get('peak')
    if not best or best['outcome']!='late':
        return None
    when=state['end_ms']+best['age_ms']
    if not 0<=now-when<=15_000:
        return None
    return dict(**({'caps':best['caps']} if 'caps' in best else {}),
                timestamp=when,targets=best['targets'],mix=best['mix'],net=best['net'],
                gain=best['gain'],face=best['anchor_face'],passed=best['margin']>=0)


# Frozen from the 4+6 screen. These slots are not added to the market pool.
UMP=f.e.ST+'UMP-45 | Neo-Noir (Well-Worn)'
DUAL=f.e.ST+'Dual Berettas | Melondrama'
JOBS=((UMP,4),(DUAL+' (Minimal Wear)',4),(DUAL+' (Field-Tested)',1),
      (f.e.ST+'FAMAS | Rapid Eye Movement (Minimal Wear)',1))
MIX={'Gallery':4,'Dreams & Nightmares':6}
TARGET={g:tuple(n for n,(group,a,b,k) in ST['outputs'].items() if g==group and
            k==(1 if 'Vaporwave' in n else 2)) for g in MIX}


def remaining(seq,cash,count):
    """Lowest spend on eight or nine observed slots. Give the complementary
    UMP wear SUM and fee-adjusted price cap for that choice, even if absent.
    """
    from math import ceil
    if count not in (1,2):
        raise ValueError('count')
    base=f.recompute(MIX,TARGET,cash,0.)
    if not base:
        return dict(status='depth')
    deck={t:[x for x in seq if x.skin==t] for t,n in JOBS}
    jobs=tuple((t,n-count if t==UMP else n) for t,n in JOBS)
    if any(len(deck[t])<n for t,n in jobs):
        return dict(status='supply')
    outs={n:ST['outputs'][n] for names in TARGET.values() for n in names}
    lo,hi=(ceil(a*f.SCALE) for a in f.e.target.limits({'outputs':outs}))
    unit=f.e.UNIT
    small,large=ceil(.38*unit)*count,(ceil(.45*unit)-1)*count
    proj={(t,n):tuple(v[n]for v in f.p.projections(deck[t])) for t,n in jobs}
    try:
        selected=f.old._cheapest(jobs,lo-large,hi-small,deck,proj,{},f.e.Work(1_000_000))
    except f.e.Budget:
        return dict(status='limit')
    if not selected:
        return dict(status='wear')
    face,held=selected
    used={x.key for x in held}
    wear=sum(x.norm for x in held)
    lower=max(small,lo-wear)
    upper=min(large+1,hi-wear)
    if not lower<upper or len(used)!=10-count:
        raise ArithmeticError('support')
    avail=[x for x in deck[UMP] if x.key not in used]
    replacement=f.fill([UMP]*count,{UMP:avail},lower,upper)
    quote=sum(x.price for x in replacement)/1000 if replacement else None
    return dict(status='bounded',fixed=face/1000,needed=count,observed=quote,
                wear_sum=[lower/unit,upper/unit],**f.caps(face,base))


def solve(rows,book):
    result=f.solve(rows,book)
    seq=f.e.merge(f.e.item(ST,r) for r in rows)
    cash=f.proceeds(ST,book)
    result['budget46']=[remaining(seq,cash,n) for n in (1,2)]
    return result
