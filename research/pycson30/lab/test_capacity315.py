import unittest
import capacity315 as c


class TestCapacity(unittest.TestCase):
    def test_floor(self):
        z=dict(weights={'a':.3,'b':.7},spend=50.,sources={'LIS':10})
        b=dict(a=[(36,'A'),(35,'B'),(34,'C')],b=[(61,'A')]*4)
        result=c.minimum_exit(z,b)
        self.assertAlmostEqual(result['net'],(50-.7*61)/.3)
        self.assertTrue(result['possible'])
        self.assertGreater(c.minimum_exit(z,b,.01,.35)['net'],result['net'])
        self.assertFalse(c.minimum_exit(z,b,.1,0.)['possible'])
        self.assertIsNone(c.minimum_exit(z,dict(a=b['a'],b=[])))
        b['a'][0]=(36,'Waxpeer')
        self.assertIsNone(c.minimum_exit(z,b)['wax_face'])

    def test_disjoint(self):
        from types import SimpleNamespace
        lot=SimpleNamespace
        items=[lot(title='a',raw=j*.01) for j in range(12)]
        used={'lots':[['a',x.raw] for x in items[:10]]}
        self.assertEqual(c.strip(items,used),items[10:])
        used['lots'][-1]=used['lots'][0]
        with self.assertRaises(ValueError):
            c.strip(items,used)

    def test_catalogue_isolation(self):
        original=c.s.EX
        with c.expanded():
            self.assertEqual(len(c.s.EX),len(original)+6)
            self.assertFalse(set(c.s.EX)&set(c.s.rv.ds.OMIT))
        self.assertIs(c.s.EX,original)

    def test_discount_only_as_sensitivity(self):
        import pricegate315 as solver
        import test_venue315 as fixture
        rows,ladder=fixture.sample()
        # Six A at 4, four P at 5. Use equal net at all ranks.
        sub={n:[q/c.s.C.sell for q in (50,49,44,43)] for n in ladder}
        result=solver.discount(rows,sub,2,3)
        z=result['first']
        self.assertFalse(result['previous']['passed'])
        self.assertTrue(z['passed'])
        self.assertAlmostEqual(z['spend'],(44-10*z['points']/1000)*1.02*c.s.HOLD,places=6)
        self.assertTrue(all(not x.marked for x in rows))

    def test_hypothetical_quote_is_not_an_order(self):
        a=c.gate.WILDFIRE
        b=c.gate.title('SSG 08 | Dragonfire',2)
        z=dict(weights={a:.35,b:.65},spend=55)
        book={a:[80.,70.,65.,60.]}
        old=c.old_order_sensitivity(z,book,None)
        self.assertNotIn('conditional_net',old['3'])
        r=c.old_order_sensitivity(z,book,old['3']['dragonfire_required'])
        self.assertAlmostEqual(r['3']['conditional_net'],0.)
        self.assertAlmostEqual(r['3']['wildfire_required'],65.)

    def test_public_cash_reprice(self):
        import reprice315 as rp
        g=c.gate
        p=c.v.f.pulse.P
        codes=[('Five-SeveN | Fowl Play',2,1,.19),('Five-SeveN | Fowl Play',3,1,.41),
               ('P90 | Shallow Grave',2,3,.18),('Dual Berettas | Melondrama',2,3,.21),
               ('XM1014 | XOXO',2,2,.23)]
        groups={n.rsplit(' (',1)[0]:r[0] for n,r in p['inputs'].items()}
        schema={n.rsplit(' (',1)[0]:r[1:] for n,r in p['inputs'].items()}
        src=[[g.title(name,k),format(raw+j/1000,'.7f'),5.,'LIS']
             for name,k,m,raw in codes for j in range(m)]
        seq=c.v.intake(src,groups,schema,{'LIS'})
        book={k:[60.,57.,55.,52.] for k in p['outputs']}
        z=rp.fixed(seq,book)
        self.assertAlmostEqual(z[0]['spend'],50*1.02*c.s.HOLD)
        self.assertAlmostEqual(z[-1]['spend'],(40*.94+10*.8)*1.02*c.s.HOLD)
        self.assertIsNone(rp.fixed(seq[:-1],book))
