"""Incremental local replay on committed observations. No credentials or orders.
Select once at A+B. Only B+C can grade that selection. Do not re-optimize it.
"""
from collections import Counter
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import time

import engine315 as e
from feed316 import P
import journal316 as j
import fit316
import pair316

CACHE='study3161.sqlite3'
SAVE='review3161.json'
OPTIONS=('best','best3','classic','r1612','g55')
BATCH=8


def compact(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False,sort_keys=True)


def signature(obj):
    return hashlib.sha256(compact(obj).encode('utf-8')).hexdigest()


def score(mix,book,cost,profile=P):
    """Reconstruct the exit from the five observed orders per title."""
    allocation={g:mix.get(g,0) for g,*_ in profile['outputs'].values()}
    w=e.weight(profile,allocation)
    if any(len(book.get(n,()))<5 for n in w):return None
    cash={n:[.99*(e.SELL*q-.99) for q in book[n]] for n in w}
    if min(v[3] for v in cash.values())<12:return None
    revenue=[sum(w[n]*v[i] for n,v in cash.items()) for i in (2,3,4)]
    if any(w[n]*v[2]>.45*(revenue[1]+w[n]*(v[2]-v[3]))+1e-10 for n,v in cash.items()):
        return None
    net=[r-cost for r in revenue]
    return dict(net=net,margin=min(net[0]-1.,net[1]-2*e.EPS,net[2]),
                loss_weight4=sum(w[n] for n,v in cash.items() if v[4]<cost))


def index(rows,keys,profile=P):
    if len(rows)!=len(keys) or len(set(keys))!=len(keys):raise ValueError('identity')
    # Do not infer a listing identifier from the price or from wear alone.
    return {key:e.item(profile,r) for r,key in zip(rows,keys)}


def verify(plan,book,known,profile=P):
    """Independent reconstruction before any result is recorded."""
    picked=[e.item(profile,r) for r in plan['items']]
    if len(picked)!=10 or len({x.key for x in picked})!=10 or any(x.site!='W' for x in picked):
        raise ValueError('composition')
    mix=dict(Counter(profile['inputs'][x.skin][0] for x in picked))
    if len(mix)<2 or mix!={k:n for k,n in plan['mix'].items() if n}:raise ValueError('mix')
    mean=sum(x.norm for x in picked)/(10*e.UNIT)
    if 'outputs' in plan:
        names=plan['outputs']
        if set(names)!=set(mix):raise ValueError('missing outcome')
        for g,titles in names.items():
            if (len(titles)!=2 or len({t.rsplit(' (',1)[0] for t in titles})!=2 or
                    any(profile['outputs'][t][0]!=g for t in titles)):
                raise ValueError('outcome mismatch')
        profile={'outputs':{n:profile['outputs'][n] for pair in names.values() for n in pair}}
    lo,hi=e.target.limits({'outputs':{n:a for n,a in profile['outputs'].items() if a[0] in mix}})
    if not lo<=mean<hi:raise ValueError('outside grade')
    cost=e.expense({'W':sum(x.price for x in picked)/1000})-.99  # sale charge is in score()
    tested=score(mix,book,cost,profile)
    if (not tested or abs(cost-plan['cost'])>1e-6 or len(plan['net'])!=3 or
            any(abs(x-y)>1e-6 for x,y in zip(tested['net'],plan['net']))):
        raise ValueError('reconstruction')
    distinct=score(mix,known,cost,profile)
    return dict(mix=mix,cost=cost,**tested,
                **(dict(mean=mean,outputs=plan['outputs']) if 'outputs' in plan else {}),
                distinct_net=distinct['net'] if distinct else None,
                distinct_pass=bool(distinct and distinct['margin']>=0))


def lock(plan,by_id,profile=P):
    selected=[]
    for row in plan['items']:
        x=e.item(profile,row)
        matches=[key for key,v in by_id.items() if v==x]
        if not matches:raise ValueError('not observed')
        # A tie in price and wear is a single choice, selected before looking ahead.
        selected.append([min(matches),x.skin,x.raw,x.price])
    return selected


def follow(prior,frame,by_id,profile=P):
    if (not prior or prior['sid']!=frame['sid'] or prior['seq']!=frame['prev_seq']
            or frame['end_ms']<=prior['end_ms']):return 'no_predecessor',None
    if prior['gap'] or frame['gap']:return 'gap',None
    if not prior.get('locked'):return 'no_pick',None
    spend=0
    for key,skin,raw,price in prior['locked']:
        x=by_id.get(key)
        if not x or x.key!=(skin,raw):return 'unseen',None
        spend+=max(price,x.price)
    cost=e.expense({'W':spend/1000})-.99
    mix=prior['mix']
    if prior.get('outputs'):
        profile={'outputs':{n:profile['outputs'][n] for ns in prior['outputs'].values() for n in ns}}
    outcome=score(mix,frame['book'],cost,profile)
    if not outcome:return 'exit_unavailable',None
    distinct=score(mix,frame['known'],cost,profile)
    report=dict(**outcome,cost=cost,distinct_pass=bool(distinct and distinct['margin']>=0))
    return ('pass' if outcome['margin']>=0 else 'shortfall'),report


def evaluate(frame,prior=None,model=None):
    """Reuse a solve only on an identical economic input, including wear."""
    profile=model.ST if model else P
    by_id=index(frame['rows'],frame['keys'],profile)
    check,followup=follow(prior,frame,by_id,profile)
    digest=signature([sorted(frame['rows']),frame['book']])
    reusable=bool(prior and prior.get('digest')==digest)
    status='complete'
    try:
        result=prior['result'] if reusable else (model or fit316).solve(frame['rows'],frame['book'])
    except e.Budget:
        result={}
        status='limit'
    obs=dict(end_ms=frame['end_ms'],gap=bool(frame['gap']),rows=len(by_id),
             eligible=result.get('eligible',0),status=status,reused=reusable,
             follow=check,followup=followup,plans={})
    if model:
        obs.update({k:result.get(k,0) for k in ('groups','depth','regions','pruned','evaluated')})
    if model:obs['coverage']=model.coverage(frame['book'],frame['known'])
    if model:obs['watch']=result.get('watch',{})
    if 'budget46' in result:obs['budget46']=result['budget46']
    if model and check=='unseen':
        obs['repair']=model.repair(prior,frame,by_id)
    for k in OPTIONS:
        v=result.get(k)
        if v:obs['plans'][k]=verify(v,frame['book'],frame['known'],profile)
    best=obs['plans'].get('best')
    flag=bool(best and best['margin']>=0 and not frame['gap'])
    obs['screen_pass']=flag
    obs['confirmed']=bool(check=='pass' and prior.get('flag'))
    obs['buyer_confirmed']=bool(obs['confirmed'] and followup['distinct_pass'] and prior.get('distinct'))
    # An uninterrupted run of positive windows counts once, including when
    # the best mixture changes. This is a time segment, not a count of trades.
    obs['onset']=flag and not (prior and prior['sid']==frame['sid'] and
                               prior['seq']==frame['prev_seq'] and prior.get('flag'))
    state={k:frame[k] for k in ('sid','seq','end_ms','gap')}
    state.update(flag=flag,distinct=bool(best and best['distinct_pass']),
                 digest=digest if result else '',result=result)
    if best:
        state.update(locked=lock(result['best'],by_id,profile),mix=best['mix'],outputs=best.get('outputs'))
    return obs,state


def pending(path,last):
    """Short read transaction. Leave a small tail for the recorder's queue."""
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=4)) as db:
        db.execute('PRAGMA query_only=ON')
        if db.execute('PRAGMA user_version').fetchone()[0]!=316:raise ValueError('version')
        salt=db.execute("SELECT v FROM setting WHERE k='salt'").fetchone()[0]
        source=hashlib.sha256(b'replay3161'+salt).hexdigest()
        cut=j.ms(time.time())-12000
        rows=db.execute("SELECT seq,end_ms FROM scan WHERE seq>? AND kind='bids' AND end_ms<=? ORDER BY seq LIMIT ?",
                        (last,cut,BATCH)).fetchall()
        return source,rows


def summary(db):
    counts=Counter()
    best={}
    latest=None
    for raw, in db.execute('SELECT data FROM replay ORDER BY seq DESC LIMIT 1440'):
        row=json.loads(raw)
        if latest is None:latest=row
        counts['bid_samples']+=1
        if row['status']=='unpaired':continue
        counts['pairs']+=1
        counts['gaps']+=int(row['gap'])
        counts['limits']+=int(row['status']=='limit')
        counts['reused']+=int(row['reused'])
        counts['follow_'+row['follow']]+=1
        for k in ('screen_pass','onset','confirmed','buyer_confirmed'):counts[k]+=int(row[k])
        if 'ticks' in row:
            t=row['ticks']
            counts['ticks_'+t['status']]+=1
            for k,v in t.get('counts',{}).items():
                counts['events_'+k]+=v
            if 'first' in t:
                counts['ticks_pass']+=1
                if t['first'].get('stress_reseen'):
                    counts['ticks_first_stress_reseen']+=1
                counts['ticks_first_'+t['first']['outcome']]+=1
            if 'peak' in t:
                hit=t['peak']
                counts['ticks_completion' if hit.get('gain',0) is None else 'ticks_better']+=1
                if 'tick_peak' not in best or hit['margin']>best['tick_peak']['margin']:
                    best['tick_peak']=dict(end_ms=row['end_ms'],**hit)
        if row['gap']:continue
        for x in row.get('budget46',[]):
            prefix='g46_'+str(x.get('needed',0))+'_'
            counts[prefix+x['status']]+=1
            if x['status']=='bounded' and x['observed'] is not None:
                counts[prefix+'filled']+=1
                counts[prefix+'pass']+=int(x['joint_cap'] is not None and x['observed']<=x['joint_cap'])
        for name,x in row.get('watch',{}).items():
            counts[name+'_'+x['status']]+=1
            if x['status']=='fit':
                for key in ('third_cap','joint_cap','stress_cap'):
                    counts[name+'_'+key]+=int(x[key] is not None and x['price']<=x[key])
        repair=row.get('repair')
        if repair:
            counts['repair_attempt']+=1
            if repair['status']=='fit':
                counts['repair_fit']+=1
                counts['repair_pass']+=int(repair['margin']>=0)
        counts['with_fit']+=int('best' in row['plans'])
        if row['plans'].get('best3'):
            q=row['plans']['best3']['net'][1]
            counts['within_dollar']+=int(q>=-1.)
            counts['positive_third']+=int(q>e.EPS)
        for k,plan in row['plans'].items():
            metric=plan['net'][1] if k=='best3' else plan['margin']
            if k not in best or metric>best[k]['metric']:
                best[k]=dict(metric=metric,end_ms=row['end_ms'],**plan)
    return dict(format='review3161',scope='latest 1440 processed bid samples',unit='USD',
                counters=dict(counts),latest=latest,best=best)


class Replay:
    """One resumable private cache next to, never inside, the observation DB."""
    def __init__(self,folder,model=None):
        self.model=model
        self.cache=getattr(model,'CACHE','study317.sqlite3') if model else CACHE
        self.save=getattr(model,'SAVE','review317.json') if model else SAVE
        self.folder=Path(folder)
        self.path=self.folder/j.DB
        self.last_summary=None
        self.latest_state=None

    def step(self,stop=None):
        if not self.path.exists():return None,False
        j.room(self.folder)
        with closing(sqlite3.connect(self.folder/self.cache,timeout=4)) as db:
            db.executescript('CREATE TABLE IF NOT EXISTS replay(seq INTEGER PRIMARY KEY,data TEXT);'
                'CREATE TABLE IF NOT EXISTS cursor(id INTEGER PRIMARY KEY,source TEXT,pos INTEGER,tail TEXT);')
            state=db.execute('SELECT source,pos,tail FROM cursor WHERE id=1').fetchone()
            last=state[1] if state else 0
            source,rows=pending(self.path,last)
            if state and source!=state[0]:raise j.UserError('观察库已改变。请先备份并移走对应版本的旧研究缓存。')
            if not rows and self.last_summary is not None:return self.last_summary,False
            prior=json.loads(state[2]) if state else None
            if rows:
                times=[r[1] for r in rows]
                wanted={r[0] for r in rows}
                frames={f['seq']:f for f in pair316.frames(self.path,min(times),max(times),profile=self.model.ST if self.model else None)
                        if f['seq'] in wanted}
                for seq,end in rows:
                    if stop and stop.is_set():break
                    if seq in frames:
                        previous=prior
                        obs,prior=evaluate(frames[seq],prior,self.model)
                        if hasattr(self.model,'between'):
                            obs['ticks']=self.model.between(self.path,previous,frames[seq])
                            self.model.remember(prior,frames[seq])
                    else:
                        obs,prior=dict(status='unpaired',end_ms=end),None
                    with db:
                        db.execute('INSERT INTO replay VALUES(?,?)',(seq,compact(obs)))
                        db.execute('INSERT OR REPLACE INTO cursor VALUES(1,?,?,?)',(source,seq,compact(prior)))
            report=summary(db)
            # No item, buyer or order aliases in the shareable report.
            out=self.folder/'Reports'
            out.mkdir(exist_ok=True)
            if self.model:
                report['format']=Path(self.save).stem
                report['coverage']=(report.get('latest') or {}).get('coverage',{})
            target=out/self.save
            tmp=out/(self.save+'.writing')
            tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
            tmp.replace(target)
            self.last_summary=report
            self.latest_state=prior
            return report,len(rows)>=BATCH
