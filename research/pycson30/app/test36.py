"""Small exhaustive oracles, historical input fixtures and mocked network, never uses an API key."""
from window36 import *
from view import analyse,page
import ledger36 as radar
from shock import optimize,UNIT,material
from itertools import combinations
from unittest.mock import patch
import random, unittest
class Clock:
    def __init__(self):self.t=0
    def wait(self,s):self.t+=s;return False
    def is_set(self):return False
def fixtures(n=1):
    s=load(ROOT/'con.gz');s.update(format='PYCSON34',mode='pilot',fixed={});i=0
    for b in s['books'].values():
        for z in b['orders']+b['unknown_quotes']:i+=1;z['tag']=i
    out=[]
    for j in range(n):
        u=deepcopy(s)
        for k in ['utc','end']:u[k]=(stamp(u[k])+timedelta(minutes=12*j)).isoformat()
        out.append(u)
    return dict(format='PYCSON34_WATCH',mode='pilot',samples=out)
class Checks(unittest.TestCase):
    def test_integer_robustness(self):
        rng=random.Random(3403)
        for trial in range(55):
            xs=list(range(14));w=[rng.randrange(100)for _ in xs];c=[i%5 for i in xs]
            v=[rng.randrange(-8,18)*UNIT//100 for _ in xs];p={k:rng.randrange(1,17)*UNIT//10000 for k in range(5)}
            l=rng.randint(290,605);h=l+rng.randint(1,90)
            for rho in (25,100):
                best=max([0]+[sum(v[i]for i in r)-rho*max(p[k]*j for k,j in Counter(c[i]for i in r).items())for r in combinations(xs,10)if l<=sum(w[i]for i in r)<=h])
                y=optimize((xs,c,w,v,p,100,l,h,{}),rho,0,3000)
                self.assertEqual((y[0],y[2]),(best,best))
    def test_curve(self):
        f=fixtures(2);h=analyse(f)
        self.assertEqual(h[0]['switch']['threshold'],522)
        self.assertEqual(h[0]['switch']['segments'][-1]['low'],549)
        self.assertAlmostEqual(h[0]['top']['combined'],.002652,places=6)
        self.assertIsNotNone(h[1]['confirm']);self.assertEqual(h[1]['excluded'],10)
        self.assertIn('0.522',page(h))
    def test_legacy(self):
        for k in ('old','new'):
            s=load(ROOT/(k+'.gz'))
            f=dict(format='PYCSON32_WATCH',mode='mil',samples=[s])
            with patch.object(collector,'request_once',side_effect=RuntimeError())as api:
                h=analyse(f);self.assertIsNone(h[0]['choice']);self.assertIn('未筛到',page(h));api.assert_not_called()
        s=fixtures()['samples'][0]
        s.update(format='PYCSON33',mode='wide',frame={'d':{}},books={k:dict(orders=[],unknown_quotes=[])for k in CONFIG['wide']['books']})
        a=analyse(dict(format='PYCSON33_WATCH',mode='wide',samples=[s]))
        self.assertEqual(a[0]['pool'],0)
    def test_no_crossing(self):
        f=fixtures(2);f['samples'].reverse()
        with self.assertRaises(ValueError):session(f)
        f=fixtures(2);f['samples'][1]['frame']['d']['1279946'][2]='0.1625'
        with self.assertRaises(ValueError):session(f)
    def test_limits(self):
        with tempfile.TemporaryDirectory()as d,patch.object(collector,'request_once',side_effect=collector.Limited())as req:
            ev=[];worker('FAKE_KEY',3,Path(d),Clock(),lambda *v:ev.append(v))
            self.assertEqual(req.call_count,3);self.assertFalse(list(Path(d).glob('*.json')))
            self.assertIn('HTTP_429',str(ev));self.assertNotIn('FAKE_KEY',str(ev))
    def test_sampler(self):
        t=Clock();s=fixtures()['samples'][0];watch=CONFIG['scout']['d'];count=[]
        def record(i):
            p,n,w,*_=watch[i]
            return dict(name=n,price=p,item_id=i,delivery='regular',float=float(w))
        def fake(key,params=None,ids=None,lookup=None):
            if ids is not None:return [record(i)for i in ids]
            if lookup is not None:
                count.append(lookup);return [record(i)for i,x in watch.items() if x[1]==lookup][:50]
            if params.get('own'):return []
            ar=[dict(id=x['tag'],name=n,price=x['price'],by=None,game='csgo',filters=x['filters'],amount=x['remaining'],filled=0)for n in params['name'] if n in s['books'] for x in s['books'][n]['orders']+s['books'][n]['unknown_quotes']]
            return ar[params['skip']:params['skip']+100]
        with tempfile.TemporaryDirectory()as tmp,patch.object(time,'monotonic',lambda:t.t),patch.object(collector,'request_once',fake):
            ev=[];worker('FAKE_KEY',3,Path(tmp),t,lambda *v:ev.append(v))
            self.assertEqual(len(count),34);self.assertIn('核验完成',str(ev[-4:]))
            path=next(Path(tmp).glob('check36_radar*.json'));f=read(path);u=f['samples'][0]
            self.assertEqual(len(u['frame']['d']),1666)
            self.assertEqual(len(u['books']),106)
            self.assertNotIn('FAKE_KEY',str(f)+str(ev)+path.with_suffix('.html').read_text(encoding='utf8'))
    def test_allocations(self):
        from front35 import cheap
        rng=random.Random(3531)
        for _ in range(220):
            w=[rng.randrange(45)for i in range(13)]
            p=[rng.randrange(1,25) for i in w]
            g={c:tuple(sorted(range(c,len(w),3),key=p.__getitem__))for c in range(3)}
            m={0:rng.randrange(1,5),1:rng.randrange(1,4),2:rng.randrange(1,4)}
            l=rng.randrange(10,200);h=l+rng.randrange(0,70);cap=rng.randrange(32,180)
            t,miss,_=cheap(g,m,w,p,l,h,cap,[20000])
            self.assertFalse(miss)
            brute=[sum(p[i] for i in a+b+c)for a,b,c in product(*(combinations(g[k],m[k])for k in m))if l<=sum(w[i]for i in a+b+c)<=h]
            self.assertEqual(sum(p[i]for i in t)if t else None,min(brute) if brute and min(brute)<=cap else None)
    def test_pressure_and_capacity(self):
        from scout35 import surface,capacity
        f=fixtures();s,a=session(f)[0];ps,m=surface(a,s['books'],stress=True)
        self.assertTrue(m['finished']);self.assertEqual(len(ps),4)
        self.assertAlmostEqual(min(p['peak_fraction'] for p in ps),.532348,places=5)
        t=capacity(ps,a)
        self.assertEqual((t['n'],len(t['open'])),(10,0))
        for i in ['1269266','1279946']:
            ps,m=surface({j:x for j,x in a.items()if i!=j},s['books'],stress=True)
            self.assertTrue(m['finished']);self.assertFalse(ps)
    def test_discounts(self):
        from scout35 import surface
        f=fixtures();s,a=session(f)[0]
        for v in [22,21,11]:
            pack={**a,'1269266':replace(a['1269266'],price=v)}
            ps,m=surface(pack,s['books'],stress=True,ceiling=.50)
            self.assertTrue(m['finished'])
            self.assertEqual(bool(ps),v<22)
            if v==11:self.assertTrue(any(p['safe']>.01 for p in ps))
    def test_partial(self):
        from scout35 import surface
        s,a=session(fixtures())[0]
        self.assertFalse(surface(a,s['books'],budget=0)[1]['finished'])
    def test_oracle36(self):
        rng=random.Random(361)
        for _ in range(400):
            p=[rng.randint(1,50)for i in range(19)]
            w=[rng.randint(0,100)for i in p]
            gps={k:tuple(sorted(range(k,len(w),2),key=p.__getitem__))for k in (0,1)}
            m=((0,rng.randint(1,5)),(1,rng.randint(1,4)))
            lo=rng.randint(-105,670);hi=lo+rng.randint(99,230)
            ids=envelopes(gps,p,w,100)(m,lo,hi)
            brute=min((sum(p[i]for i in v+u) for v in combinations(gps[0],m[0][1]) for u in combinations(gps[1],m[1][1]) if lo<=sum(w[i]for i in v+u)<=hi),default=None)
            self.assertEqual(sum(p[i]for i in ids) if ids else None,brute)
    def test_times(self):
        t=stamp('2026-12-22T00:00:00+00:00')
        h=[dict(dt=(1200 if i else 0),s={'end':(t+timedelta(minutes=20*i)).isoformat()},confirm=i%10==0,weak=None,done=True)for i in range(73)]
        self.assertFalse(timebox(h[:-1])[1]);self.assertEqual(timebox(h)[1][0]['strict'],7)
        h[10]['dt']=0;self.assertFalse(timebox(h)[1])
        self.assertFalse(gap(h[2]['s'],h[0]['s']))
    def test_reverse(self):
        s,a=session(fixtures())[0];b=s['books'];q=Quotes(b,1,False)
        ps,m=inverse(a,b,2,only_clean=True,goal=10,share=50)
        self.assertTrue(m['complete']);self.assertEqual(len(ps),346)
        for r in ps[::7]:
            # Artificial open slots with midpoint wear, at and one mill over budget.
            v=(F(r['low'])+F(r['high']))/4
            rows={**a}
            for i,c in enumerate(r['open']):
                x=next(x for x in a.values()if x.col==c)
                rows[str(i+1)]=replace(x,w=v,asset=str(i+1),price=1 if i==0 else r['goal']-1)
            ids=r['lock']+['1','2']
            self.assertTrue(gate(mark(ids,rows,q)))
            rows['2']=replace(rows['2'],price=r['goal'])
            self.assertFalse(gate(mark(ids,rows,q)))
        self.assertFalse(inverse(a,b,2,budget=0)[1]['complete'])
    def test_replay36(self):
        s=load(ROOT/'old.gz')
        f=dict(format='PYCSON32_WATCH',mode='mil',samples=[s])
        with patch.object(collector,'request_once',side_effect=RuntimeError())as api:
            h=radar.analyse(f);self.assertNotIn('FAKE_KEY',radar.page(h))
            self.assertFalse(h[0]['choice']);self.assertEqual(h[0]['nforecast'],[2098,23814])
            api.assert_not_called()
    def test_no_reuse(self):
        f=fixtures(3)
        for s in f['samples']:
            for k in list(s['frame']['d']):
                x=s['frame']['d'][k]
                if x[1].startswith(('P250 | Boreal Forest','SSG 08 | Blue Spruce')):x[0]=1
            for v in s['books'].values():
                for o in v['orders']+v['unknown_quotes']:o['price']*=4
        # One fixed cross-series synthetic ten using the actual input names and floats.
        s,a=session(f)[0];q=Quotes(s['books'],1,False)
        plan=single([x for x in a.values()if independent(x)],q)[0]
        self.assertTrue(plan)
        for u in f['samples']:
            d=u['frame']['d'];u['frame']['d']={i:d[i]for i in plan['ids']}
            for x in u['frame']['d'].values():x[0]=1
        for u in f['samples']:
            for v in u['books'].values():
                for o in v['orders']+v['unknown_quotes']:o['price']=200
        h=radar.analyse(f)
        self.assertTrue(h[1]['weak']);self.assertFalse(h[2]['weak'])
        self.assertTrue(h[1]['confirm']);self.assertEqual(h[2]['used'],10)
        self.assertTrue(h[1]['held']);self.assertFalse(h[2]['confirm'])
        self.assertIn('严格确认 1 次',radar.page(h))
        self.assertIn('未满',radar.delayed_page(f,f))
    def test_reserve(self):
        b={'item':{'orders':[dict(tag=1,remaining=2)],'unknown_quotes':[dict(tag=2,remaining=1)]}}
        u=available(b,Counter([1,2]));self.assertEqual(u['item']['orders'][0]['remaining'],1)
        self.assertEqual(u['item']['unknown_quotes'],[]);self.assertEqual(b['item']['orders'][0]['remaining'],2)
    def test_radar_and_match(self):
        s,a=session(fixtures())[0];b=s['books']
        ps,m=inverse(a,b,2,only_clean=True,goal=10,share=50)
        r=next(t for t in ps if len(set(t['open']))==2)
        v=(F(r['low'])+F(r['high']))/4;rows={**a}
        for i,c in enumerate(r['open']):
            x=next(x for x in a.values()if x.col==c)
            rows[str(i+1)]=replace(x,w=v,asset=str(i+1),price=1 if i==0 else r['goal']-1)
        status=transitions(a,rows,{'1'})
        self.assertEqual(status,{'1':'back','2':'new'})
        picks,meta=scan([r],rows,b,status)
        self.assertEqual(meta['clear'],1)
        self.assertFalse(scan([r],rows,b,status,blocked=[r['lock'][0]])[0])
        rows[r['lock'][0]]=replace(rows[r['lock'][0]],price=100000)
        self.assertFalse(scan([r],rows,b,status)[0])
    def test_zone_and_route(self):
        for choice,mode in [(5,'route'),(7,'zone')]:
            t=Clock();watch=CONFIG[mode]['d']
            if mode=='zone':
                watch={str(9000+j):[5300+j,PFX+'MP5-SD | Phosphor (Field-Tested)',str(.29+.001*j)]for j in range(14)}
            def record(i):
                p,n,w,*_=watch[i]
                return dict(name=n,price=p,item_id=i,delivery='regular',float=float(w))
            def fake(key,params=None,ids=None,lookup=None):
                if ids is not None:return [record(i)for i in ids]
                if lookup is not None:return [record(i)for i,x in watch.items()if x[1]==lookup][:50]
                if mode=='route' or params.get('own'):return []
                return [dict(id=100+i*10+j,name=n,price=50000-j,by=None,game='csgo',filters=None,amount=1,filled=0) for i,n in enumerate(params['name'])for j in range(3)]
            with tempfile.TemporaryDirectory()as tmp,patch.object(time,'monotonic',lambda:t.t),patch.object(collector,'request_once',fake):
                ev=[];worker('FAKE_KEY',choice,Path(tmp),t,lambda *v:ev.append(v))
                self.assertIn('核验完成',str(ev[-4:]),str(ev[-4:]))
                path=next(Path(tmp).glob('check36_'+mode+'*.json'));f=read(path)
                self.assertEqual(len(session(f)[0][1]),len(watch))
                self.assertNotIn('FAKE_KEY',str(f)+str(ev))
if __name__=='__main__':unittest.main(verbosity=2)
