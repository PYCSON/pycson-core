"""Synthetic only. Use the real B1 selection, browser code and C/D gates."""
import contextlib,io,json,unittest,itertools
from functools import lru_cache
from unittest.mock import patch
from test_buyer import source,h
from test_retained import case as retained_case
import counterflow as flow

CASES=('steady','one','two','depleted','rollback','reverseFirst','mixed','readOnly',
       'flat','release','unbalanced','releasePlus','nullFreeze','nullFreezeAll','fullFreeze',
       'null','nullOnce','nullAlias','nullStale','nullSwap','nullMissing','alias',
       'noTime','newId','lateFee','newOwner','newTerms','newTotal',
       'aliasChange','shopChange','reprice','differentTerms','otherId','differentTotal',
       'feeChange','typeChange','absentTime','priorTime','nine')
@lru_cache(None)
def case(k):
    frames=source('delta_flow_'+k)
    with contextlib.redirect_stdout(io.StringIO()),patch.object(h,'sample',return_value=frames):
        return h.simulate(price=2730,arrivals=1 if k=='nine' else 2)

def report(k):return case(k)['follow']['counter_flow']
def joint(k,label='direct',cut='snapshot'):return report(k)['same_orders_C_D'][label][cut]
def cap(k,label='direct'):return report(k)['b2'][label]
def stage(k,label='direct',index=1):return report(k)['stages'][index][label]

def witness():
    # Unit A is already pending. Unit B is available. No distinction between
    # identical units is visible in the order total, even with exact times.
    routes=[['AQ','RQ'],['AQ','QQ','QA','QR']]
    def counts(s):return [len(s),s.count('R'),s.count('A'),s.count('Q')]
    def valid(a,b):
        changed=[(u,v) for u,v in zip(a,b) if u!=v]
        return len(changed)==1 and changed[0] in [('A','Q'),('Q','A'),('A','R')]
    assert all(valid(a,b) for p in routes for a,b in itertools.pairwise(p))
    starts,ends=({tuple(counts(p[i])) for p in routes} for i in (0,-1))
    assert len(starts)==len(ends)==1
    return dict(model='Q displayed, A pending, R processed (hypothesis only)',
        states=routes,observable_start=list(next(iter(starts))),
        observable_end=list(next(iter(ends))),original_pending_processed=[p[-1][0]=='R' for p in routes])

def capacity():
    # Freeze F=0 at the three reads. Enumerate every possible R at C and D,
    # keeping Q positive and without any assumption of continuous availability.
    configs=paths=0
    for n in range(1,33):
        for r in range(n):
            move=rise=False
            for c,d in itertools.product(range(n),repeat=2):
                paths+=1
                move|=(r!=c and c!=d)
                rise|=(r<c<d)
            assert move==(n>=2)
            assert rise==(n-r>=3)
            configs+=1
    return dict(max_total=32,initial_states=configs,positive_endpoint_paths=paths)

class FlowTests(unittest.TestCase):
    def test_unit_paths_are_indistinguishable(self):
        w=witness()
        self.assertEqual(w['original_pending_processed'],[True,False])
        self.assertEqual(flow.transition(w['observable_start'],w['observable_end']),'F_down_R_up_Q_flat')
        self.assertEqual(capacity()['initial_states'],528)
    def test_per_product_bound(self):
        for k,q,two,rise in [('one',20,0,0),('depleted',20,20,0),('two',0,20,0),('mixed',4,16,12),
                             ('steady',0,20,20)]:
            a=cap(k)
            self.assertEqual(a['Q_one'],q)
            self.assertEqual(sum(a['possible_two_moves_allowing_R_reversal_by_product']),two)
            self.assertEqual(sum(a['possible_two_R_rises_by_product']),rise)
        self.assertEqual(cap('mixed')['possible_two_R_rises_after_leader_234'],8)
        self.assertEqual(joint('mixed')['original_two_R_rises_by_product'],[3]*4)
        self.assertEqual(joint('mixed')['after_leader_234_two_R_rises'],8)
        self.assertEqual(cap('one')['original_by_product'],[5]*4)
        self.assertEqual(joint('one')['original_timed_moves'],0)
    def test_rising_vs_rolling(self):
        for k in ('steady','nine','rollback','reverseFirst'):
            a=joint(k)
            self.assertEqual(a['original_timed_moves'],20)
            up=k in ('steady','nine')
            self.assertEqual(a['after_leader_234_two_R_rises'],12 if up else 0)
            self.assertEqual(a['moves_with_R_decrease'],0 if up else 20)
            self.assertEqual(case(k)['first_decision']['pressure_example']['support_plan'],
                             '9+1' if k=='nine' else '8+2')
        self.assertEqual(case('two')['first_decision'],case('rollback')['first_decision'])
    def test_distinct_net_flows_without_seat_credit(self):
        for k,kind in [('flat','F_down_R_up_Q_flat'),('release','F_down_Q_up'),
                        ('unbalanced','F_down_R_up_Q_down'),('releasePlus','F_down_R_up_Q_up')]:
            self.assertEqual(stage(k,index=0)['partial_freeze_excluded_from_depth'],4)
            self.assertEqual(stage(k)['timed_changes']['snapshot'][kind],4)
            self.assertEqual(joint(k)['original_two_R_rises_by_product'],[4]*4)
            self.assertEqual(joint(k)['original_timed_moves'],16)
            self.assertEqual(joint(k)['F_up_then_F_down_R_up_Q_flat'],4 if k=='flat' else 0)
            self.assertEqual(joint(k)['F_up_then_F_down_Q_up'],4 if k=='release' else 0)
        self.assertEqual(case('flat')['first_decision'],case('release')['first_decision'])
    def test_local_output(self):
        text=h.follow.present(case('rollback'))
        self.assertIn('出现回退 20 席',text)
        self.assertIn('增加 0 席',text)
        self.assertNotIn('出现回退',h.follow.present(case('fullFreeze')))

    def test_integrity(self):
        for k in ('newId','lateFee','newOwner','newTerms','newTotal','aliasChange','shopChange',
                  'reprice','differentTerms','otherId','differentTotal','feeChange','typeChange'):
            self.assertEqual(stage(k)['lost_or_excluded'],4,k)
            self.assertEqual(joint(k)['F_up_then_F_down_R_up_Q_flat'],0)
            self.assertEqual(joint(k)['original_two_R_rises_by_product'],[4]*4)
        self.assertEqual(stage('noTime')['net_changes']['F_down_R_up_Q_flat'],4)
        self.assertEqual(joint('noTime')['F_up_then_F_down_R_up_Q_flat'],0)
        self.assertEqual(joint('absentTime')['original_two_R_rises_by_product'],[4]*4)
    def test_nulls_not_credited(self):
        for k in ('null','nullAlias','nullFreeze','nullOnce','nullSwap','nullMissing','nullStale'):
            self.assertEqual(cap(k,'null_only')['original_by_product'],[5]*4)
            for group in ('direct','mapped'):
                self.assertEqual(joint(k,group)['original_timed_moves'],0)
                self.assertEqual(joint(k,group)['original_two_R_rises_by_product'],[0]*4)
            self.assertIsNone(case(k)['follow']['account_trace']['conditional_stress_each_read'])
        self.assertEqual(joint('nullFreeze','null_only')['F_up_then_F_down_R_up_Q_flat'],4)
        for k in ('null','nullAlias'):
            self.assertEqual(joint(k,'null_only')['timed_R_rises_by_product'],[5]*4)
        for k in ('nullOnce','nullSwap','nullMissing','nullStale'):
            self.assertEqual(joint(k,'null_only')['timed_R_rises_by_product'],[0]*4)
        self.assertEqual(joint('alias')['original_two_R_rises_by_product'],[0]*4)
        self.assertEqual(joint('alias','mapped')['original_two_R_rises_by_product'],[5]*4)
    def test_loss_no_overreach_and_time(self):
        for k in ('fullFreeze','nullFreezeAll'):
            self.assertIsNone(report(k)['same_orders_C_D'])
            self.assertEqual(len(report(k)['stages']),1)
            self.assertEqual(case(k)['follow']['exit_rechecks'],1)
        for k in ('lost_D','old_deleted','legacy'):
            self.assertIsNone(retained_case(k)['follow']['counter_flow']['same_orders_C_D'])
        a=retained_case('ten')['follow']['counter_flow']['same_orders_C_D']['direct']
        self.assertEqual(a['snapshot']['original_two_R_rises_by_product'],[0]*4)
        self.assertEqual(a['ten_updates']['original_two_R_rises_by_product'],[5]*4)
        self.assertEqual(joint('priorTime')['original_timed_moves'],0)
    def test_unpriced_private(self):
        for k in CASES:
            a=report(k)
            self.assertFalse(any(a[t] for t in ('used_in_pricing','used_for_selection',
                  'expiry_inferred','confirmed_buyers','independent_samples_added','execution_verified')))
            self.assertNotRegex(json.dumps(a),r'[0-9a-f]{32}|maker_|profile_|#trade_|synthshop_')
            d=case(k)
            self.assertTrue(d['ev_usd'] is None and not d['confirmed_furnaces'])
            self.assertTrue(all(s['postcheck']['substitutions']==0 for s in d['follow']['steps']))
            if a['same_orders_C_D']:
                for name in ('direct','mapped'):
                    for ch in ('snapshot','ten_updates'):
                        q=joint(k,name,ch)
                        self.assertLessEqual(sum(q['original_two_R_rises_by_product'])+q['moves_with_R_decrease'],
                                             q['original_timed_moves'])
                        self.assertTrue(all(v<=u for v,u in zip(q['original_two_R_rises_by_product'],
                                         cap(k,name)['possible_two_R_rises_by_product'])))
    def test_invalid(self):
        for b in ([2,1,0,0],[2,2,0,0],[2,-1,2,1],[2,True,0,1],[1,0,None,1],[2,0,0,1]):
            self.assertEqual(flow.transition([2,0,1,1],b),'invalid')
        self.assertEqual(flow.transition([2,0,1,1],[3,1,1,1]),'different_total')
    def test_null_ambiguity_and_no_rank_promotion(self):
        d={};a=({'user':'a'},{});b=({'user':'b'},{});p=({'user':'p'},{});q=({'user':'q'},{})
        flow.pin(d,0,[a],[a,b],[a,b,p,p,q],lambda t:t[0]['user'])
        self.assertEqual(d['_counter_pins'][0]['null_only'],[q])

def summary(k):
    d=case(k)
    label='null_only' if k.startswith('null') else 'mapped' if k=='alias' else 'direct'
    return dict(plan=d['first_decision']['pressure_example']['support_plan'],stop=d['follow']['stop_reason'],
        confirmed=d['confirmed_furnaces'],ev_usd=d['ev_usd'],lane=label,b2=cap(k,label),
        changes=[s[label]['net_changes'] for s in report(k)['stages']],
        direct_moves=joint(k)['original_timed_moves'] if report(k)['same_orders_C_D'] else None,
        joint=joint(k,label) if report(k)['same_orders_C_D'] else None)

if __name__=='__main__':
    print(json.dumps(dict(synthetic=True,new_real_windows=0,capacity=capacity(),
        equivalent_paths=witness(),variants={k:summary(k) for k in CASES}),indent=2,sort_keys=True))
