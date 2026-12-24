from itertools import combinations, product
import json
from random import Random
import time
import unittest
from unittest.mock import patch
import watch314 as monitor
import target314 as m
from test_speed314 import Clock


class MixedWear(unittest.TestCase):
    def test_shapes(self):
        for key,p in m.PROFILES.items():
            self.assertNotIn('Falak',str(p))
            self.assertEqual(10,sum(p['allocation'].values()))
            self.assertEqual(set(p['allocation']),{v[0] for v in p['inputs'].values()})
            self.assertEqual(8,len(p['inputs']))
            self.assertLess(m.limits(p)[0],m.limits(p)[1])
            for name,(g,a,b,k) in p['outputs'].items():
                self.assertTrue(name.endswith(' ('+m.GRADES[k]+')'))
                self.assertEqual(name.startswith('StatTrak™ '),p['group'].endswith('ST'))

    def test_differential(self):
        rnd=Random(3148)
        for rep in range(40):
            pool=[]
            for g in ('a','b'):
                for i in range(7):
                    w=rnd.random()
                    for site in rnd.sample(['Market','W'],1+int(i==1)):
                        pool.append((g,(g,i),site,rnd.randint(1,1100)/1000,w,g))
            lo=rnd.random()*.7
            hi=min(1.,lo+rnd.random()*.25)
            result=m.plan(pool,{'a':5,'b':5},lo,hi,1.3)
            brute=[]
            for x,y in product(*(list(combinations([r for r in pool if r[0]==g],5)) for g in 'ab')):
                if len({z[1] for z in x+y})==10 and lo<=sum(z[4] for z in x+y)/10<hi:
                    brute.append(m.cost(x+y,1.3))
            self.assertTrue(result['complete'])
            self.assertAlmostEqual(min(brute,default=None),result['cost'])

    def test_too_few_or_budget(self):
        pool=[('a' if i<6 else 'b',i,'W',.2,.3,'x') for i in range(10)]
        self.assertFalse(m.plan(pool,{'a':6,'b':4},.1,.4,budget=0)['complete'])
        self.assertIsNone(m.plan(pool[:-1]+[pool[0]],{'a':6,'b':4},.1,.4)['cost'])

    def test_cross_clock(self):
        t=1800000000
        clk=[t,t+35,t+60,t+100]
        monitor.aligned(clk,[[t,t+6,t+5,t+30],[t+60]*4])
        for m0,m1 in [(6,7),(0,31),(-1,0)]:
            with self.assertRaises(ValueError):
                monitor.aligned(clk,[[t,t+6,t+m0,t+m1],[t+60]*4])

    def test_orders(self):
        p={'outputs':{'x':0}}
        rows=[dict(name='x',id=i,by='b',filters=None,price=10000-i,amount=1,filled=0) for i in range(5)]
        rows[0]['filters']={'float_min':.1}
        rows[3]['by']=None
        q,d=monitor.depth(p,rows,rows,{1})
        self.assertEqual(q['x'],[9.998,9.997,9.996])
        self.assertEqual(d['x'],[9.998])
        with self.assertRaises(monitor.wx.Problem):
            monitor.depth(p,rows+rows,rows,set())

    def test_roundtrip(self):
        p=m.PROFILES['weave']
        a,b=list(p['inputs'])[0],list(p['inputs'])[3]
        clock=Clock()
        listings=[dict(item_id=str(100+i),name=a if i<6 else b,delivery='instant',
                       price=1000,float=(.67 if i<6 else .4)+.001*i) for i in range(10)]
        groups={n:{'listings':[r for r in listings if r['name']==n]} for n in (a,b)}
        market={'currency':'USD','success':True,'data':{a:[{'source':'STEAM','id':'178887',
                'price':'100','class':'178888','instance':'0','extra':{
                'asset':'178889','percent_success':98,'float':.67}}]}}
        count=0
        def request(key,params,ids,lookup):
            nonlocal count
            if ids:
                count+=1
                return [dict(r,price=r['price']+count) for r in listings]
            if 'own' in params:
                return []
            return [dict(id=i*5+j+1,price=50000-1000*j,game='csgo',by=None,
                         amount=1,filled=0,name=n,filters=None)
                    for i,n in enumerate(params['name']) for j in range(3)]
        with patch.object(time,'time',clock.now),patch.object(time,'monotonic',clock.now),\
                patch.object(monitor.speed,'mass_info',return_value=groups),\
                patch.object(monitor.market,'fetch',return_value=market),\
                patch.object(monitor.wx,'request_once',request):
            data=monitor.run('secret-test','other-test','weave',0,lambda _:None,clock)
        result=data['result']
        self.assertEqual(10,data['unique'])
        self.assertEqual([1,1],data['seen_market'])
        self.assertEqual(result['venues'],{'W':9,'Market':1})
        self.assertEqual('model_pass',result['status'])
        self.assertFalse(result['known_buyers']['passed'])
        self.assertAlmostEqual(48*m.c.SELL-m.cost([('','',site,v) for n,site,v,w in result['picks']],0),
                               result['net'][2])
        self.assertIn('第三笔',monitor.summary(data))
        for word in ('secret-test','other-test','178887','178888','178889','item_id','paint_seed'):
            self.assertNotIn(word,json.dumps(data))
        self.assertTrue(all(r[2]==1.002 for r in data['gross_asks'] if r[1]=='W'))
        picked=[m.material(p,r['name'],r['float'],'W',1.) for r in listings]
        depth=data['orders']
        depth[next(iter(depth))]=[40.,35.,10.]
        self.assertFalse(m.mark(p,picked,depth)['passed'])
        depth[next(iter(depth))].pop()
        self.assertIsNone(m.mark(p,picked,depth)['net'][2])
        self.assertFalse(m.mark(p,picked,depth)['passed'])


if __name__=='__main__':
    unittest.main()
