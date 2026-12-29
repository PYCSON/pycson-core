"""Only synthetic local loopback B/C/D. Compare the previous code with identical inputs."""
from pathlib import Path
from contextlib import redirect_stdout
from io import StringIO
import json,unittest
import ready_writer,follow

CASES=('keep','repeat','frozen','wear','cheap','costly','weak','rescue','twin','last')
def collect(writer,k):
    path=Path(__file__).resolve().parents[2]/'observer'/'fixtures'/writer/'journal316.py'
    with redirect_stdout(StringIO()):
        d,n=ready_writer.run(path,'cut_prefix_'+k)
    a=d.get('follow',{})
    plan=d.get('first_decision',{}).get('pressure_example',{})
    q=d['gate']['before_pages']
    prefix=q.get('prefix_bound',{})
    assert follow.present(d) and not d['execution_verified'] and d['ev_usd'] is None
    if d.get('stop_reason')=='prefix_bound':
        assert not d['paired_windows'] and 'first_decision' not in d
        assert d['exit_pages']==n==prefix['pages']
        assert not any(x in json.dumps(d) for x in ('"user"','"oid"','"profile"'))
    return dict(pages=n,stop=d.get('stop_reason') or a.get('stop_reason'),
        paired=d.get('paired_windows',0),cut_mills=plan.get('cut_saving_mills'),
        locked_mills=plan.get('face_mills'),stress=plan.get('pressure_stress_234_usd'),
        prefix=prefix,CD=a.get('exit_rechecks',0),first_ms=q.get('last_quote_lag_ms'))

def report():
    a,b=[{k:collect(w,k) for k in CASES} for w in ('legacy317','base327')]
    assert a==b
    return dict(synthetic=True,real_windows=0,ev_usd=None,cases=a,total_pages=sum(v['pages'] for v in a.values()))

if __name__=='__main__':
    print(json.dumps(report(),indent=2,sort_keys=True))

class PrefixTests(unittest.TestCase):
    def test_loopback(self):
        expected=json.loads(Path(__file__).with_name('prefix_result.json').read_bytes())
        result=report()
        self.assertEqual(result,expected['current'])
        old=expected['baseline']
        self.assertEqual((old['total_pages'],result['total_pages']),(64,51))
        for k,r in result['cases'].items():
            previous=old['cases'][k]
            if k in ('keep','last','rescue','twin'):
                self.assertEqual({**r,'prefix':{}},previous)
            else:
                self.assertEqual(previous['paired'],0)
                self.assertEqual(r['stop'],'prefix_bound')
                self.assertLess(r['pages'],4)
            self.assertEqual(r['CD'],previous['CD'])
        self.assertEqual(result['cases']['rescue']['CD'],2)
        self.assertEqual(result['cases']['twin']['paired'],0)
        self.assertEqual(result['cases']['rescue']['prefix'],result['cases']['twin']['prefix'])

    def test_payout_jumps(self):
        import prefixbound as p
        # The withdrawal reserve jumps a full yuan just after the boundary.
        found=0
        for bid in range(10140,10180):
            lower=p.v.payouts(bid)
            higher=p.v.payouts(bid+1)
            found+=higher<lower
            self.assertLessEqual(lower,higher+p.JUMP)
            self.assertLessEqual(lower,p.ceiling(bid+1))
        self.assertEqual(found,1)

    def test_adversarial_ladders(self):
        from random import Random
        from fractions import Fraction as F
        import prefixbound as p
        import ten
        rng=Random(301231)
        checked=0
        for g in range(1,10):
            for _ in range(120):
                face=rng.randrange(10000,95000)
                books=[]
                net=[]
                for i in range(4):
                    prices=sorted([rng.randrange(11500,65000) for _ in range(7)],reverse=True)
                    # Final filtering can remove a higher offer before ranking.
                    net.append(p.ceiling(prices[3]))
                    kept=sorted(rng.sample(prices,5),reverse=True)
                    books.append([(dict(user=j,fen=x),{}) for j,x in enumerate(kept)])
                result,third,_=ten.rate(books,g,face)
                if not result['controls_ok']:continue
                checked+=1
                for n in (2,3):
                    self.assertGreaterEqual(p.margin(net[:n],g,face),third)
                    self.assertGreaterEqual(p.margin(net[:n],g,face-1),third)
        self.assertGreater(checked,250)

    def test_lot_relaxation(self):
        from test_ten import row,combinations,F
        import prefixbound as p
        from dataclasses import replace
        lots=[row(i,i%2,2000+i,F(1,3),i<11) for i in range(13)]
        lots[2]=replace(lots[2],cut_mills=1)
        lo=p.floors(lots)
        for c in combinations(lots,10):
            if sum(r.base for r in c) in (8,9):
                self.assertLessEqual(lo[sum(r.family==0 for r in c)],sum(r.cost for r in c))

    def test_incomplete(self):
        from test_ten import row,F
        import prefixbound as p
        lots=[row(i,i%2,2000,F(1,3),i<9) for i in range(10)]
        page=dict(goods=p.exposure.G[0],stats=dict(unique_raw=0),diagnostic=dict(rows=[]))
        self.assertEqual(p.bound([page],lots,seconds=0)['reason'],'unknown')
        self.assertEqual(p.bound([page],lots)['reason'],'depth')
