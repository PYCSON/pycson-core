import unittest,tempfile,random
from unittest.mock import patch
from window38 import *
class Clock:
    t=0.
    def is_set(self):return False
    def wait(self,x):self.t+=x;return False
class Test38(unittest.TestCase):
    def fake(self,key,params=None,ids=None,lookup=None):
        d=self.cfg['d'];base=self.cfg['ref']['cash']
        def one(i):
            v=d[i];return dict(item_id=i,name=v[1],price=v[0],float=float(v[2]),delivery='regular')
        if lookup:return [one(i)for i,v in d.items()if v[1]==lookup][:50]
        if ids:return [one(i)for i in ids if i in base]
        if params.get('own'):return []
        return [dict(id=self.cfg['books'].index(n)*10+j+1,name=n,game='csgo',price=1500000-1000*j,by=None,amount=4,filled=0,filters=None)for n in params['name']for j in range(3)]
    def snap(self,m):
        self.cfg=SEED[m];clock=Clock()
        with patch.object(collector,'request_once',self.fake),patch.object(time,'monotonic',lambda:clock.t):
            s=collect37('TEST-ONLY-SECRET',m,{},{},{},lambda x:None,clock)
        self.assertNotIn('TEST-ONLY-SECRET',json.dumps(s));self.assertEqual(len(parse(s)),10)
        return dict(format=FORM[m]+'_WATCH',mode=m,samples=[s])
    def later(self,s,j=20):
        b=deepcopy(s)
        for k in ['utc','end']:b[k]=(stamp(b[k])+timedelta(minutes=j)).isoformat()
        return b
    def test_rotation(self):
        for m,c in ALT.items():
            self.assertTrue(set(c['ref']['cash'])<=set(c['d']))
            self.assertTrue(all(safe(item('manual',i,i,v[1],v[2],v[0]),'away') for i,v in c['d'].items()))
            self.assertEqual(set(c['search']),{s for j in range(74)for s in rotation(c,j,c['hot'])})
    def test_legacy(self):
        d=self.snap('Cla_Normal')
        v=analyse(d)[0];self.assertEqual(v['removed'],1);self.assertFalse(v['pick'])
    def test_three(self):
        for m in ALT:
            d=self.snap(m);s=d['samples'][0];h=analyse(d)
            self.assertTrue(h[0]['nom']);self.assertTrue(h[0]['pick']['away'])
            self.assertAlmostEqual(h[0]['pick']['gross'],1499)
            d['samples'].append(self.later(s));h=analyse(d,hist=h)
            self.assertEqual(len(h[-1]['filled']),10)
            self.assertFalse(h[-1]['nom']);self.assertEqual(h[-1]['used'],10)
            self.assertIn('跨轮确认',page(h));self.assertTrue(h[0]['menu'])
    def test_gap_and_incomplete(self):
        d=self.snap('AltCla');s=d['samples'][0];d['samples'].append(self.later(s,31))
        self.assertFalse(analyse(d)[1]['filled'])
        for b in s['books'].values():b['unknown_quotes']=b['unknown_quotes'][:1]
        self.assertFalse(analyse(d)[0]['pick'])
    def test_index(self):
        rng=random.Random(123)
        a=list(ALT['AltCla']['d'].items())[:240]
        rows=[item('manual',i,i,z[1],z[2],z[0])for i,z in a]
        tree=Range(rows)
        for _ in range(150):
            l,h=sorted([F(rng.randint(-2,102),100)for i in range(2)])
            ids={x.asset for x in rng.sample(rows,9)}
            x=tree.query(l,h,ids)
            self.assertEqual(x.price if x else None,min((y.price for y in rows if l<y.w<h and y.asset not in ids),default=None))
    def test_threshold(self):
        for g in [2,4,6,7,8.5,17.5,35,1024]:
            for spend in [0,1000,7000]:
                c=threshold(int(g*1800000),spend)
                if c<1:continue
                self.assertGreaterEqual(val(g,(spend+c)/1000,200),1-1e-8)
                self.assertLess(val(g,(spend+c+1)/1000,200),1+1e-8)
    def test_pairs(self):
        d=self.snap('AltCla');z=analyse(d)[0];a=z['active'];r=z['pairs'][0]
        x,y=[a[i] for i in r['trigger']]
        self.assertTrue(list(pair_hits([r],[x,y])))
        self.assertFalse(list(pair_hits([r],[x,x])))
        self.assertFalse(list(pair_hits([dict(r,cap=x.price+y.price-1)],[x,y])))
        self.assertFalse(list(pair_hits([dict(r,ids=list(r['ids'])+[x.asset])],[x,y])))
        c=Counter(i for t in shortlist(z['menu']*12) for i in t['ids'])
        self.assertEqual(max(c.values()),3)
        s=self.later(d['samples'][0])
        for v in s['frame']['d'].values():v[0]-=1
        d['samples'].append(s)
        z['nom']=[]
        h=analyse(d,hist=[z])
        self.assertGreater(h[1]['twins'],0);self.assertGreater(h[1]['live'],0)
    def test_forecast(self):
        d=self.snap('AltCla');s=d['samples'][0];a=parse(s);q=Quotes(s['books'],1,False)
        z=analyse(d)[0];r=next(v for v in z['menu'] if v['slot'])
        t=a[r['slot']];self.assertGreater(r['cap'],t.price)
        self.assertEqual(follow([r],None,a,q,[t])[0],1)
        w={i:x for i,x in a.items()if i!=r['ids'][0]}
        self.assertFalse(follow([r],None,w,q,[t])[1])
        self.assertEqual(follow([r],None,a,q,[replace(t,price=r['cap']+1)])[0],0)
    def test_offline_worker(self):
        d=self.snap('AltMil')
        with tempfile.TemporaryDirectory()as t:
            path=Path(t);f=path/'input.json';f.write_text(json.dumps(d),encoding='utf8');msgs=[]
            with patch.object(collector,'request_once',side_effect=AssertionError('network')):
                worker('',0,path,Clock(),lambda x,y:msgs.append((x,y)),f)
            self.assertIn('open',[k for k,v in msgs],msgs)
    def test_online_simulated(self):
        self.cfg=SEED['AltCla'];clk=Clock()
        with tempfile.TemporaryDirectory()as t:
            path=Path(t);msgs=[]
            with patch.object(collector,'request_once',self.fake),patch.object(time,'monotonic',lambda:clk.t):
                worker('TEST-ONLY-SECRET',2,path,clk,lambda x,y:msgs.append((x,y)))
            self.assertIn('open',[k for k,v in msgs],msgs)
            self.assertEqual(len(list(path.glob('check38*.json'))),1)
            for f in path.iterdir():self.assertNotIn('TEST-ONLY-SECRET',f.read_text(encoding='utf8'))
if __name__=='__main__':unittest.main()
