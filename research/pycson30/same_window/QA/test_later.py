"""Offline only. Fixture clock, temporary SQLite WAL, production page parsers."""
import contextlib,io,json,unittest
from functools import lru_cache
import test_ready as base
import later

@lru_cache(None)
def case(k):
    z=base.h.f.Series()
    with contextlib.redirect_stdout(io.StringIO()):
        try:return base.scenario(z,{'nine':'nine','lost':'dLost'}.get(k,'sparse'),k)
        finally:z.doCleanups()

MODES='gap backup unit two lost nine early stampOnly countOnly replaced fee terms frozen merge reprice total reverse missing noRescue mixed future inside'.split()
def outcome(k):
    d=case(k)
    f=d['follow']
    b=d['first_decision']['pressure_example']
    return dict(plan=b['support_plan'],face_mills=b['face_mills'],stop=f['stop_reason'],
        field_stage=f['field_chain_stage'],slack_ms=d['gate']['before_pages']['slack_ms'],
        original_activity=[x['ten_event']['seats'] for x in f['material_activity']['cuts']],
        all_null_B2=f['conditional_exit']['direct']['cuts'][0]['all_null_assumed'],
        later=f['later_order'])

def comparisons(k):return outcome(k)['later']['comparisons']
def seats(k):return [x['seats'] for x in comparisons(k)]

class Later(unittest.TestCase):
    def test_clock(self):
        def stamp(lo,hi):
            return later.stamp_test((1000,1000),(lo,hi),[1900,1999,1000],2000,
                                    [60000,60100,60000],(-100,200))
        self.assertEqual(stamp(32200,32200),'edge')
        self.assertEqual(stamp(32201,32201),'inside')
        self.assertEqual(stamp(32000,32999),'edge')
        self.assertEqual(stamp(33000,33999),'inside')
        self.assertEqual(stamp(60000,60001),'edge')
        self.assertEqual(stamp(62000,62000),'after_response')
    def test_two_timelines(self):
        self.assertEqual(outcome('gap')['original_activity'],[20,0,0])
        self.assertEqual(outcome('gap')['plan'],'8+2')
        self.assertEqual(outcome('nine')['plan'],'9+1')
        for k in ['gap','nine','inside','mixed','future']:
            self.assertEqual(seats(k),[20,20],k)
        self.assertEqual(comparisons('mixed')[0]['explicit_depth'],[4]*4)
        self.assertEqual(comparisons('gap')[0]['explicit_depth'],[0]*4)
        self.assertEqual(comparisons('future')[0]['explicit_depth'],[5]*4)
    def test_static_or_missing(self):
        for k in ['stampOnly','unit','countOnly','early']:
            self.assertEqual(seats(k),[0,0],k)
            expected=20 if k in ['stampOnly','unit'] else 0
            self.assertEqual([x['also_allow_stamp_only']['seats'] for x in comparisons(k)],[expected]*2)
        self.assertEqual(seats('two'),[20,0])
        self.assertEqual(seats('reverse'),[20,19])
    def test_id_terms_and_no_backfill(self):
        for k in 'replaced fee terms frozen reprice total missing noRescue'.split():
            self.assertEqual(seats(k),[19,19],k)
            self.assertIsNone(comparisons(k)[0]['conditional_on_later_evidence'])
        self.assertEqual(comparisons('noRescue')[1]['page_row_counts'][2],{'stamp_and_count':5})
        self.assertEqual(seats('merge'),[16,16])
    def test_lock_prefix_and_right_censor(self):
        self.assertEqual(outcome('lost')['stop'],'D_original_missing')
        self.assertEqual(seats('lost'),[20])
        self.assertEqual(outcome('lost')['later']['terminal']['through'],'C')
        self.assertEqual(outcome('gap')['later']['terminal'],dict(through='D',null_rows_without_followup=[5]*4))
        self.assertEqual(comparisons('reverse')[0],comparisons('gap')[0])
    def test_price_break(self):
        self.assertEqual(seats('backup'),[20,20])
        x=comparisons('backup')[0]
        baseline=outcome('backup')['all_null_B2']
        self.assertTrue(baseline['pressure_line_stress'])
        self.assertEqual(x['also_allow_stamp_only']['conditional'],baseline)
        self.assertEqual(x['filtered_depth'],[6,6,5,6])
        self.assertEqual(baseline['pressure_stress_234_usd'][-1],3.584465)
        self.assertEqual(x['conditional_on_later_evidence']['pressure_stress_234_usd'][-1],-3.763725)
        self.assertTrue(x['ceiling_within_filtered_rows']['line_excluded'])
        self.assertEqual(x['ceiling_within_filtered_rows']['stress_failed_ranks'],[4])
    def test_no_promotion_or_leak(self):
        for k in MODES:
            d=case(k)
            self.assertEqual(d['confirmed_furnaces'],0)
            self.assertFalse(d['execution_verified'])
            self.assertIsNone(d['ev_usd'])
            self.assertEqual(d['paired_windows'],1)
            f=d['follow']
            self.assertFalse(f['fresh_server_book_proven'])
            if k!='future':self.assertFalse(f['field_chain_stage'])
            z=f['later_order']
            self.assertFalse(z['added_samples'] or z['verified_buyers'] or z['used_for_selection'] or z['expiry_inferred'])
            self.assertFalse(z['continuous_availability_verified'])
            self.assertIsNone(z['real_ev_usd'])
            self.assertNotRegex(json.dumps(z),r'maker_|trade_|synthshop|[0-9a-f]{32}|1800000[0-9]{6}')
            self.assertIn('事后',base.follow.present(d))
            for step in f['steps']:self.assertFalse(step.get('postcheck',{}).get('substitutions',0))

if __name__=='__main__':
    print(json.dumps(dict(synthetic=True,real_observations=0,fees_scenario=case('gap')['fee_parameters'],
         cases={k:outcome(k) for k in MODES}),indent=2,sort_keys=True))
