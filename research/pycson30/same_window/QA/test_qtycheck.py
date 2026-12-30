"""Synthetic only. Verify per-order joins, unknown evidence and exact ten bounds."""
from fractions import Fraction as F
from itertools import combinations
from pathlib import Path
from random import Random
from types import SimpleNamespace
import json,unittest
from test_depthloss import page,pool,row,NONE
import qtycheck as q
import qty_cases

def fixture(j,specs):
    p=page(j,[(format(u,'032x'),cond) for u,cond,_,_ in specs])
    cells=[];actions=[]
    for i,((_,_,left,fee),r,m) in enumerate(zip(specs,p['diagnostic']['rows'],p['paired'],strict=True)):
        oid=format(1000*j+i+1,'032x')
        r.update(oid=oid,real=['integer',1-left])
        m.update(shown=left,profile=r['user'],fee='nominal' if fee else 'zero')
        cells.insert(0,[oid,r['fen'],left])
        actions.append([oid,r['user']])
    p.update(stamp=[100+j*150,200+j*150,0],screen=dict(kind='keyed',cells=cells,actions=actions))
    return p

class Quantity(unittest.TestCase):
    def test_both_writers(self):
        expected=json.loads(Path(__file__).with_name('qty_result.json').read_bytes())
        current=qty_cases.report()
        self.assertEqual(current,expected['current'])
        old=expected['baseline']
        self.assertEqual((old['pages'],current['pages']),(104,95))
        for k,z in current['cases'].items():
            prior=old['cases'][k]
            for name in ('paired','CD','locked_mills','stress','field_stage'):
                self.assertEqual(z[name],prior[name])
            d=z['check']
            if k in ('qty0','qty1','qty2','qty0wear'):
                self.assertEqual(prior['paired'],0)
                self.assertEqual(z['pages'],int(k[3])+1)
                self.assertEqual(d['lost_fifth'],1)
                self.assertTrue(q.blocks(d))
            else:
                self.assertEqual(z['pages'],prior['pages'])
                self.assertEqual(z['stop'],prior['stop'])
        cases=current['cases']
        for k,status in dict(swap='remain_conflict',stale='partial_keys',buyer='buyer_conflict',
                             cache='time_unbound',price='price_only').items():
            check=cases['qty0'+k]['check']
            self.assertEqual(check['pages'][0]['status'],status)
            self.assertNotIn('lost_fifth',check)
        self.assertEqual(cases['qty0lower']['check']['pages'][0]['max_ids'],[5]*4)
        self.assertEqual(cases['qty0fee']['check']['pages'][0]['max_ids'],[6,5,5,4])
        self.assertFalse(cases['qty0fee']['field_stage'])
        self.assertEqual(cases['qty3']['check']['lost_fifth'],1)

    def test_fail_closed(self):
        s=SimpleNamespace(pool=(pool(F('.4')),{}),release=0,deadline=800)
        def gen():return fixture(0,[(u,NONE,int(u<5),True) for u in range(1,7)])
        self.assertTrue(q.blocks(q.audit(s,[gen()])))
        self.assertEqual(q.audit(s,[gen()],0)['status'],'timeout')
        for key in ('actions','cells'):
            p=gen()
            p['screen'][key][0][0]=p['screen'][key][1][0]
            self.assertEqual(q.audit(s,[p])['status'],'unresolved')
        p=gen()
        p['screen']['actions'][1][1]=None
        self.assertEqual(q.audit(s,[p])['status'],'cancel_present')
        p=gen()
        p['paired'][0]['shown']=True
        self.assertEqual(q.audit(s,[p])['status'],'unresolved')
        p=gen()
        p['stamp'][1]=801
        self.assertEqual(q.audit(s,[p])['status'],'clock_unknown')

    def test_ten_enumeration(self):
        rng=Random(627)
        domain=q.bands.bounds(q.exposure.PR)
        transforms=q.bands.mapping(q.exposure.PR)
        rejected=survived=0
        for _ in range(80):
            lots=[row(i,i%2,2000,F(rng.randrange(28,49),100),i<10,
                      0 if i==2 else i) for i in range(13)]
            xs={sum(t.wear for t in a)/10 for a in combinations(lots,10)
                if 8<=sum(t.base for t in a)<=9 and len({t.bucket for t in a})==10}
            xs={x for x in xs if domain[0]<=x<domain[1]}
            specs=[]
            for j in range(rng.randrange(1,4)):
                group=[(i,NONE,1,True) for i in range(1,5)]
                group.append((5,NONE,0,True))
                for i in range(3):
                    group.append((rng.randrange(4,8),rng.choice([NONE,['wear',[.15,.27]],['wear',[.27,.37]]]),
                                  rng.randrange(2),rng.randrange(2)))
                specs.append(group)
            pages=[fixture(j,g) for j,g in enumerate(specs)]
            result=q.compare(pages,lots,float('inf'))
            def ok(x,j,mode):
                a,m=transforms[pages[j]['goods']]
                w=a+m*x
                guard=q.bands.v.GUARD
                ids=set()
                for user,(_,span),left,fee in specs[j]:
                    if span and not F(str(span[0]))+guard<=w<F(str(span[1]))-guard:continue
                    if (mode%2 and not left) or (mode>=2 and not fee):continue
                    ids.add(user)
                return len(ids)>=5
            expected=[any(all(ok(x,j,i) for j in range(len(pages))) for x in xs) for i in range(4)]
            self.assertEqual(result['common'],expected)
            rejected+=q.blocks(result)
            survived+=expected[1]
        self.assertGreater(min(rejected,survived),10)
        print('Synthetic ten enumeration',rejected,'excluded',survived,'still possible')
