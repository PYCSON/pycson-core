"""Condition the multi-family solver on one or two actual incoming tickets."""
from collections import Counter
import fit317 as f
from fit317 import ST, coverage, repair
import pulse318 as prev
from pulse318 import solve

CACHE='study319.sqlite3'
SAVE='review319.json'


def remember(state,frame):
    # Only the private cursor sees aliases. A prior optimum is optional.
    if not state['gap'] and state.get('result') and len(frame['rows'])>=8:
        state['reserve']=[[k,*r] for k,r in zip(frame['keys'],frame['rows'],strict=True)]
        state['prior_book']=frame['book']


class Search:
    def __init__(self,prior,budget):
        self.pool={k:f.e.item(ST,r) for k,*r in prior['reserve']}
        self.locked={row[0] for row in prior.get('locked',())}
        self.minimum=prior['result']['best']['margin'] if self.locked else None
        self.work=f.e.Work(budget)
        self.cached=None

    def retire(self,key,item):
        old=self.pool.pop(key,None)
        if old:
            self.cached=None
        return not old or not item or old.key==item.key

    def find(self,changes,cash):
        fixed=tuple(x for _,x in changes)
        used={x.key for x in fixed}
        if len(used)!=len(fixed):
            return None
        if self.cached is None:
            cheapest={}
            for key,x in sorted(self.pool.items()):
                if x.key not in cheapest or cheapest[x.key][1].price>x.price:
                    cheapest[x.key]=(key,x)
            self.cached=cheapest
        source=self.cached
        if len(source)+len(used-source.keys())<10:
            return None
        # An anchor consumes its whole same-skin, same-float bucket, even if
        # another alias has a better quote. Never replace it after the fact.
        seq=f.e.merge([x for k,x in source.values() if x.key not in used]+list(fixed))
        self.work.take(1000+len(seq)*len(f.p.SLOPES))
        result=f._search(ST,seq,cash,0.,self.work.left,True,fixed,self.minimum)
        self.work.take(result['work'])
        best=result['best']
        if not best:
            return None
        support=tuple(source[x.key] for x in (f.e.item(ST,r) for r in best['items']) if x.key not in used)
        basket=support+changes
        if len(basket)!=10 or len(dict(basket))!=10:
            raise ArithmeticError('physical tickets')
        entry={k:best[k] for k in ('mix','outputs','cost','net','margin','loss_weight4')}
        income=f.recompute(best['mix'],best['outputs'],cash,0.)
        entry['caps']=f.caps(sum(x.price for _,x in support),income)
        entry.update(changed=len(changes),targets=dict(Counter(x.skin for x in fixed)),
                     anchor_face=sum(x.price for x in fixed)/1000,
                     support_face=sum(x.price for k,x in support)/1000,
                     outside_lock=bool(self.locked and any(k not in self.locked for k,x in support)),
                     stress_margin=best['margin']-.01*best['cost'])
        return basket,entry


def replay(prior,frame,events,ask_start,current,limit=prev.LIMIT,*,budget=f.LIMIT):
    if not prior.get('reserve'):
        return dict(status='no_base')
    try:
        return prev.replay(prior,frame,events,ask_start,current,limit,matcher=Search(prior,budget))
    except f.e.Budget:
        return dict(status='limit')


def between(path,prior,frame):
    return prev.between(path,prior,frame,driver=replay)


def preview(path,state,now):
    return prev.preview(path,state,now,driver=replay)
