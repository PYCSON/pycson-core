"""First five fixed. Compare full-page evidence to direct order-list membership."""
import json
import random
import unittest
from fractions import Fraction as F
from test_focuswear import rows,screen
import focuspair
import pagehold


def proof(a,b,x=F('.4')):
    left,right=screen(a)[0],screen(b)[0]
    result=focuspair.compare(left,right,page_check=True)
    assert 'abcdef01' not in json.dumps(result)
    for band in result.get('bands',[]):
        if F(band['lo'])<=x<F(band['hi']):
            return result.get('page5',{}).get(band['lo'])


def extra(r,k):
    return dict(r,id=100+k,by=f'abcdef01-1234-4321-abcd-{100+k:012d}',price=40000+k)


class Page(unittest.TestCase):
    def test_no_synthetic_old_upgrade(self):
        a=screen(rows())[0]
        b=screen([extra(rows()[-1],1)]+rows())[0]
        self.assertNotIn('page5',focuspair.compare(a,b))
        self.assertIsNone(proof(rows(),rows()))

    def test_last_position_and_truncation(self):
        a=rows()
        b=[extra(a[-1],i) for i in range(80)]+a
        self.assertEqual(proof(a,b)['counts'][3],[5,0])
        self.assertIsNone(proof(a,b[:-1]))
        with self.assertRaises(ValueError):proof(a,b+[extra(a[-1],81)])

    def test_shadow(self):
        a=rows()
        high=dict(a[-1],id=300,price=41000)
        self.assertEqual(proof(a,[high]+a)['counts'][3],[0,1])
        self.assertIsNone(proof(a,[high]+a[:-1]))

    def test_wear_not_crossed(self):
        a=rows()
        b=[dict(extra(a[-1],10),filters={'float_max':.22})]+a
        self.assertIsNotNone(proof(a,b,F('.4')))
        self.assertIsNone(proof(a,b,F('.46')))

    def test_no_replacements(self):
        a=rows()
        for delta in (dict(id=805),dict(allow_trade_locked=True),dict(price=21000),
                      dict(amount=3,filled=2),dict(by=None),dict(filled=2),
                      dict(filters={'float_min':.16}),dict(by=a[0]['by'])):
            with self.subTest(delta=delta):
                b=[extra(a[-1],2)]+a[:-1]+[dict(a[-1],**delta)]
                self.assertIsNone(proof(a,b))

    def test_random_oracle(self):
        rng=random.Random(5803)
        yes=no=0
        for _ in range(256):
            a=rows()
            # More orders per account, price ties and more buyers than seats.
            for k in range(14):
                r=rng.choice(a[:20])
                item=extra(r,k)
                if k%2:item['by']=r['by']
                item['price']=rng.choice((36000,32000,41000))
                a.append(item)
            b=a.copy()
            rng.shuffle(b)
            if rng.randrange(2):b.pop()
            for k in range(rng.randrange(9)):b.append(extra(rng.choice(a),k+20))
            def choose(book):
                chosen=[]
                for i in range(4):
                    seen=set()
                    for r in sorted(book,key=lambda t:-t['price']):
                        if r['name']!=a[i*5]['name'] or r['by'] in seen:continue
                        seen.add(r['by'])
                        chosen.append(r)
                        if len(seen)==5:break
                return chosen
            fixed,later=choose(a),choose(b)
            expected=all(r in b for r in fixed) and any(r not in later for r in fixed)
            self.assertEqual(bool(proof(a,b)),expected)
            if expected:yes+=1
            else:no+=1
        self.assertTrue(yes and no)
