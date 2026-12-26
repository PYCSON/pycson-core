"""Offline intake of displayed asks and *separate* third-party sale prints.
No requests, account data, automatic purchasing or assumption of fills.
"""
import argparse
import datetime as dt
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from pathlib import Path

import reserve315 as r
s = r.s
PAIR = {'Dreams & Nightmares': 5, 'Snakebite': 5}
PUBLIC = .02


@dataclass(frozen=True)
class Incoming:
    # Keep uncertainty even for a six-decimal published float. 'proxy' denotes
    # costs already loaded here. Only historical sales use the fixed-fee switch.
    title: str
    group: str
    venue: str
    face: float
    wear: float
    uncertainty: float
    raw: float
    err: float
    marked: bool
    source: str
    day: dt.date
    face_usd: float

    @property
    def name(self):
        return self.title.rsplit(' (', 1)[0]

    def overlaps(self, other):
        return self.name == other.name and abs(self.raw - other.raw) <= self.err + other.err


def parse(rec, groups, schema, asof, sale=False):
    title, raw, usd, source, date = rec
    when = dt.date.fromisoformat(date)
    if not 0 <= (asof-when).days <= (6 if sale else 0):
        raise ValueError('observation outside the intake window')
    if source not in (('CSFloat',) if sale else ('Aim','SIH','buycs2','SkinSwap','haloskins','JJSKIN')):
        raise ValueError('unknown channel or mixed evidence types')
    if type(usd) not in (int,float) or not .001 <= usd <= 1e6:
        raise ValueError('USD price')
    if not isinstance(raw,str) or not re.fullmatch(r'0\.[0-9]{5,17}',raw):
        raise ValueError('original decimal float text required')
    name, grade = title.rsplit(' (',1)
    if not name.startswith('StatTrak™ ') or name not in groups or not grade.endswith(')'):
        raise ValueError('unsupported name')
    index = s.rv.L.ro.GRADES.index(grade[:-1])
    m, h = schema[name]
    value = float(raw)
    # Allow truncation by one displayed unit, plus one prior matching tolerance.
    error = 10.**(2-len(raw)) + s.TOL
    lo, hi = s.rv.L.ro.EDGES[index:index+2]
    if value-error < max(m,lo) or value+error >= min(h,hi):
        raise ValueError('ambiguous grade')
    return Incoming(title,groups[name],'public' if sale else 'proxy',
                    usd*(r.carry(7)/s.HOLD if sale else 1+PUBLIC),
                    (value-m)/(h-m), error/(h-m),value,error,sale,source,when,usd)


def unique_to(rows, old):
    # One connected overlap component supplies at most one candidate for the
    # independent-only screen. A component touching old inventory is excluded.
    by = defaultdict(list)
    for flag, items in enumerate((old,rows)):
        for x in items:
            by[x.name].append((x.raw-x.err,x.raw+x.err,flag,x))
    keep=[]
    blocked=repeats=0
    for entries in by.values():
        end=-1.
        component=[]
        for lo,hi,flag,x in sorted(entries,key=lambda a:a[:3])+[(2.,2.,0,None)]:
            if lo>end and component:
                fresh=[q for f,q in component if f]
                if len(fresh)<len(component):
                    blocked+=len(fresh)
                elif fresh:
                    keep.append(min(fresh,key=lambda v:(v.face,v.uncertainty,v.raw,v.source,v.day)))
                    repeats+=len(fresh)-1
                component=[]
            component.append((flag,x))
            end=max(end,hi)
    if blocked+repeats+len(keep)!=len(rows):
        raise ArithmeticError('partition')
    return keep,dict(total=len(rows),matched=blocked,internal=repeats,retained=len(keep),
                     channels=dict(Counter(x.source for x in keep)))


def prepare(old, asks, sales, schema, asof):
    if any(x.marked or x.venue not in (*s.WALLETS,'public') for x in old):
        raise ValueError('unpriced baseline required')
    source={x.name:x.group for x in old}
    base=[replace(x,venue='proxy',face=x.face*(1+PUBLIC)) if x.venue=='public' else x for x in old]
    offers=[parse(z,source,schema,asof) for z in asks]
    history=[parse(z,source,schema,asof,True) for z in sales]
    new,a=unique_to(offers,base)
    prior,h=unique_to(history,base+offers)
    return base,offers,new,prior,dict(asks=a,sales=h)


def optimize(spot, history, book, cap=10, fee=.028, flat=0., **kw):
    if any(x.marked or x.venue=='public' for x in spot) or any(
            not x.marked or x.venue!='public' for x in history):
        raise ValueError('mixed ledgers')
    run=s.solve(spot+history,book,prior_limit=cap,load=fee,
                fixed=flat*r.carry(7),**kw)
    if not run:
        return None
    z,picks=run
    prior=[x for x in picks if x.marked]
    other=[x for x in picks if not x.marked]
    wallets=Counter()
    for x in other:
        if x.venue in s.WALLETS:
            wallets[x.venue]+=x.face
    ticket=sum(x.face_usd for x in prior)
    bill=(ticket*(1+fee)+flat)*r.carry(7) if prior else 0.
    subtotal=s.C.cost(wallets.values())+s.HOLD*sum(x.face for x in other if x.venue=='proxy')
    if abs(z['cost']-subtotal-bill)>1.e-6:
        raise ArithmeticError('bill')
    added=Counter(x.source for x in picks if isinstance(x,Incoming) and not x.marked)
    report=dict(cost=z['cost'],q=z['net'][:4],mix=z['mix'],printed=len(prior),
                incoming=dict(added),printed_face=ticket,printed_paid=bill,loss=z['loss'],
                materials=z['materials'],room=z['room'],mean=z['normalized'],
                peak=z['peak'],days=len(set(x.day for x in prior)),
                need_both=max(0.,-z['net'][2],1-z['net'][1]))
    return report,picks


def savings(before, after):
    if before['mix']!=after['mix']:
        raise ValueError('different outputs')
    return (before['cost']-after['cost'])/(before['cost']-s.C.fixed)


def summarize(base,offers,new,prior,book):
    out={}
    spot=base+new
    def measure(key,market=spot,orders=prior,**kw):
        sol=optimize(market,orders,book,**kw)
        if not sol:
            raise ValueError('infeasible study: '+key)
        out[key]=sol[0]
        return sol[1]
    for code,exclude in r.ROUTES.items():
        measure(code+'_old',base,[],exclude=exclude)
        measure(code+'_asks',spot,[],exclude=exclude)
        measure(code+'_incl',base+offers,[],exclude=exclude)
        measure(code+'_week',exclude=exclude)
    for n in range(1,7):
        measure('cap'+str(n),cap=n)
    winner=measure('pair',forced=PAIR)
    measure('same',spot,[],forced=PAIR)
    measure('pair_old',base,[],forced=PAIR)
    measure('stress',fee=.039,flat=.35)
    measure('free_prints',fee=0.)
    measure('joint',guard=True)
    # Public-only supplement avoids relying on the earlier double-site scan.
    public=[x for x in spot if x.venue not in s.WALLETS]
    measure('recent',public)
    measure('recent_asks',public,[])
    measure('recent_same',public,[],forced=PAIR)
    measure('recent_pair',public,forced=PAIR)
    measure('no_older',orders=[x for x in prior if x.day>=dt.date(2026,12,24)])
    for day in sorted(set(x.day for x in winner if x.marked)):
        measure('skip_'+day.isoformat(),orders=[x for x in prior if x.day!=day])
    for i,x in enumerate(sorted((x for x in winner if x.marked),key=lambda x:(x.day,x.title,x.raw))):
        measure('miss_'+str(i+1),orders=[y for y in prior if y!=x])
    return out


def inputs():
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('archive','depth','lis','land','asks','sales'):
        ap.add_argument(key,type=Path)
    args=ap.parse_args()
    def read(path):
        return json.loads(path.read_text(encoding='utf-8-sig'))
    book=s.rv.validate(read(args.depth),True)
    old=[x.row for x in r.load_pool(args.archive,read(args.lis),read(args.land))]
    schema=s.rv.ds.prepare(args.archive,'D','Cla_ST')[-1]
    base,offers,new,prior,stats=prepare(old,read(args.asks),read(args.sales),schema,dt.date(2026,12,26))
    return old,schema,book,base,offers,new,prior,stats


if __name__=='__main__':
    _,_,book,base,offers,new,prior,stats=inputs()
    print(json.dumps(dict(counts=stats,cases=summarize(base,offers,new,prior,book)),
                     ensure_ascii=False,indent=2,allow_nan=False))
