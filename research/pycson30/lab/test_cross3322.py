"""Synthetic 3.15.2 snapshots and cross-source budget checks."""
from dataclasses import replace
import unittest
import cross3322 as c

P=c.v.f.pulse.P


def fixture():
    kinds=('Dual Berettas | Melondrama','P90 | Shallow Grave','XM1014 | XOXO','Five-SeveN | Fowl Play')
    rows=[]
    for name,k in zip(kinds,[3,3,2,2]):
        title='StatTrak™ '+name+' (Field-Tested)'
        for j in range(k):
            rows.append([title,'W',.223+.001*j,5.])
    return dict(format='check315',kind='double',code='pulse',reason='checked',extra=.2,
                started='2026-12-27T10:00:00+08:00',pass_seconds=[0,8,30,41],elapsed=43,
                rows=rows,first=rows,book={n:[59.,57.,55.,52.] for n in P['outputs']},
                known={n:[] for n in P['outputs']},market_calls=0)


class Cross(unittest.TestCase):
    def setUp(self):
        self.d=fixture()
        self.book=self.d['book']
        self.rows=[]
        for n,site,raw,p in self.d['rows']:
            g,a,b=P['inputs'][n]
            self.rows.append(c.i.Incoming(n,g,'proxy',p,(raw-a)/(b-a),0.,raw,0.,
                                          False,'A',c.t.LATE,p))

    def test_expense(self):
        z=c.pulse_report(self.d)
        self.assertEqual(z['venues'],{'W':10})
        self.assertAlmostEqual(z['orders']['net'][1],55*c.s.C.sell-c.v.f.pulse.e.expense({'W':50.},.2))
        self.assertFalse(z['known_buyers']['eligible'])

    def test_wallet_residue(self):
        self.d['rows'][-1][1]='Market'
        self.d['rows'][-1][3]=2
        self.d['market_calls']=2
        z=c.pulse_report(self.d)
        self.assertAlmostEqual(z['paid'],c.v.f.pulse.e.expense({'W':45.,'Market':2.},.2)-.99)

    def test_thin_fourth(self):
        next(iter(self.book.values())).pop()
        z=c.pulse_report(self.d)
        self.assertIsNone(z['orders']['pass4'])
        self.assertIsNone(z['orders']['net'][2])
        next(iter(self.book.values())).pop()
        self.assertEqual(c.pulse_report(self.d)['state'],'missing_third')

    def test_first_view(self):
        self.d.update(kind='prefilter',reason='far',known={},rows=[],pass_seconds=[0,8])
        self.assertFalse(c.pulse_report(self.d)['confirmed'])

    def test_duplicate(self):
        clone=replace(self.rows[1],source='B',face_usd=1.)
        self.assertIsNone(c.price(self.rows[1:]+[clone],[],self.book))
        z=c.price(self.rows+[clone],[],self.book)[0]
        self.assertAlmostEqual(z['total'],46*c.PRICE)

    def test_no_complement(self):
        z=c.price(self.rows,[],self.book,cut_pair=.2,cut_eight=.06,per_site=.35)[0]
        self.assertAlmostEqual(z['total'],(40*.94+10*.8)*c.PRICE+.35)
        self.assertEqual(z['missing'],0)

    def test_one_grade_minimum(self):
        x=self.rows[0]
        q=c.Floor(x.group,x.title,'C',2.,3,.15,.38)
        self.assertIsNone(c.price(self.rows[2:],[q],self.book))
        self.assertIsNone(c.price(self.rows[2:],[q],self.book,per_quote=3,max_floors=1))
        z=c.price(self.rows[2:],[q],self.book,per_quote=2)[0]
        self.assertEqual(z['missing'],2)
        with self.assertRaises(ValueError):
            c.budgets(z,c.terms(self.book)[2])

    def test_no_rounding_escape(self):
        xs=[replace(x,wear=.299) for x in self.rows]
        self.assertIsNone(c.price(xs,[],self.book))
        xs[0]=replace(xs[0],wear=.298)
        self.assertIsNotNone(c.price(xs,[],self.book))

    def test_source_charge(self):
        x=replace(self.rows[0],source='B',face_usd=4.95)
        z=c.price(self.rows+[x],[],self.book,per_site=.35)[0]
        self.assertEqual(z['sources'],{'A':10})
        self.assertAlmostEqual(z['total'],50*c.PRICE+.35)

    def test_reject_historical(self):
        with self.assertRaises(ValueError):
            c.price(self.rows+[replace(self.rows[0],marked=True)],[],self.book)
        with self.assertRaises(ValueError):
            c.price(self.rows+[replace(self.rows[0],day=c.t.EARLY)],[],self.book)

    def test_losing_mirror(self):
        duplicate=replace(self.rows[0],source='C',face_usd=3.)
        spare=replace(self.rows[0],raw=.2247,wear=.2247,face_usd=5.25)
        result=c.fallback(self.rows+[duplicate,spare],self.book)
        entry=next(q for q in result['one_lost'] if q['venue']=='C')
        self.assertAlmostEqual(entry['after']['premium'],2.25*c.PRICE)
        self.assertIsNone(result['disjoint'])

    def test_deal_does_not_follow_replacement(self):
        spare=replace(self.rows[-1],raw=.2251,wear=.2251,face_usd=5.25)
        result=c.fallback(self.rows+[spare],self.book,cut_pair=.2)
        entry=result['one_lost'][-1]
        self.assertAlmostEqual(entry['after']['premium'],1.25*c.PRICE)
        self.assertAlmostEqual(entry['portable']['premium'],.2*c.PRICE)

    def test_prefilter_short(self):
        self.d.update(kind='prefilter',reason='no_depth',known={},rows=[],pass_seconds=[0,8])
        next(iter(self.book.values())).clear()
        ans=c.pulse_report(self.d)
        self.assertEqual(ans['incomplete_outputs'],1)
        self.assertNotIn('unverified_only',ans)
        self.assertFalse(ans['confirmed'])

    def test_require_one_new_piece(self):
        x=self.rows[0]
        q=c.Floor(x.group,x.title,'C',8.,1,.22,.22)
        z=c.price(self.rows,[q],self.book,minimum_floors=1)[0]
        self.assertEqual(z['missing'],1)
        self.assertAlmostEqual(z['total'],53*c.PRICE)
        self.assertIsNone(c.price(self.rows,[],self.book,minimum_floors=1))
        with self.assertRaises(ValueError):
            c.price(self.rows,[q],self.book,max_floors=0,minimum_floors=1)

    def test_prefilter_diagnostic_only(self):
        self.d.update(kind='prefilter',reason='far',known={},rows=[],pass_seconds=[0,8])
        ans=c.pulse_report(self.d)
        self.assertFalse(ans['confirmed'])
        self.assertNotIn('orders',ans)
        self.assertAlmostEqual(ans['unverified_only']['net'][1],
                               55*c.s.C.sell-c.v.f.pulse.e.expense({'W':50.},.2))
