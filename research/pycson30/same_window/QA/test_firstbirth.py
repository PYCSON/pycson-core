"""Synthetic only: exact integer clock oracle plus full first-read fixtures."""
import contextlib,io,json,random,unittest
from functools import lru_cache
from unittest.mock import patch
import test_ready as base
import firstbirth as f

@lru_cache(None)
def run(mode,case='sparse',enabled=True):
    z=base.h.f.Series()
    with contextlib.redirect_stdout(io.StringIO()),patch.object(
            base.ready,'Gated',f.Observed if enabled else base.ready.Gated):
        try:return base.scenario(z,case,'event_'+mode)
        finally:z.doCleanups()

def result(*args):return run(*args)['first_birth']
def band(*args):return result(*args)['best_single_band']

def separate():
    stamps=[(3400+j*2000,3600+j*2000,3000+j*2000) for j in range(4)]
    pages=[]
    for j in range(4):
        times=[[3400]*4+[3800],[4200]*4+[3000],[4500]*5,[4700]*5][j]
        pages.append([(str(i),(t,t),100+i) for i,t in enumerate(times)])
    return f.evaluate(pages,stamps,f.paired.offset(stamps),3000)[0]

@lru_cache(None)
def oracle():
    rng=random.Random(291229)
    collision=0;cases=500;steps=0
    for q in range(cases):
        # Use one response near the beginning of an HTTP second and
        # another near the end to keep the exhaustive shift range small.
        stamps=[];pages=[]
        for j in range(4):
            d=10000+2000*j
            t=d+(rng.randrange(6) if j==0 else 999-rng.randrange(6) if j==1 else rng.randrange(1000))
            a=t-rng.randrange(1,6);b=t+rng.randrange(1,6)
            stamps.append((a,b,d))
            page=[]
            for k in range(8):
                l=rng.choice([t+rng.randint(-6,6),10000+rng.randint(-8,8),d-1000,d])
                h=l+(999 if l%1000==0 and rng.randrange(2) else 0)
                page.append((k if k<6 else rng.randrange(6),(l,h),100+k))
            pages.append(page)
        cut=10000+rng.randrange(-6,6)
        # No analytic bound used in the oracle. Enumerate feasible
        # response instants on every page for every candidate offset.
        valid={}
        for x in range(-24,25):
            choices=[[u+x for u in range(a,b+1) if d<=u+x<=d+999] for a,b,d in stamps]
            if all(choices):valid[x]=choices
        bounds=f.paired.offset(stamps)
        assert list(valid)==list(range(bounds[0],bounds[1]+1))
        steps+=len(valid)
        r,_=f.evaluate(pages,stamps,bounds,cut)
        cap=-1;best=None
        def fifth(groups):
            if min(map(len,groups))>=5:
                return min(sorted(m.values())[-5] for m in groups)
        for x,choices in valid.items():
            groups=[]
            for page,ts in zip(pages,choices):
                m={}
                for key,(l,h),_ in page:
                    possible=[min(h,t)-x-1 for t in ts if l<=t]
                    if possible:m[key]=max(m.get(key,-10**8),max(possible))
                groups.append(m)
            cap=max(cap,sum(min(5,sum(t>=cut for t in m.values())) for m in groups))
            hit=fifth(groups)
            if hit is not None:best=max(best if best is not None else hit,hit)
        assert cap==r['possible_seats']
        assert r['possible_margin_ms']==(best-cut if best is not None else None)
        certain=[]
        for j,page in enumerate(pages):
            m={}
            for key,(l,h),_ in page:
                if all(h<=min(ts[j]) for ts in valid.values()):
                    m[key]=max(m.get(key,-10**8),min(l-x-1 for x in valid))
            certain.append(m)
        limit=fifth(certain)
        assert r['robust_margin_ms']==(limit-cut if limit is not None else None)
        assert r['robust_depth']==[sum(t>=cut for t in m.values()) for m in certain]
        collision+=cap<sum(min(5,n) for n in r['separate_max_not_additive'])
    return dict(cases=cases,offsets=steps,separate_overcounts=collision)

class Birth(unittest.TestCase):
    def test_joint_offsets(self):
        self.assertEqual(oracle()['cases'],500)
        r=separate()
        self.assertEqual(r['separate_max_not_additive'],[5]*4)
        self.assertEqual(r['possible_seats'],19)
        self.assertEqual(r['possible_margin_ms'],-201)
    def test_decline_before_second(self):
        d=run('shortPage')
        self.assertEqual(d['stop_reason'],'no_common_five')
        self.assertEqual(d['paired_windows'],0)
        self.assertEqual(band('shortPage')['possible_seats'],19)
        z=result('beforeQuote','slowerFirst')
        self.assertFalse(z['locked_ten'])
        self.assertEqual(z['best_single_band']['robust_seats'],20)
        self.assertEqual(z['five_each_with_materials'],'excluded_for_dated_rows')
        self.assertEqual(run('beforeQuote','slowerFirst')['stop_reason'],'time_budget')
    def test_no_time_borrowing(self):
        self.assertEqual(result('nine','nine')['five_each_with_materials'],'clock_dependent')
        self.assertEqual(band('nine','nine')['robust_seats'],15)
        self.assertIsNone(result('nine','nine')['conditional_pressure_only'])
        self.assertLess(band('oldFirst')['possible_margin_ms'],0)
        self.assertEqual(result('beforeQuote')['five_each_with_materials'],'excluded_for_dated_rows')
        self.assertEqual(result('oneSecond')['five_each_with_materials'],'robust_time')
        self.assertEqual(band('good')['explicit_robust_depth'],[0]*4)
        self.assertEqual(band('mixed')['explicit_robust_depth'],[3]*4)
    def test_filters(self):
        for k in ('sameShop','firstFrozen','feeFirst','oldFirst'):
            self.assertLess(band(k)['possible_seats'],20)
        self.assertEqual(band('sameShop')['possible_seats'],16)
        self.assertEqual(band('newBatch')['robust_depth'],[6,6,6,5])
        self.assertEqual(run('lowFirst')['stop_reason'],'below_stage_even_relaxed')
        self.assertIsNone(result('lowFirst')['conditional_pressure_only'])
        self.assertTrue(result('good')['conditional_pressure_only']['pressure_stage'])
        self.assertEqual(result('good'),result('early'))
    def test_previous_fields_unchanged(self):
        for k,case in CASES:
            d=run(k,case).copy();z=d.pop('first_birth')
            self.assertIsNone(d['ev_usd'])
            self.assertFalse(z['added_samples'] or z['execution_verified'] or z['verified_buyers'])
            self.assertNotIn('maker_',json.dumps(z))
            self.assertNotIn('0000000000000000000000',json.dumps(z))
            self.assertEqual(d,run(k,case,False))

CASES=[(k,'sparse') for k in ('good','shortPage','firstFrozen','newBatch','sameShop','oldFirst',
       'oneSecond','beforeQuote','feeFirst','lowFirst','early','mixed')]+[
       ('nine','nine'),('beforeQuote','slowerFirst'),('nine','dLost'),('nine','withdrawFirst')]
if __name__=='__main__':
    print(json.dumps(dict(synthetic=True,real_windows_added=0,clock_check=oracle(),
        separate_pages_counterexample=separate(),samples=[
        dict(mode=k,material_case=t,stop=run(k,t).get('stop_reason') or run(k,t).get('follow',{}).get('stop_reason'),
             result=result(k,t)) for k,t in CASES]),sort_keys=True,indent=2))
