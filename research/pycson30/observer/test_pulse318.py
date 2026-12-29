import json
import tempfile
from pathlib import Path
import unittest

import study316 as s
import pulse318 as p
import feed318
import panel316
from test_study316 import frame,append


class PulseTest(unittest.TestCase):
    def setUp(self):
        self.a=frame()
        self.b=frame(1)
        _,self.state=s.evaluate(self.a,None,p)
        p.remember(self.state,self.a)
        self.locks=self.state['locked']
        self.live={k:p.quote(n,w,m,'instant') for k,n,w,m in self.locks}

    def event(self,delta=.002,price=1200,stamp=80_000,key='another'):
        _,n,w,m=self.locks[0]
        return (stamp,'new',key,p.quote(n,w+delta,price,'regular'))

    def run_tape(self,*events,**kw):
        return p.replay(self.state,self.b,events,130_000,self.live,**kw)

    def test_freeze_before_future_book(self):
        event=self.event()
        self.live[event[2]]=event[3]
        result=self.run_tape(event)['first']
        self.assertEqual(result['outcome'],'reseen')
        self.assertAlmostEqual(result['gain'],2.8*s.e.BUY)
        self.b['book']={k:[20]*5 for k in self.b['book']}
        r=self.run_tape(event)['first']
        self.assertEqual(r['net'],result['net'])
        self.assertEqual(r['outcome'],'shortfall')
        self.b['book']={}
        self.assertEqual(self.run_tape(event)['first']['outcome'],'depth')

    def test_pair_before_disappearance(self):
        e=self.event()
        m=self.event(.003,1100,84000,'b')
        d=(88000,'removed','b',None)
        r=self.run_tape(e,m,d)
        self.assertEqual(r['first']['changed'],1)
        self.assertEqual(r['peak']['changed'],2)
        self.assertEqual(r['peak']['outcome'],'withdrawn')
        self.assertEqual(r['peak']['after_ms'],4000)
        self.assertEqual(self.run_tape(e,(82000,'removed','another',None),m)['peak']['changed'],1)
        self.assertEqual(self.run_tape(e,self.event(.003,1100,141000,'b'))['peak']['changed'],1)

    def test_same_identity_and_alias(self):
        e=self.event()
        self.assertEqual(self.run_tape(e,self.event(0.003))['peak']['changed'],1)
        self.assertEqual(self.run_tape(e,self.event(key='b'))['peak']['changed'],1)
        key,n,w,m=self.locks[0]
        self.assertEqual(self.run_tape(self.event(0,key=key))['first']['outcome'],'unseen')
        r=self.run_tape(e,(81000,'update',e[2],None))
        self.assertEqual(r['first']['outcome'],'changed')
        self.assertEqual(self.run_tape(self.event(stamp=130000))['first']['outcome'],'late')
        self.assertEqual(self.run_tape(e,limit=1),dict(status='limit'))

    def test_bad_data(self):
        for w,v,d in [(None,1000,'instant'),(.41,0,'instant'),(.41,1000,'hold'),(.77,500,'regular')]:
            self.assertIsNone(p.quote(self.locks[0][1],w,v,d))
        self.assertEqual(p.between(None,None,self.b)['status'],'unpaired')
        self.assertEqual(p.between(None,self.state,dict(self.b,gap=True))['status'],'gap')
        self.assertEqual(p.between(None,self.state,dict(self.b,sid=2))['status'],'unpaired')
        self.state['prior_book']={}
        self.assertEqual(p.between(None,self.state,self.b)['status'],'no_base')

    def test_cache_and_no_identifiers(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder=Path(tmp.name)
        j=s.j.Journal(folder,True,60)
        self.addCleanup(j.close)
        append(j,100)
        append(j,160)
        s.Replay(folder,p).step()
        key,n,w,m=self.locks[0]
        event=dict(kind='new',ts=172,id='private-123',name=n,mills=1234,wear=w+.003,delivery='instant')
        j.batch([event,dict(event,kind='removed',ts=174,mills=None,wear=None)])
        append(j,220)
        report,_=s.Replay(folder,p).step()
        self.assertEqual(report['format'],'review318')
        self.assertEqual(report['latest']['ticks']['first']['after_ms'],2000)
        self.assertEqual(report['counters']['ticks_first_withdrawn'],1)
        self.assertIn('换料回放',panel316.display(report,False,True)[1])
        self.assertNotIn('private-123',json.dumps(report))
        self.assertNotIn(j.alias('item','private-123').hex(),json.dumps(report))
        self.assertEqual(s.Replay(folder,p).step()[0],report)
        plain=s.Replay(folder,p.f).step()[0]
        for k in ('screen_pass','confirmed','buyer_confirmed','onset'):
            self.assertEqual(plain['counters'][k],report['counters'][k])

    def test_preview_is_temporary_and_not_exported(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder=Path(tmp.name)
        j=s.j.Journal(folder,True,60)
        self.addCleanup(j.close)
        append(j,100)
        append(j,160)
        reader=s.Replay(folder,p)
        reader.step()
        path=folder/'Reports'/p.SAVE
        before=path.read_bytes()
        key,n,w,m=self.locks[0]
        event=dict(kind='new',ts=172,id='private-123',name=n,mills=1234,wear=w+.003,delivery='instant')
        j.batch([event])
        preview=lambda t:p.preview(reader.path,reader.latest_state,t*1000)
        self.assertAlmostEqual(preview(178)['face'],1.234)
        self.assertIsNone(preview(190))
        j.batch([dict(event,ts=180,kind='removed')])
        self.assertIsNone(preview(182))
        j.batch([dict(event,ts=183),dict(kind='traffic',ts=184,seen=10,invalid=1)])
        self.assertIsNone(preview(186))
        self.assertEqual(before,path.read_bytes())

    def test_46_even_with_only_eight_real_items(self):
        ns=[n for pair in p.TARGET.values() for n in pair]
        book={n:[100,95,90,85,80] for n in ns}
        rows=[]
        for (t,n),wear in zip(p.JOBS,[.394,.13,.20,.125]):
            for i in range(n-(2 if t==p.UMP else 0)):
                rows.append([t,'W',wear+i*.001,5.])
        z=p.solve(rows,book)
        self.assertIsNone(z['best'])
        one,two=z['budget46']
        self.assertEqual(one['status'],'supply')
        self.assertEqual(two['status'],'bounded')
        self.assertAlmostEqual(two['fixed'],40.)
        self.assertIsNone(two['observed'])
        self.assertLess(two['stress_cap'],two['joint_cap'])
        rows.extend([[p.UMP,'W',.399,5.5],[p.UMP,'W',.401,6.]])
        q=p.solve(rows,book)['budget46'][1]
        self.assertEqual(q['observed'],11.5)
        self.assertTrue(q['wear_sum'][0]<=.8<q['wear_sum'][1])
        rows[-1][2]=.449
        rows[-2][2]=.448
        self.assertIsNone(p.solve(rows,book)['budget46'][1]['observed'])
        self.assertEqual(p.solve(rows,{})['budget46'][1]['status'],'depth')

    def test_free_score_and_event_score_agree_on_single_new_lot(self):
        e=self.event()
        actual=self.run_tape(e)['peak']
        full=p.solve(self.a['rows']+[e[3].export()],self.a['book'])['best']
        self.assertAlmostEqual(actual['margin'],full['margin'])

    def test_focus(self):
        self.assertEqual((len(feed318.INPUTS),len(feed318.OUTPUTS)),(20,37))
        self.assertEqual(len({p.ST['inputs'][t][0] for t in feed318.INPUTS}),13)
        self.assertIn('StatTrak™ FAMAS | Rapid Eye Movement (Minimal Wear)',feed318.INPUTS)
        self.assertIn('StatTrak™ P90 | Shallow Grave (Field-Tested)',feed318.INPUTS)
        self.assertTrue(set(feed318.INPUTS).issubset(s.j.NAMES))


if __name__=='__main__':
    unittest.main()
