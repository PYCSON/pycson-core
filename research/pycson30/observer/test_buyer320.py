import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import buyer320 as b
from buyer320 import p,s,f,pair316

def sample():
    rows=[]
    for g in f.old.G55:
        grade='Well-Worn' if g=='Gallery' else 'Field-Tested'
        n=next(n for n,(group,*_) in f.old.P['inputs'].items() if group==g and grade in n)
        rows.extend([[n,'W',.4*f.old.P['inputs'][n][2]+i*.0001,4.] for i in range(5)])
    return rows

names={i:n for i,(n,(g,*_)) in enumerate(f.old.P['outputs'].items()) if g in f.old.G55}

def depth(prices,ids):
    raw={(i,h):[i,str(h),round(q*1000),key] for i in names
         for h,(q,key) in enumerate(zip(prices,ids,strict=True))}
    return pair316._depth(names,raw,raw,names.values())

def hit():
    rows=sample()
    keys=['local-'+str(i) for i in range(10)]
    book,known=depth([50,49,48,47,46],range(5))
    a=dict(sid=1,seq=4,prev_seq=2,end_ms=76000,rows=rows[:8],keys=keys[:8],
           gap=False,book=book,known=known)
    _,state=s.evaluate(a,None,p)
    p.remember(state,a)
    cur=s.index(rows,keys,p.ST)
    events=[(80000+i*1000,'new',k,cur[k]) for i,k in enumerate(keys[8:])]
    return p.replay(state,a,events,120000,cur)['first'],known

class Audit(unittest.TestCase):
    def test_unknown(self):
        h,k=hit()
        for ids in [[0,0,1,2,3],[None,0,1,2,3]]:
            _,poor=depth([50,49,48,47,46],ids)
            self.assertTrue(h['stress_reseen'])
            r=b.audit(h,poor,k)
            self.assertEqual(r['verdict'],'initial_unknown_depth')
            self.assertEqual(r['initial']['missing'],4)
            self.assertEqual(b.audit(h,k,poor)['verdict'],'following_unknown_depth')

    def test_duplicate_with_lower_fifth(self):
        h,k=hit()
        _,thin=depth([50,49,48,47,46,44],[0,0,1,2,3,4])
        r=b.audit(h,thin,k)
        self.assertEqual(r['verdict'],'initial_shortfall')
        self.assertAlmostEqual(r['initial']['net'][2],.99*(44*f.e.SELL-.99)-h['cost'])
        self.assertEqual(b.audit(h,k,thin)['verdict'],'following_shortfall')

    def test_cap(self):
        h,k=hit()
        _,thin=depth([50,49,48,47,46,45.6],[0,0,1,2,3,4])
        r=b.audit(h,k,thin)
        self.assertEqual(r['verdict'],'base_only')
        cap=round(1000*r['both_stress_cap'])
        revenue=.99*(45.6*f.e.SELL-.99)
        self.assertLessEqual(1.01*f.old._bill(8000+cap),revenue)
        self.assertGreater(1.01*f.old._bill(8001+cap),revenue)
        self.assertEqual(b.audit(h,k,k)['verdict'],'stress_pass')

    def test_no_substitution(self):
        h,k=hit()
        for reason in ['late','changed','unseen','withdrawn']:
            r=b.audit(dict(h,outcome=reason),k,k)
            self.assertNotIn('following',r)
            self.assertEqual(r['verdict'],'unverified_'+reason)

    def test_end_to_end(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/s.j.DB
            j=s.j.Journal(Path(tmp),True,60)
            rows=sample()
            def ask(i,x):
                return dict(id='local-'+str(i),name=x[0],wear=x[2],mills=4000,delivery='instant')
            try:
                for t in (100,160,220):
                    prices=[50,49,48,47,46,44]
                    ids=[0,0,1,2,3,4]
                    orders=[dict(name=n,id=f'order-{i}-{h}',mills=q*1000,remaining=1,
                                 buyer='user-'+str(ids[h])) for i,n in names.items()
                            for h,q in enumerate(prices)]
                    book,known=depth(prices,ids)
                    j.batch([dict(kind='asks',ts=t+1,data=dict(started=t,ended=t+1,calls=2,coverage={},
                              rows=[ask(i,x) for i,x in enumerate(rows[:10 if t==220 else 8])])),
                             dict(kind='bids',ts=t+6,data=dict(started=t+2,ended=t+6,orders=orders,
                                  calls=2,book=book,known=known,truncated={}))])
                    j.batch([dict(ts=t+i,kind='traffic',seen=1,invalid=0) for i in range(1,60,5)])
                    if t==160:
                        j.batch([dict(kind='new',ts=170+i,**ask(i,rows[i])) for i in [8,9]])
            finally:
                j.close()
            original=path.read_bytes()
            r=b.review(path)
            self.assertEqual(path.read_bytes(),original)
            self.assertEqual(r['counts']['order_stress_unconfirmed'],1,r)
            self.assertEqual(r['counts']['initial_shortfall'],1)
            for token in ['local-','user-','order-']:
                self.assertNotIn(token,json.dumps(r))
