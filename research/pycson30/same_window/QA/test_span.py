"""Synthetic typed orders rendered with the production parser, temporary local WAL."""
import contextlib,io,json,unittest,random
from functools import lru_cache
import test_ready as base
import unitspan,paired

@lru_cache(None)
def run(k):
    z=base.h.f.Series()
    with contextlib.redirect_stdout(io.StringIO()):
        try:return base.scenario(z,{'lost':'dLost','nine':'nine'}.get(k,'sparse'),'span_'+k)
        finally:z.doCleanups()
def cuts(k):
    return run(k)['follow']['unit_span']['cuts']

MODES=('good nine lost static between thin second mixed unanchored oldC oldD missing '
       'edge whole reissue switch merged counter frozen term fee price expire bChanged typed '
       'batch partialBatch').split()
def oracle():
    gen=random.Random(2947);tightened=0
    for _ in range(640):
        offset=gen.randrange(-1400,1901)
        def sample(t):
            a=t+gen.randrange(1000);b=a+gen.randrange(1,1401)
            return a,b,((gen.randint(a,b)+offset)//1000)*1000
        first,second=sample(10000),sample(60000)
        stamps=[first,second,sample(14000),sample(56000)]
        lo,hi=paired.offset(stamps)
        _,b,e=first;a,_,d=second
        exact=min(max(a,d-x)-min(b,e+999-x) for x in range(lo,hi+1))
        assert exact==unitspan.gap(first,second,(lo,hi))
        tightened+=exact>a-b
    return dict(count=640,tightened=tightened)

def summary(k):
    d=run(k);p=d['first_decision']['pressure_example'];f=d['follow']
    return dict(plan=p['support_plan'],face_mills=p['face_mills'],stop=f['stop_reason'],
        field_stage=f['field_chain_stage'],paired=d['paired_windows'],rechecks=f['exit_rechecks'],
        result=f['unit_span'])

class Span(unittest.TestCase):
    def test_clock_exact(self):
        self.assertGreater(oracle()['tightened'],0)
        self.assertIsNone(unitspan.gap((1,2,0),(3,4,0),(1,0)))
        old=(1200,1400,1000);new=(3000,3200,3000)
        self.assertFalse(unitspan.anchor((1700,1700),(2300,2300),2100,old,new,(0,100)))
        self.assertFalse(unitspan.anchor((1300,1300),(2200,2200),2100,old,new,(0,100)))
        self.assertTrue(unitspan.anchor((1300,1300),(2201,2201),2100,old,new,(0,100)))
    def test_full_intervals(self):
        for k in ['good','nine','second','mixed']:
            self.assertEqual(len(cuts(k)),3)
            self.assertEqual(cuts(k)[2]['in_window_update']['seats'],20)
        self.assertEqual(summary('nine')['plan'],'9+1')
        self.assertEqual(summary('good')['plan'],'8+2')
        self.assertEqual(cuts('mixed')[1]['unit_groups_by_page'],[4]*4)
        self.assertEqual(cuts('good')[1]['min_B2_to_current_update_ms'],57410)
        self.assertEqual(cuts('good')[1]['pages'][0]['response_gap_min_ms'],49960)
        self.assertEqual(cuts('good')[2]['min_B2_to_current_update_ms'],117410)
        self.assertEqual(cuts('second')[1]['min_B2_to_current_update_ms'],56001)
        self.assertEqual(cuts('second')[2]['min_B2_to_current_update_ms'],116001)
    def test_stale_or_missing(self):
        for k in ['static','oldC','unanchored']:
            s=cuts(k)[1]
            self.assertEqual(s['repeat_only']['seats'],20)
            self.assertEqual(s['in_window_update']['seats'],0)
            self.assertIsNone(s['min_B2_to_current_update_ms'])
        for k in ['missing','edge','whole','between']:
            self.assertEqual(cuts(k)[1]['repeat_only']['depth'],[7]*4)
            self.assertEqual(cuts(k)[1]['in_window_update']['depth'],[7,7,5,7])
            self.assertEqual(cuts(k)[2]['unit_groups_by_page'][2],5)
        self.assertEqual(cuts('oldD')[:2],cuts('good')[:2])
        self.assertEqual(cuts('oldD')[2]['unit_groups_by_page'][2],5)
    def test_no_replacement(self):
        for k in 'reissue switch counter frozen term fee price expire bChanged typed'.split():
            for s in cuts(k)[1:]:
                self.assertEqual(s['repeat_only']['depth'],[7,7,5,7],k)
                self.assertEqual(s['unit_groups_by_page'],[7,7,5,7],k)
        self.assertEqual(cuts('merged')[1]['unit_groups_by_page'],[6]*4)
        self.assertEqual(cuts('lost')[-1]['through'],'C')
        self.assertEqual(summary('lost')['stop'],'D_original_missing')
    def test_material_and_price(self):
        c=cuts('between')[1];a=c['repeat_only'];b=c['in_window_update']
        self.assertEqual((a['seats'],b['seats']),(20,20))
        self.assertTrue(a['conditional']['pressure_line_stress'])
        self.assertEqual(a['conditional']['pressure_234_usd'][1],1.301101)
        self.assertEqual(b['conditional']['pressure_234_usd'][1],-2.675828)
        self.assertFalse(b['conditional']['pressure_stage'])
        self.assertIsNone(cuts('thin')[1]['in_window_update']['conditional'])
        self.assertEqual(run('between')['first_decision'],run('good')['first_decision'])
    def test_same_tick_not_transferable(self):
        c=cuts('batch')[1]
        self.assertEqual(c['in_window_update']['seats'],20)
        self.assertEqual(c['excluding_coincident_ticks']['seats'],0)
        self.assertEqual(cuts('batch')[2]['excluding_coincident_ticks']['seats'],0)
        c=cuts('partialBatch')[1]
        self.assertEqual(c['excluding_coincident_ticks']['depth'],[7,7,5,7])
        self.assertTrue(c['in_window_update']['conditional']['pressure_line_stress'])
        self.assertFalse(c['excluding_coincident_ticks']['conditional']['pressure_stage'])
        self.assertFalse(unitspan.isolated({1:(1000,1999),2:(1999,1999)},1))
        self.assertTrue(unitspan.isolated({1:(1000,1999),2:(2000,2000)},1))
    def test_no_promotion_or_identifiers(self):
        for k in MODES:
            d=run(k);s=summary(k);z=s['result']
            self.assertEqual(s['paired'],1)
            self.assertFalse(s['field_stage'] or d['execution_verified'] or d['confirmed_furnaces'])
            self.assertIsNone(d['ev_usd'])
            self.assertFalse(z['added_samples'] or z['confirmed_buyers'] or z['expiry_inferred']
                or z['continuous_presence_proven'] or z['used_for_selection'])
            self.assertNotRegex(json.dumps(z),'[0-9a-f]{32}|maker_|synthshop|#trade_|1800000[0-9]{6}')
            self.assertIn('观测端点',base.follow.present(d))
            for step in d['follow']['steps']:
                self.assertFalse(step.get('postcheck',{}).get('substitutions',0))

if __name__=='__main__':
    print(json.dumps(dict(synthetic=True,new_real_windows=0,clock_oracle=oracle(),
          scenarios={k:summary(k) for k in MODES}),sort_keys=True,indent=2))
