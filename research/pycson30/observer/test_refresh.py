"""Generated observations only. Use the desktop reader, not a live account."""
import json, unittest, zlib
from unittest.mock import patch
import test_cut_scope, waxrefresh, scope_probe


class Case:
    strict_book=True
    def __init__(self,kind):self.kind=kind
    def own(self,t,n,mine):
        if n==1 and self.kind=='self':
            return [r for r in scope_probe.book(t,'strict',n,'own') if r['id']==35]
        return mine

    def book(self,t,rows,n,mode):
        k=self.kind
        r=next(y for y in rows if y['id']==35)
        if n==2 and k=='C_missing':r['by']=None
        if n==3 and k=='D_swap':r['id']=735
        if k=='persistent' and n==2:
            for v in rows:
                if v['id'] in (5,35):v['by']=None
        if n!=1:return
        if mode=='group':
            for v in rows:
                if v['id'] in (5,35) or k=='all':v['by']=None
            if k=='wrong_type':r['by']=123
            if k=='missing':del r['by']
            if k=='blank':r['by']=''
            if k=='spent':r['filled']=r['amount']
            if k=='seed_filter':r['filters']={'paint_seed':7}
            if k=='wear':r['filters']={'float_max':.005}
            if k=='wrong_account':rows[0]['by']=t.uid(981)
            return
        if k=='persistent' or k=='late_null' and mode=='group3':r['by']=None
        if k=='swap_between_reads' and mode=='group3':r.update(id=735,by=t.uid(735))
        if k=='duplicate':r['by']=t.uid(34)
        if k=='replaced':r['id']=735
        if k=='terms':r['allow_trade_locked']=not r['allow_trade_locked']
        if k=='price':r['price']+=1
        if k=='qty':r.update(amount=r['amount']+1,filled=r['filled']+1)
        if k=='changed' and mode=='group3':r['by']=t.uid(999)
        if k=='drift' and mode=='group3':r['price']+=1

    def stamp(self,page,n,mode):
        if n!=1:return
        if self.kind=='stale' and mode=='group':page.stamp[2]-=60000
        if self.kind=='overlap' and mode=='group2':page.stamp[0]-=3500
    def events(self,events,base,n):
        if n==1 and self.kind=='lost':
            events.append(dict(kind='removed',ts=(base+11000)/1000,id='9009',mills=3000,
                               name='StatTrak™ AUG | Death by Puppy (Field-Tested)',delivery='instant'))
    def inspect(self,rep,journal):
        for (packed,) in journal.db.execute("SELECT packed FROM scan WHERE kind='bids'"):
            assert b'abcdef12' not in zlib.decompress(packed)
        self.report=rep


def sim(kind='two',delay=600,case='strict'):
    obj=Case(kind)
    if kind=='baseline':
        with patch.object(waxrefresh,'request',return_value=False):
            d=test_cut_scope.run(case,delay,desktop=True,scenario=obj)
    else:d=test_cut_scope.run(case,delay,desktop=True,scenario=obj)
    return d,obj.report


class Refresh(unittest.TestCase):
    def test_control(self):
        d,r=sim('baseline')
        self.assertEqual(d['calls'][1],['bulk','check','group','own'])
        self.assertFalse(d['locked'])
        self.assertIn('depth_short',r['skips'])

    def test_complete_pair(self):
        for case,cuts in [('strict',1),('double',2)]:
            d,r=sim(case=case)
            q=r['refresh']
            self.assertEqual(d['calls'][1],['bulk','check','group','group2','own','mid','group3'])
            self.assertTrue(q['accepted'] and d['six_read'])
            self.assertEqual(q['before'],[4,5,5,4])
            self.assertEqual(q['newly_visible'],[1,0,0,1])
            self.assertEqual(q['independent_pair'],[5]*4)
            self.assertEqual(q['raw_before'][3]['eligible_by_null'],1)
            self.assertEqual(q['raw_repeat'][3]['identified_wear'],1)
            self.assertEqual(q['min_remaining'],1)
            self.assertEqual(d['orig'],[10]*3)
            self.assertEqual(d['cut_lock']['cuts'],cuts)
            self.assertEqual(d['cut_lock']['held'],10-cuts)
            self.assertEqual(d['cut_lock']['spans_ms'],[28200,23600,23600])
            self.assertFalse(d['execution'] or q['anonymous_used'] or r['actual_fees_verified'])
            self.assertIsNone(r['actual_ev_usd'])

    def test_shapes(self):
        for k in ('all','missing','blank'):
            d,r=sim(k)
            self.assertTrue(d['six_read'] and r['refresh']['accepted'])
            if k=='all':self.assertEqual(r['refresh']['before'],[0]*4)
        for k in ('wrong_type','spent','seed_filter','wear'):
            d,r=sim(k)
            self.assertNotIn('refresh',r)
            self.assertEqual(len(d['calls'][1]),4)

    def test_gate(self):
        for case in ('seed','expensive','flat'):
            d,r=sim(case=case)
            self.assertNotIn('refresh',r)
            self.assertEqual(len(d['calls'][1]),4)

    def test_one_shot(self):
        for k in ('persistent','self','duplicate'):
            d,r=sim(k)
            self.assertFalse(r['refresh']['accepted'] or d['locked'])
            self.assertEqual(r['refresh']['failure'],'depth_short')
            self.assertEqual(len(d['calls'][1]),5)
        d,r=sim('persistent',case='twice')
        self.assertEqual([len(a) for a in d['calls'][1:3]],[5,4])
        self.assertEqual(r['refresh']['seq'],4)

    def test_first_lock_final(self):
        for k,cause in [('wrong_account','refresh_binding_conflict'),
                        ('changed','order_binding_conflict'),('drift','refresh_pair_changed'),
                        ('swap_between_reads','same_order_depth_short'),('late_null','same_order_depth_short')]+[
                (k,'refresh_not_same_terms') for k in ('qty','terms','price','replaced')]:
            d,r=sim(k)
            self.assertTrue(d['locked'] and r['closed'])
            self.assertFalse(d['six_read'] or r['refresh']['accepted'])
            self.assertEqual(d['result'],cause)
            self.assertEqual(r['substitutions'],0)

    def test_clock(self):
        for k in ('overlap','stale'):
            d,r=sim(k)
            self.assertIn('refresh_overlap' if k=='overlap' else 'refresh_bad_date',r['skips'])
            self.assertFalse(d['six_read'])
        for delay in (857,858):
            d,r=sim(delay=delay)
            self.assertEqual(d['cut_lock']['spans_ms'][0],24000+7*delay)
            self.assertEqual(bool(d['six_read']),delay==857)
            if delay==858:self.assertEqual(d['result'],'cut_over_30s')
        self.assertEqual(len(sim(delay=2001)[0]['calls'][1]),4)

    def test_hold(self):
        self.assertEqual(sim('lost')[1]['refresh']['failure'],'no_ten')
        self.assertEqual(sim(case='mid_rise')[0]['result'],'mid_original_unverified')
        self.assertEqual(sim(case='rise')[0]['result'],'original_lost')
        self.assertFalse(sim('C_missing')[0]['six_read'])
        d,r=sim('D_swap')
        self.assertTrue(d['stress_chain'])
        self.assertEqual(r['six_read_depth'],[5,5,5,4])
        self.assertFalse(d['six_read'])


def record(*args):
    d,r=sim(*args)
    q=r.get('refresh',{})
    return dict(focus_B=d['calls'][1],B_check={k:v for k,v in q.items() if not k.startswith('raw')},
                skips=r['skips'],spans_ms=(d['cut_lock'] or {}).get('spans_ms'),
                original=d['orig'],common_accounts=r.get('six_read_depth'),
                common_stress=d['six_read'],execution=d['execution'])


if __name__=='__main__':
    cases={k:record(k) for k in ('baseline','two','all','persistent','self','duplicate',
                                'wrong_type','qty','replaced','late_null','swap_between_reads','stale','lost','D_swap')}
    cases.update(double=record('two',600,'double'),ms857=record('two',857),ms858=record('two',858))
    print(json.dumps(dict(synthetic=True,market_windows_added=0,transport_ms_default=600,
                          cases=cases),sort_keys=True,indent=2))
