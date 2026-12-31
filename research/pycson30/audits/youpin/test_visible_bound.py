import random
import unittest
from copy import deepcopy
import visible_bound as v


def sample():
    books = [[[1, p, 0] for p in (8000, 7000, 6000, 5000, 4000, 3000)] for _ in range(4)]
    return dict(material_ms=[[[0,1]]*2, [[3,4]]*2, [[8,9]]*2],
                book_ms=[[[2,3]]*4, [[5,7]]*4], templates=[109917,109937,50146,2137],
                materials=[[[1600+i,100+i] for i in range(4)], [[4000+i,100+i] for i in range(8)]],
                exact_pin_matches=[[1]*8]*3, distinct_listing_counts=[12]*3,
                visible_books=[books,deepcopy(books)], cny_per_usd='7')


class Visible(unittest.TestCase):
    def test_buckets(self):
        r = v.audit(sample())
        self.assertEqual([g['pair_count'] for g in r['groups']], [1,4,1])
        self.assertEqual([g['cheapest_pair_cents'] for g in r['groups']], [205,208,213])
        self.assertEqual(r['pinned_cents'],816)
        self.assertFalse(r['timing']['strict_ms'])
        self.assertFalse(r['ten_locked'])
        self.assertIsNone(r['net_ev_usd'])

    def test_never_expand_units(self):
        d=sample()
        before=v.audit(d)
        for book in d['visible_books']:
            book[0][0][0]=999
        self.assertEqual(v.audit(d)['groups'],before['groups'])

    def test_stop(self):
        for key in ('changed','short','overlap','removed','no_quantity','order','template','duplicate'):
            d=sample()
            if key=='changed':d['visible_books'][1][0][0][1]+=1
            if key=='short':
                for b in d['visible_books']:del b[1][4:]
            if key=='overlap':d['book_ms'][0][0][1]+=1
            if key=='removed':d['exact_pin_matches'][2][7]=0
            if key=='no_quantity':
                for b in d['visible_books']:b[1][2][0]=0
            if key=='order':
                for b in d['visible_books']:b[1].reverse()
            if key=='template':d['templates'].reverse()
            if key=='duplicate':
                for r in d['materials'][0]:r[0]=1650
            with self.subTest(key=key),self.assertRaises(ValueError):v.audit(d)

    def test_discrimination(self):
        d=sample()
        self.assertTrue(v.audit(d)['stage_excluded'])
        d['cny_per_usd']='3'
        r=v.audit(d)
        self.assertFalse(r['stage_excluded'])
        self.assertFalse(r['ten_locked'])

    def test_rank_bound(self):
        rng=random.Random(341)
        for _ in range(1000):
            rows=sorted(((rng.randrange(1,1000),rng.randrange(1,90000),0)
                         for _ in range(22)),key=lambda r:-r[1])
            best={}
            for i,(_,p,_) in enumerate(rows):
                if i<5 or rng.randrange(3):
                    account=i if i<5 else rng.randrange(12)
                    best[account]=max(best.get(account,0),p)
            # Randomly reject any subset while keeping at least five accounts.
            chosen=rng.sample(list(best),rng.randint(5,len(best)))
            actual=sorted((best[k] for k in chosen),reverse=True)[2:5]
            self.assertTrue(all(a<=b for a,b in zip(actual,v.ladder(rows))))

if __name__=='__main__':
    unittest.main()
