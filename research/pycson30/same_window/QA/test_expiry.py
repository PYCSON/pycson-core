"""New synthetic fixtures only, full passive decoder and temporary journal."""
import io,json,contextlib,itertools,random,unittest
from copy import deepcopy
from functools import lru_cache
from unittest.mock import patch
from test_buyer import h,source
from test_one import T
import expiryproof,paired,follow,cue

CASES=('future','reuse','rotateC','rotate','freeC','allNull','aliasAll','alias',
       'oneShort','rotatingBuyer','conflictB','sameShop','shop','wear','fee','payment',
       'frozen','missing','zero','string','blank','near','api','ttl','typed','falsified',
       'ttlFalsified','irrelevant','conflict','late','proxyDistinct','legacy','partial','nine')
def frames(k):
    rows=deepcopy(source('delta_life_'+k))
    if k in ('legacy','partial'):
        for p in (rows if k=='legacy' else rows[2:3]):
            for page in p['record']['pages']:
                for m in page['paired']:del m['ep']
    return rows
@lru_cache(None)
def case(k):
    with contextlib.redirect_stdout(io.StringIO()),patch.object(h,'sample',return_value=frames(k)):
        return h.simulate(price=2730,arrivals=1 if k=='nine' else 2)
def evidence(k):return case(k)['follow']['expiry_evidence']
def cut(k,j=-1):return evidence(k)['cuts'][j]
def lane(k,j=-1,label='direct'):return cut(k,j)[label]
def costs(k):return [q['direct']['minimum_order_proofs_for_20'] for q in evidence(k)['cuts']]
def summary(k):
    d=case(k);a=evidence(k);c=cut(k);z=c['direct']
    return dict(stopped=d['follow']['stop_reason'],plan=d['first_decision']['pressure_example']['support_plan'],
        full=a['same_furnace_C_D'] is not None,
        explicit_slots=z['slots_with_explicit_expiry'],ceiling=z['slots_if_all_null'],
        mapped_ceiling=c['mapped']['slots_if_all_null'],minimum_by_prefix=costs(k),
        missing_by_product=[p['still_short'] for p in z['by_product']],
        literal_ceiling=z['slots_if_unverified_literals_only'],
        contradicted=c['contradicted_literal_rules'],
        overlaps=[p['proxy_also_has_finite_expiry'] for p in z['by_product']],
        verified_lifetime_from_null=c['verified_lifetime_from_null'],
        confirmed=d['confirmed_furnaces'],ev_usd=d['ev_usd'])

def oracle():
    # Exhaustive reference: every set of nonempty masks over B, C and D,
    # every would-be free explicit mask, and all subsets of order proofs.
    checked=0
    for full in (1,3,7):
        for explicit in range(full+1):
            for flags in range(1<<full):
                masks=[i+1 for i in range(full) if flags>>i&1]
                expected=None
                for n in range(len(masks)+1):
                    for pick in itertools.combinations(masks,n):
                        seen=explicit
                        for mask in pick:seen|=mask
                        if seen==full:expected=n;break
                    if expected is not None:break
                actual=expiryproof.cover(explicit,masks,full)
                assert expected==actual
                checked+=1
    return checked

class Expiry(unittest.TestCase):
    def test_cover_optimum(self):
        self.assertEqual(oracle(),1060)
        self.assertEqual(expiryproof.cover(0,[3,5,6],7),2)
        self.assertEqual(expiryproof.cover(1,[2,2,2],7),None)

    def test_replacements_require_separate_facts(self):
        for name,counts in [('future',[0,0,0]),('allNull',[20,20,20]),('reuse',[4,4,4]),
                             ('rotateC',[4,8,8]),('rotate',[4,8,12]),('freeC',[4,4,4])]:
            self.assertEqual(costs(name),counts)
            self.assertEqual(summary(name)['ceiling'],20)
        self.assertEqual(case('rotate')['first_decision'],case('reuse')['first_decision'])
        self.assertEqual(summary('rotate')['overlaps'],[3]*4)
        self.assertEqual(summary('nine')['plan'],'9+1')
        self.assertEqual(costs('nine'),[4,4,4])
        self.assertIn('12 笔',follow.present(case('rotate')))

    def test_no_rescue(self):
        for k in ('conflictB','frozen','fee','payment','wear','rotatingBuyer','sameShop'):
            self.assertEqual(summary(k)['ceiling'],16,k)
            self.assertIsNone(costs(k)[-1])
        self.assertEqual(costs('rotatingBuyer'),[4,None,None])
        self.assertEqual(summary('shop')['ceiling'],12)
        self.assertEqual(costs('shop'),[4,4,None])
        self.assertEqual(summary('oneShort')['missing_by_product'],[0,0,0,1])
        self.assertEqual(summary('oneShort')['ceiling'],19)
        self.assertIn('仍缺 1 席',follow.present(case('oneShort')))
        self.assertEqual(summary('aliasAll')['ceiling'],0)
        self.assertEqual(summary('aliasAll')['mapped_ceiling'],20)
        self.assertEqual(summary('alias')['ceiling'],16)

    def test_falsification_never_verifies(self):
        for k,rule in [('falsified','api'),('ttlFalsified','duration')]:
            self.assertEqual(cut(k,0)['contradicted_literal_rules'],[])
            self.assertEqual(cut(k)['contradicted_literal_rules'],[rule])
            self.assertEqual(lane(k,0)['slots_if_unverified_literals_only'],20)
            self.assertEqual(lane(k)['slots_if_unverified_literals_only'],16)
        for k in ('api','ttl'):
            self.assertEqual(summary(k)['literal_ceiling'],20)
            self.assertEqual(summary(k)['explicit_slots'],16)
            self.assertEqual(costs(k),[4]*3)
        for k in ('conflict','late','typed','irrelevant'):
            self.assertEqual(summary(k)['literal_ceiling'],16)
        self.assertEqual(summary('proxyDistinct')['overlaps'],[0]*4)
        self.assertEqual(summary('reuse')['overlaps'],[1]*4)
        self.assertEqual(costs('proxyDistinct'),costs('reuse'))

    def test_unknown_types_are_not_null(self):
        for k in ('blank','string','zero','missing','near'):
            self.assertEqual(summary(k)['ceiling'],16)
            self.assertIsNone(costs(k)[0])
        for k in ('legacy','partial'):
            self.assertIsNone(summary(k)['overlaps'][0])
            self.assertIsNone(summary(k)['literal_ceiling'])
            self.assertEqual(costs(k),[4,4,4])

    def test_malformed_optional_metadata(self):
        q=frames('reuse')[0]
        def decode(s):return paired.decode(s,cue.Pin(3,1,T,b''),T+5000)
        self.assertEqual(decode(q)['audit']['expiry_probe'][1]['explicit_null'],1)
        for wrong in ([0,True,0,None,None],[8,0,0,None,None],[0,0,0,'private',None],
                       [0,0,0,None,'0'*32],[0,1,0,None,'0'*32],[1,1,0,None,None],None,[]):
            tmp=deepcopy(q)
            tmp['record']['pages'][0]['paired'][0]['ep']=wrong
            with self.assertRaises(ValueError):decode(tmp)
        tmp=deepcopy(q)
        del tmp['record']['pages'][1]['paired'][0]['ep']
        with self.assertRaises(ValueError):decode(tmp)
        self.assertNotIn('DO_NOT_KEEP',json.dumps(frames('irrelevant')))

    def test_failed_d_never_completes(self):
        old=h.f.Series.observe
        def lost(self,i,q):
            if i==2:
                r=self.p.locked[-1];self.event(121200,r.key,'removed',r.cost,r.n)
            return old(self,i,q)
        with contextlib.redirect_stdout(io.StringIO()),patch.object(h,'sample',return_value=frames('reuse')),patch.object(h.f.Series,'observe',lost):
            d=h.simulate(price=2730)
        self.assertEqual(d['follow']['stop_reason'],'D_original_lost')
        e=d['follow']['expiry_evidence']
        self.assertEqual(len(e['cuts']),2)
        self.assertIsNone(e['same_furnace_C_D'])

    def test_no_pricing_or_identifiers(self):
        for k in CASES:
            d=case(k);e=evidence(k)
            self.assertNotRegex(json.dumps(e),r'[0-9a-f]{32}|DO_NOT_KEEP|maker_|#trade_|synthshop_')
            self.assertFalse(e['execution_verified'] or e['used_in_pricing'] or e['used_in_selection']
                             or e['verified_buyers'] or e['added_market_windows'])
            self.assertIsNone(d['ev_usd'])
            self.assertEqual(d['confirmed_furnaces'],0)
            self.assertTrue(all(s['postcheck']['substitutions']==0 for s in d['follow']['steps']))
            for q,account in zip(e['cuts'],d['follow']['account_trace']['cuts'],strict=True):
                self.assertEqual(q['verified_lifetime_from_null'],0)
                for name in ('mapped','direct'):
                    v=q[name]
                    self.assertLessEqual(v['slots_with_explicit_expiry'],v['slots_if_all_null'])
                    self.assertEqual(20-v['slots_if_all_null'],v['still_short_if_all_null'])
                    if name=='mapped':
                        self.assertEqual([a['explicit'] for a in v['by_product']],account['groups_by_product'])
                    if v['minimum_order_proofs_for_20'] is not None:
                        self.assertGreaterEqual(v['minimum_order_proofs_for_20'],20-v['slots_with_explicit_expiry'])

if __name__=='__main__':
    print(json.dumps(dict(oracle_cases=oracle(),synthetic=True,new_real_windows=0,variants={k:summary(k) for k in CASES}),indent=2,sort_keys=True))
