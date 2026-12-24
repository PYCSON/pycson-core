import itertools
import random
import unittest
from dataclasses import replace

import costaudit as a
import costbatch as batch
import costscreen as s
import test_ladder314 as fixtures


class Audit(unittest.TestCase):
    def test_prior_coefficient_provenance(self):
        for ask in (.19, 4.8, 4.99, 10, 19.016, 100):
            gross=19.50666666666667
            credit=max(5.,1.03*ask)
            actual=((gross*.98*.97*.98+credit-1.03*ask)*.985-1.)*.99
            expense=(1.039*credit+.35)*(1+.05*14/365)
            self.assertAlmostEqual(actual-expense,a.ledger(ask,gross)['original_stress'],places=8)
            self.assertAlmostEqual(a.ledger(ask,gross)['original_stress'],
                                   gross*s.l.c.SELL-s.l.ro.cost(ask,0),places=8)

    def test_one_charge_per_funded_site(self):
        p=s.CARD
        self.assertAlmostEqual(p.cost([10.,12.])-p.cost([22.]),p.site)
        self.assertAlmostEqual(a.ledger(23.,28.,10)['card_reference']-a.ledger(23.,28.)['card_reference'],
                               (p.fixed+p.site)*.9)
        self.assertAlmostEqual(a.ledger(23.,28.,10)['wallet2'],28*.98-23.)
        self.assertRaises(ValueError,a.ledger,2.,1.,0)
        self.assertRaises(ValueError,replace,p,buy=-.1)

    def test_missing_does_not_generate_third_bid(self):
        items,ex,book=fixtures.DepthChecks().sample()
        for q in book.values():
            q.pop()
        for basis in a.BASES.values():
            self.assertIsNone(s.l.solve(items,ex,book,3,basis=basis))
            self.assertIsNone(s.l.solve(items,ex,book,1,basis=basis)['net'][2])

    def test_reprice_and_reselect(self):
        items,ex,book=fixtures.DepthChecks().sample()
        for basis in a.BASES.values():
            x=s.l.solve(items,ex,book,3,basis=basis)
            brute=max(sum((36.5-2*(i.group=='B'))*basis.sell/10 for i in pick)
                      -basis.cost([sum(i.price for i in pick)]) for pick in itertools.combinations(items,10))
            self.assertAlmostEqual(x['score'],brute,places=6)

    def test_exclusion_against_exhaustive_small_instances(self):
        rnd=random.Random(825)
        for turn in range(16):
            rows={g:[(rnd.uniform(.2,2.),float('inf'),rnd.uniform(.08,.49),g) for _ in range(6)] for g in 'AB'}
            ex={g:[(g,0,1)] for g in 'AB'}
            book={g+' (Field-Tested)':[rnd.uniform(3.,20.)] for g in 'AB'}
            rates=s.CARD
            available=[(g,j) for g in rows for j in range(6)]
            feasible=[]
            for pick in itertools.combinations(available,10):
                wear=sum(rows[g][j][2] for g,j in pick)/10
                if .1505<=wear<.3795:
                    gross=sum(book[g+' (Field-Tested)'][0] for g,j in pick)/10
                    price=sum(rows[g][j][0] for g,j in pick)
                    feasible.append(gross*rates.sell-rates.cost([price]))
            best=max(feasible,default=-100)
            result=s.screen(rows,ex,book,'W')
            self.assertGreaterEqual(result['upper'],best-1e-6)
            if best>=1:
                self.assertAlmostEqual(result['candidates'][0]['first_scenario'],best,places=6)
            else:
                self.assertFalse(result['candidates'])

    def test_cross_band_stock_is_not_reused(self):
        rows={g:[(1.,float('inf'),.22,g) for _ in range(5)] for g in 'AB'}
        ex={g:[(g,0,1)] for g in 'AB'}
        book={g+' (Field-Tested)':[16.] for g in 'AB'}
        source=dict(s.prices(rows,'W'))
        windows=list(s.envelopes(source,ex,book,batch.SHARED))
        expected=16*batch.SHARED.sell-10*batch.SHARED.buy-1.
        self.assertAlmostEqual(batch.capacity(source,windows+windows),expected,places=4)
        self.assertEqual(batch.capacity(source,[]),0.)

    def test_small_account_is_not_cash(self):
        z=a.ledger(.121,.07782)
        self.assertGreater(z['wallet2'],z['card_reference'])
        self.assertLess(z['wallet2'],0.)

    def test_missing_scope_never_passes(self):
        self.assertRaises(ValueError,batch.classify,{}, {})
        screen={k:{'pooled_bound':{'upper':-1.5}} for k in s.s.ab.GROUPS}
        self.assertEqual(batch.classify(screen,{})['action'],'stop_under_model')
        screen['Res_ST']['pooled_bound']['upper']=.4
        self.assertRaises(ValueError,batch.classify,screen,{})
        self.assertEqual(batch.classify(screen,{'Res_ST':{'upper_excess':2.}})['action'],
                         'needs_disjoint_witness')
