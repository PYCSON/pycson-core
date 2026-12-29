"""Four synthetic rounds. No market observations or external requests."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
import confirm322 as c
from test_buyer320 import names,sample,s


def run_case(n=2,change='',drop=0):
    rows=sample()
    for i,row in enumerate(rows):
        row[3]=(4.6 if n==2 else 4.1) if i<10-n else (1.2 if n==2 else 2.3)
    def ask(i):
        row=rows[i]
        return dict(id='private-'+str(i),name=row[0],wear=row[2],
                    mills=round(row[3]*1000),delivery='instant',paint=1,seed=i)
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/s.j.DB
        j=s.j.Journal(Path(tmp),True,60)
        alias=j.alias('item','private-9').hex()
        try:
            for t in (100,160,220,280):
                if t==280 and change=='pending':
                    break
                asks=[ask(i) for i in range(10-n if t<220 else 10)]
                orders=[dict(name=name,id=f'order-{i}-{h}',mills=v,remaining=1,
                             buyer=f'user-{i}-{h}')
                        for i,name in names.items()
                        for h,v in enumerate([51000,49000,48000,47000,45000])]
                if t==280:
                    orders[4]['mills']-=drop
                    if change=='duplicate':
                        orders[4]['buyer']=orders[0]['buyer']
                    if change=='replacement':
                        asks[-1]['id']='new-id'
                    if change=='seed':
                        asks[-1]['seed']+=1
                    if change=='hold':
                        asks[-1]['delivery']='hold'
                    if change=='up':
                        asks[-1]['mills']+=1
                    if change=='down':
                        asks[-1]['mills']-=1
                    if change=='removed':
                        j.batch([dict(ask(9),kind='removed',ts=260)])
                book={name:[x['mills']/1000 for x in orders if x['name']==name]
                      for name in names.values()}
                known={name:list(v) for name,v in book.items()}
                if t==280 and change=='duplicate':
                    known[orders[4]['name']].pop()
                j.batch([dict(kind='asks',ts=t+1,data=dict(started=t,ended=t+1,
                           calls=2,coverage={},rows=asks)),
                         dict(kind='bids',ts=t+6,data=dict(started=t+2,ended=t+6,
                           orders=orders,calls=2,book=book,known=known,truncated={}))])
                if t!=280 or change!='gap':
                    j.batch([dict(ts=t+i,kind='traffic',seen=1,invalid=0)
                             for i in range(1,60,5)])
                if t==160:
                    j.batch([dict(ask(i),kind='new',ts=170+i) for i in range(10-n,10)])
        finally:
            j.close()
        before=path.read_bytes()
        report=c.review(path)
        assert path.read_bytes()==before
        assert not any(k in json.dumps(report) for k in (alias,'_held','private-','order-','user-'))
        return report


class Confirmation(unittest.TestCase):
    def test_two_sizes(self):
        for n in (1,2):
            r=run_case(n)
            self.assertEqual(r['counts']['early_stress'],1)
            h=r['latest']
            self.assertEqual(h['status'],'stress_pass')
            self.assertEqual(h['first_check']['changed'],n)
            self.assertEqual(h['same'],10)
            self.assertAlmostEqual(h['post']['stress_net'][2],.02481677712328434)

    def test_missing_observation(self):
        for flag,label in [('pending','pending'),('gap','unpaired_post')]:
            r=run_case(change=flag)
            self.assertEqual(r['latest']['status'],label)
            self.assertEqual(r['counts']['stress_pass'],0)

    def test_lost_supply(self):
        for flag in ('replacement','seed','hold','removed'):
            with self.subTest(flag=flag):
                r=run_case(change=flag)
                self.assertEqual(r['counts']['early_stress'],1)
                self.assertEqual(r['latest']['same'],9)
                self.assertEqual(r['latest']['status'],'not_matched')

    def test_price(self):
        self.assertEqual(run_case(change='up')['latest']['status'],'price_up')
        self.assertEqual(run_case(change='down')['latest']['post'],
                         run_case()['latest']['post'])

    def test_buyer(self):
        self.assertEqual(run_case(change='duplicate')['latest']['status'],'post_unknown_depth')

    def test_one_output(self):
        for drop,expected in [(104,'stress_pass'),(105,'base_only'),(2000,'post_shortfall')]:
            h=run_case(drop=drop)['latest']
            self.assertEqual(h['status'],expected)
            self.assertEqual(h['first_check']['verdict'],'stress_pass')
            self.assertAlmostEqual(h['post']['stress_net'][2],
                 .02481677712328434-.25*.99*.955647*drop/1000)
