"""Flexible allocations within a single double-read. Never pool snapshots."""
from collections import defaultdict,Counter
from itertools import product
from time import monotonic
import core314 as c
import target314 as m
from sets314 import SETS, profile

TITLES={'violet':'受限 ST · Spectrum / Wildfire / Broken Fang',
        'pink':'保密 ST · Gallery / Danger Zone / Recoil / Kilowatt',
        'normal':'普通保密 · Dead Hand / Genesis / Recoil / Revolution'}


def allocations(p,books,availability):
    """Every combination supported by the sampled wear grades, even if other series lack depth."""
    by=defaultdict(lambda:defaultdict(list))
    for name,(group,a,b,k) in p['outputs'].items():
        by[group][name.rsplit(' (',1)[0]].append(name)
    options=[]
    for group,skins in by.items():
        options_g=[(group,(),0.,1.)]
        if availability[group]:
            for names in product(*([n for n in grades if len(books.get(n,()))>=3]
                                   for grades in skins.values())):
                try:
                    lo,hi=m.limits({'outputs':{n:p['outputs'][n] for n in names}})
                except ValueError:
                    continue
                options_g.append((group,names,lo,hi))
        options.append(options_g)
    for combination in product(*options):
        active=[r for r in combination if r[1]]
        if len(active)<2 or not set(p.get('required',())).issubset({r[0] for r in active}):
            continue
        lo=max(r[2] for r in active)
        hi=min(r[3] for r in active)
        if lo>=hi:
            continue
        for numbers in product(*(range(1,min(6,availability[r[0]])+1) for r in active)):
            if sum(numbers)!=10:
                continue
            amounts={r[0]:num for r,num in zip(active,numbers)}
            prob={name:num/(10*len(r[1])) for r,num in zip(active,numbers) for name in r[1]}
            yield amounts,prob,lo,hi


def candidates(p,rows,books,extra):
    groups=defaultdict(dict)
    for g,key,site,price,w,name in rows:
        groups[g][key]=min(groups[g].get(key,(price,w)),(price,w))
    counts=Counter({g:len(a) for g,a in groups.items()})
    slopes=(-80.,-25.,-8.,-2.,-.5,0.,.5,2.,8.,25.,80.)
    priced={}
    for g,items in groups.items():
        for t in slopes:
            sums=[0.]
            for v in sorted(c.BUY*price+t*wear for price,wear in items.values())[:6]:
                sums.append(sums[-1]+v)
            priced[g,t]=sums
    for mix,prob,lo,hi in allocations(p,books,counts):
        cash=[sum(q*books[n][j]*c.SELL for n,q in prob.items()) for j in range(3)]
        peak=max(books[n][2]*q*c.SELL for n,q in prob.items())/cash[2]
        safe=peak<=.45 and all(books[n][2]*.9506*.98>=12. for n in prob)
        low=.99+extra+c.SITE+max(sum(priced[g,t][k] for g,k in mix.items())-
                                   10*t*(hi if t>0 else lo) for t in slopes)-1.e-7
        yield (cash[2]-low,min(cash[2],cash[1]-1.)-low if safe else None,mix,prob,lo,hi)


def evaluate(name,rows,books,distinct,extra,stop=None,seconds=20):
    p=profile(name)
    start=monotonic()
    cases=list(candidates(p,rows,books,extra))
    cases.sort(key=lambda x:-x[0])
    best=gate=None
    tried=0
    relaxed=[]
    q3={n:q[:3] for n,q in books.items()}
    known={n:q[:3] for n,q in distinct.items()}
    def margin(x):
        return min(x['net'][2],x['net'][1]-1.)
    for upper,score,mix,prob,lo,hi in cases:
        if stop and stop.is_set():
            from collector import Problem
            raise Problem('STOPPED')
        if best and best['net'][2]>=upper and (score is None or gate and margin(gate)>=score):
            continue
        if monotonic()-start>seconds:
            relaxed.append((upper,score))
            continue
        tried+=1
        trial=m.plan(rows,mix,lo,hi,extra,budget=35000)
        if not trial['complete']:
            relaxed.append((upper,score))
        pick=trial['chosen']
        if not pick:
            continue
        selected={'outputs':{n:p['outputs'][n] for n in prob},'allocation':mix}
        result=m.mark(selected,pick,q3,extra)
        c.check(result['net'][2]<=upper+1e-6)
        result.update(mix=mix,prob=prob,picks=[[x[5],x[2],x[3],x[4]] for x in pick],
                      known_buyers=m.mark(selected,pick,known,extra),
                      venues=dict(Counter(x[2] for x in pick)),half_savings=m.stress(pick,extra))
        if not best or best['net'][2]<result['net'][2]:
            best=result
        if result['minimum']>=12. and result['peak']<=.45 and (not gate or margin(result)>margin(gate)):
            gate=result
    remaining=[x for x in relaxed if not best or x[0]>best['net'][2]+1e-7
               or (x[1] is not None and (not gate or x[1]>margin(gate)+1e-7))]
    if remaining:
        status='budget_limit'
    elif gate and gate['passed']:
        status='model_pass'
    elif best:
        status='below_gate'
    else:
        status='no_basket' if cases else 'insufficient_coverage'
    return dict(status=status,passed=status=='model_pass',complete=not remaining,priced=tried,
                possible=len(cases),unresolved=len(remaining),best_third=best,best_gate=gate,
                upper_unresolved=max((u for u,v in remaining),default=None),
                coverage=[sum(len(q)>=j for q in books.values()) for j in range(1,6)],
                known_three=sum(len(q)>=3 for q in distinct.values()))


def summary(data):
    r=data['result']
    status={'budget_limit':'搜索未完成','model_pass':'模型通过，待复核','below_gate':'未达门槛',
            'no_basket':'没有配齐','insufficient_coverage':'深度或材料不足'}[r['status']]
    best=r['best_third']
    net=f"第三笔最优候选 {best['net'][2]:+.3f} 美元" if best else '第三笔无结果'
    return f"{status} · {net} · 第三笔覆盖 {r['coverage'][2]}/{len(data['orders'])} 个出口"


if __name__=='__main__':
    import watch314
    watch314.main(dynamic=True)
