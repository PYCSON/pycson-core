"""3.15.4. One aligned snapshot, locked inventory and up to two outside arrivals.
No API in this module. Rebuild a Desk when its book, pool, holdings or fees change.
"""
from collections import Counter
from datetime import date, datetime
from itertools import combinations, combinations_with_replacement
from math import ceil, inf

import engine315 as e
import pulse315 as p
import watch314 as watch

# Display order follows 1612 (1 Dream, 6 Glove, 1 Snakebite, 2 Breakout).
ORDER = (p.G[1], p.G[3], p.G[2], p.G[0])
SCALE = 10*e.UNIT
SL = p.SLOPES
BUY = e.BUY/1000
GOALS = ('q3','q4')


def code(mix):
    return ''.join(str(mix[g]) for g in ORDER)


def checked(data):
    """Read only the double intersections. Do not run the legacy optimizer."""
    if (data['format'],data['code'],data['kind'],data['reason']) != (
            'check315','pulse','double','checked'):
        raise ValueError('double pulse required')
    e.amount(data['extra'])
    t = datetime.fromisoformat(data['started'])
    ts = data['pass_seconds']
    if (t.tzinfo is None or len(ts)!=4 or ts[0]!=0 or type(data['market_calls'])!=int
        or data['market_calls'] not in (0,2) or not ts[-1]-.01 <= e.amount(data['elapsed']) <= 180.01):
        raise ValueError('invalid time')
    watch.aligned([t.timestamp()+e.amount(x) for x in ts],[])
    for k in ('book','known'):
        if set(data[k])!=set(p.P['outputs']) or any(
                type(q)!=list or len(q)>5 for q in data[k].values()):
            raise ValueError('missing depth field')
    b,k = p.book_state(data['book'],data['known'])
    a,r = p.prices(data['first']),p.prices(data['rows'])
    if not data['market_calls'] and any(x.site!='W' for x in a+r):
        raise ValueError('source')
    floors={}
    for x in a:
        j=x.site,x.key
        floors[j]=min(x.price,floors.get(j,inf))
    if (Counter((x.site,x.key) for x in r)-Counter((x.site,x.key) for x in a)
            or any(x.price<floors[x.site,x.key] for x in r)):
        raise ValueError('unmatched or improved price')
    return r,b,k,t.date()


def stock(records,day):
    """One line per owned unit. USD cost already includes buying and FX fees.
    Add 14 days carry plus actual days held. All supplied units are mandatory.
    """
    if len(records)>10:
        raise ValueError('inventory size')
    items=[]
    paid=0.
    for name,raw,usd,stamp in records:
        days=(day-date.fromisoformat(stamp)).days
        if not 0<=days<=6:
            raise ValueError('not in this seven-day window')
        usd=e.amount(usd,.01)
        x=e.item(p.P,[name,'W',raw,usd])
        items.append(e.Item(x.skin,'Held',x.raw,x.price,x.norm))
        paid+=usd*(e.CARRY+.05*days/365)
    if len(e.merge(items))!=len(items):
        raise ValueError('duplicate inventory')
    return tuple(items),paid


def exits(book,extra,held_cost):
    # Remove the first order independently for each possible output.
    # Five orders are mandatory. The third is now the original fourth.
    for indices in combinations_with_replacement(ORDER,10):
        mix={g:indices.count(g) for g in ORDER}
        if max(mix.values())>=10:
            continue
        w=e.weight(p.P,mix)
        if any(len(book[n])<5 for n in w):
            continue
        cash={n:[.99*(e.SELL*x-.99) for x in book[n]] for n in w}
        if min(v[3] for v in cash.values())<12:
            continue
        income=tuple(sum(w[n]*cash[n][j] for n in w) for j in (2,3,4))
        peak=max(w[n]*v[2]/(income[1]+w[n]*(v[2]-v[3])) for n,v in cash.items())
        if peak>.45:
            continue
        lo,hi=e.target.limits({'outputs':{n:p.P['outputs'][n] for n in w}})
        # Round inward. No decision on one of the unguarded grade edges.
        bounds=(ceil(lo*SCALE),ceil(hi*SCALE))
        third=min(income[0]-1.,income[1]-2*e.EPS)
        caps=(third-extra-held_cost,min(third,income[2])-extra-held_cost)
        yield (mix,w,income,caps,bounds,cash)


def bill(milli):
    if not milli:
        return 0.
    return e.expense({'source':milli/1000})-.99


class Desk:
    """Reverse search. Optimistic projections reject; only a complete fit scores."""
    def __init__(self,rows,book,extra=0.,held=(),paid=0.,limit=22000000):
        self.extra=e.amount(extra)
        self.held=tuple(held)
        self.paid=e.amount(paid)
        self.used={x.key for x in held}
        if (len(held)>10 or len(self.used)!=len(held) or bool(held)!=bool(paid)
                or any(x.site!='Held' for x in held)):
            raise ValueError('holdings')
        self.work=e.Work(limit)
        self.prices=e.ladder(p.P,book)
        self.rows=e.merge(x for x in rows if x.site=='W' and x.key not in self.used)
        self.used.update(x.key for x in self.rows)
        self.decks={g:tuple(x for x in self.rows if p.group_of(x)==g) for g in ORDER}
        self.routes=list(exits(self.prices,self.extra,self.paid))
        self.proj={g:p.projections(v) for g,v in self.decks.items()}
        self.layers={}
        self.curves={}
        self.compiled={}
        self.wear=sum(x.norm for x in held)
        self.solves=0

    def plans(self,groups):
        """Group and residual count determine the reusable cost lower bounds."""
        if groups in self.compiled:
            return self.compiled[groups]
        have=Counter(p.group_of(x) for x in self.held)
        have.update(groups)
        plans=[]
        for route in self.routes:
            mix,w,inc,caps,(lo,hi),cash=route
            jobs=tuple((g,mix[g]-have[g]) for g in ORDER if mix[g]!=have[g])
            if any(not 0<n<=len(self.decks[g]) for g,n in jobs):
                continue
            projections=[tuple(v[n] for v in self.proj[g]) for g,n in jobs]
            # For slope s, the sum of k cheapest (price + s*wear)
            # lower bounds the tilted bill of every admissible k-subset.
            intercept=tuple(sum(row[i] for row in projections) -
                            s*((hi if s>=0 else lo)-self.wear) for i,s in enumerate(SL))
            plans.append((route,jobs,projections,intercept))
        self.compiled[groups]=plans
        return plans

    def ceiling(self,groups,wear):
        """Bucket only the incoming wear for fast rejection. Use the favourable
        end per slope. All accepted fits below use unbucketed integer weights.
        """
        cell=wear*100//e.UNIT
        key=groups,cell
        if key not in self.curves:
            lo=cell*e.UNIT//100
            hi=((cell+1)*e.UNIT+99)//100
            best=[-inf,-inf]
            for route,jobs,_,intercept in self.plans(groups):
                a,b=route[4]
                if self.wear+lo>=b or self.wear+hi+sum(n for g,n in jobs)*e.UNIT<a:
                    continue
                lb=max(v+s*(lo if s>=0 else hi) for v,s in zip(intercept,SL))
                cost=lb/e.UNIT*BUY + (e.SITE if jobs else 0.)
                for j in range(2):
                    best[j]=max(best[j],route[3][j]-cost)
            self.curves[key]=tuple(best)
        return self.curves[key]

    def cheapest(self,plan,wear):
        route,jobs,projections,_=plan
        a,b=route[4]
        lo,hi=a-wear-self.wear,b-wear-self.wear
        if not jobs:
            return (0,()) if lo<=0<hi else None
        cols=[]
        for (g,n),proj in zip(jobs,projections):
            key=(g,a,b)
            if key not in self.layers:
                self.layers[key]=e.pieces(self.decks[g],min(9,10-len(self.held)),a,b,self.work)
            cols.append((self.layers[key][n],proj))
        cols.sort(key=lambda t:len(t[0]))
        suffix=[(0,)*len(SL)]
        for _,vals in reversed(cols):
            suffix.append(tuple(x+y for x,y in zip(suffix[-1],vals)))
        self.solves+=1
        return p.cheapest([c for c,v in cols],lo,hi,self.work,suffix[::-1])

    def fit(self,incoming=(),floor=(-inf,-inf),only=None):
        """Force 0–2 market observations; all other purchases are Waxpeer.
        Pass incumbent margins to skip candidates that cannot improve them.
        """
        if (len(incoming)>2 or len({x.key for x in incoming})!=len(incoming) or
                any(x.key in self.used or x.site!='Market' for x in incoming)):
            raise ValueError('repeated or unverified outside unit')
        groups=tuple(sorted(p.group_of(x) for x in incoming))
        wear=sum(x.norm for x in incoming)
        outside=bill(sum(x.price for x in incoming))
        best=list(floor)
        choices=[None,None]
        todo=[]
        for plan in self.plans(groups):
            route,jobs,_,intercept=plan
            if only and code(route[0])!=only:
                continue
            lb=max(v+s*wear for v,s in zip(intercept,SL))
            cost=lb/e.UNIT*BUY+(e.SITE if jobs else 0.)+outside
            ub=tuple(v-cost for v in route[3])
            todo.append((ub,plan))
        for ub,plan in sorted(todo,key=lambda v:-v[0][1]):
            if all(u<y-1e-8 for u,y in zip(ub,best)):
                continue
            z=self.cheapest(plan,wear)
            if z is None:
                continue
            face,rest=z
            mix,w,inc,caps,(lo,hi),cash=plan[0]
            picks=self.held+tuple(incoming)+rest
            total=sum(x.norm for x in picks)
            if (len(set(x.key for x in picks))!=10 or not lo<=total<hi
                    or any(sum(p.group_of(x)==g for x in picks)!=n for g,n in mix.items())):
                raise ArithmeticError('invalid combination')
            paid=bill(face)+outside
            final=paid+self.paid+self.extra
            for j,cap in enumerate(caps):
                margin=cap-paid
                if margin>ub[j]+1e-7:
                    raise ArithmeticError('screen is not admissible')
                if margin<=best[j]:
                    continue
                best[j]=margin
                choices[j]=dict(mix=code(mix),cost=final,mean=total/SCALE,
                    net=[v-final for v in inc],margin=margin,
                    risk4=sum(w[n] for n in w if cash[n][4]<final),
                    outside=outside,limit=cap-bill(face),
                    held_cost=self.paid,held_limit=margin+self.paid,items=[x.export() for x in picks])
        return choices

    def batch(self,others,stop=None):
        """Exact best by number of arrivals. Do not count duplicates as new supply."""
        pool=e.merge(others)
        if any(x.site!='Market' for x in pool) or len(pool)>1000:
            raise ValueError('outside source')
        incoming=[x for x in pool if x.key not in self.used]
        tiers=[self.fit()]
        counts=[]
        for k in (1,2):
            best=[-inf,-inf]
            wins=[None,None]
            n=skipped=0
            for v in combinations(incoming,k):
                n+=1
                if stop and n%128==1 and stop.is_set():
                    raise InterruptedError()
                groups=tuple(sorted(p.group_of(x) for x in v))
                wear=sum(x.norm for x in v)
                cost=bill(sum(x.price for x in v))
                upper=self.ceiling(groups,wear)
                if all(x==-inf or x-cost<y-1e-8 for x,y in zip(upper,best)):
                    skipped+=1
                    continue
                for j,z in enumerate(self.fit(v,best)):
                    if z:
                        best[j]=z['margin']
                        wins[j]=z
            tiers.append(wins)
            counts.append((n,skipped))
        return dict(tiers=tiers,checked=counts,mirrors=len(pool)-len(incoming),
                    added=len(incoming),held=len(self.held),base=len(self.rows),
                    regions=len(self.routes),solves=self.solves)


def analyse(data,inventory=(),extra=None,stop=None):
    rows,book,known,day=checked(data)
    held,paid=stock(inventory,day)
    fee=data['extra'] if extra is None else extra
    orders=Desk(rows,book,fee,held,paid)
    market=[x for x in rows if x.site=='Market']
    overall=orders.batch(market,stop)
    focus={m:orders.fit(only=m)[1] for m in ('0703','1612')}
    unique=Desk(rows,known,fee,held,paid)
    buyers=unique.batch(market,stop) if unique.routes else None
    return dict(orders=overall,buyers=buyers,focus=focus,extra=fee,
                first=len(e.merge(p.prices(data['first']))),stable=len(e.merge(rows)))


def show(data,report):
    o=report['orders']
    def text(x):
        if x is None:
            return '材料或合格深度不足'
        a,b,c=x['net']
        return (f"{x['mix']}   成本 {x['cost']:.3f}   二 {a:+.3f}   三 {b:+.3f}   "
                f"四 {c:+.3f}   第四笔亏损概率 {x['risk4']:.0%}")
    def best(block,j):
        return max((t[j] for t in block['tiers'] if t[j]),key=lambda x:x['margin'],default=None)
    lines=[data['started']+'   只读快照   美元 / 炉',
           '配比顺序为梦魇、手套、蛇噬、突围。先移除每种产物的最强买单，再计算二、三、四笔。',
           f"首批 {report['first']} 件，两次都在 {report['stable']} 件。额外成本 {report['extra']:.3f}。",
           f"固定库存 {o['held']} 件，待补 {10-o['held']} 件。W 可选 {o['base']} 件，"
           f"Market 独有 {o['added']} 件，剔除重合 {o['mirrors']} 件。",
           '库存仅使用本次明确导入的材料。未把上次挂单算入库存。','']
    if not data['market_calls']:
        lines.append('本次没有 Market 样本。')
    for label,block in [('订单压力',o),('可识别买家压力',report['buyers'])]:
        lines.append(label)
        if not block:
            lines.append('可识别的不同买家深度不足，不能确认独立承接。')
            continue
        for j in range(2):
            x=best(block,j)
            lines.append(('第三笔择优    ' if not j else '第四笔择优    ')+text(x))
            if x:
                gap=x['margin']
                lines.append(('模型过线，余量 ' if gap>=0 else '未过线，仍差 ')+f'{abs(gap):.3f} 美元')
                if o['held']:
                    lines.append(f"固定库存含占用 {x['held_cost']:.3f}，在当前磨损下合计上限 {x['held_limit']:.3f} 美元")
        lines.append('')
    lines.append('按第四笔综合要求比较，强制使用对应的 Market 件数')
    for k,tier in enumerate(o['tiers']):
        if k>o['added']:
            break
        x=tier[1]
        lines.append(f"{k} 件    "+text(x))
        if k and x:
            lines.append(f"跨站含费 {x['outside']:.3f}，该组磨损下可用预算 {x['limit']:.3f} 美元"
                         '（负数表示免费也无法补足）')
    lines.append('仅用 W 补足固定库存的对照')
    for m,x in report['focus'].items():
        lines.append(text(x) if x else m+'    '+text(x))
    x=best(o,1)
    if x:
        lines.extend(['',f"第四笔订单对照的十件明细    归一化均磨 {x['mean']:.6f}",
                      'W 和 Market 显示面价，Held 显示实付成本。未过线的明细只用于定位缺口。'])
        for n,s,w,price in x['items']:
            lines.append(f'{s:6}   {price:.3f}   {w:.9f}   '+n[len(e.ST):])
    lines.extend(['','每种产物要求五笔。可识别买家另算，普通订单不能证明买家独立。'
                  '未知费用、解锁等待和未来买单变化仍需另行核对。未下单。'])
    return '\n'.join(lines)
