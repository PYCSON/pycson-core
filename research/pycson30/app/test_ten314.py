from itertools import combinations
from pathlib import Path
import json
import time
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import test_nine314 as prev
from test_speed314 import Clock
import collector as wx
import margin314 as audit
import flex314 as flex
import rotate314 as rotate
import speed314


class Diagnostics(TestCase):
    def test_slot_bounds_are_exact_per_slope(self):
        vals=[(i*.02+.3,(i%5)*.17) for i in range(12)]
        for slope in (-5,0,13):
            for discount in (.5,1.):
                costs=audit.line_cost(vals,slope,discount)
                for count in (1,2,4,6):
                    for k in range(min(count,2)+1):
                        value=min(sum(audit.c.BUY*p+slope*w for p,w in pick)-
                                  discount*audit.c.BUY*sum(sorted((p for p,w in pick),reverse=True)[:k])
                                  for pick in combinations(vals,count))
                        self.assertAlmostEqual(costs[count][k],value)

    def test_boundary_and_witness_do_not_change_observation(self):
        p,rows,b=prev.Dynamic().fixture()
        quotes=[flex.m.material(p,r['name'],r['float'],'W',4.2) for r in rows]
        quotes+=[flex.m.material(p,r['name'],r['float'],'Market',4.3) for r in rows]
        r=flex.evaluate('violet',quotes,b,{},0.)
        saved=json.dumps(r)
        self.assertFalse(r['passed'])
        d=audit.diagnose('violet',quotes,b,r,0.)
        self.assertFalse(d['third_missing'])
        self.assertIsNotNone(d['fixed_two'])
        self.assertTrue(d['rebalanced']['examples'])
        self.assertEqual(saved,json.dumps(r))
        for n,example in d['rebalanced']['examples'].items():
            self.assertEqual(len(example['boundary']['slots']),int(n))
            self.assertGreater(example['scenario_net'][2],0.)
            self.assertGreaterEqual(example['scenario_net'][1],1.)
        self.assertAlmostEqual(d['fixed_two']['cost_at_boundary'],
                               min(48*audit.c.SELL,49*audit.c.SELL-1),places=6)
        self.assertAlmostEqual(d['fixed_net5'],46*audit.c.SELL-r['best_gate']['cost'])

    def test_unknown_depth_cannot_pass(self):
        p,rows,b=prev.Dynamic().fixture()
        pool=[flex.m.material(p,r['name'],r['float'],'W',1.) for r in rows]
        book={n:v[:2] for n,v in b.items()}
        r=flex.evaluate('violet',pool,book,{},0.)
        d=audit.diagnose('violet',pool,book,r,0.)
        self.assertTrue(all(x is None for x in d['margin_ceiling'].values()))
        self.assertEqual(len(d['third_missing']),16)
        self.assertFalse(d['excluded'])

    def test_expensive_inputs_excluded_and_extra_applied(self):
        p,rows,b=prev.Dynamic().fixture()
        pool=[flex.m.material(p,r['name'],r['float'],'W',11.) for r in rows]
        r=flex.evaluate('violet',pool,b,{},0.)
        d=audit.diagnose('violet',pool,b,r,0.)
        self.assertIn('two_free',d['excluded'])
        self.assertFalse(d.get('rebalanced'))
        self.assertIsNone(d['fixed_two'])
        caps=audit.ceilings(p,pool,b,2.,.5)
        self.assertAlmostEqual(caps[1],d['margin_ceiling']['one_half']-2.)


class Rotation(TestCase):
    def test_catalog_and_independence(self):
        pools=[flex.profile(label) for label in rotate.GROUPS]
        self.assertEqual([len(p['inputs']) for p in pools],[8]*3)
        self.assertEqual([len(p['outputs']) for p in pools],[16,14,20])
        self.assertEqual(len({v[0] for p in pools for v in p['inputs'].values()}),10)
        self.assertNotIn('P250 | Visions (Field-Tested)',flex.SETS['normal']['inputs'])
        for group in ['Prisma 2','Arabesque','Falak']:
            self.assertNotIn(group,str(pools))

    def exercise(self,fail=None):
        p,rows,b=prev.Dynamic().fixture()
        clock=Clock()
        starts=[]
        log=[]
        def discover(key,inputs):
            self.assertEqual(len(inputs),8)
            starts.append(clock.now())
            if fail and len(starts)==2:
                raise fail
            if len(starts)>1:
                return {}
            return {n:{'listings':[r for r in rows if r['name']==n]} for n in p['inputs']}
        def request(key,params,ids,lookup):
            if ids:
                return rows
            if params.get('own'):
                return []
            names=params['name']
            self.assertLessEqual(len(names),12)
            return [dict(name=n,game='csgo',amount=1,filled=0,filters=None,by=None,
                         price=round(v*1000),id=i*5+j+1)
                    for i,n in enumerate(b) if n in names for j,v in enumerate(b[n])]
        with TemporaryDirectory() as folder,patch.object(time,'monotonic',clock.now),\
                patch.object(time,'time',clock.now),patch.object(speed314,'mass_info',discover),\
                patch.object(wx,'request_once',request):
            def report(msg):
                log.append(msg)
                if fail=='stop' and '秒后' in msg:
                    clock.stopped=True
            def run():
                return rotate.run_batch('private-placeholder','','rotate',0.,folder,report,clock)
            if fail:
                with self.assertRaises(wx.Problem if fail=='stop' else type(fail)):
                    run()
            else:
                log.append(run())
            files=list(Path(folder).iterdir())
            self.assertEqual(len(files),1)
            raw=files[0].read_text(encoding='utf8')
            self.assertNotIn('private-placeholder',raw+str(log))
            self.assertNotIn('item_id',raw)
            d=json.loads(raw)
            self.assertEqual(d['format'],'depth31410')
            self.assertEqual(len(d['samples']),1 if fail else 3)
            self.assertTrue(d['samples'][0]['result']['passed'])
            if not fail:
                self.assertEqual([r['profile'] for r in d['samples']],list(rotate.GROUPS))
                self.assertEqual([r['unique'] for r in d['samples']],[12,0,0])
                self.assertEqual([r['result']['coverage'][2] for r in d['samples']],[16,0,0])
            self.assertEqual(len(starts),3 if not fail else (1 if fail=='stop' else 2))
            self.assertTrue(all(y-x>=600 for x,y in zip(starts,starts[1:])))

    def test_rotation(self):
        self.exercise()

    def test_interrupt_preserves_complete_groups(self):
        for fail in (wx.Limited(300),ConnectionResetError(),'stop'):
            self.exercise(fail)

    def test_write_failure_preserves_previous_file(self):
        with TemporaryDirectory() as folder:
            p=Path(folder)/'example.json'
            rotate.save(p,dict(a=1))
            with patch.object(rotate.os,'replace',side_effect=PermissionError()),self.assertRaises(PermissionError):
                rotate.save(p,dict(a=2))
            self.assertEqual(json.loads(p.read_text()),dict(a=1))
            self.assertEqual(list(p.parent.iterdir()),[p])


class Recovery(TestCase):
    def test_retry_on_second_availability_uses_fresh_pair(self):
        from test_procure314 import RotationTape
        tape=RotationTape()
        events=[]
        checks=[]
        def request(key,params,ids,lookup):
            if ids:
                checks.append(tape.clock.now())
                if len(checks)==2:
                    raise ConnectionResetError('never show private response')
            quotes=tape.request(key,params,ids,lookup)
            if ids and len(checks)==1:
                return [dict(r,price=999000) for r in quotes]
            return quotes
        with tape.offline(),patch.object(wx,'request_once',request),patch('connect314.probe') as probe:
            result=speed314.run_one('private-placeholder',events.append,tape.clock,{},'',{},7.,0.,None,
                                    tracking=True,rotate=True,recover=True,repair=True)
        self.assertEqual(len(checks),4)
        self.assertGreaterEqual(checks[2]-checks[1],65)
        probe.assert_called_once()
        self.assertEqual(tape.catalogs,[speed314.ROTATE]*2)
        self.assertEqual(result['timing']['availability_restarts'],1)
        self.assertEqual(result['clock'][0],checks[2])
        self.assertTrue(result['offers'])
        self.assertFalse(any(x[3]>=999 for x in result['offers']))
        self.assertNotIn('private',json.dumps(result)+str(events))

    def test_bounded_and_no_retry_after_rejection_or_stop(self):
        from test_procure314 import RotationTape
        import ssl
        for failure,expected in [(wx.Limited(320),1),(wx.Problem('HTTP_403'),1),
                                 (ssl.SSLCertVerificationError(),1),(ConnectionResetError(),2)]:
            tape=RotationTape()
            cache={}
            with tape.offline(),patch('connect314.probe') as probe,\
                    patch.object(wx,'request_once',side_effect=failure) as request,\
                    self.assertRaises(ConnectionError if expected==2 else type(failure)):
                speed314.run_one('example',lambda _:None,tape.clock,cache,'',{},7.,0.,None,repair=True)
            self.assertEqual(probe.call_count,expected-1)
            self.assertEqual(request.call_count,expected)
            self.assertFalse(cache)
        from connect314 import recollect,AvailabilityLost
        clock=Clock()
        def stop():
            clock.stopped=True
            raise AvailabilityLost()
        with patch('connect314.probe') as probe,self.assertRaisesRegex(wx.Problem,'STOPPED'):
            recollect(stop,lambda _:None,clock)
        probe.assert_not_called()
