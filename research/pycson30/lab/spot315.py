"""Offline 1-2 spot purchases. The other 9/8 items use unchanged asks.
Counterfactuals use a common fraction of the *lowest* ask per market name.
No credentials, network, bid placements, or inference that an ask filled.
"""
from collections import Counter
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np

import capture1612 as c
e,r=c.e,c.r


def regions(offers):
    """Use the intersection for each active subset only. Never impute depth."""
    mask={n:[100.]*len(x) for n,x in offers.items()}
    bands={g:[(lo,hi,v[g]) for lo,hi,v in r.s.rv.L.windows(
        {g:r.s.EX[g]},mask,3,True,allow_single=True)] for g in c.ORDER}
    for mix in e.universe(c.ORDER):
        if len(mix)<2:
            continue
        for active in product(*(bands[g] for g in mix)):
            if max(t[0] for t in active)>=min(t[1] for t in active):
                continue
            gs=dict(zip(mix,active))
            gate=c.limits(mix,gs,offers)
            if gate and gate['cap4'] is not None:
                yield mix,gs,gate


class Spot(c.Panel):
    """The paired columns in Panel share an overlap clique. Alternative
    amounts are in USD at an explicit fraction, not a CNY order quote.
    """
    def __init__(self,rows):
        self.ref={}
        for x in rows:
            self.ref[x.title]=min(x.face_usd,self.ref.get(x.title,float('inf')))
        # Panel uses the keys to choose which templates to copy. Initial
        # placeholder prices are replaced before the first call to solve.
        super().__init__(rows,'pooled_samples',prices=dict.fromkeys(self.ref,1))
        self.price(1.)

    def price(self,fraction):
        if not 0<=fraction<=1:
            raise ValueError('fraction')
        self.fraction=fraction
        self.face[self.n:]=[self.ref[x.title]*fraction for x in self.seq[self.n:]]
        self.cost=[v*r.RATE for v in self.face]
        if hasattr(self,'priced'):
            del self.priced
        self.saving={g:a*(1-fraction) for g,a in self.floor.items()}
        # Minimise adjusted item prices over relaxed inventories, separately
        # for spot and unchanged items. Signed wear multipliers also account
        # for lower wear bounds. Reuse all partial sums across eligible mixes.
        pos=np.array([0.,.2,.5,1.,1.5,2.,3.,4.,5.,6.,7.,8.,10.,12.,14.,16.,
                      18.,20.,24.,28.,32.,40.,50.,60.,80.,100.,150.,200.])
        self.lam=l=np.r_[-pos[:0:-1],pos]
        self.prefix={}
        for g in self.groups:
            for special in (False,True):
                idx=[i for i,x in enumerate(self.seq) if x.group==g and (i>=self.n)==special]
                raw=np.array([[self.cost[i],self.seq[i].wear,self.seq[i].uncertainty]
                              for i in idx])
                values=raw[:,0]+l[:,None]*raw[:,1]+abs(l[:,None])*raw[:,2]
                t=min(len(idx),10)
                first=np.partition(values,t-1,axis=1)[:,:t]
                self.prefix[g,special]=np.vstack([np.zeros(len(l)),np.sort(
                    first,axis=1).cumsum(axis=1).T])

    def lower_cost(self,mix,groups,k):
        # This is for complete baskets only. All copies are <= normal price.
        # Any feasible basket can label exactly k items special without
        # increasing its cost. min over allocations; max over valid bounds.
        if not 0<=k<=2 or set(mix)-set(self.groups):
            raise ValueError('spot scope')
        hi=min(groups[g][1] for g in mix)
        lo=max(groups[g][0] for g in mix)
        adjust=10*self.lam*np.where(self.lam>=0,hi,lo)
        bound=float('inf')
        for alloc in product(*(range(min(k,count)+1) for count in mix.values())):
            if sum(alloc)!=k:
                continue
            if any(count>=len(self.prefix[g,False]) for g,count in mix.items()):
                continue
            vec=sum(self.prefix[g,False][count-n]+self.prefix[g,True][n]
                    for (g,count),n in zip(mix.items(),alloc))
            bound=min(bound,float(np.max(vec-adjust)))
        return bound

    def best(self,options,k,rank=4):
        """Return largest feasible budget slack, not biggest nominal discount."""
        if type(k)!=int or k not in (0,1,2) or rank not in (3,4):
            raise ValueError('slots or rank')
        name='cap'+str(rank)
        ordered=sorted(((gate[name]-self.lower_cost(m,gs,k),m,gs,gate)
                        for m,gs,gate in options),key=lambda t:-t[0])
        top=None
        for ceiling,mix,gs,gate in ordered:
            if top and ceiling<top['slack']-1e-7:
                break
            z=self.solve(mix,gs,k)
            if not z:
                continue
            plan,picks=z
            slack=gate[name]-plan['cost']
            if slack>ceiling+1e-6:
                raise ArithmeticError('unsafe bound')
            if top and top['slack']>=slack:
                continue
            # At fraction=1 the solver can choose the identical normal
            # column. Only promote these ties for spend attribution.
            chosen=picks[:10-plan['fills']]
            specials=picks[10-plan['fills']:]
            if len(specials)<k:
                chosen=sorted(chosen,key=lambda x:x.face_usd-self.ref[x.title]*self.fraction)
                count=k-len(specials)
                specials=specials+chosen[:count]
                chosen=chosen[count:]
            regular=sum(x.face_usd for x in chosen)
            reference=sum(self.ref[x.title] for x in specials)
            nominal=reference*self.fraction
            if abs((regular+nominal)*r.RATE-plan['cost'])>1e-6:
                raise ArithmeticError('incorrect attribution')
            z=c.annotate(dict(cost=plan['cost']),gate)
            top=dict(mix=c.key(mix),k=k,rank=rank,fraction=self.fraction,
                     regular_cny=regular*e.FX,reference_cny=reference*e.FX,
                     target_cny=nominal*e.FX,slack=slack,
                     cap_cny=[(gate['cap'+str(j)]/r.RATE-regular)*e.FX for j in (3,4)],
                     targets=dict(Counter(x.title for x in specials)),
                     max_raw_sum=sum(x.raw+x.err for x in specials),
                     ordinary_inputs=dict(Counter(x.title for x in chosen)),
                     band=[max(v[0] for v in gs.values()),min(v[1] for v in gs.values())],
                     mean_range=plan['mean_range'],**z)
        return top


def threshold(panel,options,k,rank=4):
    """Piecewise affine envelope. For a winning basket find its zero,
    then re-optimise at exactly that fraction. End only at a global zero.
    """
    f=.80
    for i in range(24):
        panel.price(f)
        x=panel.best(options,k,rank)
        if not x:
            return None
        if abs(x['slack'])<1e-7 or (f==1. and x['slack']>=0):
            return dict(boundary=x,steps=i+1,discount=1-f)
        if f==0. and x['slack']<0:
            return dict(no_feasible_price=True,steps=i+1)
        f=max(0.,min(1.,x['cap_cny'][rank-3]/x['reference_cny']))
    raise ArithmeticError('no certified boundary')


def verified_ladder(rows):
    """A single unrestricted price per distinct displayed group. Ignore size."""
    e.prepare({'input':rows})
    visible={}
    for label,qty,price,limited in rows:
        if not limited:
            visible[label]=max(visible.get(label,0.),price)
    return sorted(visible.values(),reverse=True)


def compare_cash(gate,ladder,regular_usd):
    """Conditional alternative if the two FT inputs are already in hand.
    Their acquisition cost cancels. Compare separate stress minima, not
    scenario-matched buyer IDs. No claim that the orders are locked.
    """
    out={}
    for state in ('ordinary','worst'):
        fall=int(state=='worst')
        entries=[]
        for k in (3,4):
            idx=k-1+fall
            if len(ladder)<idx+2:
                entries.append(None)
                continue
            a,b=ladder[idx:idx+2]
            split=(e.eco_net(a)+e.eco_net(b))*(1-e.LOSS)
            joint=e.eco_net(round(a+b,2))*(1-e.LOSS)
            income=gate[state][k-2]
            craft=income-regular_usd*r.RATE
            entries.append(dict(rank=k,craft_before_pair=craft,
                          sell_split=split,sell_joint=joint,
                          delta_split=craft-split,delta_joint=craft-joint,
                          regular_limit_joint_cny=(income-joint)*e.FX/r.RATE))
        out[state]=entries
    return out


def fit_eight(rows,lo,hi,target):
    """Two FT Fowl Plays use [0.30,target] of the normalized wear sum.
    Only Glove inputs remain, disjoint by market name from the locked pair.
    """
    if not .30<=target<.76 or not 0<=lo<hi<=1:
        raise ValueError('wear envelope')
    seq=[x for x in rows if x.group==e.T.G]
    if len(seq)<8:
        return None
    if any(x.marked or x.venue!='proxy' or x.day!=e.T.LATE or not 0<x.face_usd<1e6
           or x.title==c.FT for x in seq):
        raise ValueError('unusable remainder')
    n=len(seq)
    mat=[np.ones(n),[1e4*(x.wear-x.uncertainty) for x in seq],
         [1e4*(x.wear+x.uncertainty) for x in seq]]
    lb=[8,(10*lo-.30)*1e4,-np.inf]
    ub=[8,np.inf,(10*hi-target)*1e4-1e-5]
    for ix in e.old.s.conflicts(seq):
        row=np.zeros(n)
        row[ix]=1
        mat.append(row)
        lb.append(0)
        ub.append(1)
    z=e.milp([x.face_usd for x in seq],integrality=1,bounds=e.Bounds(0,1),
             constraints=e.LinearConstraint(mat,lb,ub),options={'mip_rel_gap':0.})
    if z.status==2:
        return None
    if not z.success or abs(z.fun-z.mip_dual_bound)>1e-6:
        raise ArithmeticError('unproven complement')
    items=[x for x,v in zip(seq,z.x) if v>.5]
    upper=10*hi-sum(x.wear+x.uncertainty for x in items)
    if (len(items)!=8 or list(e.old.s.conflicts(items)) or upper<=target
            or sum(x.wear-x.uncertainty for x in items)+.30 < 10*lo-1e-10
            or abs(sum(x.face_usd for x in items)-z.fun)>1e-6):
        raise ArithmeticError('invalid eight')
    return float(z.fun),upper,dict(Counter(x.title for x in items))


def curve(rows,options,ladder):
    """Only the 0802 window with complete depth. Each entry certifies a
    remainder for a box of incoming wears. A box endpoint is not a fill.
    """
    eligible=[z for z in options if z[0]=={e.T.G:8,e.T.B:2}]
    if len(eligible)!=1:
        raise ValueError('expected one eligible 0802 window')
    mix,gs,gate=eligible[0]
    lo=max(x[0] for x in gs.values())
    hi=min(x[1] for x in gs.values())
    ft=[x for x in rows if x.title==c.FT and x.raw-x.err>=.15 and x.raw+x.err<.38]
    if any(abs(x.wear-x.raw)>1e-8 or x.group!=e.T.B or x.marked
           or x.venue!='proxy' or x.day!=e.T.LATE for x in ft):
        raise ValueError('expected normalized FT inputs')
    pairs=[(x.raw+x.err+y.raw+y.err,(x.face_usd+y.face_usd)*e.FX)
           for i,x in enumerate(ft) for y in ft[:i] if not x.overlaps(y)]
    steps=[]
    for target in (.30,.33,.36,.40,.45,.50,.55,.60,.65):
        z=fit_eight(rows,lo,hi,target)
        if not z:
            continue
        cost,limit,names=z
        market=min((price for wear,price in pairs if wear<limit),default=None)
        steps.append(dict(wear_probe=target,wear_upper_exclusive=limit,
              regular_cny=cost*e.FX,inputs=names,lowest_compatible_pair_cny=market,
              cap3_cny=(gate['cap3']/r.RATE-cost)*e.FX,
              cap4_cny=(gate['cap4']/r.RATE-cost)*e.FX,
              use_value=compare_cash(gate,ladder,cost)))
    # Even an ideal pair cannot consume less than .30 raw wear. Removing
    # the lower condition gives a true cost floor across all such pairs.
    relaxed=fit_eight(rows,0.,hi,.30)
    bound=None
    if relaxed is not None:
        rest=relaxed[0]
        bound=dict(min_eight_cny=rest*e.FX,
                   max_pair_cny=(gate['cap4']/r.RATE-rest)*e.FX,
                   best_possible_advantage=compare_cash(gate,ladder,rest))
    return dict(gate=gate,band=[lo,hi],relaxation=bound,steps=steps)


def study(rows,offers,ladder):
    options=list(regions(offers))
    panel=Spot(rows)
    output={}
    for name,sub in [
            ('all',options),
            ('1612',[v for v in options if v[0]==r.MIX]),
            ('3610',[v for v in options if v[0]==c.ALT]),
            ('0802',[v for v in options if v[0]=={e.T.G:8,e.T.B:2}]),
            ('without_glove',[v for v in options if e.T.G not in v[0]])]:
        if not sub:
            raise ValueError('scope has no usable exits')
        panel.price(1.)
        direct=panel.best(sub,0)
        panel.price(.8)
        at20=panel.best(sub,2)
        single=threshold(panel,sub,1)
        pair3=threshold(panel,sub,2,3)
        pair4=threshold(panel,sub,2,4)
        output[name]=dict(windows=len(sub),mixes=len(set(c.key(x[0]) for x in sub)),
                          direct=direct,pair_cut20=at20,one4=single,two3=pair3,two4=pair4)
    return r.audit.rounded(dict(
        state='Offline pooled quote test. Repriced slots never count as observed fills.',
        usd_in_cny=e.FX,inputs=len(rows),ft_cash_bids_cny=ladder[:6],
        screens=output,locked_0802=curve(rows,options,ladder)))


def run(root,first,second,local,extra,books,ft_bids):
    schema,groups=e.old.lab.scope(root)
    old=r.intersection(*(r.read_panel(a,groups,schema)[0] for a in (first,second)))[1]
    asks=e.old.v.intake([[n,f,p/e.FX,t] for n,f,p,t in local],groups,schema,{'ECO'})
    extra=e.old.v.intake(extra,groups,schema,{'Land','LIS','Baltic','Trackly'})
    if any(x.group not in c.ORDER for x in extra):
        raise ValueError('unexpected input')
    return study(old+[a for a in asks if a.group in c.ORDER]+extra,
                 e.prepare(books)[0],verified_ladder(ft_bids))


if __name__=='__main__':
    if len(sys.argv)!=8:
        raise SystemExit('ARCHIVE FIRST16 SECOND16 ASKS EXTRA BOOKS FT_BIDS')
    def read(path):
        return Path(path).read_text(encoding='utf-8')
    root,first,second,*paths=sys.argv[1:]
    result=run(root,*(list(map(json.loads,read(p).splitlines())) for p in (first,second)),
               *(json.loads(read(p)) for p in paths))
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
