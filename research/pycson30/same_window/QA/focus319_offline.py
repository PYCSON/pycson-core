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
        pair=mode.startswith('pair_')
        clock=Sim(3)
        lots=[sale(i+1,name=INPUTS[0 if i%2 else 1],price=3000+i,
                   float=(.16 if i%2 else .4)+i*.00001) for i in range(12)]
        calls=[]
        checks=[]
        def mass(key,d):
            self.assertEqual(tuple(d.values()),INPUTS)
            if (mode.startswith('wear_') or pair) and mode not in ('wear_outer','pair_outer') and clock.now>=1700000120:
                lots[-1]['price']=2900
                if mode!='wear_9':lots[-2]['price']=2900
            return {n:dict(listings=[x for x in lots if x['name']==n]) for n in d.values()}
        def response(key,params,ids,lookup):
            if ids is not None:
                checks.append(clock.now)
                if len(checks)!=5:return lots
                self.assertEqual(set(ids),{r['item_id'] for r in lots})
                # Silent change only, with no event in the stream. No material
                # references are mutated. Index 9 is an eligible spare.
                rows=[dict(r) for r in lots]
                if mode=='pair_absent':rows.pop(0)
                if mode=='pair_fill':rows.pop(10)
                if mode=='pair_spare':rows.pop(9)
                if mode=='pair_rise':rows[0]['price']+=1
                if mode=='pair_drop':rows[0]['price']-=100
                if mode=='pair_hold':rows[0]['delivery']='hold'
                if mode=='pair_float':rows[0]['float']+=.0001
                if mode=='pair_duplicate':rows.append(rows[0])
                if mode=='pair_seed':rows[0]['paint_seed']+=1
                return rows[::-1]
            self.assertEqual(tuple(params['name']),OUTPUTS)
            calls.append(clock.now)
            if pair and params.get('own') and mode=='pair_self' and len(calls)==10:
                return [bid(1,name=OUTPUTS[0])]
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
            if pair:
                if mode=='pair_short':rows[4]['by']=None
                if mode=='pair_wear':rows[4]['filters']={'float_min':.28,'float_max':.31}
                if len(calls)==9:
                    if mode=='pair_swap':rows[4].update(id=801,by='abcdef01-1234-4321-abcd-123456789011')
                    if mode=='pair_qty':rows[4]['filled']+=1
                    if mode=='pair_lock':rows[4]['allow_trade_locked']=True
                    if mode=='pair_new':rows[4]['id']=802
                    if mode=='pair_ownchange':rows[4]['by']=rows[3]['by']
                    if mode=='pair_price':rows[4]['price']-=1
                    if mode=='pair_missing':del rows[4]['by']
                    if mode=='pair_condition':rows[4]['filters']={'float_max':.23}
                    if mode=='pair_six':rows.append(dict(rows[4],id=804,price=39000,by='abcdef01-1234-4321-abcd-123456789012'))
            if mode=='pair_full':
                rows.extend(dict(rows[0],id=1000+i,price=31000-i) for i in range(280))
                rows.sort(key=lambda r:-r['price'])
                return rows[params['skip']:params['skip']+100]
            if mode=='short':rows=rows[5:]
            return rows
        with tempfile.TemporaryDirectory() as folder,ExitStack() as st:
            root=Path(folder)
            st.enter_context(patch.object(app.Focus,'pair_enabled',pair))
            for m in (monitor,base,journal):st.enter_context(patch.object(m,'time',clock))
            st.enter_context(patch.object(base.speed,'mass_info',mass))
            st.enter_context(patch.object(base.wx,'request_once',response))
            log=journal.Journal(root,True,60)
            log.activity=clock.bus.activity=stream319.Activity(catalog.KNOWN)
            try:
                log.db.execute('INSERT INTO setting VALUES(?,?)',(app.feed.CURSOR,17))
                monitor.snapshots('offline-fixture',60,0,clock,clock.bus,app.bind(log,clock.bus))
                events=list(clock.bus.q.queue)
                double=pair and mode!='pair_short'
                self.assertEqual(len(calls),10 if double else 6)
                self.assertTrue(all(b-a>=4 for a,b in zip(calls,calls[1:])))
                bids=[x['data'] for x in events if x['kind']=='bids']
                self.assertEqual([x['scope319']['round'] for x in bids],[1,2,3])
                self.assertEqual([x['calls'] for x in bids],[2,5,5] if double else [2]*3)
                self.assertEqual(len(checks),5 if double else 3)
                if double:
                    self.assertEqual(checks[-1]-calls[-4],8)
                    self.assertEqual(calls[-2]-checks[-1],4)
                if mode=='pair_full':self.assertTrue(all(bids[-1]['truncated'].values()))
                if mode in ('pair_loss','pair_supp'):
                    events.append(dict(kind='removed',id='1' if mode=='pair_loss' else '11',
                                   name=INPUTS[1],mills=3000,delivery='instant',ts=bids[-1]['started']+6))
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
            if pair:
                self.assertNotIn('states',report)
                info=json.loads(report)
                if mode=='pair_loss':
                    self.assertEqual(q['status'],'original_lost')
                    self.assertNotIn('pair4',q)
                    return q
                u=q['pair4']
                self.assertEqual(u['independent_samples_added'],0)
                self.assertFalse(u['execution_verified'] or u['fee_verified'] or u['verified_buyers'])
                if double:
                    self.assertEqual(info['first_pair4']['scan'],4)
                    self.assertEqual(info['first_pair4']['pair4']['support'],'eight_outer_only')
                self.assertEqual('first_pair_ten' in info,u['status']=='original_twice' and u['support']=='ten')
                if u['status']=='original_twice' and u['support']=='ten':
                    self.assertEqual(u['original_orders'],[5]*4)
                    self.assertEqual(u['cache_clearance_ms'],11000)
                    self.assertEqual(u['midpoint']['second_cache_margin_ms'],3000)
                    self.assertEqual(u['midpoint']['base']['held'],8)
                    self.assertEqual(u['midpoint']['supplements']['held'],2)
                    self.assertEqual(u['pressure_only'],q['wear_screen']['pressure_only'])
                else:self.assertNotIn('pressure_only',u)
                return q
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

    def test_dual(self):
        for mode in ('ok','wear','outer','swap','new','qty','price','lock','six','self',
                     'condition','ownchange','missing','short','loss','supp'):
            with self.subTest(mode=mode):
                q=self.run_case('pair_'+mode)
                if mode=='loss':continue
                u=q['pair4']
                expect='buyer_short'
                if mode in ('ok','wear','outer','supp'):expect='original_twice'
                if mode in ('new','qty','price','lock'):expect='terms_short'
                if mode=='short':expect='first_short'
                if mode=='self':expect='self_changed'
                if mode=='ownchange':expect='order_conflict'
                self.assertEqual(u['status'],expect)
                if mode in ('outer','supp'):self.assertEqual(u['support'],'eight_outer_only')
                if mode=='qty':self.assertEqual(u['increased_filled'],[1,0,0,0])
                if mode=='ok':self.assertEqual(u['increased_filled'],[0]*4)
                if mode=='six':self.assertEqual(u['original_accounts'],[4,5,5,5])
                if mode in ('ok','wear'):self.assertEqual(u['support'],'ten')
                if mode=='missing':self.assertEqual(u['second_page'][0]['before_missing'],1)

    def test_midpoint(self):
        for mode in ('absent','fill','spare','rise','drop','hold','float','duplicate','seed','full'):
            with self.subTest(mode=mode):
                q=self.run_case('pair_'+mode)
                self.assertEqual(q['retained'],8)
                self.assertEqual(q['wear_screen']['status'],'ten_screen')
                u=q['pair4']
                self.assertEqual(u['original_orders'],[5]*4)
                if mode in ('drop','spare','full'):
                    self.assertEqual(u['status'],'original_twice')
                    if mode=='full':self.assertTrue(q['first_page_full'])
                    if mode=='drop':
                        self.assertEqual(u['midpoint']['base']['lower_at_original_cost'],1)
                        self.assertEqual(q['wear_screen']['face_mills'],29828)
                else:
                    self.assertEqual(u['book_status'],'original_twice')
                    self.assertEqual(u['status'],'mid_supplement_short' if mode=='fill' else 'mid_base_short')
                    self.assertNotIn('pressure_only',u)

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
