"""Independent oracle and causal replay, synthetic only, no network."""
from fractions import Fraction as F
from itertools import combinations
from math import inf
from random import Random
from time import perf_counter
import unittest, json, struct
from unittest.mock import patch
import test_one as old
import test_pair as pair
from test_one import T
import ten,paired,verify as v,engine

def row(i,family,cost,x,stable=True,bucket=None):
    return ten.Lot(str(i),family,cost,x,stable,(family,bucket if bucket is not None else i),i,None,T,T,'B')

def book(p):
    return [[(dict(user=str(j),fen=q),{}) for j,q in enumerate(p)] for _ in range(4)]

class Exact(unittest.TestCase):
    def test_brute_oracle(self):
        rng=Random(417)
        compared=0;feasible=0
        for t in range(50):
            n=rng.randrange(10,15)
            pool=[row(i,rng.randrange(2),rng.randrange(100,7000),F(rng.randrange(1,89),100),
                 rng.randrange(5)!=0,i if i!=4 or t%2 else 1) for i in range(n)]
            f=ten.Finder(pool)
            lo=F(rng.randrange(28,50),100);hi=lo+F(rng.randrange(1,11),100)
            oracle={}
            for combo in combinations(pool,10):
                if len({r.bucket for r in combo})!=10:continue
                if not lo<=sum(r.wear for r in combo)/10<hi:continue
                for k in (8,9):
                    if sum(r.stable for r in combo)<k:continue
                    g=sum(not r.family for r in combo)
                    cost=sum(r.cost for r in combo)
                    oracle[g,k]=min(cost,oracle.get((g,k),inf))
            for g in range(1,10):
                for k in (8,9):
                    selected=f.minimum(g,lo,hi,inf,k)
                    self.assertEqual(sum(r.cost for r in selected) if selected else None,oracle.get((g,k)))
                    compared+=1;feasible+=bool(selected)
        self.assertGreater(feasible,15)
        print('ORACLE identical results',compared,'valid plans',feasible,'infeasible',compared-feasible,flush=True)
    def test_bounds_and_dedup(self):
        a=[row(i,i%2,100,F('.31'),i<8) for i in range(10)]
        self.assertTrue(ten.Finder(a).minimum(5,F('.31'),F('.32'),inf))
        self.assertIsNone(ten.Finder(a).minimum(5,F('.30'),F('.31'),inf))
        self.assertIsNone(ten.Finder(a).minimum(5,F('.31'),F('.32'),inf,9))
        a[-1]=row(9,1,100,F('.31'),True,1)
        self.assertIsNone(ten.Finder(a).minimum(5,F('.31'),F('.32'),inf))
    def test_must_pay_for_wear(self):
        a=[row(i,i%2,100,F('.30')) for i in range(10)]+[row(11,1,300,F('.45'),False)]
        c=ten.Finder(a).minimum(5,F('.301'),F('.32'),inf)
        self.assertEqual(sum(r.cost for r in c),1200)
    def test_no_false_elimination(self):
        rng=Random(28)
        for _ in range(50):
            p=sorted(rng.sample(range(8000,42000),7),reverse=True)
            ub=ten.upper(book(p),4,37123)
            for subset in combinations(p,5):
                model,third,stress=ten.rate(book(subset),4,37123)
                self.assertLessEqual(third,ub)
                self.assertLessEqual(stress,ub)
        self.assertGreater(v.payouts(10153),v.payouts(10154))
        print('PRICE BOUND 1050 subsets checked including buyer removal, rounding checked separately',flush=True)
    def test_timeout_not_reject(self):
        d,pick=ten.decide([],[],T,seconds=0)
        self.assertEqual(d['status'],'undecided')
        self.assertIsNone(pick)
    def test_price_stress(self):
        p=book([30000,29900,29800,29700,29600])
        r,_,_=ten.rate(p,5,33000)
        self.assertTrue(r['pressure_line_stress'])
        self.assertFalse(r['receipt_verified'])
        for x,y in zip(r['pressure_234_usd'],r['pressure_stress_234_usd']):
            self.assertAlmostEqual(x-y,float((33*F('1.039')+F('.35'))*v.CARRY/100),5)
    def test_stage_kept(self):
        p=book([30000,29900,29800,29700,29600])
        x=(v.payouts(29700)+F('.50'))/v.CARRY
        mills=int((x-F('.35'))/F('1.039')*1000)
        a=[row(i,i%2,mills//10,F('.35')) for i in range(10)]
        d,pick=ten.decide(a,[(F('.31'),F('.4'),p)],T)
        self.assertEqual(d['status'],'recheck')
        self.assertTrue(d['pressure_example']['pressure_stage'])
        self.assertFalse(d['pressure_example']['pressure_line'])
    def test_large_pool_speed(self):
        rng=Random(77)
        for n in [60,220,850]:
            a=[row(i,i%2,rng.randrange(2500,8000),F(31000+rng.randrange(9000),100000),i%6!=0) for i in range(n)]
            start=perf_counter()
            d,pick=ten.decide(a,[(F('.301'),F('.5'),book([23000,22000,21000,20000,19000]))],T)
            ms=(perf_counter()-start)*1000
            self.assertTrue(d['complete'])
            print('BENCH synthetic, easy wear, n',n,'nine ratios ms',round(ms,2),'visited',d['visited'],flush=True)

class Signals(unittest.TestCase):
    frame=old.Test.frame
    traffic=old.Test.traffic
    ready=old.Test.ready
    setUp=pair.Collector.setUp
    def event(self,t,key,kind,mills=3000,name=1,wear=None):
        i=self.writer.execute('select count(*) from tape').fetchone()[0]
        self.writer.execute("insert into tape values(1,?,?,?,?,?,?,?,'instant',NULL)",(T+t,i,bytes.fromhex(key),name,kind,mills,wear))
        self.writer.commit()
    def test_reject_before_second(self):
        for i in range(12):
            self.event(2000,format(i,'032x'),'update',7900,i//6+1)
        self.assertFalse(self.p.first(pair.fixture(T+500))['again'])
        data=json.loads(self.p.output.read_bytes())
        self.assertEqual(data['stop_reason'],'below_stage_even_relaxed')
        self.assertLess(data['first_decision']['optimistic_third_upper_usd'],-1)
        self.assertIsNone(data['ev_usd'])
    def test_actual_new_only_until_cut(self):
        for i in range(4):self.event(2000,format(i,'032x'),'removed')
        self.event(3000,'a'*32,'new',1400,1,.418)
        self.event(3700,'b'*32,'new',1300,1,.429)
        # Later cheap listing must never be used in the first decision.
        self.event(4501,'c'*32,'new',10,1,.433)
        self.assertTrue(self.p.first(pair.fixture(T+500))['again'])
        a=self.p.ten['pressure_example']
        self.assertEqual((a['face_mills'],a['retained'],a['support_plan']),(26700,8,'8+2'))
        self.assertTrue(a['has_one_or_two_supplements'])
        self.assertEqual(a['shortest_observed_ms'],750)
        self.assertNotIn('c'*32,[x.key for x in self.p.locked])
        self.ready();self.p.finish(pair.fixture(T+7100))
        saved=self.p.output.read_text(encoding='utf8')
        self.assertNotIn('a'*32,saved)
        d=json.loads(saved)
        self.assertEqual(d['original_ten_check']['not_invalidated'],10)
        self.assertEqual(d['original_ten_check']['replaced_materials'],0)
        self.assertFalse(d['execution_verified'])
    def test_reprice_new_leader_same_ten(self):
        self.assertTrue(self.p.first(pair.fixture(T+500))['again'])
        self.ready()
        d=pair.fixture(T+7100)
        for p in d['record']['pages']:
            r=p['diagnostic']['rows']
            r[0]['user']=format(p['goods']+1000000,'032x');r[0]['oid']=format(p['goods'],'032x')
            p['paired'][0]['profile']=format(p['goods']+2000000,'032x')
            r[3]['fen']-=40
        self.p.finish(d)
        y=json.loads(self.p.output.read_bytes())
        self.assertFalse(y['exit_observation']['original_fallbacks_seen_twice'])
        self.assertTrue(y['joint_observed_depth'])
        x=y['original_ten_check']
        self.assertEqual(x['not_invalidated'],10)
        self.assertLess(x['reads'][1]['pressure']['pressure_234_usd'][1],x['reads'][0]['pressure']['pressure_234_usd'][1])
        self.assertFalse(x['reads'][1]['top5_fields_complete'])
        self.assertFalse(y['execution_verified'])
    def test_rise_and_recovery_must_not_rescue(self):
        self.p.first(pair.fixture(T+500));one=self.p.locked[0]
        self.event(7600,one.key,'update',3001,one.n)
        self.event(8100,one.key,'update',900,one.n)
        self.ready();self.p.finish(pair.fixture(T+7100))
        d=json.loads(self.p.output.read_bytes())
        self.assertEqual(d['original_ten_check']['causes'],{'price_rose':1})
        self.assertEqual(d['original_ten_check']['not_invalidated'],9)
        self.assertFalse(d['joint_observed_depth'])
        self.assertNotIn('reads',d['original_ten_check'])
    def test_unseen_update_or_incomplete_new(self):
        for i in range(4):self.event(2000,format(i,'032x'),'removed')
        self.event(3000,'a'*32,'update',100,1,.418)
        self.event(3700,'b'*32,'new',100,1,None)
        self.assertFalse(self.p.first(pair.fixture(T+500))['again'])
        self.assertEqual(self.p.ten['materials']['tape_only_fills'],0)
