"""Synthetic only. Both SQLite writers replay the SAME panel scenarios."""
from contextlib import redirect_stdout
from fractions import Fraction as F
from io import StringIO
from itertools import combinations
from pathlib import Path
from random import Random
import json,unittest
import ready_writer,follow,depthloss as dl
from test_ten import row

CASES=('absent','repeat','frozenBlank','zero','feeGap','expires','shapes','conflict','outside','fourth','keep')
def collect(writer,k):
    path=Path(__file__).resolve().parents[2]/'observer'/'fixtures'/writer/'journal316.py'
    with redirect_stdout(StringIO()):
        d,n=ready_writer.run(path,'cut_prefix_'+k)
    assert not d['execution_verified'] and not d['confirmed_furnaces'] and d['ev_usd'] is None
    if k=='keep':
        assert 'depth_loss' not in d and d['follow']['stop_reason']=='D_observed' and n==16
        return dict(pages=n,stop='D_observed')
    z=d['depth_loss']
    assert '零缺口' in follow.present(d) and z['status']=='bounded'
    assert not d['paired_windows'] and z['unread']==4-n and not z['selection']
    assert z['added_windows']==z['confirmed_buyers']==0 and z['net_ev'] is None
    assert not any(tag in json.dumps(z) for tag in ('"user"','"oid"','"profile"','"price"','"fen"'))
    assert d['stop_reason']==('no_common_five' if k=='fourth' else 'prefix_bound')
    assert len(z['clock']['request_response_ms'])==n and z['clock']['common_offset_ms']
    return dict(pages=n,stop=d['stop_reason'],trace=z['pages'],gaps=z['gaps'],clock=z['clock'])

def report():
    a,b=[{k:collect(w,k) for k in CASES} for w in ('legacy317','base327')]
    assert a==b
    return dict(synthetic=True,real_windows=0,ev_usd=None,cases=a)

def page(j,specs):
    rows=[];meta=[]
    for i,(u,cond) in enumerate(specs):
        rows.append(dict(oid=str(i),user=u,link='linked' if u else 'no_uid',
            uid_shape='valid' if u else 'null',fen=20000,active=True,order_type='text',
            created=['integer','s','past'],expiry=['integer','s','future'],time_ok=True,
            num=['integer',1],real=['integer',0],frozen=['integer',0],cond=cond))
        meta.append(dict(fee='nominal',pay=True,cool=True))
    return dict(goods=dl.exposure.G[j],diagnostic=dict(rows=rows),paired=meta)

NONE=['none',None]
def pool(x):
    return [row(i,i%2,1234,x,i<9) for i in range(10)]

class DepthLoss(unittest.TestCase):
    def test_chain(self):
        r=report()
        self.assertEqual(r,json.loads(Path(__file__).with_name('depthloss_result.json').read_bytes()))
        a=r['cases']
        for k,gaps in dict(absent=[1,0,0,0,1],repeat=[1]*5,frozenBlank=[1]*5,
                          zero=[1,0,1,1,1],feeGap=[1,0,0,1,1],expires=[1,0,0,1,1],
                          conflict=[5]*5,outside=[6,5,5,5,6],fourth=[1,0,0,0,1]).items():
            self.assertEqual([a[k]['gaps'][s]['pool_gap'] for s in dl.LANES],gaps)
        self.assertEqual(a['conflict']['gaps']['known']['wear_conflict'],5)
        self.assertEqual(a['outside']['gaps']['identity_ceiling']['material_penalty'],5)
        self.assertEqual(a['repeat']['trace'][0]['repeated_named_rows'],2)
        self.assertEqual(a['shapes']['trace'][0]['raw'],dict.fromkeys(dl.SHAPES,1))
        self.assertEqual(a['frozenBlank']['trace'][0]['filtered']['null'],0)
        self.assertEqual(a['zero']['trace'][0]['filtered_zero_residual'],2)

    def test_ambiguous_and_repeated_order(self):
        p=page(0,[(None,NONE)]*2)
        a,b=p['diagnostic']['rows']
        a['oid']=b['oid']
        lots=pool(F('.4'))
        z=dl.measure([p],lots)
        self.assertEqual(z['gaps']['identity_ceiling']['pool_gap'],4)
        b.update(user='u',uid_shape='valid')
        with self.assertRaises(ValueError):dl.measure([p],lots)

    def test_unknown_not_zero(self):
        p=page(0,[])
        for lots,budget,expected in [(pool(F('.4')),0,'unknown_timeout'),(pool(F('.4'))[:9],1,'no_material_witness')]:
            z=dl.measure([p],lots,budget)
            self.assertEqual(z['status'],expected)
            self.assertNotIn('gaps',z)

    def test_conflicting_dates(self):
        from types import SimpleNamespace
        pages=[dict(stamp=[100,120,0]),dict(stamp=[300,350,3000])]
        session=SimpleNamespace(pool=(pool(F('.4')),{}),left={'pages':pages},release=0,deadline=30000)
        d=dict(stop_reason='no_common_five')
        dl.attach(session,d)
        self.assertEqual(d['depth_loss']['status'],'unknown_clock')
        self.assertNotIn('gaps',d['depth_loss'])
        session.locked=pool(F('.4'))
        d=dict(stop_reason='no_ten')
        dl.attach(session,d)
        self.assertNotIn('depth_loss',d)

    def test_oracle(self):
        # Enumerate physical ten-tuples directly, no wear cell or finder reuse.
        rng=Random(92563)
        domain=dl.bands.bounds(dl.exposure.PR)
        transforms=dl.bands.mapping(dl.exposure.PR)
        trials=0
        for _ in range(40):
            lots=[row(i,i%2,1700,F(rng.randrange(27,49),100),i<10,
                      0 if i==2 else i) for i in range(13)]
            means={sum(t.wear for t in a)/10 for a in combinations(lots,10)
                   if 8<=sum(t.base for t in a)<=9 and len({t.bucket for t in a})==10}
            means={x for x in means if domain[0]<=x<domain[1]}
            if not means:continue
            pages=[]
            for j in range(4):
                specs=[(rng.choice(['a','b','c','d','e','f',None]),
                        rng.choice([NONE,['wear',[0.15,0.27]],['wear',[0.24,0.37]]])) for _ in range(9)]
                pages.append(page(j,specs))
            def gap(x,relax):
                total=0
                for p in pages:
                    a,m=transforms[p['goods']]
                    wear=a+m*x
                    ids=set()
                    for t in p['diagnostic']['rows']:
                        span=t['cond'][1]
                        if span and not F(str(span[0]))+dl.bands.v.GUARD<=wear<F(str(span[1]))-dl.bands.v.GUARD:continue
                        if t['user']:ids.add(t['user'])
                        elif relax:ids.add(('unknown',t['oid']))
                    total+=max(0,5-len(ids))
                return total
            z=dl.measure(pages,lots,2)['gaps']
            for name,relax in [('known',False),('identity_ceiling',True)]:
                g=z[name]
                self.assertEqual(g['pool_gap'],min(gap(x,relax) for x in means))
                self.assertLessEqual(g['separate_gap'],g['shared_gap'])
                self.assertLessEqual(g['shared_gap'],g['pool_gap'])
                self.assertGreaterEqual(g['joint_extra'],0)
            trials+=1
        self.assertEqual(trials,40)

if __name__=='__main__':print(json.dumps(report(),indent=2,sort_keys=True))
