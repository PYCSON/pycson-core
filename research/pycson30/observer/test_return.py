"""Constructed B with two complete primary books following an incomplete A."""
import json, unittest, zlib
from unittest.mock import patch
import test_cut_scope, waxreturn


class Case:
    def __init__(self,kind):self.kind=kind
    def book(self,t,rows,n,mode):
        r=next(y for y in rows if y['id']==35)
        if n==0:
            if self.kind!='no_hint':r['by']=None
            if self.kind=='unknown':r['filters']={'paint_seed':123}
            if self.kind=='wrong_wear':r['filters']={'float_max':.005}
            if self.kind=='prior_qty':r.update(amount=5,filled=4)
            if self.kind=='replace':r['id']=935
        if n==2:
            if self.kind=='C_ticket':r['id']=535
            if self.kind=='C_account':r.update(id=535,by=t.uid(535))
            if self.kind=='C_price':r['price']-=1
        if n!=1:return
        if self.kind=='repeat_loss' and mode=='group2':r['by']=None
        if self.kind=='primary_alias':r['by']=t.uid(34)
        if self.kind=='tie':rows.append(dict(r,id=456,by=t.uid(456)))
        if self.kind=='only_single' and mode=='group':r['by']=None
        if self.kind=='bad_terms' and mode=='group2':r['allow_trade_locked']=True
        if mode!='single':return
        if self.kind=='overtaken':rows.append(dict(r,id=456,by=t.uid(456),price=60000))
        if self.kind=='alias':r['by']=t.uid(34)
        if self.kind=='changed_user':r['by']=t.uid(854)
        if self.kind=='quantity':r.update(amount=5,filled=4)
        if self.kind=='terms':r['allow_trade_locked']=True
        if self.kind=='spent':r['filled']=4
        if self.kind=='missing':del r['by']
        if self.kind=='price':r['price']+=1
        if self.kind=='old_lost':rows[:]=[y for y in rows if y['id']!=31]
        if self.kind=='new_order':r['id']=888
    def stamp(self,page,n,mode):
        if n==1 and mode=='single':
            if self.kind=='cache':page.stamp[2]-=60000
            if self.kind=='missing_time':page.stamp=None
            if self.kind=='overlap':page.stamp[0]-=3500
    def events(self,events,base,n):
        if n==1 and self.kind=='remove_after':
            events.append(dict(kind='removed',ts=(base+25000)/1000,id='9009',mills=3000,
                               name='StatTrak™ AUG | Death by Puppy (Field-Tested)',delivery='instant'))
    def inspect(self,rep,journal):
        for (packed,) in journal.db.execute("SELECT packed FROM scan WHERE kind='bids'"):
            assert b'abcdef12' not in zlib.decompress(packed)
        self.result=rep.get('return_check')
        self.original=rep.get('first')


def run(kind='recover',delay=600,enabled=True):
    c=Case(kind)
    with patch.object(waxreturn,'trigger',**({'wraps':waxreturn.trigger} if enabled else {'return_value':False})):
        r=test_cut_scope.run('strict',delay,desktop=True,scenario=c)
    return dict(B=r['calls'][1],trial=r['result'],spans=(r['cut_lock'] or {}).get('spans_ms'),
                original=r['orig'],first=c.original,check=c.result,stress=r['stress_chain'],
                six=r['six_read'],execution=r['execution'])


class TestReturn(unittest.TestCase):
    def test_confirm(self):
        a=run()
        self.assertEqual(a['check']['status'],'fifth_in_both_and_single')
        self.assertEqual(a['check']['depth'],[4,5,5,5])
        self.assertEqual(a['check']['min_remaining'],1)
        self.assertEqual(a['B'],['bulk','check','group','own','mid','group2','single'])
        self.assertEqual(a['spans'],[23600]*3)
        self.assertEqual(a['original'],[10]*3)
        self.assertTrue(a['stress'] and a['six'])
        self.assertFalse(a['execution'] or a['check']['used_for_selection'] or a['check']['added_buyers'])

    def test_continuity(self):
        for mode,expected in [('recover',(True,True,True)),('C_ticket',(True,False,False)),
                              ('C_account',(False,False,False)),('C_price',(True,True,False))]:
            with self.subTest(mode=mode):
                r=run(mode)
                self.assertTrue(r['stress'])
                chain=r['check']['continuity']
                self.assertEqual([x['round'] for x in chain],list('BCD'))
                for record in chain[1:]:
                    self.assertEqual((record['account'],record['same_ticket'],record['one_unit_at_B']),expected)

    def test_control(self):
        a=run(enabled=False)
        self.assertIsNone(a['check'])
        for mode in ('recover','quantity','replace','price','old_lost','terms','new_order','alias'):
            b=run(mode)
            self.assertEqual(a['first'],b['first'])
            self.assertEqual(a['B'],b['B'][:-1])

    def test_no_promote(self):
        for mode in ('repeat_loss','only_single','primary_alias','bad_terms'):
            with self.subTest(mode=mode):
                d=run(mode)
                self.assertNotIn('single',d['B'])
                self.assertIsNone(d['check'])
                self.assertFalse(d['stress'])

    def test_hint(self):
        for k in ('no_hint','wrong_wear','unknown'):
            self.assertIsNone(run(k)['check'])

    def test_terms_and_identity(self):
        for mode in ('price','new_order','quantity','prior_qty','missing','replace','old_lost','terms','spent','overtaken'):
            with self.subTest(mode=mode):
                self.assertEqual(run(mode)['check']['status'],'not_reproduced')
        self.assertEqual(run('tie')['check']['status'],'boundary_tie')
        for mode in ('alias','changed_user'):
            d=run(mode)
            self.assertEqual(d['check']['status'],'binding_conflict')
            self.assertEqual(d['trial'],'order_binding_conflict')
            self.assertIsNone(d['stress'])

    def test_clock_and_visibility(self):
        for k,reason in [('overlap','tail_cache_overlap'),('cache','tail_clock_mismatch'),
                        ('missing_time','missing_tail_clock'),('remove_after','lost_before_tail')]:
            with self.subTest(k=k):self.assertEqual(run(k)['check']['status'],reason)
        a=run(delay=857)['check']
        self.assertEqual((a['span_ms'],a['status']),(29999,'fifth_in_both_and_single'))
        b=run(delay=858)['check']
        self.assertEqual((b['span_ms'],b['status']),(30006,'tail_over_30s'))
        self.assertNotIn('single',run(delay=1001)['B'])


def evidence():
    modes=('repeat_loss','only_single','unknown','tie','overtaken','replace','changed_user',
           'prior_qty','spent','terms','remove_after','cache','missing_time')
    def summary(a):
        return dict(trial=a['trial'],tail=a['B'][-1]=='single',status=(a['check'] or {}).get('status'))
    print(json.dumps(dict(synthetic=True,real_windows=0,control=run(enabled=False),positive=run(),
                          negative={k:summary(run(k)) for k in modes},
                          changes={k:run(k)['check']['continuity'] for k in ('C_ticket','C_account','C_price')},
                          limits={str(d):run(delay=d)['check'] for d in (857,858,1001)}),indent=2))


if __name__=='__main__':evidence()
