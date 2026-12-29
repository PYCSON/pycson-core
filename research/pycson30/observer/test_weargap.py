"""Generated disjoint buyer bands; exercise feed, journal and desktop reader."""
import json, unittest
from unittest.mock import patch
import test_cut_scope, test_arrival, waxrefresh


class Scenario(test_arrival.Arrival):
    def indices(self,n):
        if self.kind=='cut':return range(10)
        return super().indices(n)

    def book(self,t,rows,n,mode):
        case=self.kind
        one=case in ('single','no_prior','prior_swap','overlap_ok')
        if not one:super().book(t,rows,n,mode)
        glock=next(r for r in rows if r['id']==5)
        famas=next(r for r in rows if r['id'] in (35,735))
        if one:
            glock['filters']={'float_min':.27}
            if n==1 and mode=='group':famas['by']=None
            if n==0 and case=='no_prior':famas['by']=None
            if n==1 and mode!='group' and case=='prior_swap':famas['by']=t.uid(739)
        if n==1 and mode=='group':
            if case=='bad_owner':famas['by']=True
            if case=='no_room':famas['filters']={'float_max':.165}
            if case=='expired':famas['filled']=famas['amount']
        if not one:
            rows.append(dict(glock,id=105,by=t.uid(105),filters={'float_min':.324}))
        rows.append(dict(famas,id=135,by=t.uid(135),filters={
            'float_max':.235 if case in ('overlap_ok','direct') else .174}))
        if isinstance(case,tuple):
            rows[-2]['filters']['float_min']=case[0]
            rows[-1]['filters']['float_max']=case[1]
        if case=='all_allow':
            for r in rows:r['allow_trade_locked']=True
        if case=='weak':
            for r in rows:r['price']-=20000
        rows.sort(key=lambda r:-r['price'])


def run(case='one',delay=600,old=False):
    obj=Scenario(case)
    with patch.object(waxrefresh,'request',return_value=False) if old else patch.object(
            waxrefresh,'request',wraps=waxrefresh.request):
        d=test_cut_scope.run('strict' if case=='cut' else 'flat',delay,desktop=True,scenario=obj)
    r=obj.report
    q=r.get('refresh',{})
    return dict(calls=d['calls'][1],elapsed=obj.elapsed,status=d['result'],original=d['orig'],
                locked=d['locked'],substitutions=r['substitutions'],depth=r.get('six_read_depth'),
                stress=d['six_read'],executed=d['execution'],ev=r['actual_ev_usd'],
                skips=r['skips'],B={k:v for k,v in q.items() if not k.startswith('raw')},
                spans=(r.get('common_exit') or {}).get('spans_ms'),
                locked_listing=(r.get('if_locked') or {}).get('chain_stress'))


def sweep():
    # Independent two-threshold oracle, with exact decimal constants. All
    # other buyers in the old page are plain, all 10 material lots fixed.
    from fractions import Fraction as F
    counts=dict(disjoint=0,overlap=0,one_short=0,two_short=0)
    for g in (.26,.291,.292,.293,.324):
        for f in (.174,.199,.2,.201,.235):
            lo=(F(str(g))+F('.0005'))/F('.730496')
            hi=(F(str(f))-F('.0005'))/F('.5')
            d=run((g,f))
            if lo>=hi:
                assert d['B']['accepted'] and d['stress'],(g,f,d)
                counts['disjoint']+=1
                counts['one_short' if d['B'].get('prior_checks') else 'two_short']+=1
            else:
                assert not d['B'] and len(d['calls'])==6,(g,f,d)
                counts['overlap']+=1
    return counts


class WearGap(unittest.TestCase):
    def test_threshold_grid(self):
        a=sweep()
        self.assertEqual(a['disjoint']+a['overlap'],25)
        self.assertTrue(min(a.values())>0)

    def test_old_control(self):
        for k in ('one','pair','cut','single'):
            d=run(k,old=True)
            self.assertEqual(d['elapsed'],23600)
            self.assertFalse(d['locked'] or d['stress'])
            self.assertEqual(d['skips']['depth_short'],1)

    def test_pair(self):
        for k in ('one','pair','cut','mixed','missing','blank','all_allow'):
            d=run(k)
            self.assertEqual(d['calls'],['bulk','check','group','group2','own','mid','group3'])
            self.assertEqual(d['spans'],[28200,23600,23600])
            q=d['B']
            self.assertEqual(q['before_wear'],[5]*4)
            self.assertEqual(q['min_joint_missing'],1)
            self.assertEqual(q['before'],[4,5,5,4])
            self.assertEqual(q['independent_pair'],[5]*4)
            self.assertTrue(q['accepted'] and d['stress'])
            self.assertEqual(d['original'],[10]*3)
            self.assertEqual(d['depth'],[5]*4)
            self.assertEqual(d['locked_listing'] is True,k=='all_allow')
            self.assertFalse(d['executed'] or q['anonymous_used'] or d['substitutions'])
            self.assertIsNone(d['ev'])

    def test_single(self):
        d=run('single')
        self.assertEqual(d['B']['prior_checks'],2)
        self.assertEqual(d['B']['before'],[5,5,5,4])
        self.assertTrue(d['stress'])
        self.assertEqual(run('prior_swap')['B']['failure'],'prior_ticket_conflict')
        self.assertFalse(run('no_prior')['B'])

    def test_never_displace_direct(self):
        for k in ('direct','overlap_ok'):
            self.assertEqual(run(k),run(k,old=True))
        self.assertTrue(run('overlap_ok')['stress'])
        # Force a scheduler error; the journal must independently refuse.
        with patch.object(waxrefresh,'request',side_effect=['', 'wear_gap', '', '']):
            self.assertIn('refresh_direct_available',run('overlap_ok')['skips'])

    def test_no_spend(self):
        for k in ('no_room','weak','bad_owner','wrong_type','expired','seed_filter','three',
                  'duplicate_item','expensive_new','mixed_three'):
            d=run(k)
            self.assertNotIn('group3',d['calls'],k)
            self.assertFalse(d['B'] or d['stress'],k)

    def test_binding_and_clock(self):
        for k in ('persistent','self','duplicate','qty','terms','price','changed','drift','replaced',
                  'late_null','stale','overlap','lost','rises','wrong_account'):
            d=run(k)
            self.assertFalse(d['stress'] or d['B'].get('accepted'),k)
        self.assertTrue(run(delay=857)['stress'])
        self.assertEqual(run(delay=858)['status'],'cut_over_30s')

    def test_no_reselection(self):
        for k in ('D_swap','replace_C','late_price'):
            d=run(k)
            self.assertTrue(d['B']['accepted'])
            self.assertFalse(d['stress'] or d['substitutions'])
        self.assertEqual(run('D_swap')['depth'],[5,5,5,4])


if __name__=='__main__':
    cases={k:run(k) for k in ('one','pair','mixed','cut','single','prior_swap','persistent',
                               'no_room','weak','direct','overlap_ok','D_swap','replace_C','all_allow')}
    cases.update({'old_'+k:run(k,old=True) for k in ('one','pair','mixed','cut','single')})
    print(json.dumps(dict(synthetic=True,market_windows_added=0,ms_per_request=600,
                          grid=sweep(),cases=cases),sort_keys=True,indent=2))
