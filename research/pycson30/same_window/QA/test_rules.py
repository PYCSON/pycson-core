"""Synthetic proof and fixed metadata audit only. Never reads live market files."""
import hashlib,json,unittest,sys
from pathlib import Path
from fractions import Fraction as F
from copy import deepcopy
import test_pair as pair, test_follow as series, test_ten as t
import bands, paired, follow, verify as v, exposure as exp, ten, join
from test_one import T
Q=Path(__file__).resolve().parent

def prepare():
    first=pair.decode(pair.fixture(T+500))
    for p in first['pages']:
        for r,m in paired.by_order(p):
            r.update(real=['integer',1],qty_ok=True,link='linked',time_ok=True,
                     expiry=['integer','ms','future'])
            m.update(profile=r['user'],pay=True,cool=True,fee='nominal')
    return first

def lots(x=F('.34')):
    return [t.row(i,i%2,3700,x) for i in range(10)]

def compare():
    rnd=prepare()
    page=rnd['pages'][0]
    r,m=next(paired.by_order(page))
    # Same account posts two orders. Higher has an undocumented fee.
    page['diagnostic']['rows'].append(dict(r,oid='9'*32,fen=15000))
    page['paired'].append(m.copy())
    m['fee']='unknown'
    z=follow.measured([rnd],lots())['reads'][0]
    old=next(b for l,h,b in paired.freeze(rnd) if l<=F('.34')<h)
    return dict(visible_depth=z['depth'],old_plain_post_dedup=[sum(paired.fields_complete(r,m) for r,m in p) for p in old],
              visible_234_stress=z['pressure']['pressure_stress_234_usd'],visible_stress_line=z['pressure']['pressure_line_stress'],
              aligned=z['current_aligned'])

def waxpeer(gross,fee):
    # 3.27 fit317.proceeds, 3.27 engine315.SELL. Parameter sensitivity only.
    return ((1-fee)*F('.985')*F('.99')*gross-F('.99'))*F('.99')

def catalog():
    raw=(Q/'scope316.json').read_bytes()
    scope=json.loads(raw)
    d=json.loads((Q/'catalog_check.json').read_text())
    assert hashlib.sha256(raw).hexdigest()=='72bf0609242ba8863cdc640817d8445d4c9ef462d35b6b679f707ae26f6dced3'
    assert len(scope)==13 and all(s==scope[g] for g,s in v.CAT.items())
    expected={(g,k,n):(F(str(l))/100,F(str(h))/100) for g,s in scope.items() for k,items in s.items() for n,l,h in items}
    assert len(d['cases'])==len(expected)==65
    pools={}
    families={}
    for r in d['cases']:
        group,kind,name=r['group'],r['kind'],r['name']
        assert 'falak' not in name.lower() and r['stattrak'] is True
        value=expected.pop((group,kind,name))
        assert value==tuple(map(lambda x:F(str(x)),r['index_range']))==tuple(map(lambda x:F(str(x)),r['game_range']))
        key,rarity=r['loot'].rsplit('_',1)
        assert rarity=={'inputs':'legendary','outputs':'ancient'}[kind]
        assert r['rarity']=='rarity_'+rarity+'_weapon'
        assert families.setdefault(group,(key,r['collection']))==(key,r['collection'])
        pools.setdefault(r['loot'],[]).append(r['kit'])
    assert not expected and len(set(families.values()))==len(families)==13
    assert {k:sorted(r) for k,r in pools.items()}=={k:sorted(r) for k,r in d['pools'].items()}
    assert all(len(x['inputs'])==3 and len(x['outputs'])==2 for x in scope.values())
    return dict(series=len(scope),matched_ranges=65,inputs=39,outputs=26,matching_game_pools=len(pools),
                default_bounds=sum(r['default_min'] or r['default_max'] for r in d['cases']))

class Rules(unittest.TestCase):
    def test_13_series(self):
        self.assertEqual(catalog()['matching_game_pools'],26)
    def test_wallet_not_counted_and_no_fake_inventory_or_horizon(self):
        case=series.Series()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.initial()
        for i in (1,2):
            case.advance(i);case.observe(i)
        d=json.loads(case.p.output.read_text(encoding='utf8'))
        prices=d['first_decision']['pressure_example']
        self.assertEqual((prices['retained'],prices['support_plan']),(10,'10+0'))
        self.assertFalse(prices['has_one_or_two_supplements'])
        self.assertTrue(all(r['seen_in_A_and_B'] and 'held' not in r for r in prices['rows']))
        self.assertNotIn('trade_horizon',json.dumps(d))
        z=d['market_basis']
        self.assertFalse(z['steam_wallet_included'] or z['cash_fees_verified'] or z['requires_same_bid_until_unlock'])
        self.assertTrue(all(z[k] is None for k in ['trade_up_ready_at','output_transferable_at','output_marketable_at','settlement','future_prices']))
        self.assertEqual(z['delivery'],'not_observed')
        self.assertEqual(d['follow']['stop_reason'],'D_observed')
        self.assertIsNone(d['ev_usd'])
        self.assertFalse(d['execution_verified'] or d['confirmed_furnaces'])
    def test_old_panel_accepts_ms_but_rejects_inconsistent_status(self):
        q=pair.fixture(T+500)
        q['record']['pages'][0]['paired'][0].update(expires_ms=None)
        pair.decode(q)
        q['record']['pages'][0]['paired'][0].update(expires_ms=T+100000)
        with self.assertRaises(ValueError):pair.decode(q)
    def test_now_not_day_seven(self):
        cases=[]
        for hours in (1,24,168,192):
            rnd=prepare()
            for p in rnd['pages']:
                for r,m in paired.by_order(p):
                    m['expires_ms']=T+3600000*hours
                    paired.check_legacy_expiry(r,m,p['stamp'][1])
            cases.append(follow.measured([rnd],lots())['reads'][0])
        self.assertTrue(all(v==cases[0] for v in cases))
        self.assertEqual(cases[0]['current_aligned']['depth'],[5]*4)
        self.assertFalse(cases[0]['current_aligned']['execution_verified'])
    def test_lower_eligible_bid_same_account(self):
        c=compare()
        self.assertEqual(c['visible_depth'],[5]*4)
        self.assertEqual(c['old_plain_post_dedup'],[4,5,5,5])
        self.assertEqual(c['aligned']['plain_depth'],[5]*4)
        self.assertTrue(c['visible_stress_line'])
        self.assertLess(c['aligned']['pressure']['pressure_stress_234_usd'][2],0)
        self.assertFalse(c['aligned']['pressure']['pressure_line_stress'])
    def test_wear_limit_applied_to_actual_result_with_guard(self):
        first=prepare()
        r,m=next(paired.by_order(first['pages'][0]))
        for hi,expected in [(.25,5),(.2485,4),(.23,4)]:
            r['cond']=['wear',[.15,hi]]
            z=follow.measured([first],lots())['reads'][0]['current_aligned']
            self.assertEqual(z['plain_depth'][0],4)
            self.assertEqual(z['depth'][0],expected)
            self.assertEqual(z['wear_in_top5'][0],int(expected==5))
    def test_expired_unknown_zero_qty_channel_fee_anonymous(self):
        for attr,extra in [({'expiry':['integer','s','expired'],'time_ok':False},{}),
              ({'expiry':['null','unknown','unknown'],'time_ok':False},{}),
              ({'real':['integer',0],'qty_ok':False},{}),({},dict(fee='zero')),
              ({'user':None},{}),({'frozen':['integer',1],'qty_ok':False},{}),
              ({},dict(cool=False)),({},dict(pay=False)),({'cond':['unknown',None]},{}),
              ({'link':'mismatch'},dict(profile='9'*32)),({},dict(shown=None))]:
            rnd=prepare()
            r,m=next(paired.by_order(rnd['pages'][0]))
            r.update(attr);m.update(extra)
            z=follow.measured([rnd],lots())['reads'][0]['current_aligned']
            self.assertEqual(z['depth'],[4,5,5,5])
            self.assertIsNone(z['pressure'])
    def test_no_identity_persistence_required(self):
        a=prepare();b=deepcopy(a)
        for p in b['pages']:
            for r,m in paired.by_order(p):
                r.update(user=format(int(r['user'],16)+5000,'032x'),oid=format(int(r['oid'],16)+5000,'032x'))
                m.update(profile=r['user'])
        z=follow.measured([a,b],lots())
        self.assertTrue(z['five_aligned_each_read'])
        self.assertEqual(z['common_account_depth'],[0]*4)
        self.assertFalse(z['independent_buyers_verified'])
    def test_waxpeer_sale_delta_cannot_enter_buff(self):
        self.assertEqual(waxpeer(100,F('.02'))-waxpeer(100,F('.06')),F('3.861594'))
        self.assertEqual(v.payouts(30000),((F('292.5')*F('.99')/F('6.6994'))-1)*F('.99'))
    def test_normalized_wear_and_probabilities(self):
        name=next(n for n,(g,lo,hi,k) in join.SPECS.items() if hi!=1 and k==2)
        g,lo,hi,k=join.SPECS[name]
        x=join.shape([1,'a'*32,1234,.22,None,None,'instant'],{1:name})[1]
        self.assertEqual(x,(F('.22')-lo)/(hi-lo))
        for n in range(1,10):
            ps=[F(n,20)]*2+[F(10-n,20)]*2
            self.assertEqual(sum(ps),1)
            b=t.book([32000,31000,30000,29000,28000])
            b[0][3][0]['fen']=29500
            rev=ps[0]*v.payouts(29500)+(1-ps[0])*v.payouts(29000)
            self.assertEqual(ten.rate(b,n,37000)[1],rev-(37*F('1.039')+F('.35'))*v.CARRY)

if __name__=='__main__':
    print(json.dumps(dict(real_windows_added=0,confirmed_furnaces=0,catalog=catalog(),
          synthetic_same_account=compare(),waxpeer_only_100usd_sensitivity={
              str(r):float(waxpeer(100,F(r))) for r in ('.02','.06')}),indent=2))
