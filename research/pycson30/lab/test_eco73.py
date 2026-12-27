"""Synthetic fixtures, including brute-force checks for tiny panels."""
from itertools import combinations
import unittest

import eco73 as e


class Eco(unittest.TestCase):
    def setUp(self):
        self.mix = {'a':6,'b':4}
        self.groups = {'a':(.15,.33,('A','B')),'b':(.15,.33,('C','D'))}
        self.wax = {n:[66.,65.,64.,63.] for n in 'ABCD'}
        self.raw = {n:[[0,3,520,False],[1,1,490,False],[2,1,430,False],
                       [3,1,405,False]] for n in 'ABCD'}
        self.bids,_ = e.prepare(self.raw)
        self.books = {k:e.book(self.wax,self.bids,k) for k in e.MODES}
        titles = {'StatTrak™ one':'a','StatTrak™ two':'b'}
        schema = {n:(0.,1.) for n in titles}
        self.rows = e.old.v.intake(
            [[n+' (Field-Tested)',format(.16+.01*i,'.6f'),4+i*.2,'ECO']
             for n,count in zip(titles,(7,5)) for i in range(count)],titles,schema,{'ECO'})

    def test_fee_rounds_and_keeps_reserve(self):
        self.assertAlmostEqual(e.eco_net(500.,7.),495*.99/7-1)
        self.assertAlmostEqual(e.eco_net(500.01,7.),494.01*.99/7-1)
        with self.assertRaises(ValueError):
            e.eco_net(float('nan'))

    def test_quantity_and_repeats(self):
        rows = [[1,8,300,False],[1,4,350,False],[2,1,700,True]]
        bid,summary = e.prepare({'A':rows})
        self.assertEqual(bid,{'A':{1:e.eco_net(350)}})
        self.assertEqual(summary['by_title']['A']['units'],13)
        self.assertEqual(summary['by_title']['A']['restricted'],1)

    def test_unnamed_or_uncertain(self):
        for row in [[None,1,1,False],[0,0,1,False],[2,1,1,None]]:
            with self.assertRaises(ValueError):
                e.prepare({'A':[row]})

    def test_shared_display_name_removal(self):
        lad = e.book(self.wax,self.bids,'eco',[0])
        self.assertTrue(all(len(z)==3 for z in lad.values()))
        ans = e.score(self.mix,self.groups,lad,35)
        self.assertIsNone(ans['net'][2])
        self.assertFalse(ans['ok4'])
        self.assertTrue(ans['ok3'])

    def test_separate_not_merged(self):
        for i in range(4):
            actual = self.books['separate']['A'][i][0]
            self.assertEqual(actual,max(self.books[k]['A'][i][0] for k in ('wax','eco')))
        self.assertLess(self.books['separate']['A'][2][0],self.books['pool']['A'][2][0])
        self.assertEqual(len(self.books['one']['A']),5)

    def test_missing_orders(self):
        empty = {k:{} for k in self.bids}
        a = e.book(self.wax,empty,'eco')
        self.assertFalse(e.score(self.mix,self.groups,a,20)['eligible'])
        with self.assertRaises(ValueError):
            e.book(self.wax,{},'pool')
        with self.assertRaises(ValueError):
            e.book({**self.wax,'A':[1.,3.]},self.bids,'pool')

    def test_gate_two(self):
        q = {n:[(50.5,'test')]*4 for n in 'ABCD'}
        s = e.score(self.mix,self.groups,q,50)
        self.assertTrue(s['eligible'])
        self.assertFalse(s['ok3'])

    def test_enumeration(self):
        self.assertEqual(len(list(e.universe(e.G4))),286)
        self.assertEqual(len(list(e.universe(e.G2))),11)

    def test_pressure_concentration(self):
        q = {n:[(50.,'test')]*4 for n in 'ABCD'}
        q['A'] = [(220.,'test')]*4
        s = e.score(self.mix,self.groups,q,30)
        self.assertGreater(s['net'][1],0)
        self.assertFalse(s['ok3'])

    def test_repeated_offer_does_not_fill_two_slots(self):
        rows = self.rows[:5]+self.rows[7:]+[self.rows[0]]
        self.assertIsNone(e.cheapest(rows,self.mix,self.groups,slots=2,cut=.9))

    def test_milp_against_small_enumeration(self):
        costs = []
        for row in combinations(self.rows,10):
            if sum(x.group=='a' for x in row)==6:
                px = sorted(e.T.pay(x) for x in row)
                costs.append(sum(px)-.2*sum(px[-2:]))
        z,_ = e.cheapest(self.rows,self.mix,self.groups,slots=2,cut=.2)
        self.assertAlmostEqual(z['cost'],min(costs))
        self.assertAlmostEqual(z['cost'],e.relaxed_bill(self.rows,self.mix,2,.2,0.))

    def test_threshold_reselects_and_guards(self):
        result = e.reverse(self.rows,self.mix,self.groups,0.,2,43.)
        self.assertGreater(result['cut'],0.)
        for dx in (0.,-.00001):
            z,_ = e.cheapest(self.rows,self.mix,self.groups,0.,2,result['cut']+dx)
            if dx:
                self.assertGreater(z['cost'],43.)
            else:
                self.assertAlmostEqual(z['cost'],43.)

    def test_nonstacked(self):
        q = e.opportunity(self.rows,('a','b'),self.groups,self.books,0.,2,.06)
        for key,z in q['best'].items():
            self.assertAlmostEqual(z['cost'],e.rev.RATE*(.8*z['face']+.94*z['rest_face']))
            b,c,d = z['net']
            self.assertAlmostEqual(z['margin'],min(b-1,c-e.old.TOL,
                                   d if key.endswith('4') else float('inf')))
        self.assertTrue(q['best'])


    def test_guard_rejects_missing_fourth_after_removal(self):
        q = e.quote_gate(self.mix,self.groups,self.wax,self.bids,
                         self.rows,self.rows,0.,2,.06)
        self.assertIsNone(q['all_caps'])
        self.assertEqual(q['still4'],0)
        self.assertEqual(q['removals'],4)

    def test_single_venue_caps_and_shared_shock(self):
        for n in self.bids:
            self.bids[n][4] = 54.
        q = e.quote_gate(self.mix,self.groups,self.wax,self.bids,
                         self.rows,self.rows,0.,2,.04)
        self.assertLessEqual(q['all_caps'][1],q['normal_caps'][1])
        self.assertLessEqual(q['all_caps'][1],q['all_caps'][0])
        self.assertAlmostEqual(q['hypothetical_cost'],
                          (.8*q['special_face']+.96*q['others_face'])*e.rev.RATE)
        self.assertLessEqual(q['robust_special_cap'][1],q['special_cap'][1])

    def test_discount_search_vs_unpruned(self):
        out = e.opportunity(self.rows,('a','b'),self.groups,self.books,0.,1,.06)
        values = []
        for mix in e.universe(('a','b')):
            z = e.cheapest(self.rows,mix,self.groups,0.,1,(.2-.06)/.94)
            if not z:
                continue
            s = e.score(mix,self.groups,self.books['separate'],z[0]['cost']*.94,
                        e.LOSS,e.EXTRA)
            if s['eligible']:
                b,c,d = s['net']
                values.append(min(b-1,c-e.old.TOL,d))
        self.assertAlmostEqual(out['best']['separate4']['margin'],max(values))


if __name__ == '__main__':
    unittest.main()
