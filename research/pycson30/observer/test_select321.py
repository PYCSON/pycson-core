from test_buyer320 import sample,names,b,p,s,f,pair316

def fixture(n=1):
    rows=sample()+[[sample()[-1][0],'W',.1605,4.]]
    for i,r in enumerate(rows):
        r[3]=(4.1 if n==1 else 4.7) if i<11-n else (3.1 if n==1 else 1.2)
    orders={}
    for i,name in names.items():
        g=p.ST['outputs'][name][0]
        prices,ids=([53,52,51,50,49,42],[0,0,1,2,3,4]) if g=='Gallery' else ([52.5,51.5,50.5,49.5,48.5],range(5))
        for j,(v,k) in enumerate(zip(prices,ids)):
            orders[i,j]=[i,str(j),round(1000*v),k]
    book,known=pair316._depth(names,orders,orders,names.values())
    keys=['local-'+str(i) for i in range(len(rows))]
    a=dict(sid=1,seq=4,prev_seq=2,end_ms=76000,rows=rows[:-n],keys=keys[:-n],gap=False,book=book,known=known)
    cur=s.index(rows,keys,p.ST)
    events=[(80000+i*1000,'new',k,cur[k]) for i,k in enumerate(keys[-n:])]
    return a,cur,events,orders

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from itertools import combinations
import unittest
import select321 as q

def arm(a,cur,ev,distinct=True,after=None):
    state=q.prepare(a,distinct)
    future=a if after is None else after
    x=dict(future,book=future['known']) if distinct else future
    return q.result(p.replay(state,x,ev,120000,cur),state,future)

class Selection(unittest.TestCase):
    def test_equal_cost_switch(self):
        for n in (1,2):
            a,cur,ev,_=fixture(n)
            old,new=[arm(a,cur,ev,d)['first'] for d in (False,True)]
            self.assertEqual(old['age_ms'],new['age_ms'])
            self.assertEqual(old['changed'],n)
            self.assertEqual(new['changed'],n)
            self.assertEqual(old['cost'],new['cost'])
            self.assertEqual(old['mix'],{'Gallery':5,'CS20':5})
            self.assertEqual(new['mix'],{'Gallery':4,'CS20':6})
            self.assertEqual(old['verdict'],'initial_shortfall')
            self.assertEqual(new['verdict'],'stress_pass')
            self.assertAlmostEqual(new['initial']['stress_net'][2],.03517623110959)
            self.assertEqual(new['both_stress_cap'],36.933 if n==1 else 37.633)

    def test_freeze(self):
        a,cur,ev,_=fixture()
        # Every CS20 ticket is required for 4+6, but a spare UMP remains.
        reduced=dict(cur)
        reduced.pop('local-5')
        self.assertEqual(arm(a,reduced,ev)['first']['verdict'],'unverified_unseen')
        later=ev+[(81000,'removed','local-5',None),
                  (82000,'new','replacement',cur['local-5'])]
        self.assertEqual(arm(a,dict(reduced,replacement=cur['local-5']),later)
                         ['first']['verdict'],'unverified_withdrawn')
        hit=arm(a,cur,ev,after=dict(a,known={}))['first']
        self.assertEqual(hit['verdict'],'following_unknown_depth')
        self.assertEqual(hit['mix'],{'Gallery':4,'CS20':6})

    def test_no_imputed_buyers(self):
        a,cur,ev,_=fixture()
        self.assertNotIn('first',arm(dict(a,known={}),cur,ev))
        known=dict(a['known'])
        known[names[8]]=known[names[8]][:4]
        self.assertNotIn('first',arm(dict(a,known=known),cur,ev))

    def test_independent_enumeration(self):
        # All 10 choices of 9 supports have the same guarded output grades.
        # Vary price asymmetrically to force different optima. No engine
        # pricing or solver calls in the exhaustive reference.
        a,cur,ev,_=fixture()
        for delta in range(-800,801,25):
            rows=[r[:3]+[round(4.1+(delta/1000 if i<5 else 0),3)]
                  for i,r in enumerate(a['rows'])]
            sample=dict(a,rows=rows)
            vals=[]
            for group in combinations(rows,9):
                g=sum('UMP-' in r[0] for r in group)
                paid=sum(r[3] for r in group)+3.1
                # Full desk fee, with fixed charge carried as in engine315.
                cost=(paid*1.039+.35)*(1+.05*14/365)
                net=[.99*(.955647*(g*x+(10-g)*y)/10-.99)-cost
                     for x,y in zip([50,49,42],[50.5,49.5,48.5])]
                vals.append(min(net[0]-1,net[1],net[2]))
            state=q.prepare(sample,True)
            actual=p.replay(state,a,ev,120000,cur)['peak']
            self.assertAlmostEqual(actual['margin'],max(vals),places=7)
            self.assertEqual(actual['margin']>=0,max(vals)>=0)

    def test_read_only(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/s.j.DB
            j=s.j.Journal(Path(tmp),True,60)
            a,cur,ev,orders=fixture(2)
            def ask(k,x):
                return dict(id=k,name=x.skin,wear=x.raw,mills=x.price,delivery='instant')
            try:
                for t in (100,160,220):
                    bids=[dict(name=names[i],id=f'order-{i}-{h}',mills=row[2],remaining=1,
                               buyer='user-'+str(row[3])) for (i,h),row in orders.items()]
                    j.batch([dict(kind='asks',ts=t+1,data=dict(started=t,ended=t+1,calls=2,coverage={},
                              rows=[ask(k,x) for k,x in cur.items() if t==220 or k in a['keys']])),
                             dict(kind='bids',ts=t+6,data=dict(started=t+2,ended=t+6,orders=bids,
                                  calls=2,book=a['book'],known=a['known'],truncated={}))])
                    j.batch([dict(ts=t+i,kind='traffic',seen=1,invalid=0) for i in range(1,60,5)])
                    if t==160:
                        j.batch([dict(kind='new',ts=170+i,**ask(k,x)) for i,(_,_,k,x) in enumerate(ev)])
            finally:
                j.close()
            original=path.read_bytes()
            r=q.review(path)
            self.assertEqual(path.read_bytes(),original)
            self.assertEqual(r['counts']['only_buyer_first'],1,r)
            self.assertEqual(r['arms']['order_first']['initial_shortfall'],1)
            for token in ['local-','user-','order-']:
                self.assertNotIn(token,json.dumps(r))

    def test_mill_boundary(self):
        for n in (1,2):
            for increment in (.033,.034):
                a,cur,ev,_=fixture(n)
                t,kind,key,x=ev[-1]
                cur[key]=f.e.item(p.ST,[x.skin,'W',x.raw,x.price/1000+increment])
                ev[-1]=(t,kind,key,cur[key])
                hit=arm(a,cur,ev)['first']
                self.assertEqual(hit['verdict'],'stress_pass' if increment==.033 else 'base_only')
