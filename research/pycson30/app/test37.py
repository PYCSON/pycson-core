import unittest
from unittest.mock import patch
from window37 import *
from test36 import Clock
class Check37(unittest.TestCase):
    def setUp(self):
        self.g='Cla_Normal';self.conf=SEED[self.g]
        self.v={'prices':[(.6,5),(.4,20)],'ask':10,'g':[14,11]}
    def test_tolls(self):
        f=Fees(annual=.04)
        x=budget(self.v,25,4,f)
        self.assertAlmostEqual(x['cash'],(25+4*(.98*11-10.3))*.985-1-(25*1.039+.35)*(1+.04*35/365))
        self.assertAlmostEqual(budget({**self.v,'ask':x['pricecap']},25,4,f)['cash'],0)
        self.assertFalse(budget(self.v,5,1,f)['funded'])
        with self.assertRaises(ValueError):Fees(sale=1.)
    def test_no_money_creation(self):
        t=paths(self.v,10.30,2)
        self.assertAlmostEqual(t['finish'],.4);self.assertAlmostEqual(t['completed'],1.4)
        self.assertAlmostEqual(t['mean_balance'],10.3+1.4*(11*.98-10.30))
        self.assertEqual(paths(self.v,10.30,2,reuse=False)['finish'],0)
        self.assertAlmostEqual(paths(self.v,10.3,1)['can_exit'],.4)
        self.assertIsNone(guarded_cash(self.v))
    def test_rotation(self):
        for g,c in SEED.items():
            s=set()
            for i in range(74):
                z=rotation(c,i,c['hot']);s.update(z)
                self.assertLessEqual(len(z),16)
                self.assertEqual(len(z),len(set(z)))
            self.assertEqual(s,set(c['search']))
            self.assertTrue(set(c['ref']['cash'])<=set(c['d']))
            self.assertTrue(set(c['target'])<=set(c['books']))
            v=trim(c['d'],{'d':{}},set(c['ref']['cash']),115)
            self.assertEqual(len(v),115);self.assertTrue(set(c['ref']['cash'])<=set(v))
    def fake(self,key,params=None,ids=None,lookup=None):
        d=self.conf['d']
        def one(i):
            v=d[i];return dict(item_id=i,name=v[1],price=v[0],float=float(v[2]),delivery='regular')
        if lookup:return [one(i)for i,v in d.items()if v[1]==lookup][:50]
        if ids:return [one(i)for i in ids if i in self.conf['ref']['cash']]
        if params.get('own'):return []
        return [dict(id=self.conf['books'].index(n)*10+j+1,name=n,game='csgo',price=120000-1000*j,by=None,amount=2,filled=0,filters=None) for n in params['name']for j in range(3)]
    def snap(self):
        clock=Clock()
        with patch.object(collector,'request_once',self.fake),patch.object(time,'monotonic',lambda:clock.t):
            s=collect37('FAKE',self.g,{},{},{},lambda x:None,clock)
        self.assertEqual(len(parse(s)),10)
        return dict(format='PYCSON37_WATCH',mode=self.g,samples=[s])
    def timed(self,f,t):
        v=deepcopy(f)
        for r in v['samples']:
            for k in ('utc','end'):r[k]=(stamp(r[k])+timedelta(minutes=t)).isoformat()
        return v
    def test_history(self):
        s=self.snap();v=deepcopy(s)
        for j in (1,2):v['samples'].extend(self.timed(s,j*15)['samples'])
        a=analyse(v)
        self.assertEqual([bool(x['confirm'])for x in a],[False,True,False])
        self.assertTrue(a[1]['closed'])
        self.assertEqual(a[2]['used'],10)
        self.assertIsNotNone(a[2]['ref'])
        self.assertAlmostEqual(a[0]['app']['plan']['g'][1],119)
        self.assertAlmostEqual(a[0]['app']['plan']['g'][2],118)
        self.assertIn('10/10',page(a))
        with self.assertRaises(collector.Problem):delayed_page(v,self.timed(s,10079))
        self.assertIn('0.0%',delayed_page(v,self.timed(s,10100)))
        b=self.timed(s,10100)
        for x in b['samples'][0]['books'].values():x['unknown_quotes']=[]
        self.assertIn('100.0%',delayed_page(v,b))
        b=deepcopy(s);b['samples'].extend(self.timed(s,31)['samples'])
        self.assertFalse(analyse(b)[1]['confirm'])
    def test_refill(self):
        s=self.snap()['samples'][0];a=parse(s);ref=s['fixed']['cash']
        for count in (1,2):
            pool={i:x for i,x in a.items()if i not in ref[:count]}
            for j in range(count):
                i=str(10000+j);pool[i]=replace(a[ref[j]],asset=i,listing=i)
            ans=fill(ref,pool,s['books'])
            self.assertEqual(len(ans['plan']['newids']),count)
            self.assertAlmostEqual(ans['plan']['cap'],119*.936341/1.07017-1.35/1.07017-sum(x.price/1000 for i,x in pool.items()if i in ref))
    def test_worker(self):
        c=Clock()
        with tempfile.TemporaryDirectory() as tmp,patch.object(collector,'request_once',self.fake),patch.object(time,'monotonic',lambda:c.t):
            d=Path(tmp);events=[]
            worker('PRIVATE_FAKE',3,d,c,lambda *k:events.append(k))
            self.assertEqual(len(list(d.glob('*.html'))),1,events[-3:])
            p=next(d.glob('*.json'));x=read(p)
            self.assertEqual(len(session(x)[0][1]),10)
            for path in d.iterdir():
                self.assertNotIn('PRIVATE_FAKE',path.read_text('utf8'))
                self.assertNotIn(self.conf['ref']['cash'][0],path.read_text('utf8'))
            with patch.object(collector,'request_once',side_effect=Exception('offline'))as call:
                worker('',0,d,c,lambda *k:None,p)
                call.assert_not_called()
                self.assertEqual(len(list(d.glob('*.html'))),2)
    def test_limit(self):
        c=Clock()
        with tempfile.TemporaryDirectory()as d,patch.object(time,'monotonic',lambda:c.t),patch.object(collector,'request_once',side_effect=collector.Limited(140))as mock:
            events=[];worker('PRIVATE_FAKE',3,Path(d),c,lambda *v:events.append(v))
            self.assertEqual(mock.call_count,3);self.assertGreaterEqual(c.t,284)
            self.assertIn('429',str(events[-2]));self.assertFalse(list(Path(d).iterdir()))
    def test_windows(self):
        base=datetime.now(timezone.utc)
        h=[dict(s={'end':(base+timedelta(minutes=20*j)).isoformat()},confirm=0,partial=0,closed=0,dt=1200)for j in range(74)]
        self.assertEqual(len(daywindows(h)),1);h[48]['dt']=0
        self.assertEqual(daywindows(h),[])
if __name__=='__main__':unittest.main()
