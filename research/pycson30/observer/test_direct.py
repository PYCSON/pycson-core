"""First complete book vs initially deficient book. Synthetic only."""
import itertools, json, unittest
from unittest.mock import patch
import test_arrival, test_cut_scope, waxscan


class Direct(test_arrival.Arrival):
    mixed=('exit_loss','late_cheaper','mid_lost','C_lost','two_cuts','D_lost',
           'moving','prefer_new','unprofitable','cheap_alternative')
    def book(self,t,rows,n,mode):
        if self.kind=='moving' and n and mode in ('group','group2'):
            for row in rows:row['price']-=200*(2*(n-1)+(mode=='group2'))
        if n==1 and mode=='group2' and self.kind=='exit_loss':
            rows[-1]['by']=None
        if n==1 and mode=='group2' and self.kind=='late_cheaper':
            for row in rows:row['price']-=10000

    def indices(self,n):
        if isinstance(self.kind,tuple):return range(10 if not n else 12)
        if self.kind in self.mixed:
            return range(10 if not n else 11)
        return super().indices(n)

    def item(self,row,n,k,count):
        if isinstance(self.kind,tuple):
            if k>=8:row['price']=9000 if not n else self.kind[k-8]
            return row
        if self.kind in self.mixed:
            if k==9 and not n:row['price']=9000
            if k==8 and not n and self.kind=='two_cuts':row['price']=9000
            if k==10:row['price']=17000
            if self.kind=='moving' and k==10:row['price']=7300
            if self.kind=='prefer_new':
                if k==10:row['price']=1800
                if k==9 and n:row['price']=4600
            if self.kind=='unprofitable':row['price']+=1300
            if self.kind=='cheap_alternative' and n==2:
                if k==9:row['price']=3100
                if k==10:row['price']=1000
            if k==9 and ((n==1 and self.kind=='mid_lost' and count>=4) or
                        (n==2 and self.kind=='C_lost') or (n==3 and self.kind=='D_lost')):
                row['price']+=1
            return row
        return super().item(row,n,k,count)


def run(kind='incidental',delay=600,previous=False):
    obj=Direct(kind)
    desktop=waxscan.DesktopTrack
    def old(self,db,pin,t,pool,rows):
        picked=waxscan.Track._select(self,db,pin,t,pool,rows)
        if picked or 'subset_indices' in t:return picked
        import waxcut
        return waxcut.live_select(db,pin,pool,rows,self.report)
    with patch.object(desktop,'_select',old if previous else desktop._select):
        d=test_cut_scope.run('flat',delay,desktop=True,scenario=obj)
    r=obj.report
    first=r.get('first',{})
    steps=r['steps']
    model=steps[0].get('first_only') if steps else None
    return dict(B_transport_ms=obj.elapsed,B_requests=d['calls'][1],
        face_mills=first.get('face_mills'),first_seq=first.get('bid_seq'),
        B_net=model and model['net234'],B_stress=model and model['stress234'],
        screen=r.get('direct_screen'),mix=r.get('mix_lock'),
        accounts=r.get('six_read_depth'),
        six_stress=[a['stress234'] for a in (r.get('common_exit') or {}).get('checks',[])
                    if not a['view'].endswith('_pair')],
        original=d['orig'],same_order=d['six_read'],
        status=d['result'],skips=r['skips'],substitutions=r['substitutions'],
        actual=r['execution_verified'])


def oracle():
    # Eight fixed base items, two repricings, two arrivals, all eligible at
    # the same wear. Identical exit curves, thus least cost wins exactly.
    cases=0
    hist=[0]*3
    for prices in itertools.permutations((2000,2500,3200,3600)):
        eligible=list(itertools.combinations(range(4),2))
        pair=min(eligible,key=lambda pair:sum(prices[i] for i in pair))
        expected=sum(i>=2 for i in pair)
        d=run(prices)
        assert d['face_mills']==24000+sum(prices[i] for i in pair)
        assert d['mix']['held']==8 and d['mix']['new_to_B']==expected
        assert d['mix']['cuts']==2-expected and d['six_stress'] and d['same_order']
        hist[expected]+=1
        cases+=1
    return dict(permutations=cases,eligible_baskets_per_permutation=6,wins_by_arrival_count=hist)


class TestDirect(unittest.TestCase):
    def test_moving(self):
        old=run('moving',previous=True)
        new=run('moving')
        self.assertEqual((old['face_mills'],new['face_mills']),(34300,30000))
        self.assertEqual(new['B_requests'],old['B_requests'])
        self.assertEqual(new['B_transport_ms'],23600)
        self.assertEqual(old['B_net'][1],-.737834)
        self.assertFalse(old['same_order'])
        self.assertTrue(new['same_order'])
        self.assertEqual(new['mix']['spans_ms'],[23600]*3)
        self.assertEqual(new['accounts'],[5]*4)
        self.assertEqual(new['original'],[10]*3)
        self.assertEqual(len({x[1] for x in new['six_stress']}),6)
        self.assertEqual(new['six_stress'][-1],[3.42263,2.515155,1.607681])
        self.assertFalse(new['actual'])

    def test_no_preference(self):
        for k,role in [('incidental',(9,1,0)),('two_cuts',(8,2,0)),
                       ('mixed',(8,1,1)),('prefer_new',(9,0,1))]:
            r=run(k)
            self.assertTrue(r['same_order'])
            self.assertEqual(tuple(r['mix'][j] for j in ('held','cuts','new_to_B')),role)
        self.assertEqual(run('unprofitable')['screen']['rejection'],'below_stage')

    def test_no_false_positive(self):
        for name,cause in [('mixed_three','fewer_than_eight_base'),('collision','insufficient_distinct_material')]:
            self.assertTrue(run(name,previous=True)['same_order'])
            r=run(name)
            self.assertFalse(r['same_order'])
            self.assertIsNone(r['first_seq'])
            self.assertEqual(r['screen']['rejection'],cause)

    def test_no_future(self):
        first=run('incidental')
        for name,status in [('exit_loss','same_order_depth_short'),('C_lost','original_lost'),
                            ('mid_lost','mid_original_unverified'),('D_lost','original_lost'),
                            ('cheap_alternative','original_lost'),('late_cheaper','D_observed')]:
            d=run(name)
            for key in ('face_mills','first_seq','screen','B_net','B_stress'):
                self.assertEqual(d[key],first[key],name)
            self.assertEqual(d['status'],status)
            self.assertFalse(d['substitutions'] or d['same_order'])

    def test_all_price_assignments(self):
        self.assertEqual(oracle()['wins_by_arrival_count'],[4,16,4])

    def test_time(self):
        self.assertEqual(run(delay=1666)['mix']['spans_ms'],[29996]*3)
        over=run(delay=1667)
        self.assertEqual(over['status'],'cut_over_30s')
        self.assertFalse(over['same_order'])


if __name__=='__main__':
    cases={k:dict(previous=run(k,previous=True),current=run(k))
           for k in ('moving','mixed_three','collision','prefer_new','cheap_alternative')}
    print(json.dumps(dict(synthetic=True,real_windows=0,oracle=oracle(),cases=cases),
                     indent=2,sort_keys=True))
