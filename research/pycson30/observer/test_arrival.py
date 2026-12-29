"""Synthetic transport only. Full discovery, quote checks, journal and desktop."""
import json, unittest
from unittest.mock import patch
import test_cut_scope, test_refresh, waxrefresh


class Arrival(test_refresh.Case):
    def observe(self,mode,n,elapsed):
        if n==1 and mode!='other':self.elapsed=elapsed

    def indices(self,n):
        k=self.kind
        if k in ('alternative','cheap_old','cheaper_C'):
            return [*range(9),10] if not n else range(11)
        if not n:
            if k=='collision':return range(10)
            if k=='incidental':return range(10)
            if k in ('pair','mixed_three'):return range(8)
            if k=='three':return range(7)
            return range(9)
        if k=='collision':return [*range(9),10]
        if k=='incidental':return range(11)
        if k=='replace_C' and n>=2:return [*range(9),10]
        return range(10)

    def item(self,row,n,k,count):
        if k==10 and self.kind=='alternative':row['price']=9000
        if k==10 and self.kind=='cheap_old':row['price']=3100
        if k==10 and self.kind=='cheaper_C':row['price']=9000 if n<2 else 1000
        if k==9 and self.kind=='cheaper_C' and n==2:row['price']=3100
        if k==8 and not n and self.kind=='mixed':row['price']=9000
        if k==7 and not n and self.kind=='mixed_three':row['price']=9000
        if k==9 and not n and self.kind=='incidental':row['price']=9000
        if k==10 and self.kind=='incidental':row['price']=17000
        if k==10 and self.kind=='collision':row['float']=.16009
        if k==9 and self.kind=='duplicate_item':row['float']=.16008
        if k==9 and self.kind=='expensive_new':row['price']=15000
        if k==9 and self.kind=='rises' and n==1 and count>=5:row['price']+=1
        if k==9 and self.kind=='late_price' and n==3:row['price']+=1
        return row


def simulate(kind='one',delay=600,baseline=False):
    obj=Arrival(kind)
    old=waxrefresh.request
    def gate(feed,page):
        if baseline and feed.prev_prices and feed.cur_prices.keys()-feed.prev_prices.keys():
            return False
        return old(feed,page)
    with patch.object(waxrefresh,'request',gate):
        d=test_cut_scope.run('flat',delay,desktop=True,scenario=obj)
    r=obj.report
    m=r.get('mix_lock')
    return dict(B_transport_ms=obj.elapsed,B_requests=d['calls'][1],B=r.get('refresh',{}).get('accepted'),
                B_failure=r.get('refresh',{}).get('failure'),mix=m,
                depth=r.get('six_read_depth'),status=d['result'],original=d['orig'],
                six_read=d['six_read'],substitutions=r['substitutions'],execution=d['execution'])


class TestArrival(unittest.TestCase):
    def test_comparison(self):
        old=simulate('alternative',baseline=True)
        new=simulate('alternative')
        self.assertEqual((old['B_transport_ms'],new['B_transport_ms']),(32800,28200))
        self.assertEqual(len(old['B_requests']),8)
        self.assertIsNone(old['mix'])
        self.assertFalse(old['six_read'])
        self.assertEqual(new['B_requests'],['bulk','check','group','group2','own','mid','group3'])
        self.assertTrue(new['six_read'])
        # Even a faster connection cannot make the old singleton a named pair.
        self.assertFalse(simulate('alternative',200,True)['six_read'])

    def test_roles(self):
        for k,role in [('one',(9,0,1)),('pair',(8,0,2)),('mixed',(8,1,1)),('incidental',(9,1,0))]:
            d=simulate(k)
            m=d['mix']
            self.assertEqual((m['held'],m['cuts'],m['new_to_B']),role)
            self.assertTrue(d['B'] and d['six_read'])
            self.assertEqual(d['depth'],[5]*4)
            self.assertEqual(d['original'],[10]*3)
            self.assertEqual(m['spans_ms'],[28200,23600,23600])
            self.assertFalse(d['execution'] or d['substitutions'])

    def test_unusable(self):
        for kind in ('three','mixed_three','collision','duplicate_item','expensive_new'):
            r=simulate(kind)
            self.assertIsNone(r['mix'],kind)
            self.assertFalse(r['B'] or r['six_read'])
            self.assertNotIn('group3',r['B_requests'])

    def test_bound(self):
        d=simulate('alternative')['mix']
        upper=d['retained_only']
        self.assertEqual(upper['third_max_usd'],-2.507521)
        self.assertTrue(upper['stage_excluded'])
        self.assertEqual(d['B']['net234'][1],3.738434)
        self.assertFalse(simulate('cheap_old')['mix']['retained_only']['stage_excluded'])
        self.assertEqual(simulate()['mix']['retained_only']['status'],'no_retained_mix')

    def test_bound_against_enumeration(self):
        from itertools import combinations
        from types import SimpleNamespace
        import waxarrival, waxscan as w
        # 66 distinct retained subsets. Include a duplicate bid per product.
        lots=[SimpleNamespace(family=i%2,cost=2500+100*i) for i in range(12)]
        rows=[(j,seat%5,seat,41000+2000*j-seat*1000,w.BASE,True)
              for j in range(4) for seat in range(6)]
        bound=waxarrival.retained_bound(lots,rows)
        books=w.ladder(rows,w.BASE[0])
        values=[w.calc(books,sum(x.family==0 for x in choice),
                       sum(x.cost for x in choice))['net234'][1]
                for choice in combinations(lots,10)]
        self.assertEqual(bound['mixes'],3)
        self.assertEqual(bound['third_max_usd'],max(values))
        self.assertEqual(bound['stage_excluded'],max(values)<-1)

    def test_no_rescue(self):
        for k in ('replace_C','late_price','cheaper_C'):
            d=simulate(k)
            self.assertEqual(d['status'],'original_lost')
            self.assertEqual(d['substitutions'],0)
            self.assertFalse(d['six_read'])
        d=simulate('cheaper_C')
        self.assertEqual(d['original'],[10,9])
        self.assertEqual(d['mix']['retained_only'],simulate('alternative')['mix']['retained_only'])
        self.assertEqual(simulate('rises')['B_failure'],'mid_original_unverified')
        self.assertEqual(simulate('lost')['B_failure'],'no_ten')

    def test_orders(self):
        for k in ('persistent','swap_between_reads','duplicate','self','drift','qty','terms','late_null'):
            d=simulate(k)
            self.assertFalse(d['B'] or d['six_read'],k)
        self.assertEqual(simulate('D_swap')['depth'],[5,5,5,4])

    def test_deadline(self):
        self.assertTrue(simulate('one',857)['six_read'])
        self.assertEqual(simulate('one',858)['status'],'cut_over_30s')


if __name__=='__main__':
    cases={k:simulate(k) for k in ('one','pair','mixed','incidental','alternative','cheap_old',
            'cheaper_C','persistent','swap_between_reads','collision','rises','D_swap')}
    cases['previous']=simulate('alternative',baseline=True)
    print(json.dumps(dict(synthetic=True,market_windows_added=0,transport_ms_per_request=600,
                          cases=cases),sort_keys=True,indent=2))
