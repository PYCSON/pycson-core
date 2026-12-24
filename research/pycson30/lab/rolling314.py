"""Offline, single-Waxpeer panel analysis. No network. Never combine contract types.
Supports 3.14 normal / FT-only and archived 3.9 MixST with all priced output bands.
Only aggregate statistics leave this process. Requires NumPy + SciPy (milp).
"""
import argparse
import json
import math
import struct
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from itertools import product
from pathlib import Path

import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'app'))
import core314 as c
import report314 as rr
from depthcheck314 import LOW

BJT = timezone(timedelta(hours=8))
GRADES = ['Factory New','Minimal Wear','Field-Tested','Well-Worn','Battle-Scarred']
EDGES = (0.,.07,.15,.38,.45,1.)
GUARD = .0005
# Fixed ranges from the 3.9 case schema with limits applied. All input minima 0.
ST_IN = {
    'D': [('Desert Eagle | Mecha Industries',.6),('MP5-SD | Phosphor',.8),('UMP-45 | Momentum',.5)],
    'G': [('AK-47 | The Outsiders',.9),('P250 | Epicenter',.8),('UMP-45 | Neo-Noir',1.)],
    'Z': [('M4A1-S | Black Lotus',.7),('USP-S | Jawbreaker',1.),('Zeus x27 | Olympus',.67)],
    'P': [('AK-47 | Phantom Disruptor',.65),('MAC-10 | Disco Tech',1.),('MAG-7 | Justice',1.)]}
ST_OUT = {
    'D': [('AK-47 | Asiimov',.05,.7),('AWP | Neo-Noir',0.,.5)],
    'G': [('Glock-18 | Gold Toof',0.,.730496),('M4A1-S | Vaporwave',0.,.597321)],
    'Z': [('AK-47 | Inheritance',0.,.797346),('AWP | Chrome Cannon',0.,1.)],
    'P': [('Glock-18 | Bullet Queen',0.,1.),('M4A1-S | Player Two',0.,.84)]}
PREFIX = 'StatTrak™ '
TOL = 1e-7


@dataclass(frozen=True)
class Row:
    group: str
    key: str
    price: float
    wear: float


@dataclass
class Frame:
    start: float
    end: float
    items: dict
    prices: dict
    tags: dict
    known: dict
    audit: dict
    recovered: frozenset | None = None


@dataclass(frozen=True)
class Region:
    group: str
    lo: float
    hi: float
    exits: tuple


def validated(ok):
    if not ok:
        raise ValueError('unsupported or inconsistent observation')


def legacy(sample):
    validated(sample['mode']=='MixST' and sample['format']=='PYCSON39')
    catalog = {PREFIX+n:(s,hi) for s,pairs in ST_IN.items() for n,hi in pairs}
    items = {}
    for price,name,raw in sample['frame']['d'].values():
        base,grade = name.rsplit(' (',1)
        s,hi = catalog[base]
        wear = float(raw)
        k = GRADES.index(grade.removesuffix(')'))
        validated(isinstance(price,int) and price>0 and 0<=wear<=hi and
                  EDGES[k]<=wear<=EDGES[k+1])
        key = base+'#'+struct.pack('>f',wear).hex()
        row = Row(s,key,price/1000,wear/hi)
        if key not in items or row.price<items[key].price:
            items[key] = row
    prices,tags,known,seen = {},{},{},set()
    for name,b in sample['books'].items():
        records = [v for v in b['orders']+b['unknown_quotes']
                   if v['filters'] is None and v['remaining']>0]
        records.sort(key=lambda v:-v['price'])
        for order in records:
            validated(order['price']>0 and order['tag'] not in seen)
            seen.add(order['tag'])
        prices[name] = [o['price']/1000 for o in records[:3]]
        tags[name] = [o['tag'] for o in records]
        known[name] = len({o['buyer'] for o in records if 'buyer' in o})
    times = [datetime.fromisoformat(sample[k]) for k in ('utc','end')]
    validated(all(x.tzinfo is not None for x in times))
    return Frame(*(x.timestamp() for x in times),items,prices,tags,known,
                 dict(retries=sample['discovery']['retries429'],seed_count=sample['discovery']['new']))


def normal(raw,fx,extra):
    # Recompute from allowlisted observations. No imported ranking is trusted.
    frame = rr.review(raw,fx,extra)
    validated(not raw.get('manual') and not frame['c5'])
    items = {}
    for v in frame['offers']:
        key,venue,micro,norm = c.offer(*v,fx)
        validated(venue=='W')
        item = Row(c.series(key),key,micro/c.UNIT,norm/1e9)
        if key not in items or item.price<items[key].price:
            items[key] = item
    audit = {}
    tm = raw.get('timing') or {}
    if tm.get('mode')=='batch':
        for k,limit in [('rechecked_extra',len(items)),('extra_used',10)]:
            x = tm.get(k)
            if x is not None:
                validated(type(x) is int and 0<=x<=limit)
                audit[k] = x
        if 'extra_used' in audit:
            validated(audit['extra_used']<=audit.get('rechecked_extra',-1))
        secs = tm.get('ms',{}).get('to_result')
        if secs is not None and c.real(secs,0,1e8):
            audit['elapsed_s'] = secs/1000
    from trace314 import source_rows
    trace = source_rows(frame,tm,fx)
    recovered = None
    if trace is not None:
        audit.update(tried=trace['tried'],kept=trace['kept'])
        recovered = frozenset(c.offer(*frame['offers'][i],fx)[0] for i in trace['indices'])
    return Frame(frame['clock'][0],frame['clock'][-1],items,
                 {k:[v/1000 for v in line] for k,line in frame['bids'].items()},
                 {},{k:len(q) for k,q in frame['distinct'].items()},audit,recovered)


def load(path):
    validated(path.stat().st_size<=30000000)
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if data.get('format')==rr.VERSION:
        validated(1<=len(data['rounds'])<=74)
        cfg,extra = 'normal',data['extra']
        frames = [normal(r,data['fx'],extra) for r in data['rounds']]
    else:
        validated(data.get('mode')=='MixST' and 1<=len(data['samples'])<=74)
        cfg,extra = 'st',0.
        frames = [legacy(s) for s in data['samples']]
    validated(all(a.start<=a.end for a in frames))
    validated(all(a.end<b.start for a,b in zip(frames,frames[1:])))
    return cfg,extra,frames


def regions(cfg,prices,mapping=None,prefix=PREFIX):
    eligible = lambda name: len(prices.get(name,()))==3
    index = defaultdict(list)
    if cfg=='normal':
        for group in c.NAMES:
            exits = (group+'0',group+'1')
            if all(map(eligible,exits)):
                index[group].append(Region(group,max(.1905,LOW[group]),.3795,exits))
        return index
    for group,pairs in (ST_OUT if mapping is None else mapping).items():
        choices = []
        for skin,start,end in pairs:
            allowed = []
            for j,grade in enumerate(GRADES):
                name = prefix+skin+' ('+grade+')'
                if eligible(name):
                    lo = (EDGES[j]+(GUARD if j else 0)-start)/(end-start)
                    hi = (EDGES[j+1]-(GUARD if j<4 else 0)-start)/(end-start)
                    allowed.append((name,max(0.,lo),min(1.,hi)))
            choices.append(allowed)
        for left,right in product(*choices):
            lo,hi = max(left[1],right[1]),min(left[2],right[2])
            if lo<hi:
                index[group].append(Region(group,lo,hi,(left[0],right[0])))
    return index


def shapes(index,available):
    groups = sorted(g for g in index if available[g])
    for counts in product(*(range(min(6,available[g])+1) for g in groups)):
        if sum(counts)!=10:
            continue
        active = [(n,index[g]) for n,g in zip(counts,groups) if n]
        for selected in product(*(regs for n,regs in active)):
            lo,hi = max(r.lo for r in selected),min(r.hi for r in selected)
            if lo<hi:
                yield tuple((r.group,a[0]) for a,r in zip(active,selected)),tuple(
                    (name,a[0]/20) for a,r in zip(active,selected) for name in r.exits),lo,hi


def cost(ask,extra):
    return .99+extra+c.SITE+c.BUY*ask+c.RESIDUAL*max(0.,5-1.03*ask)


def allowed(mean,lo,hi,cfg):
    if cfg=='normal':
        return lo<=mean<hi
    return (mean>lo or lo==mean==0) and (mean<hi or hi==mean==1)


class Pool:
    """Cost lower bounds at supporting slopes, followed by exact integer selection."""
    def __init__(self,items,cfg,pin=None):
        self.items,self.cfg = items,cfg
        self.locked = [items[pin]] if pin is not None else []
        self.by = defaultdict(list)
        for row in items.values():
            if row.key!=pin:
                self.by[row.group].append(row)
        self.counts = Counter(x.group for x in items.values())
        slopes = np.array([.025,.1,.25,.5,1.,1.5,2.,3.,4.,5.,6.,8.,10.,13.,16.,20.,25.,32.,45.,60.,100.,200.])
        self.t = np.r_[-slopes,0.,slopes]
        self.cum = {}
        self.minmax = {}
        self.calls = 0
        for g,rows in self.by.items():
            rows.sort(key=lambda r:(r.price,r.wear,r.key))
            w = np.array([r.wear for r in rows])
            p = np.array([r.price for r in rows])
            totals = np.sort(p+w*self.t[:,None],axis=1)[:,:6].cumsum(axis=1)
            for k in range(1,min(6,len(rows))+1):
                self.cum[g,k] = totals[:,k-1]
                self.minmax[g,k] = (sum(sorted(w)[:k]),sum(sorted(w,reverse=True)[:k]))

    def residual(self,pat):
        if not self.locked:
            return pat
        g0 = self.locked[0].group
        return tuple((g,n-int(g==g0)) for g,n in pat if g!=g0 or n>1)

    def lower(self,pat,lo,hi):
        if self.locked and self.locked[0].group not in dict(pat):
            return math.inf
        pat = self.residual(pat)
        locked_wear = sum(r.wear for r in self.locked)
        lo,hi = lo-locked_wear/10,hi-locked_wear/10
        if (sum(self.minmax[k][0] for k in pat)>hi*10+TOL or
                sum(self.minmax[k][1] for k in pat)<lo*10-TOL):
            return math.inf
        # Negative slope uses the lower wear bound, positive the upper.
        return sum(r.price for r in self.locked)+float(np.max(sum(self.cum[k] for k in pat)-np.where(
            self.t>=0,hi*10*self.t,lo*10*self.t)))-TOL

    def choose(self,pat,lo,hi):
        original = pat
        pat = self.residual(pat)
        cheap = self.locked+[r for g,n in pat for r in self.by[g][:n]]
        if allowed(sum(r.wear for r in cheap)/10,lo,hi,self.cfg):
            return cheap
        self.calls += 1
        rows = [r for g,n in pat for r in self.by[g]]
        wear = [r.wear*10000 for r in rows]
        lines = [[int(r.group==g) for r in rows] for g,num in pat]+[wear]
        req = [num for g,num in pat]
        offset = sum(r.wear for r in self.locked)*10000
        cons = LinearConstraint(lines,req+[lo*100000-offset],req+[hi*100000-offset])
        res = milp([r.price for r in rows],integrality=1,bounds=Bounds(0,1),
                   constraints=cons,options={'mip_rel_gap':0.,'time_limit':15})
        if res.status==2:
            return None
        if res.status!=0 or abs(res.fun-res.mip_dual_bound)>1e-6:
            raise ArithmeticError('uncertified allocation')
        picked = [r for r,x in zip(rows,res.x) if x>.5]
        if (Counter(r.group for r in self.locked+picked)!=dict(original) or
            not allowed(sum(r.wear for r in self.locked+picked)/10,lo,hi,self.cfg) or
            abs(sum(r.price for r in picked)-res.fun)>1e-6):
            raise ArithmeticError('boundary could not be certified')
        return self.locked+picked


@dataclass
class Plan:
    picked: list
    targets: tuple
    net: list
    total: float
    peak: float
    safety: bool
    loss: float

    def score(self,kind):
        if kind=='third':
            return self.net[-1]
        return min(self.net[1]-1,self.net[2]) if self.peak<=.45 and self.safety else -math.inf

    @property
    def keys(self):
        return {r.key for r in self.picked}

    @property
    def ok(self):
        return self.net[1]>=1 and self.net[2]>0 and self.peak<=.45 and self.safety

    def public(self):
        counts = Counter(r.group for r in self.picked)
        mix = ' '.join(g+str(counts[g]) for g in sorted(counts))
        grades = Counter(name.rsplit(' (',1)[-1].rstrip(')') if ' (' in name
                         else 'Field-Tested' for name,p in self.targets)
        return dict(mix=mix,cost=self.total,net=self.net,loss=self.loss,peak=self.peak,
                    pass_model=self.ok,grades=dict(grades))


def receipts(targets,prices):
    values = [(prices[name],p) for name,p in targets]
    cash = [sum(q[j]*p for q,p in values)*c.SELL for j in range(3)]
    peak = max(q[2]*p*c.SELL for q,p in values)/cash[2]
    safe = min(q[2]*.9506*.98 for q,p in values)>=12
    return cash,peak,safe


def value(picked,targets,prices,extra,gross=False):
    if any(len(prices.get(name,()))!=3 for name,p in targets):
        return None
    ask = sum(r.price for r in picked)
    total = ask if gross else cost(ask,extra)
    cash,peak,safety = receipts(targets,prices)
    if gross:
        cash = [x/c.SELL for x in cash]
        safety = False  # A zero-cost diagnostic cannot qualify as a signal.
    loss = sum(p for name,p in targets if prices[name][2]*(1 if gross else c.SELL)<total)
    return Plan(picked,targets,[x-total for x in cash],total,peak,safety,loss)


def optimize(items,cfg,prices,extra,independent=True,pin=None,gross=False,index=None):
    pool = Pool(items,cfg,pin)
    exclude = 'P' if cfg=='st' else 'F'
    metrics = ['third','gate']+(['independent','ind_gate'] if independent else [])
    if gross:
        metrics = ["third"]
    win = dict.fromkeys(metrics)
    best = dict.fromkeys(metrics,-math.inf)
    candidates = []
    count = unreachable = 0
    for pat,targets,lo,hi in shapes(regions(cfg,prices) if index is None else index,pool.counts):
        count += 1
        ask = pool.lower(pat,lo,hi)
        if math.isinf(ask):
            unreachable += 1
            continue
        cash,peak,safe = receipts(targets,prices)
        ceiling = cash[2]-cost(ask,extra)
        gates = min(ceiling,cash[1]-1-cost(ask,extra)) if safe and peak<=.45 else -math.inf
        upper = dict(third=ceiling,gate=gates)
        if gross:
            if gross=='capped' and peak>.45:
                continue
            upper = dict(third=cash[2]/c.SELL-ask)
        elif independent and exclude not in dict(pat):
            upper.update(independent=ceiling,ind_gate=gates)
        candidates.append((upper,pat,targets,lo,hi))
    solved = 0
    for upper,pat,targets,lo,hi in sorted(candidates,key=lambda x:-x[0]['third']):
        if all(best[name]>=v for name,v in upper.items()):
            continue
        picked = pool.choose(pat,lo,hi)
        solved += 1
        if picked is None:
            continue
        result = value(picked,targets,prices,extra,gross)
        for name,v in upper.items():
            score = result.score('gate' if 'gate' in name else 'third')
            if score>v+1e-6:
                raise ArithmeticError('invalid cost bound')
            if score>best[name]+1e-9:
                best[name] = score
                win[name] = result
    return win,dict(regions=count,impossible=unreachable,priced=solved,milp=pool.calls)


def public(plan):
    return plan.public() if plan else None


def margin(plan):
    return plan.score('gate') if plan and math.isfinite(plan.score('gate')) else None


def grade(row,cfg):
    if cfg=='normal':
        return row.key[0]
    return row.key.split('#')[0].removeprefix(PREFIX)


def ledger(prev,frame,old,extra):
    """Hold the original ten, then update exits only, then reprice the same ten.
    A missing listing is never filled at its stale price.
    """
    if old is None:
        return None
    matched = old.keys & frame.items.keys()
    bought = value(old.picked,old.targets,frame.prices,extra)
    relisted = None
    if len(matched)==10:
        relisted = value([frame.items[r.key] for r in old.picked],old.targets,frame.prices,extra)
    seen3 = top3 = None
    if prev.tags and frame.tags:
        seen3 = sum(prev.tags[n][2] in frame.tags.get(n,[]) for n,p in old.targets)
        top3 = sum(prev.tags[n][2] in frame.tags.get(n,[])[:3] for n,p in old.targets)
    return dict(same=len(matched),old_net=old.net[2],old_pass=old.ok,
                exits=len(old.targets),old_thirds_seen=seen3,old_thirds_still_top3=top3,
                old_cost_mark=bought.net[2] if bought else None,
                repriced=relisted.net[2] if relisted else None,
                still_pass=relisted.ok if relisted else None)


def panel(cfg,extra,frames,anchors=True):
    history,first,prior = {},{},None
    out = []
    for i,f in enumerate(frames):
        prev = frames[i-1] if i else None
        alive = f.items
        common = prev.items.keys() & alive.keys() if prev else set()
        first_seen = alive.keys()-history.keys()
        returned = alive.keys()-common-first_seen
        improvements = {k for k in common if alive[k].price<prev.items[k].price}
        drops = {k for k in improvements if alive[k].price<=prev.items[k].price*.95+1e-10}
        plan,work = optimize(alive,cfg,f.prices,extra)
        current = plan['third']
        free = optimize(alive,cfg,f.prices,extra,gross=True)[0]['third']
        capped = (optimize(alive,cfg,f.prices,extra,gross='capped')[0]['third']
                  if free and free.peak>.45 else free)
        same = value(free.picked,free.targets,f.prices,extra) if free else None
        chosen = current.keys if current else set()
        outrow = dict(round=i+1,start=datetime.fromtimestamp(f.start,BJT).strftime('%Y-%m-%d %H:%M:%S'),
                      count=len(alive),first_seen=len(first_seen),returned=len(returned),
                      continuing=len(common),missing=len(prev.items)-len(common) if prev else None,
                      cuts=len(improvements),large_cuts=len(drops),chosen_new=len(chosen & first_seen) if i else None,
                      chosen_returned=len(chosen & returned),chosen_cuts=len(chosen & drops),audit=f.audit,
                      priced=sum(len(x)==3 for x in f.prices.values()),distinct=sum(n>=3 for n in f.known.values()),
                      gross_best=free.net[2] if free else None,
                      gross_mix=free.public()['mix'] if free else None,
                      gross_input=free.total if free else None,
                      gross_peak=free.peak if free else None,
                      full_same=same.net[2] if same else None,
                      gross_capped=capped.net[2] if capped else None,
                      capped_mix=capped.public()['mix'] if capped else None,
                      best=public(current),gate=public(plan['gate']),gate_margin=margin(plan['gate']),
                      excluded=public(plan['independent']),excluded_margin=margin(plan['ind_gate']),work=work,
                      hold=ledger(prev,f,prior['third'],extra) if prior else None,
                      hold_gate=ledger(prev,f,prior['gate'],extra) if prior else None)

        def marked(items):
            if items==alive:
                p = current
            else:
                p = optimize(items,cfg,f.prices,extra,False)[0]['third']
            return p.net[2] if p else None

        if f.recovered is not None:
            outrow['recovered_picked'] = len(f.recovered & chosen) if current else None
            outrow['without_recovery'] = marked({k:v for k,v in alive.items() if k not in f.recovered})
        outrow['individual_new'] = []
        if prev:
            # Counterfactuals always use current bids. They are NOT fills.
            outrow['only_continuing'] = marked({k:alive[k] for k in common})
            outrow['without_new'] = marked({k:r for k,r in alive.items() if k not in first_seen})
            for k in sorted(chosen & first_seen):
                isolated = marked({key:r for key,r in alive.items() if key not in first_seen or key==k})
                outrow['individual_new'].append(dict(skin=grade(alive[k],cfg),alone=isolated))
            outrow['without_cuts'] = marked({k:prev.items[k] if k in drops else r for k,r in alive.items()})
        for k,r in alive.items():
            first.setdefault(k,r)
            if k not in history or history[k].price>r.price:
                history[k] = r
        outrow['union_low'] = marked(history)
        outrow['union_first'] = marked(first)
        outrow['union_count'] = len(history)
        if 'without_new' in outrow and current and outrow['without_new'] is not None:
            validated(outrow['without_new']<=current.net[2]+TOL)
        if current:
            validated(free is not None and free.net[2]>=current.net[2]-TOL)
            validated(outrow['union_low']>=current.net[2]-TOL)
        signals = []
        if anchors:
            for k in sorted(drops,key=lambda x:alive[x].price/prev.items[x].price):
                pinned = optimize(alive,cfg,f.prices,extra,False,k)[0]
                focus = pinned['third']
                signals.append(dict(skin=grade(alive[k],cfg),discount=1-alive[k].price/prev.items[k].price,
                                   net=focus.net[2] if focus else None,
                                   mix=focus.public()['mix'] if focus else None,
                                   gate_margin=margin(pinned['gate']),chosen=k in chosen))
        outrow['anchors'] = signals
        out.append(outrow)
        prior = plan
    return dict(case=cfg,extra=extra,rounds=out,
                span_s=frames[-1].end-frames[0].start,first_to_last_s=frames[-1].start-frames[0].start,
                unique=len(history),common_all=len(set.intersection(*(set(f.items) for f in frames))),
                removed_group='P' if cfg=='st' else 'F',anchor_check=anchors)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('report',type=Path)
    cli.add_argument('--skip-anchors',action='store_true')
    args = cli.parse_args()
    print(json.dumps(panel(*load(args.report),anchors=not args.skip_anchors),
                     allow_nan=False,ensure_ascii=False,indent=2))
