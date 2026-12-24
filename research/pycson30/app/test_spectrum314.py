from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from unittest import TestCase
from collections import Counter
import json
import time
import spectrum314 as s
import flex314
import watch314
import speed314
import collector as wx
from test_speed314 import Clock


def tapes(label,mix,mean=.498):
    p=s.profile(label)
    rows=[]
    # Same normalized target, different binary32 identities.
    for g,n in mix.items():
        for i in range(n):
            w=mean+(i-2)*.00002
            if s.B in mix:
                w+=(-.25 if g==s.B else .25/mix[s.S] if g==s.S else 0.)
            name,a,b=next((name,a,b) for name,(group,a,b) in p['inputs'].items()
                          if group==g and any(s.m.EDGES[k]<=a+w*(b-a)<s.m.EDGES[k+1]
                            and name.endswith('('+grade+')') for k,grade in enumerate(s.m.GRADES)))
            price=17. if g in (s.E,s.B) else 2.
            rows.append(s.m.material(p,name,a+w*(b-a),'W',price))
    return p,rows,{n:[33.,32.,31.,30.,29.] for n in p['outputs']}


class Spectrum(TestCase):
    def test_catalog_edges_and_missing(self):
        for label,count in zip(s.TITLES,(30,15,18)):
            p=s.profile(label)
            self.assertEqual(len(p['inputs']),8)
            self.assertEqual(len(p['outputs']),count)
            self.assertNotIn('Falak',str(p))
            self.assertNotIn('Prisma 2',str(p))
            for t,w,mix in s.PROBES[label]:
                case,lo,hi=s.corners(p,w,mix)
                self.assertTrue(lo<=w<hi)
                self.assertEqual(len(case['outputs']),sum(len(s.OUT[g]) for g in mix))
            book={n:[40.,39.,38.] for n in p['outputs']}
            for mix,_,lo,hi in flex314.allocations(p,book,Counter({g:8 for g in s.OUT})):
                self.assertTrue(set((s.S,s.W))<=set(mix))
        p,r,q=tapes('sw11',{s.S:6,s.W:4})
        name=s.title('CZ75-Auto | Xiangliu',2)
        q[name]=[20.,15.]
        v=s.examine('sw11',r,q,0.)[0]
        self.assertEqual(v['status'],'missing_depth')
        self.assertEqual(v['missing'],[name])
        self.assertIsNone(v['observed'])
        q[name]=[20.,15.,12.881]
        self.assertEqual(s.examine('sw11',r,q,0.)[0]['status'],'below_floor')
        q[name]=[20.,15.,12.882]
        self.assertEqual(s.examine('sw11',r,q,0.)[0]['status'],'candidate')

    def test_two_real_wears_caps_and_cost(self):
        p,r,q=tapes('bravo11',{s.S:6,s.W:2,s.E:1,s.B:1})
        a=s.examine('bravo11',r,q,.0)[2]
        self.assertFalse(a['observed']['passed'])
        sol=a['conditional']
        self.assertAlmostEqual(sol['observed_total'],34.)
        limit=(min(31*s.c.SELL,32*s.c.SELL-1.)-.99-s.c.SITE)/s.c.BUY-16.
        self.assertAlmostEqual(limit,sol['boundary'],places=6)
        b=s.examine('bravo11',r,q,.75)[2]
        self.assertAlmostEqual(b['conditional']['boundary'],limit-.75/s.c.BUY)
        self.assertIsNone(s.examine('bravo11',r,q,50.)[2]['conditional'])
        book={n:q[n][:2] for n in q}
        self.assertIsNone(s.examine('bravo11',r,book,0.)[2]['conditional'])

    def test_repeated_wear_not_two_anchors(self):
        p,r,q=tapes('outers11',{s.S:6,s.W:2,s.E:2},.375)
        self.assertIsNotNone(s.examine('outers11',r,q,0.)[1]['conditional'])
        r[-1]=r[-2][:2]+('Market',)+r[-2][3:]
        v=s.examine('outers11',r,q,0.)[1]
        self.assertIsNone(v['conditional'])
        self.assertIsNone(v['observed'])

    def test_empty_book_and_extra_profiles(self):
        for label,mix,w in [('outers11',{s.S:6,s.W:2,s.E:2},.375),
                            ('bravo11',{s.S:6,s.W:2,s.E:1,s.B:1},.498)]:
            p,rows,q=tapes(label,mix,w)
            for book in (q,{n:v[:2] for n,v in q.items()}):
                d=dict(profile=label,bjt=['test'],orders=book,routes=s.examine(label,rows,book,0.),
                       result=flex314.evaluate(label,rows,book,{},0.))
                body=s.render(d)
                if len(next(iter(book.values())))<3:
                    self.assertIn('第三笔无结果',body)
                    self.assertNotIn('第三笔净额最高',body)
                    self.assertFalse(d['result']['passed'])
                else:
                    self.assertIn('距亏 1 美元还差',body)
                    self.assertIn('第三笔净额最高',body)
                    self.assertIn('未通过',body)

    def test_sensor_and_reports(self):
        p,rs,q=tapes('sw11',{s.S:6,s.W:4})
        raw=[]
        for i,(g,key,site,price,w,name) in enumerate(rs):
            _,a,b=p['inputs'][name]
            raw.append(dict(name=name,price=round(1000*price),item_id=str(120011+i),
                            float=a+(b-a)*w,delivery='instant'))
        listings={n:{'listings':[r for r in raw if r['name']==n]} for n in p['inputs']}
        calls=[]
        def request(key,params,ids,lookup):
            if ids:
                return raw
            self.assertLessEqual(len(params['name']),12)
            if params.get('own'):
                return []
            calls.append(tuple(params['name']))
            return [dict(name=n,game='csgo',amount=1,filled=0,filters=None,by=None,
                         price=round(v*1000),id=i*5+j+1)
                    for i,n in enumerate(q) if n in params['name'] for j,v in enumerate(q[n])]
        clock=Clock()
        with TemporaryDirectory() as folder,patch.object(time,'monotonic',clock.now),\
                patch.object(time,'time',clock.now),patch.object(speed314,'mass_info',return_value=listings),\
                patch.object(wx,'request_once',request):
            s.measure('private-example','','sw11',0.,folder,lambda _:None,clock)
            path=next(Path(folder).glob('depth31411_*.json'))
            body=path.read_text(encoding='utf8')
            html=path.with_suffix('.html').read_text(encoding='utf8')
            obj=json.loads(body)
            self.assertEqual(len(calls),6)
            self.assertEqual(calls[:3],calls[3:])
            self.assertEqual(obj['format'],'depth31411')
            self.assertEqual(obj['routes'][0]['status'],'candidate')
            self.assertEqual(obj['result']['coverage'],[30]*5)
            self.assertIn('Fever Dream',html)
            for text in ['item_id','private-example','<script','120011']:
                self.assertNotIn(text,html+body)
