"""Desktop path with a simulated transport, isolated session and anonymous W0."""
import json, unittest
from unittest.mock import patch
import test_arrival, test_cut_scope, waxrefresh


class Single(test_arrival.Arrival):
    def indices(self,n):
        return range(10) if self.kind=='cut' else super().indices(n)

    def book(self,t,rows,n,mode):
        k=self.kind
        r=next(y for y in rows if y['id']==35)
        if k.startswith('slot'):
            if n==1 and mode=='group':
                next(y for y in rows if y['id']==10*int(k[-1])+5)['by']=None
            return
        if n==0:
            if k=='no_prior':r['by']=None
            if k=='old_flip' and mode=='group2':r['by']=t.uid(991)
            if k=='old_terms':r['allow_trade_locked']=not r['allow_trade_locked']
            if k=='old_qty':r.update(amount=r['amount']+1,filled=r['filled']+1)
            if k=='old_price':r['price']+=1
        elif n==1 and mode=='group':
            r['by']=None
            if k=='missing':del r['by']
            if k=='blank':r['by']=' '
            if k=='wrong_type':r['by']=432
            if k=='unknown':r['filters']={'paint_seed':12}
            if k=='spent':r['filled']=r['amount']
            if k=='two_blanks':rows.append(dict(r,id=71))
        elif n==1 and k=='wear_change':r['filters']=dict(float_min=.18,float_max=.22)
        elif n==1 and k=='new_owner':r['by']=t.uid(992)
        else:super().book(t,rows,n,mode)

    def stamp(self,page,n,mode):
        if self.kind=='old_cache' and not n and mode=='group2':page.stamp[2]-=60000
        super().stamp(page,n,mode)


def sim(k='one',delay=600,old=False):
    obj=Single(k)
    with patch.object(waxrefresh,'request',return_value=False) if old else patch.object(
            waxrefresh,'request',wraps=waxrefresh.request):
        d=test_cut_scope.run('strict' if k=='cut' else 'flat',delay,desktop=True,scenario=obj)
    r=obj.report
    q=r.get('refresh',{})
    return dict(calls=d['calls'][1],elapsed=obj.elapsed,locked=d['locked'],status=d['result'],
                B={k:v for k,v in q.items() if not k.startswith('raw')},original=d['orig'],
                depth=r.get('six_read_depth'),six=d['six_read'],execution=d['execution'],
                fees=r['actual_fees_verified'],net=r['actual_ev_usd'],changes=r['substitutions'])


class Fifth(unittest.TestCase):
    def test_old_control(self):
        for k in ('one','pair','mixed'):
            a=sim(k,old=True)
            self.assertEqual((a['elapsed'],len(a['calls'])),(32800,8))
            self.assertFalse(a['locked'])
        self.assertFalse(sim(delay=200,old=True)['locked'])

    def test_recovery(self):
        for k in ('one','pair','mixed','cut','blank','missing'):
            d=sim(k)
            self.assertEqual(d['calls'],['bulk','check','group','group2','own','mid','group3'])
            self.assertEqual(d['elapsed'],28200)
            q=d['B']
            self.assertEqual((q['returned_fifth'],q['prior_checks'],q['min_remaining']),(3,2,1))
            self.assertEqual(q['before'],[5,5,5,4])
            self.assertEqual(q['independent_pair'],[5]*4)
            self.assertEqual(d['depth'],[5]*4)
            self.assertTrue(q['accepted'] and d['six'])
            self.assertEqual(d['original'],[10]*3)
            self.assertFalse(q['anonymous_used'] or d['execution'] or d['fees'] or d['changes'])
            self.assertIsNone(d['net'])

    def test_each_product(self):
        for i in range(4):
            d=sim('slot'+str(i))
            self.assertTrue(d['six'])
            self.assertEqual(d['B']['returned_fifth'],i)
            self.assertEqual(d['B']['before'],[5-int(j==i) for j in range(4)])

    def test_hint(self):
        for k in ('no_prior','old_flip','old_terms','old_qty','old_price','wrong_type',
                  'unknown','two_blanks','spent','expensive_new','duplicate_item','three'):
            d=sim(k)
            self.assertNotIn('group3',d['calls'],k)
            self.assertFalse(d['six'] or d['B'],k)

    def test_journal_veto(self):
        for k,reason in [('new_owner','prior_ticket_conflict'),('old_cache','repeat_date_mismatch'),
                         ('wear_change','refresh_not_same_terms'),
                         ('qty','refresh_not_same_terms'),('drift','refresh_pair_changed')]:
            d=sim(k)
            self.assertTrue(d['locked'])
            self.assertFalse(d['six'] or d['changes'])
            self.assertEqual(d['B']['failure'],reason)
        # Even a collision in the scheduler cannot override journal evidence.
        with patch.object(waxrefresh,'ticket',return_value=1):
            self.assertEqual(sim('old_qty')['B']['failure'],'prior_quantity_conflict')
            self.assertEqual(sim('old_price')['B']['failure'],'prior_ticket_conflict')

    def test_not_a_backfill(self):
        for k in ('duplicate','self','persistent','late_null','terms','changed','price',
                  'replaced','swap_between_reads','overlap','stale','lost','rises'):
            d=sim(k)
            self.assertFalse(d['B'].get('accepted') or d['six'],k)
        self.assertTrue(sim(delay=857)['six'])
        self.assertEqual(sim(delay=858)['status'],'cut_over_30s')

    def test_chain(self):
        for k in ('D_swap','C_missing','replace_C','late_price'):
            d=sim(k)
            self.assertTrue(d['B']['accepted'])
            self.assertFalse(d['changes'] or d['six'])
        self.assertEqual(sim('D_swap')['depth'],[5,5,5,4])


if __name__=='__main__':
    cases={k:sim(k) for k in ('one','pair','mixed','cut','new_owner','old_cache','old_flip',
           'persistent','duplicate','qty','replace_C','D_swap')}
    cases.update(previous=sim(old=True),previous_fast=sim(delay=200,old=True),
                 ms857=sim(delay=857),ms858=sim(delay=858))
    print(json.dumps(dict(synthetic=True,market_windows_added=0,default_ms=600,cases=cases),
                     indent=2,sort_keys=True))
