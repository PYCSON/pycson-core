"""All synthetic. No real credentials, market reads or historic orders."""
import io,contextlib,json,subprocess,unittest
from pathlib import Path
from functools import lru_cache
from unittest.mock import patch
from copy import deepcopy
import test_window as h,test_pair as pair
from test_one import T
import paired,orderclock

@lru_cache(None)
def source(mode):
    return json.loads(subprocess.check_output(['node',str(Path(__file__).with_name('time_source.js')),mode]))

@lru_cache(None)
def sim(mode):
    with contextlib.redirect_stdout(io.StringIO()),patch.object(h,'sample',return_value=source(mode)):
        return h.simulate()

def summary(mode):
    d=sim(mode)
    f=d.get('follow',{})
    first=d['exit_observation']['first']
    audit=f.get('audit',{});reads=audit.get('reads',[])
    return dict(stop=d.get('stop_reason',f.get('stop_reason')),basis=first['basis'],
                first_clock=first['order_clock'],bracket=(d.get('original_ten_check') or {}).get('time_bracket'),
                timed_stress=f.get('timed_identity_stress'),stage=f.get('field_chain_stage'),
                reads=[dict(label=r['label'],depth=r['current_aligned']['depth'],
                  stress=(r['current_aligned']['pressure'] or {}).get('pressure_stress_234_usd')) for r in reads],
                C_clock=f['steps'][0]['exit_audit']['order_clock'] if f.get('steps') else None,
                confirmed=d['confirmed_furnaces'],real_ev=d['ev_usd'])

class Clock(unittest.TestCase):
    def test_locked_price_outcome(self):
        d=summary('six')
        self.assertEqual(d['stop'],'D_observed')
        self.assertFalse(d['timed_stress'])
        self.assertEqual([r['depth'][2] for r in d['reads']],[6,6,5,6])
        self.assertEqual(d['reads'][2]['stress'][-1],-1.373698)
        self.assertEqual(d['C_clock']['offset_ms'],[800,1099])
        self.assertEqual(d['C_clock']['pages'][2]['under_30s_not_excluded'],1)
        self.assertTrue(d['stage'])
        self.assertEqual(d['confirmed'],0);self.assertIsNone(d['real_ev'])
    def test_exact_and_one_ms(self):
        for k in ('five','limit'):
            z=summary(k)
            self.assertEqual(z['stop'],'C_aligned_depth')
            self.assertEqual(z['reads'][2]['depth'],[5,5,4,5])
            self.assertIsNone(z['reads'][2]['stress'])
        self.assertTrue(summary('above')['timed_stress'])
    def test_recent_null_not_promoted(self):
        d=summary('recent')
        self.assertEqual(d['basis'],'visible_diagnostic_only')
        self.assertFalse(d['stage']);self.assertIsNone(d['timed_stress'])
        b=d['bracket']
        self.assertEqual(b['depth']['strict_repeat'],[5,5,4,5])
        self.assertEqual(b['depth']['strict_or_recent_null_repeat'],[5]*4)
        self.assertEqual(b['new_null_otherwise_complete'],[0,0,1,0])
        self.assertEqual(b['assumed_null_expiries'],0)
        self.assertTrue(all(r['depth']==[5,5,4,5] for r in d['reads']))
    def test_repeat_is_not_recent(self):
        for mode in ('old','edge'):
            b=summary(mode)['bracket']
            self.assertEqual(b['missing']['strict_or_recent_null_repeat'],1)
            self.assertEqual(b['missing']['strict_or_null_repeat'],0)
        self.assertEqual(summary('edge')['first_clock']['pages'][2]['null_creation_boundary_unknown'],1)
    def test_no_substitution(self):
        for mode in ('changed','changedFee','changedShop','quantity','fee'):
            b=summary(mode)['bracket']
            self.assertEqual(b['missing']['strict_or_null_repeat'],1)
            self.assertEqual(b['new_null_otherwise_complete'],[0]*4)
    def test_missing_and_zero_not_null(self):
        for mode in ('missing','zero'):
            self.assertEqual(summary(mode)['stop'],'no_common_five')
            self.assertNotIn('null_expiry',summary(mode)['first_clock']['pages'][2])
    def test_bad_metadata(self):
        for tm in ([],[0,0],[True,None],[None,None],[1,None],[-45002,None],'bad'):
            d=deepcopy(source('recent')[0]);m=d['record']['pages'][2]['paired'][4]
            m['tm']=tm
            with self.assertRaises(ValueError):pair.decode(d)
        d=deepcopy(source('recent')[0])
        del d['record']['pages'][2]['paired'][4]['tm']
        with self.assertRaises(ValueError):pair.decode(d)
    def test_legacy_untimed(self):
        d=h.simulate()
        self.assertTrue(d['follow']['field_chain_stress'])
        self.assertIsNone(d['follow']['timed_identity_stress'])
        self.assertEqual(d['follow']['time_checks'],['legacy_or_empty']*4)
    def test_no_delta_or_identifier_persisted(self):
        t=json.dumps(sim('recent'))
        self.assertNotIn('"tm"',t);self.assertNotIn('fake_',t)
        for p in source('recent')[0]['record']['pages']:
            for r,m in paired.by_order(p):
                for x in (r['user'],r['oid'],m['tag'],m['shop']):self.assertNotIn(x,t)
    def test_offset_against_integer_oracle(self):
        import random
        rng=random.Random(1025)
        for i in range(120):
            offset=rng.randrange(-2100,1900);times=[]
            for j in range(4):
                a=T+j*2300+rng.randrange(100); b=a+rng.randrange(1,600)
                d=(rng.randint(a,b)+offset)//1000*1000
                times.append([a,b,d])
            possible=[s for s in range(-4000,4001) if all(a+s<d+1000 and b+s>=d for a,b,d in times)]
            self.assertEqual(paired.offset(times),(min(possible),max(possible)))
            lo,hi=paired.offset(times)
            for ttl in [30000,30001,30000+hi,30001+hi]:
                self.assertEqual(ttl>30000+max(0,hi),ttl>30000 and all(ttl-s>30000 for s in possible))
        print('PASS 120 offset intervals against exhaustive integer enumeration')
if __name__=='__main__':
    print(json.dumps(dict(synthetic=True,real_windows_added=0,cases={k:summary(k) for k in
        ('six','five','limit','above','recent','old','edge','changed','quantity','missing','zero')}),indent=2))
