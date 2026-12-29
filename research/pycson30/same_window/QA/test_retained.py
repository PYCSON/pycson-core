"""Synthetic market, session clocks and WA journal-shaped events. No network."""
import contextlib,io,json,unittest,random
from copy import deepcopy
from functools import lru_cache
from unittest.mock import patch
from test_buyer import source,h
from test_one import T
import orderchange, retained

CASES=('ten','nine','no_wear','duplicate_id','idle','late_row','rewrite','d_only','at30','past30',
       'boundary','too_late','cheaper','after_quote','price_rise','relist','lost_D','wear','old_deleted',
       'nine_plus_one','priorNull','priorAlias','priorOut','priorMixed','priorNoTime','priorSwap',
       'priorNew','early','legacy')

@lru_cache(None)
def case(mode):
    variant=mode if mode.startswith('prior') or mode=='early' else 'prior'
    a,b,c,d=deepcopy(source('delta_'+variant))
    if mode=='legacy':
        for frame in (a,b,c,d):
            for p in frame['record']['pages']:
                for m in p['paired']:m.pop('ut')
    z=h.f.Series()
    full=h.old.materials()
    count=11 if mode=='nine_plus_one' else 12
    def adjust(rows):
        del rows[count:]
        for r in rows[10:]:r['mills']=2730
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            with patch.object(h.old,'materials',return_value=full[:10]):z.setUp()
            for i in range(10,count):
                z.event(3000,format(i,'032x'),'new',2730,2,full[i]['wear'])
            assert z.p.first(a)['again']
            z.ready()
            with patch.object(h.ten,'decide',side_effect=AssertionError('repick')):
                assert z.p.finish(b)['more']
                for n,q in enumerate([c,d],1):
                    base=n*60000
                    ordered=sorted(z.p.locked,key=lambda r:r.stable,reverse=True)
                    # Last is a supplement. All the other rows are identical across controls.
                    for j,r in enumerate(ordered):
                        if mode=='idle' or (mode=='d_only' and n==1):continue
                        if j==9 and mode in ('nine','late_row'):continue
                        t=base-4010+j
                        if j==9:
                            t=base-{'boundary':1100,'too_late':1099,'after_quote':400}.get(mode,4001)
                            if mode=='duplicate_id':r=ordered[0]
                        if mode in ('at30','past30'):t=base-25800-int(mode=='past30')
                        w=full[int(r.key,16)]['wear']
                        if mode=='no_wear' and j==9:w=None
                        if mode=='wear' and j==9:w+=.01
                        z.event(t,r.key,'update',r.cost-10 if mode=='cheaper' else r.cost,r.n,w)
                    r=ordered[-1]
                    if mode=='price_rise':
                        z.event(base-2000,r.key,'update',r.cost+1,r.n)
                        z.event(base-1500,r.key,'update',r.cost,r.n)
                    if mode=='relist':
                        z.event(base-1800,r.key,'removed',r.cost,r.n)
                        z.event(base-1600,r.key,'new',r.cost,r.n,full[int(r.key,16)]['wear'])
                    if not z.advance(n,adjust)['more']:break
                    if mode=='late_row':
                        z.event(base-4001,r.key,'update',r.cost,r.n,full[int(r.key,16)]['wear'])
                    if mode=='rewrite':
                        z.writer.execute('update tape set mills=mills-1 where ms=? and item=?',
                                         (T+base-4001,bytes.fromhex(r.key)))
                        z.writer.commit()
                    if mode=='old_deleted' and n==2:
                        z.writer.execute('delete from tape where ms=?',(T+56000-1,))
                        z.writer.commit()
                    if mode=='lost_D' and n==2:z.event(base+1200,r.key,'removed',r.cost,r.n)
                    if not z.observe(n,q)['more']:break
            return json.loads(z.p.output.read_bytes())
    finally:z.doCleanups()

def data(m):return case(m)['follow']['retained_window']
def result(m,label='direct'):return data(m)['same_orders_C_D'][label]
def bounds(m,label='direct'):
    t=result(m,label)
    return [t[k]['total'] for k in ('snapshot','ten_updates','if_uninterrupted')]
def summary(m):
    d=case(m);a=d['first_decision']['pressure_example'];f=d['follow'];h1=data(m)
    return dict(plan=a['support_plan'],mix=[a['gallery'],a['cs20']],cost_mills=a['face_mills'],
        stop=f['stop_reason'],confirmed=d['confirmed_furnaces'],ev_usd=d['ev_usd'],
        substitutions=[x['postcheck']['substitutions'] for x in f['steps'] if 'postcheck' in x],
        material=[{k:v for k,v in r.items() if k!='pages'} for r in h1['stages']],
        same_orders_C_D=h1['same_orders_C_D'])

class Retained(unittest.TestCase):
    def test_positive_receipts_both_plans(self):
        for m,plan in [('ten','8+2'),('nine_plus_one','9+1')]:
            self.assertEqual(summary(m)['plan'],plan)
            self.assertEqual(bounds(m),[0,20,20])
            self.assertEqual(result(m)['ten_updates']['after_leader_234'],12)
            self.assertEqual(result(m)['minimum_advance_for_20_ms'],[1100,1100])
            self.assertEqual([r['matched_wear_ids'] for r in data(m)['stages']],[10,10])
    def test_only_positive_not_silence(self):
        for m in ('nine','no_wear','duplicate_id','idle','d_only','after_quote'):
            self.assertEqual(bounds(m),[0,0,20],m)
        self.assertEqual(data('no_wear')['stages'][0]['unique_updated_ids'],10)
        self.assertEqual(data('no_wear')['stages'][0]['matched_wear_ids'],9)
        self.assertEqual(data('duplicate_id')['stages'][1]['repeated_full_rows'],1)
        self.assertEqual(data('idle')['stages'][0]['unique_updated_ids'],0)
    def test_fixed_cut_and_no_lookahead(self):
        for m in ('late_row','rewrite'):
            self.assertEqual(bounds(m),[0,0,20])
            self.assertEqual(data(m)['stages'][0]['post_only_updates'],1)
        self.assertEqual(data('rewrite')['stages'][0]['precheck_updates_no_longer_identical'],1)
        self.assertEqual(data('old_deleted')['stages'][0],data('ten')['stages'][0])
        self.assertFalse(data('old_deleted')['stages'][1]['prior_receipts_preserved'])
        self.assertIsNone(data('old_deleted')['same_orders_C_D'])
    def test_first_and_last_ms(self):
        self.assertEqual(bounds('at30'),[0,20,20])
        self.assertEqual(data('at30')['stages'][0]['from_earliest_selected_ms'],30000)
        self.assertEqual(bounds('past30'),[0,0,20])
        self.assertEqual(bounds('boundary'),[0,20,20])
        self.assertEqual(bounds('too_late'),[0,0,20])
        self.assertEqual(result('priorMixed')['minimum_advance_for_20_ms'],[4100,4100])
        self.assertEqual(result('priorMixed')['ten_updates']['by_product'],[5,5,5,0])
    def test_prior_order_and_material_boundaries(self):
        self.assertEqual(bounds('early'),[10,10,10])
        self.assertEqual(bounds('priorOut'),[0,0,0])
        self.assertIsNone(result('early')['minimum_advance_for_20_ms'])
        for m in ('priorNew','priorNoTime','priorSwap','priorNull','priorAlias'):
            self.assertEqual(bounds(m),[0,0,0],m)
        self.assertEqual(bounds('priorAlias','mapped'),[0,20,20])
        self.assertEqual(bounds('priorNull','mapped'),[0,0,0])
        self.assertIsNone(data('legacy')['same_orders_C_D'])
    def test_loss_never_completes(self):
        for m in ('price_rise','wear','relist','lost_D'):
            self.assertIsNone(data(m)['same_orders_C_D'])
            self.assertEqual(summary(m)['stop'],'D_original_lost' if m=='lost_D' else 'C_original_missing')
    def test_no_cost_rescue_or_promotion(self):
        ref=case('ten')
        for m in CASES:
            d=case(m);f=d['follow']
            self.assertFalse(d['execution_verified'] or d['confirmed_furnaces'])
            self.assertIsNone(d['ev_usd'])
            self.assertEqual(f['primary_samples'],1)
            self.assertFalse(data(m)['used_for_selection'] or data(m)['used_in_pricing'])
            self.assertNotRegex(json.dumps(data(m)),r'[0-9a-f]{32}|maker_|#trade_|synthshop_')
            for r in data(m)['stages']:self.assertLessEqual(r['conditional_span_ms'],30000)
            self.assertTrue(all(n==0 for n in summary(m)['substitutions']))
            if data(m)['same_orders_C_D']:
                self.assertEqual(result(m)['snapshot']['total'],f['order_updates']['same_direct_orders_with_movement_in_C_and_D'])
        for m in ('nine','idle','cheaper','too_late','boundary','late_row'):
            self.assertEqual(case(m)['first_decision'],ref['first_decision'])
            self.assertEqual(case(m)['follow']['account_trace'],ref['follow']['account_trace'])
    def test_cut_bound_against_discrete_oracle(self):
        rng=random.Random(32791)
        for _ in range(300):
            h=rng.randint(-400,600)
            a=30500;b=a+300;d=(a+h)//1000*1000
            low=max(h-500,d-b)
            if low>h:continue
            starts=[rng.randint(27500,30300) for _ in range(5)]
            ticks=[(t,t+rng.choice((0,999))) for t in starts]
            last=min(p[0]-h-1 for p in ticks)
            matches=[]
            for cut in range(27000,30001):
                if all(orderchange.bracket((1000,1000),tick,10000,cut,[a,b,d],(low,h))=='inside'
                       for tick in ticks):matches.append(cut)
            expected=min(last,30000)
            feasible=expected>=27000 and max(z[1] for z in ticks)<=max(d,a+low)
            self.assertEqual(matches,list(range(27000,expected+1)) if feasible else [])
    def test_no_prearrival_or_unlocked_credit(self):
        # Directly perturb the limiting local timestamps to verify the independent clamps.
        from types import SimpleNamespace
        lots=[SimpleNamespace(key=str(i),since=2000,quote_since=2500) for i in range(10)]
        rows=frozenset((5500,r.key,1,'update',1,0.4,'instant',None,i) for i,r in enumerate(lots))
        for born,quoted in ((2000,6000),(6000,3000)):
            lots[-1].since=born;lots[-1].quote_since=quoted
            v=retained.prepare(lots,3000,4000,7000,9000,rows,rows,set())
            self.assertEqual(v['cuts'],dict(snapshot=7000,ten_updates=7000,if_uninterrupted=6000))
            self.assertEqual(v['report']['matched_wear_ids'],0)
if __name__=='__main__':
    print(json.dumps(dict(synthetic=True,real_windows_added=0,variants={m:summary(m) for m in CASES}),indent=2))
