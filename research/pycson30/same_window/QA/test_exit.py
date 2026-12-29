"""End to end synthetic data only. No historic or live markets."""
import contextlib,io,itertools,json,random,unittest
from copy import deepcopy
from fractions import Fraction as F
from functools import lru_cache
from unittest.mock import patch
from test_buyer import h,source
import exitproof as ep
import follow,ten,verify as v

CASES=('steady','changed','cheap','cheapOnce','feeEdge','atC','atD','between',
       'badFee','dupShop','invalidQuantity','alias','allFacts','noNull','switch','nine',
       'lowSecond','lowThird','lowFloor','tooHeavy')

def sample(k):
    return deepcopy(source('delta_life_exit_'+k))

@lru_cache(None)
def case(k):
    with contextlib.redirect_stdout(io.StringIO()),patch.object(h,'sample',return_value=sample(k)):
        return h.simulate(price=2730,arrivals=1 if k=='nine' else 2)

def result(k):
    return case(k)['follow']['conditional_exit']

def lane(k):
    return result(k)['direct']

def summary(k):
    d=case(k)
    a=d['follow']
    w=result(k);s=lane(k)
    plan=d['first_decision']['pressure_example']
    return dict(first_basis=d['first_decision']['basis'],plan=plan['support_plan'],
        mix=[plan['gallery'],plan['cs20']],locked_mills=plan['face_mills'],
        complete=w['complete'],stop=a['stop_reason'],cuts=s['cuts'],
        groups_only=[q['direct']['minimum_order_proofs_for_20'] for q in a['expiry_evidence']['cuts']],
        status=s['status'],minima=s['minimum_proofs'],all_stress=s['all_null_stress_every_read'],
        ceiling_exclusion=s['excluded_by_ceiling_at'],
        mapped_if_different=(w['mapped_if_different'] or {}).get('minimum_proofs'),
        substitutions=[q['postcheck']['substitutions'] for q in a['steps']],
        real_ev=d['ev_usd'],confirmed=d['confirmed_furnaces'])

def conflict():
    # B needs the nullable 540 bid to reach +1 after removing the leader.
    # C and D would require rejecting that same bid under the concentration rule.
    frames=[]
    for t in range(3):
        frame=[]
        for j in range(4):
            prices=([56000,55000]+[23000 if not t else 30000]*3+[54000]
                    if j==0 else [21900 if t else 23000]*5)
            frame.append([((i,i,i+1,'linked'),i+1,p,'same' if i==5 else None)
                          for i,p in enumerate(prices)])
        frames.append(frame)
    return frames


def brute(frames,g,cost):
    # Enumerate facts globally and apply original ten.rate directly. No DP,
    # weight conversion, upper bound, snapshot or pruning from exitproof.
    facts=sorted({(j,who,token) for frame in frames for j,page in enumerate(frame)
                  for who,_,_,token in page if token is not None})
    ids={z:i for i,z in enumerate(facts)}
    best=[None]*3
    ceiling=[[-float('inf')]*3 for _ in frames]
    for bits in range(1<<len(facts)):
        previous=[None]*4
        levels=[True]*3
        for t,frame in enumerate(frames):
            books=[]
            for j,page in enumerate(frame):
                groups={}
                now=set()
                for who,group,p,token in page:
                    if previous[j] is not None and who not in previous[j]:
                        continue
                    if token is not None and not (bits>>ids[j,who,token])&1:
                        continue
                    now.add(who)
                    groups[group]=max(groups.get(group,0),p)
                previous[j]=now
                books.append([({'user':group,'fen':p},None)
                              for group,p in sorted(groups.items(),key=lambda z:-z[1])])
            quote=ten.rate(books,g,cost)
            if not quote:
                levels=[False]*3
                continue
            q=quote[0]
            levels=[a and q[b] for a,b in zip(levels,('pressure_stage','pressure_line','pressure_line_stress'))]
            ceiling[t]=list(map(max,ceiling[t],q['pressure_stress_234_usd']))
        for i,passed in enumerate(levels):
            if passed and (best[i] is None or best[i]>bits.bit_count()):
                best[i]=bits.bit_count()
    return dict(zip(ep.LEVELS,best)),ceiling,1<<len(facts)


def random_frame(rng,n):
    frames=[[[] for _ in range(4)] for _ in range(n)]
    for j in range(4):
        for i in range(5):
            shop=1+i
            who=i,i,shop,'linked'
            for f in frames:
                fen=rng.choice([20000,20305,20306,22200,24000,26200,28800,31000])
                f[j].append((who,shop,fen,None))
        if rng.random()<.32:
            f=rng.choice(frames)
            f[j].pop()
    # Random overlap across the three cuts. A new account at C is not anchored.
    for i in range(rng.randint(1,7)):
        j=rng.randrange(4);a=rng.choice([0,1,4,5,6,7])
        shop=a+1 if a!=7 else 5
        who=a,a,shop,'linked'
        price=rng.choice([42100,80600,20305,20306,7120,99990,28600,25600])
        mask=rng.randrange(1,1<<n)
        for t,f in enumerate(frames):
            if mask>>t&1:
                f[j].append((who,shop,price,i))
    return frames


@lru_cache(None)
def oracle():
    rng=random.Random(8429)
    counts=[0,0,0]
    totals=0
    for i in range(108):
        n=1+(i//9)%3
        data=random_frame(rng,n)
        g=i%9+1;cost=rng.randint(24400,34300)
        answer=ep.lane(data,g,cost)
        expected,maximum,examined=brute(data,g,cost)
        assert expected==answer['minimum_proofs'],(i,expected,answer)
        for row,best in zip(answer['cuts'],maximum):
            up=row['ceiling'].get('stress_234_usd')
            if up is None:
                assert max(best)==-float('inf')
            else:
                assert all(x<=y for x,y in zip(best,up))
        for j,l in enumerate(ep.LEVELS):
            if expected[l] is not None:
                assert answer['excluded_by_ceiling_at'][l] is None
                counts[j]+=1
        totals+=examined
    return dict(seed=8429,books=108,subsets=totals,feasible_counts=counts)


class Exit(unittest.TestCase):
    def test_original_formula(self):
        self.assertEqual(oracle()['books'],108)
        self.assertGreater(oracle()['subsets'],1000)

    def test_economics_not_seats(self):
        for k,d,s in [('steady',4,4),('nine',4,4),('changed',12,12),
                      ('cheap',4,12),('cheapOnce',4,8),('allFacts',20,20),
                      ('noNull',0,0),('switch',4,4)]:
            a=summary(k)
            self.assertTrue(a['complete'])
            self.assertEqual(a['groups_only'][-1],d)
            self.assertEqual(a['minima'],dict(stage=d,line=s,stress=s))
        self.assertEqual(summary('nine')['plan'],'9+1')
        self.assertIn('核实 12 笔',follow.present(case('cheap')))

    def test_exclusion_and_prefixes(self):
        for k,label in [('atC','C'),('atD','D')]:
            s=summary(k)
            self.assertTrue(s['all_stress']==False and s['complete'])
            self.assertEqual(s['ceiling_exclusion']['stress'],label)
            self.assertIsNone(s['minima']['line'])
            self.assertEqual(s['minima']['stage'],8)
            self.assertEqual(case(k)['first_decision'],case('steady')['first_decision'])
        self.assertTrue(lane('atC')['cuts'][-1]['all_null_assumed']['pressure_line_stress'])
        self.assertEqual(lane('atD')['cuts'][:2],lane('steady')['cuts'][:2])
        self.assertEqual(lane('between')['minimum_proofs'],dict(stage=8,line=8,stress=None))
        for k,ranks in [('lowSecond',[2]),('lowThird',[3,4]),('atD',[4])]:
            self.assertEqual(lane(k)['cuts'][-1]['ceiling']['stress_failed_ranks'],ranks)
        self.assertIn('上限已排除',follow.present(case('between')))

    def test_conflicting_proof(self):
        w=conflict()
        a=ep.lane(w,5,29460)
        self.assertEqual([ep.lane([f],5,29460)['minimum_proofs']['stress'] for f in w],[1,0,0])
        self.assertEqual(a['minimum_proofs'],dict(stage=0,line=None,stress=None))
        self.assertEqual(a['minimum_proofs'],brute(w,5,29460)[0])
        self.assertFalse(a['cuts'][1]['all_null_assumed']['controls_ok'])
        self.assertIsNone(a['excluded_by_ceiling_at']['stress'])

    def test_rounded_cash_not_monotone(self):
        self.assertGreater(v.payouts(20305),v.payouts(20306))
        a=lane('feeEdge')
        self.assertFalse(a['all_null_stress_every_read'])
        self.assertEqual(a['minimum_proofs']['stress'],4)
        u=a['cuts'][0]
        self.assertEqual(u['all_null_assumed']['pressure_stress_234_usd'][-1],-.057444)
        self.assertEqual(u['ceiling']['stress_234_usd'][-1],.000489)
        self.assertFalse(u['ceiling']['stress_excluded'])

    def test_unverified_remains_unverified(self):
        for k in ('dupShop','invalidQuantity','alias'):
            a=lane(k)
            self.assertIn('depth',a['cuts'][-1]['ceiling']['blocks'])
            self.assertIsNone(a['minimum_proofs']['stage'])
        self.assertEqual(summary('alias')['mapped_if_different']['stress'],4)
        self.assertEqual(lane('badFee')['cuts'][-1]['max_depth'],[5]*4)
        self.assertEqual(lane('badFee')['minimum_proofs']['stress'],5)
        self.assertEqual(lane('lowFloor')['cuts'][-1]['ceiling']['blocks'],['minimum_payout'])
        self.assertFalse(lane('tooHeavy')['cuts'][-1]['all_null_assumed']['controls_ok'])
        self.assertIsNone(lane('tooHeavy')['minimum_proofs']['stress'])
        self.assertFalse(result('tooHeavy')['complete'])

    def test_privacy_and_no_promotion(self):
        for k in CASES:
            a=result(k)
            self.assertNotRegex(json.dumps(a),r'[0-9a-f]{32}|maker_|#trade_|synthshop_')
            self.assertFalse(a['used_for_selection'] or a['execution_verified'] or a['added_observations'])
            self.assertIsNone(a['real_ev_usd'])
            s=summary(k)
            self.assertIsNone(s['real_ev'])
            self.assertEqual(s['confirmed'],0)
            self.assertEqual(s['substitutions'],[0,0])
            for new,old in zip(lane(k)['cuts'],case(k)['follow']['account_trace']['cuts'],strict=True):
                self.assertEqual(new['explicit_only'],old['equal_only_pressure'])

    def test_cut_short_and_limited(self):
        q=ep.lane(conflict(),5,29460,budget=ep.Budget(work=0))
        self.assertIsNone(q['minimum_proofs'])
        self.assertEqual(q['status'],'search_incomplete')
        old=h.f.Series.observe
        def lost(self,i,q):
            if i==2:
                row=self.p.locked[-1]
                self.event(121200,row.key,'removed',row.cost,row.n)
            return old(self,i,q)
        with contextlib.redirect_stdout(io.StringIO()),patch.object(h,'sample',return_value=sample('steady')),patch.object(h.f.Series,'observe',lost):
            d=h.simulate(price=2730)
        r=d['follow']['conditional_exit']
        self.assertFalse(r['complete'])
        self.assertEqual(r['through'],'C')
        self.assertEqual(len(r['direct']['cuts']),2)
        self.assertEqual(ep.present(r),'')
        self.assertEqual(ep.close([{},{}],[],{})['status'],'missing_evidence')


if __name__=='__main__':
    a=conflict()
    print(json.dumps(dict(synthetic=True,new_windows=0,oracle=oracle(),
          fixed_order_counterexample=dict(per_cut_stress=[ep.lane([f],5,29460)['minimum_proofs']['stress']
                                              for f in a],combined=ep.lane(a,5,29460)),
          variants={k:summary(k) for k in CASES}),indent=2,sort_keys=True))
