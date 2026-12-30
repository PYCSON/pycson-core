"""Integration test for the unmodified 3.19 desktop distribution. No network."""
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import patch
import json,sys,tempfile,unittest
def offline(event,args):
    if event.startswith('socket.'):raise AssertionError('offline')
sys.addaudithook(offline)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import focus319 as app
import monitor316 as monitor, journal316 as journal, feed316 as base
import catalog319 as catalog, stream319
sys.path.insert(0,str(Path(base.__file__).parent/'QA'))
from test_fix317 import Sim
from test_feed316 import sale,bid
from focusbook import OUTPUTS,INPUTS


class TestDesktop(unittest.TestCase):
    def run_case(self,mode):
        clock=Sim(3)
        lots=[sale(i+1,name=INPUTS[0 if i%2 else 1],price=3000+i,
                   float=(.16 if i%2 else .4)+i*.00001) for i in range(12)]
        calls=[]
        def mass(key,d):
            self.assertEqual(tuple(d.values()),INPUTS)
            if mode.startswith('wear_') and mode!='wear_outer' and clock.now>=1700000120:
                lots[-1]['price']=2900
                if mode!='wear_9':lots[-2]['price']=2900
            return {n:dict(listings=[x for x in lots if x['name']==n]) for n in d.values()}
        def response(key,params,ids,lookup):
            if ids is not None:return lots
            self.assertEqual(tuple(params['name']),OUTPUTS)
            calls.append(clock.now)
            if params.get('own'):return [bid(1,name=OUTPUTS[0])] if mode=='own' else []
            rows=[]
            for i,n in enumerate(OUTPUTS):
                for k in range(5):
                    b=f'abcdef01-ff00-4000-aaaa-{i*5+k:012d}'
                    if mode=='merged' and i==0 and k==4:b=rows[0]['by'].upper()
                    if mode=='null':b=None
                    r=bid(1+i*5+k,name=n,by=b,price=36000-k,allow_trade_locked=False)
                    if i==0 and k==0:
                        if mode=='missing':del r['by']
                        if mode=='filled':r['filled']=r['amount']
                        if mode=='condition':r['filters']={'float_max':.22}
                    if i==0 and k==0 and clock.now>=1700000120 and mode in ('replace','conflict','decline'):
                        r['by']='abcdef01-ff00-4000-aaaa-222222222222'
                        if mode=='replace':r['id']=901
                        if mode=='decline':r['by']=None
                    if mode.startswith('wear_') and k==4:
                        if i==0:
                            r['filters']={'float_min':.28,'float_max':.31}
                            if mode=='wear_bad':r['filters']={'paint_seeds':[19]}
                            if mode=='wear_split':r['filters']={'float_max':.27}
                            if mode=='wear_replaced' and clock.now>=1700000120:
                                r.update(id=901,by='abcdef01-ff00-4000-aaaa-222222222222')
                        if i==1 and mode=='wear_split':r['filters']={'float_min':.24}
                    rows.append(r)
            if mode=='short':rows=rows[5:]
            return rows
        with tempfile.TemporaryDirectory() as folder,ExitStack() as st:
            root=Path(folder)
            for m in (monitor,base,journal):st.enter_context(patch.object(m,'time',clock))
            st.enter_context(patch.object(base.speed,'mass_info',mass))
            st.enter_context(patch.object(base.wx,'request_once',response))
            log=journal.Journal(root,True,60)
            log.activity=clock.bus.activity=stream319.Activity(catalog.KNOWN)
            try:
                log.db.execute('INSERT INTO setting VALUES(?,?)',(app.feed.CURSOR,17))
                monitor.snapshots('offline-fixture',60,0,clock,clock.bus,app.bind(log,clock.bus))
                events=list(clock.bus.q.queue)
                self.assertEqual(len(calls),6)
                self.assertTrue(all(b-a>=4 for a,b in zip(calls,calls[1:])))
                bids=[x['data'] for x in events if x['kind']=='bids']
                self.assertEqual([x['scope319']['round'] for x in bids],[1,2,3])
                self.assertEqual([x['calls'] for x in bids],[2]*3)
                if mode=='wear_lost':
                    events.append(dict(kind='removed',id='11',name=INPUTS[1],mills=2900,
                                  delivery='instant',ts=bids[-1]['started']+1))
                if mode=='loss':
                    events.append(dict(kind='removed',id='1',name=INPUTS[1],mills=3000,
                                  delivery='instant',ts=bids[-1]['started']+1))
                if mode=='gap':
                    events.append(dict(kind='disconnected',ts=bids[-1]['started']+1))
                if mode=='short':
                    self.assertEqual(app.feed.plan.early(app.Focus('offline',clock).profile(),
                                     lots,bids[0]['book']),'depth_floor')
                log.batch(events)
                self.assertEqual(int(log.db.execute('select v from setting where k=?',
                                 (app.feed.CURSOR,)).fetchone()[0]),17)
            finally:log.close()
            replay=app.Replay(root)
            r,_=replay.step()
            self.assertEqual(r,replay.step()[0])
            report=(root/'Reports'/'focus4_1.json').read_text('utf8')
            self.assertNotIn('abcdef01',report)
            self.assertNotIn('offline-fixture',report)
            q=json.loads(report)['latest']
            if mode in ('ok','decline'):
                self.assertEqual(json.loads(report)['first_screen']['scan'],4)
                app.Replay(root).step()
                self.assertEqual((root/'Reports'/'focus4_1.json').read_text('utf8'),report)
            if mode=='replace':
                self.assertEqual(q['repeated_accounts'],[4,5,5,5])
                self.assertEqual(q['repeated_orders_by_account'],[4,5,5,5])
            self.assertEqual(q,r['focus'])
            self.assertFalse(q['execution_verified'])
            self.assertIsNone(q['net_ev_usd'])
            self.assertIn('四品',app.display(r)[1])
            if mode.startswith('wear_'):
                self.assertEqual(q['retained'],8)
                self.assertEqual(q['depth'],[4,4,5,5] if mode=='wear_split' else [4,5,5,5])
                first=json.loads(report)['first_wear_ten']
                if q['wear_screen']['status']=='ten_screen':
                    self.assertEqual(first['scan'],6)
                    self.assertEqual(first,q)
                else:self.assertIsNone(first)
            return q

    def test_wear(self):
        for name,status in [('8','ten_screen'),('9','ten_screen'),('bad','no_shared_support'),
                            ('split','no_shared_support'),('outer','outer_only'),
                            ('replaced','ten_screen'),('lost','supplement_lost')]:
            with self.subTest(name=name):
                out=self.run_case('wear_'+name)['wear_screen']
                self.assertEqual(out['status'],status)
                self.assertIsNone(out['net_ev_usd'])
                if status=='ten_screen':
                    self.assertEqual(out['depth'],[5]*4)
                    self.assertEqual(out['repeated_accounts'],[4,5,5,5] if name=='replaced' else [5]*4)
                    self.assertEqual(out['base_count'],9 if name=='9' else 8)
                    if name=='8':self.assertEqual(out['face_mills'],29828)
                else:self.assertNotIn('pressure_only',out)

    def test_routes(self):
        for mode in ('short','ok','replace','conflict','decline','own','condition','filled','missing','merged','null','loss','gap'):
            with self.subTest(mode=mode):
                q=self.run_case(mode)
                expect={'replace':'screen_only','conflict':'order_conflict','ok':'screen_only','loss':'original_lost','gap':'interrupted'}.get(mode,'depth_unproven')
                self.assertEqual(q['status'],expect)
                if mode in ('gap','conflict'):continue
                self.assertEqual(q['retained'],7 if mode=='loss' else 8)
                self.assertEqual(q['depth'],[0,5,5,5] if mode=='short' else [0]*4 if mode=='null' else
                                 [5]*4 if mode in ('ok','loss','replace') else [4,5,5,5])


if __name__=='__main__':unittest.main()
