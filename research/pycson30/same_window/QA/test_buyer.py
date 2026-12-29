"""All synthetic. No real credentials, market reads or historic orders."""
import io,contextlib,json,subprocess,unittest
from pathlib import Path
from functools import lru_cache
from unittest.mock import patch
import test_window as h

@lru_cache(None)
def source(mode):
    return json.loads(subprocess.check_output(['node',str(Path(__file__).with_name('supply_source.js')),mode]))

@lru_cache(None)
def sim(mode):
    with contextlib.redirect_stdout(io.StringIO()),patch.object(h,'sample',return_value=source("buyer_"+mode)):
        return h.simulate(price=2730)

MODES=('same','typed','stable','reordered','null','share','replace','bQty','bExpiry',
       'bPrice','sameBuyerNewOrder','newC','rotate','many','cross','missingshop',
       'shopchange','fee','wear','missingexpiry','frozen','own','thin','wrongBuyer','cPrice')

def trace(mode):
    return sim(mode)['follow']['account_trace']

def cuts(mode):
    return trace(mode)['cuts']

def fourth(mode):
    return [(c['mapped_pressure'] or {}).get('pressure_stress_234_usd',[None])[-1] for c in cuts(mode)]

def depth(mode):
    return [c['groups_by_product'][2] for c in cuts(mode)]

def report(mode):
    d=sim(mode)
    first=d['first_decision']
    plan=first['pressure_example']
    f=d['follow']
    b=cuts(mode)[0]
    return dict(basis=first['basis'],same_first_decision_as_stable=first==sim('stable')['first_decision'],
        plan=plan['support_plan'],locked_face_mills=plan['face_mills'],mix=[plan['gallery'],plan['cs20']],
        stop=f['stop_reason'],substitutions=[s['postcheck']['substitutions'] for s in f['steps']],
        confirmed=d['confirmed_furnaces'],real_ev_usd=d['ev_usd'],
        b_pairs=[p['b_order_pairs'] for p in b['pages']],b_direct=b['equal_only_by_product'],
        b_if_only_null_expiry_blocked_count_no_pricing=[p['b_extra_if_null_expiry_allowed_count_only'] for p in b['pages']],
        reads=[dict(through=c['through'],depth=c['groups_by_product'],
                changed_pages=[i+1 for i,v in enumerate(c['unchanged_order_content_from_previous']) if not v],
                third_product_conflicts=c['pages'][2]['b_rejections'],
                third_product_roles=c['pages'][2]['selected_role_counts'],
                conditional_stress_234_usd=(c['mapped_pressure'] or {}).get('pressure_stress_234_usd'))
               for c in cuts(mode)],
        conditional_stress_each_read=trace(mode)['conditional_stress_each_read'])

class Buyer(unittest.TestCase):
    def test_direct_typed_or_different(self):
        for scenario,role in [('same','equal'),('typed','canonical'),('stable','different')]:
            for c in cuts(scenario):
                self.assertEqual(c['pages'][2]['selected_role_counts'],{role:6})
                self.assertEqual(c['equal_only_by_product'],[5,5,6,5] if role=='equal' else [0]*4)
                self.assertEqual(c['groups_by_product'],[5,5,6,5])
                self.assertEqual(c['equal_only_pressure'] is not None,role=='equal')
                self.assertEqual(sum(p['filled_by_mapping_to_five'] for p in c['pages']),0 if role=='equal' else 20)
            self.assertEqual(fourth(scenario),[5.256051]*3)
    def test_b_anchor_rejects_one_order(self):
        for m,code in [('replace','order_gone'),('bQty','shown_quantity'),('bExpiry','terms_changed'),('bPrice','price_changed')]:
            self.assertEqual(cuts(m)[0]['pages'][2]['b_rejections'],{code:1})
            self.assertEqual(depth(m),[5]*3)
            self.assertEqual(fourth(m),[-2.826548]*3)
    def test_price_flip_despite_five(self):
        self.assertEqual(sim('share')['first_decision'],sim('stable')['first_decision'])
        self.assertEqual(depth('share'),[5]*3)
        self.assertEqual(cuts('share')[0]['pages'][2]['active_account_pairs'],6)
        self.assertEqual(cuts('share')[0]['conditional_234_fen'][2],[28900,28800,9800])
        self.assertEqual(cuts('stable')[0]['conditional_234_fen'][2],[28900,28800,28700])
        self.assertEqual(fourth('share'),[-2.826548]*3)
        self.assertFalse(trace('share')['conditional_stress_each_read'])
    def test_same_buyer_repriced_in_C(self):
        self.assertEqual(depth('cPrice'),[6]*3)
        self.assertEqual(fourth('cPrice'),[5.256051,-2.697075,5.256051])
        self.assertFalse(trace('cPrice')['conditional_stress_each_read'])
        self.assertEqual(fourth('sameBuyerNewOrder'),[5.256051]*3)
        self.assertEqual(cuts('cPrice')[1]['unchanged_order_content_from_previous'],[True,True,False,True])
    def test_return_after_gap_does_not_restore(self):
        for m in ('rotate','newC','missingshop','shopchange','fee','wear','missingexpiry','frozen','own'):
            self.assertEqual(cuts(m)[0],cuts('stable')[0],m)
            self.assertEqual(depth(m),[6,5,5],m)
            self.assertEqual(fourth(m),[5.256051,-2.826548,-2.826548],m)
    def test_reject_connected_ambiguity(self):
        for m in ('many','cross'):
            self.assertEqual(depth(m),[6,4])
            self.assertEqual(cuts(m)[1]['pages'][2]['b_rejections'],{'mapping_conflict':2})
            self.assertIsNone(cuts(m)[1]['mapped_pressure'])
            self.assertIsNone(trace(m)['conditional_stress_each_read'])
    def test_no_imputation(self):
        for c in cuts('null'):
            self.assertEqual(c['groups_by_product'],[0]*4)
            self.assertEqual([p['b_extra_if_null_expiry_allowed_count_only'] for p in c['pages']],[5,5,6,5])
            self.assertIsNone(c['mapped_pressure'])
            self.assertEqual(c['conditional_234_fen'],[None]*4)
        self.assertEqual(depth('thin'),[5,4,4])
        self.assertEqual(fourth('thin'),[5.256051,None,None])
        self.assertIsNone(trace('thin')['conditional_stress_each_read'])
    def test_wrong_button_blocks_whole_product(self):
        self.assertEqual(depth('wrongBuyer'),[6,0])
        self.assertFalse(cuts('wrongBuyer')[-1]['all_pages_bound'])
        self.assertIsNone(cuts('wrongBuyer')[-1]['conditional_234_fen'])
    def test_unchanged_book_reorder_no_refresh(self):
        for m in ('stable','reordered'):
            self.assertEqual(sim(m)['follow']['primary_samples'],1)
            self.assertTrue(all(all(c['unchanged_order_content_from_previous']) for c in cuts(m)))
            self.assertFalse(trace(m)['fresh_server_book_proven'])
    def test_no_ten_plus_zero_pricing(self):
        with contextlib.redirect_stdout(io.StringIO()),patch.object(h,'sample',return_value=source('buyer_stable')):
            d=h.simulate(arrivals=0)
        self.assertEqual(d['first_decision']['pressure_example']['support_plan'],'10+0')
        for c in d['follow']['account_trace']['cuts']:
            self.assertFalse(c['original_8_or_9'])
            self.assertIsNone(c['mapped_pressure'])
            self.assertIsNone(c['conditional_234_fen'])
    def test_both_legs_must_support_display(self):
        from copy import deepcopy
        a=deepcopy(source('buyer_stable'))
        a[0]['record']['pages'][2]['screen']['template']='unknown'
        with contextlib.redirect_stdout(io.StringIO()),patch.object(h,'sample',return_value=a):
            d=h.simulate()
        for c in d['follow']['account_trace']['cuts']:
            self.assertEqual(c['groups_by_product'][2],0)
            self.assertIsNone(c['mapped_pressure'])
    def test_no_promotion_or_export(self):
        import re
        for m in MODES:
            d=sim(m)
            t=trace(m)
            self.assertEqual(d['confirmed_furnaces'],0)
            self.assertIsNone(d['ev_usd'])
            self.assertIsNone(t['real_ev_usd'])
            self.assertFalse(any(t[k] for k in ('buyer_confirmed','executable','used_for_selection',
                                                'independent_samples_added','fresh_server_book_proven')))
            self.assertIsNone(re.search(r'[0-9a-f]{32}|maker_|profile_|#trade_|synthshop_',json.dumps(t)))
            self.assertTrue(all(x['postcheck']['substitutions']==0 and x['postcheck']['locked_face_mills']==29460
                                for x in d['follow']['steps']))
            self.assertTrue(all(c['locked_face_mills']==29460 for c in cuts(m)))
            self.assertEqual(d['first_decision']['pressure_example']['support_plan'],'8+2')
if __name__=='__main__':
    print(json.dumps(dict(synthetic=True,real_windows_added=0,independent_buyers_added=0,
        variants={k:report(k) for k in MODES}),indent=2))
