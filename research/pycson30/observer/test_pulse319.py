"""Artificial arrivals. A recovered basket is not a realized trade."""
from itertools import combinations
import json
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

import pulse319 as p
import panel316
import study316 as s
from test_study316 import frame, append
from test_fit317 import oracle


class Completion(unittest.TestCase):
    def setUp(self):
        self.a=frame()
        self.b=frame(1)
        self.current=s.index(self.b['rows'],self.b['keys'],p.ST)

    def hold(self,n=2):
        a=self.a
        a['rows']=a['rows'][:-n]
        a['keys']=a['keys'][:-n]
        _,self.state=s.evaluate(a,None,p)
        p.remember(self.state,a)
        self.events=[(80000+i*1000,'new',k,self.current[k]) for i,k in enumerate(self.b['keys'][-n:])]

    def send(self,events,**kw):
        return p.replay(self.state,self.b,events,120000,self.current,**kw)

    def test_two_arrivals_and_future_exit(self):
        self.hold()
        self.assertNotIn('locked',self.state)
        self.assertNotIn('peak',self.send(self.events[:1]))
        r=self.send(self.events)
        first=r['first']
        self.assertEqual((first['support_face'],first['anchor_face']),(32,8))
        self.assertEqual(first['outcome'],'reseen')
        self.assertIsNone(first['gain'])
        self.assertGreaterEqual(first['caps']['stress_cap'],first['anchor_face'])
        self.assertTrue(first['stress_reseen'])
        self.assertEqual(r['counts']['new_fit_events'],1)
        self.assertNotIn('better_events',r['counts'])
        self.assertAlmostEqual(first['stress_margin'],first['margin']-.01*first['cost'])
        self.b['book']={n:[20]*5 for n in self.b['book']}
        new=self.send(self.events)['first']
        self.assertEqual(new['outcome'],'shortfall')
        self.assertFalse(new['stress_reseen'])
        self.assertEqual(new['net'],first['net'])
        self.b['book']={}
        self.assertEqual(self.send(self.events)['first']['outcome'],'depth')

    def test_identity_retirement_and_expiry(self):
        self.hold()
        x,y=self.events
        for seq in [[x,(140001,*y[1:])],[x,(*y[:3],x[3])],[x,(80500,'removed',x[2],None),y],
                    [(79000,'removed','local-0',None),x,y],[(79000,'update','local-0',None),x,y],
                    [x,(*y[:2],x[2],y[3])]]:
            self.assertNotIn('peak',self.send(seq))
        self.assertEqual(self.send([x,y,(82000,'removed','local-1',None)])['first']['outcome'],'withdrawn')
        self.assertEqual(self.send([x,y],budget=1),{'status':'limit'})
        self.assertEqual(self.send([x,y],limit=1),{'status':'limit'})

    def test_one_and_gap(self):
        self.hold(1)
        self.assertEqual(self.send(self.events)['first']['changed'],1)
        self.assertEqual(p.between(None,self.state,dict(self.b,gap=True))['status'],'gap')
        self.current.pop('local-0')
        self.assertEqual(self.send(self.events)['first']['outcome'],'unseen')

    def test_full_pool_after_withdrawal(self):
        a=self.a
        row=list(a['rows'][0])
        row[2]+=.0017
        row[3]+=1
        a['rows'].append(row)
        a['keys'].append('reserve')
        _,state=s.evaluate(a,None,p)
        p.remember(state,a)
        k,j=[entry[0] for entry in state['locked'][:2]]
        z=a['rows'][1]
        x=s.e.item(p.ST,[z[0],'W',z[2]+.0023,1])
        events=[(77000,'removed',k,None),(78000,'removed',j,None),(80000,'new','cheap',x)]
        self.assertNotIn('peak',p.prev.replay(state,self.b,events,120000,{}))
        peak=p.replay(state,self.b,events,120000,{})['peak']
        self.assertTrue(peak['outside_lock'])
        self.assertAlmostEqual(peak['gain'],2*s.e.BUY)

    def test_cursor_resumes_private_8_to_10(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            j=s.j.Journal(home,True,60)
            try:
                subset=frame()
                subset['rows']=subset['rows'][:-2]
                with patch('test_study316.frame',return_value=subset):
                    append(j,100)
                    append(j,160)
                reader=s.Replay(home,p)
                reader.step()
                self.assertEqual(len(reader.latest_state['reserve']),8)
                j.batch([dict(kind='new',ts=170+i,id=k,name=x.skin,wear=x.raw,
                              mills=x.price,delivery='instant')
                         for i,(k,x) in enumerate(list(self.current.items())[-2:])])
                self.assertIsNone(p.preview(reader.path,reader.latest_state,173000)['gain'])
                append(j,220)
                report,_=s.Replay(home,p).step()
                self.assertEqual(report['format'],'review319')
                self.assertEqual(report['counters']['ticks_first_reseen'],1)
                self.assertEqual(report['counters']['ticks_first_stress_reseen'],1)
                self.assertIn('新料合计上限',panel316.display(report,False,True)[1])
                self.assertIn('补全事件',panel316.display(report,False,True)[1])
                self.assertNotIn('local-',json.dumps(report))
                self.assertNotIn(j.alias('item','local-8').hex(),json.dumps(report))
                self.assertEqual(s.Replay(home,p).step()[0],report)
            finally:
                j.close()

    def test_required_against_complete_enumeration(self):
        rng=random.Random(319)
        for n in (1,2):
            for _ in range(7):
                rows=[]
                for j in range(13):
                    title=rng.choice(list(p.ST['inputs']))
                    _,l,h=p.ST['inputs'][title]
                    k=s.e.target.GRADES.index(title.rsplit(' (',1)[-1][:-1])
                    a,b=s.e.target.EDGES[k:k+2]
                    rows.append([title,'W',rng.uniform(max(a,l),min(b,h)),rng.randint(1800,8300)/1000])
                book={t:sorted([rng.randint(25,110) for _ in range(5)],reverse=True) for t in p.ST['outputs']}
                seq=[s.e.item(p.ST,r) for r in rows]
                fixed=tuple(seq[:n])
                optimum=max(oracle(rows[:n]+list(free),book,p.ST).get('best',-1e8)
                            for free in combinations(rows[n:],10-n))
                self.assertGreater(optimum,-1e8)
                for floor in [None,optimum-1e-5]:
                    r=p.f._search(p.ST,s.e.merge(seq),p.f.proceeds(p.ST,book),0.,p.f.LIMIT,True,fixed,floor)
                    self.assertAlmostEqual(r['best']['margin'],optimum)
                    s.verify(r['best'],book,{},p.ST)

if __name__=='__main__':
    unittest.main()
