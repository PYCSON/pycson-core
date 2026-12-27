"""Synthetic invariants only. No network and no saved user observations."""
import unittest
from itertools import combinations

import backup73 as m


class Backup(unittest.TestCase):
    def setUp(self):
        self.book={n:[60.,56.,50.,45.] for n in m.NAMES}
        self.book[m.A]=[85.,80.,55.,52.]
        self.empty={n:{} for n in m.NAMES}
        self.public={n:{k:[] for k in m.FEEDS} for n in m.NAMES}
        self.key='Market.CSGO'
        self.public[m.A]['folder']=[[self.key,81.,33],['Waxpeer',120.,1],
                                   ['Steam Market',500.,800]]
        self.public[m.A]['price']=[[self.key,80.,None]]
        self.public[m.A]['analyst']=[['White Market',72.,0]]
        self.bids=m.relay(self.public)

    def test_no_duplication_across_relays(self):
        self.assertEqual(self.bids[m.A],{self.key:m.v.net(self.key,80.)})
        combined=m.combine(self.book,self.bids)
        self.assertEqual(sum(k==self.key for _,k in combined[m.A]),1)
        self.assertEqual(len(combined[m.A]),5)
        self.assertEqual(len(combined[m.F]),4)
        self.assertEqual(m.combine(self.book,self.bids,mode='native'),m.v.order_depth(self.book))
        self.assertEqual(m.dependencies(self.book,self.bids,51,self.public)['double_report_count'],1)

    def test_standalone_never_borrows_native(self):
        lad=m.combine(self.book,self.bids,mode='external')
        self.assertEqual(len(lad[m.A]),1)
        self.assertFalse(lad[m.F])
        self.assertEqual(m.evaluate(lad,51)['net'],[None,None,None])

    def test_missing_fourth_is_unknown(self):
        self.book[m.F].pop()
        z=m.evaluate(m.combine(self.book,self.bids),40)
        self.assertIsNone(z['net'][2])
        self.assertFalse(z['meets4'])
        self.assertEqual(z['missing4'],[m.SHORT[m.F]])

    def test_reject_invalid_data(self):
        self.public[m.A]['folder'].append([self.key,100,False])
        with self.assertRaises(ValueError):
            m.relay(self.public)
        with self.assertRaises(ValueError):
            m.combine(self.book,{**self.empty,m.F:{'Waxpeer':66}})
        self.book[m.N][1]=64
        with self.assertRaises(ValueError):
            m.combine(self.book,self.bids)

    def test_one_high_bid_shifts_at_most_one_step(self):
        self.bids[m.A][self.key]=1000
        x=m.combine(self.book,self.bids)
        y=m.combine(self.book,self.empty)
        self.assertEqual(x[m.A][2:4],y[m.A][1:3])
        self.assertEqual(x[m.F],y[m.F])
        a,b=m.evaluate(x,51),m.evaluate(y,51)
        self.assertAlmostEqual(a['net'][1]-b['net'][1],
                               .35*(80-55)*m.s.C.sell)
        self.assertAlmostEqual(a['net'][2]-b['net'][2],.35*(55-52)*m.s.C.sell)
        self.assertGreater(a['peak'],.45)
        self.assertFalse(a['meets3'])

    def test_threshold_cent_optimality(self):
        for bill in [50.,51.,52.,53.,55.,58.]:
            z=m.threshold(self.book,bill)
            def works(net):
                self.bids[m.A][self.key]=net
                return m.evaluate(m.combine(self.book,self.bids),bill)['meets3']
            if z['state']=='conditional':
                p=z['minimum_net']
                self.assertTrue(works(p))
                self.assertFalse(works(p-.01))
            else:
                self.assertTrue(works(0.) or not any(works(i/10) for i in range(901)))
        self.assertEqual(m.threshold(self.book,51.)['state'],'conditional')
        self.assertEqual(m.threshold(self.book,51.,extra=25.)['state'],'insufficient')
        self.book[m.N]=[]
        self.assertIn('missing',m.threshold(self.book,51.)['state'])

    def test_fee_and_haircut_once(self):
        x=m.combine(self.book,self.bids)
        a,b=m.evaluate(x,51),m.evaluate(x,51,extra=.35,loss=.01)
        for i in range(3):
            self.assertAlmostEqual((a['net'][i]+51)*.99-51.35,b['net'][i])

    def test_collision_does_not_reuse_a_bid(self):
        x=m.combine(self.book,self.empty)
        pair=m.two_contracts(x,51.,52.,3)
        self.assertAlmostEqual(pair['same_outcome'],.29)
        penalty=(.35**2*3+(.35**2+2*.15**2)*5)*m.s.C.sell
        self.assertAlmostEqual(pair['drop'],penalty)
        self.assertAlmostEqual(pair['second_after'],m.evaluate(x,52)['net'][1]-penalty)
        self.assertAlmostEqual(pair['total'],sum(m.evaluate(x,k)['net'][1] for k in (51,52))-penalty)
        self.assertEqual(m.two_contracts(x,51.,52.,4)['state'],'insufficient depth')

    def test_independent_identical_prices_only_charge_once_each(self):
        x={n:[(55.,'W')]*5 for n in m.NAMES}
        pair=m.two_contracts(x,51.,52.,4,loss=.01,extra=.35)
        self.assertAlmostEqual(pair['drop'],0)
        self.assertAlmostEqual(pair['total'],110*.99-103-.7)
        self.assertAlmostEqual(pair['loss_both_combined'],0)

    def test_replan_only_after_first_draw(self):
        ladder={n:[(56.,'W')]*5 for n in m.NAMES}
        ladder[m.A][-1]=(40.,'W')
        remain=m.consume(ladder,m.A)
        self.assertEqual(len(remain[m.A]),4)
        self.assertEqual(len(ladder[m.A]),5)
        self.assertEqual(len(remain[m.M]),5)
        branches=m.replan(ladder,{7:52.},0.,0.)
        self.assertEqual(branches['Wildfire']['state'],'hold')
        self.assertEqual(branches['Commemoration']['state'],'candidate')
        # .35 * price + .65 * 56 >= 52
        q=m.additional_awp(ladder,52.,0.,0.)
        self.assertEqual(q['minimum_net'],44.58)
        self.assertEqual(m.additional_awp(ladder,49.,0.,0.)['state'],
                         'no additional bid required')
        self.assertEqual(m.additional_awp(m.consume(ladder,m.A),49.)['state'],
                         'missing next bid')

    def test_actual_minimum_and_outage(self):
        sites=[self.key,'White Market']
        for n in m.NAMES:
            self.bids[n]={k:80. for k in sites}
        scan=m.scan(self.book,self.bids,51)
        self.assertEqual(scan['pair_count'],1)
        self.assertEqual(scan['robust'],1)
        z=m.smallest(self.book,self.bids,51,sites)
        # AWP alone breaches the 45% concentration limit at this price.
        self.assertEqual(len(z[3]['quotes']),2)
        keys=[(n,k) for n in m.NAMES for k in sites]
        for k in range(len(z[4]['quotes'])):
            for subset in combinations(keys,k):
                lad=m.combine(self.book,self.bids,only=set(subset))
                self.assertFalse(m.evaluate(lad,51)['meets4'])

    def test_match_only_with_max_of_both_prices(self):
        k=m.lab.AUG
        a=[[k,'0.2254321',4.3,'LIS'],[k,'0.2111111',4.,'LIS']]
        b=[[k,'0.2254321',4.2,'LIS'],[k,'0.2111111',4.,'Land']]
        title=k.rsplit(' (',1)[0]
        rows,meta=m.intersect(a,b,{title:m.lab.C},{title:(0,.4)})
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0].face_usd,4.3)
        self.assertEqual(meta['intersection'],1)

    def test_gate_has_no_external_reference(self):
        g=m.lab.gate
        rows=[[m.lab.AUG,'W',.218+.0001*j,4.4] for j in range(8)]
        rows+=[[m.lab.DJINN,'W',.6+.001*j,7.9] for j in range(4)]
        data=dict(format='check315',code='gate',kind='double',version='3.15.3',extra=.4,
                started='2026-12-27T10:00:00+08:00',pass_seconds=[0,8,33,42],elapsed=44,
                book={n:self.book.get(n,[80.,78.,76.,74.]) for n in g.OUT},
                known={n:[] for n in g.OUT},rows=rows,market_calls=0)
        result=m.gate_replay(data)
        self.assertEqual(result['state'],'native only')
        self.assertFalse(result['native']['gate3'])
        self.assertFalse(result['known']['gate3'])
        native=m.evaluate(
            m.combine({k:data['book'][k] for k in m.NAMES},self.empty),
            result['bill'],extra=.4)['net']
        for a,b in zip(result['native']['net'][1:],native):
            self.assertAlmostEqual(a,b)
        data['code']='pulse'
        with self.assertRaises(ValueError):
            m.gate_replay(data)
