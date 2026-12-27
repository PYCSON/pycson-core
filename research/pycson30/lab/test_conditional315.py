"""Independent small-market checks for the joint grade/recipe search."""
import itertools
import unittest

import conditional315 as z


class TestDepth(unittest.TestCase):
    def setUp(self):
        self.out = {'X':[('a',0,.8),('b',0,1.)], 'Y':[('c',0,.7),('d',0,.8)]}
        self.rows = {s+' (Field-Tested)':[[j,j+1,400-j*5,None] for j in range(5)]
                     for s in 'abcd'}

    def test_limit_stops_at_projected_wear_guard(self):
        self.rows['a (Field-Tested)'][-1][-1]=[.15,.18]
        self.assertFalse(z.tiles(self.out,self.rows,False))
        q, = z.tiles(self.out,self.rows,True)
        self.assertAlmostEqual(q[1],(.18-.0005)/.8)
        self.assertAlmostEqual(q[0],(.15+.0005)/.7)
        self.assertNotIn('X',z.active(self.out,z.levels(self.out,self.rows,True),q[1])[0])

    def test_duplicate_and_quantity(self):
        b = self.rows['a (Field-Tested)']
        b[-1][0]=1
        b.append([1,999,450,None])
        self.assertFalse(z.tiles(self.out,self.rows,True))

    def test_no_incompatible_limits(self):
        self.rows['a (Field-Tested)'][-1][-1]=[.15,.18]
        self.rows['c (Field-Tested)'][-1][-1]=[.25,.38]
        self.assertFalse(z.tiles(self.out,self.rows,True))

    def test_unknown_filter(self):
        for v in ([.15,.40], [0,.16], [.19,.17], True, 'none'):
            self.rows['b (Field-Tested)'][-1][-1]=v
            with self.assertRaises(ValueError):
                z.tiles(self.out,self.rows,True)

    def test_duplicate_book(self):
        with self.assertRaises(ValueError):
            z.tiles(self.out,self.rows,True,fixed={'a (Field-Tested)':[(2.,'ECO')]*5})

    def test_no_sell_channel(self):
        for x in self.rows['c (Field-Tested)']:
            x[2]=60
        self.assertFalse(z.tiles(self.out,self.rows,True))

    def test_top_bids_do_not_include_conditional(self):
        o = {n:[[0,10,1.5,None],[1,1,2.,[.3,.4]]] for n in (z.AUG,z.WW,z.BS)}
        self.assertEqual(set(z.bids(o).values()),{1.51})


class TestSolver(unittest.TestCase):
    def setUp(self):
        names = [z.AUG,z.WW]
        limits = {n.split(' (')[0]:v for n,v in zip(names,[(0.,.4),(0.,1.)])}
        groups = dict(zip(limits,[z.CS,z.GA]))
        self.rows=z.e.old.v.intake([
            [t,format(w+.002*j,'.7f'),4.+j*.11+i*.30,'LIS']
            for i,(t,w) in enumerate(zip(names,[.16,.39])) for j in range(6)],
            groups,limits,{'LIS'})
        self.sales=z.f.parse_sales([[z.AUG,'0.1600000',2.,'CSFloat','2026-12-21'],
            [z.WW,'0.4130000',3.1,'CSFloat','2026-12-26']],groups,limits,7)
        self.panel=z.f.Replay(self.rows,self.sales,end=z.f.ASOF)
        self.t=(.37,.414,{z.CS:('a','b'),z.GA:('c','d')},
                {n:[(u-j,'ECO') for j in range(5)] for n,u in zip('abcd',[36,47,40,42])})

    def test_free_mix_by_enumeration(self):
        p=self.panel
        for k,mode,exact in [(0,4,False),(1,4,False),(2,3,True),(2,4,False)]:
            result,_=z.best(p,[self.t],k=k,rank=mode,exact=exact)
            margins=[]
            for idx in itertools.combinations(range(len(p.seq)),10):
                q=[p.seq[i] for i in idx]
                count=sum(i>=p.n for i in idx)
                if count>k or (exact and count!=k) or len({(x.title,x.raw)for x in q})<10:
                    continue
                if sum(x.wear+x.uncertainty for x in q)>=4.14:
                    continue
                g=sum(x.group==z.GA for x in q)
                values=[((10-g)*(83-2*j)+g*(82-2*j))*.99/20-.35 for j in (2,3,4)]
                paid=sum(p.cost[i] for i in idx)
                margins.append(min(values[0]-1,values[1]-z.c.EPS,
                                   values[2] if mode==4 else float('inf'))-paid)
            self.assertAlmostEqual(result['margin'],max(margins))
            self.assertGreaterEqual(z.pack(p,self.t,k=k,rank=mode,relax=True),result['margin']-1e-8)

    def test_ideal_anchors_are_not_observations(self):
        p=z.InboundBound(self.rows,{z.AUG:8.,z.WW:6.,z.BS:9.})
        v,selected=z.best(p,[self.t],k=2,exact=True)
        self.assertEqual(v['prints'],0)
        self.assertEqual(v['theoretical_slots'],2)
        self.assertIsNone(v['mean'])
        self.assertIn('MODEL',v['sites'])
        # Granting the most favourable wear must be at least as good
        # as either concrete endpoint inside the allowed intervals.
        self.assertEqual(sum(x.source=='MODEL' for x in selected),2)
        q=p.cost[-4:]
        p.reprice(.9)
        self.assertEqual(p.cost[-4:],q)
        self.assertLess(p.cost[0],self.panel.cost[0])
        p.reprice(1.)
        p.slots={k:(lo,lo) for k,(lo,hi) in p.slots.items()}
        low=z.best(p,[self.t],k=2,exact=True)[0]
        self.assertIsNotNone(low)
        self.assertLessEqual(low['margin'],v['margin']+1e-7)

    def test_passive_wear_and_hold(self):
        limits={z.AUG:23.,z.WW:21.,z.BS:22.}
        en={g:tuple(n+' (Field-Tested)' for n in pair) for g,pair in self.t[2].items()}
        prices={n+' (Field-Tested)':v for n,v in self.t[3].items()}
        block=[(.35,.52,en,prices)]
        strict=z.passive(self.rows,block,limits)
        easy=z.passive(self.rows,block,limits,optimistic=True)
        self.assertIn('10',strict)
        v=strict['10']
        self.assertEqual(v['base'],{})
        self.assertAlmostEqual(v['cost'],z.c.cost_at(v['fill_face_cny']/z.e.FX,6))
        self.assertLess(v['mean'][1],.52)
        for k,row in strict.items():
            self.assertEqual(row['ump']+row['aug'],int(k))
            self.assertLessEqual(row['margin'],easy[k]['margin']+1e-6)
            self.assertAlmostEqual(row['margin'],min(row['net'][0]-1,
                                   row['net'][1]-z.c.EPS,row['net'][2]))
        self.assertNotIn('10',z.passive(self.rows,[(.35,.41,en,prices)],limits))

    def test_pair_budget_and_real_prints(self):
        en={g:tuple(n+' (Field-Tested)' for n in pair) for g,pair in self.t[2].items()}
        prices={n+' (Field-Tested)':v for n,v in self.t[3].items()}
        block=[(.35,.45,en,prices)]
        limits={z.AUG:23.,z.WW:21.,z.BS:22.}
        d=self.sales[0][1]
        prints=[(self.rows[i],d) for i in [6,7,8]]+[(self.rows[6],d)]
        grid=z.pair_budget(self.rows,block,limits,prints=prints)
        self.assertEqual(grid['0.42']['history']['pairs'],5)
        self.assertEqual(grid['0.45']['pair_cny'],42.)
        v=grid['0.42']
        self.assertLess(v['max_eight_cny']['cost_up_one'],v['max_eight_cny']['joint'])
        self.assertAlmostEqual(v['max_eight_cny']['joint'],v['ordinary']*(1-v['cut']['joint']))
        self.assertAlmostEqual(v['stress']['6']['net'][1]-v['stress']['0']['net'][1],
                               z.c.cost_at(.06*v['ordinary']/z.e.FX))
        self.assertLessEqual(v['ordinary'],grid['0.45']['ordinary'])
        self.assertEqual(sum(v['inputs'].values()),8)

    def test_exact_two_required(self):
        p=z.f.Replay(self.rows,self.sales[:1])
        self.assertIsNone(z.best(p,[self.t],k=2,exact=True)[0])
        self.assertIsNotNone(z.best(p,[self.t],k=2)[0])

    def test_threshold(self):
        v=z.discount(self.panel,[self.t],2,4)
        self.assertGreater(v['cut'],0.)
        self.assertAlmostEqual(v['basket']['margin'],0.)
        self.assertEqual(self.panel.fraction,1.)
        self.panel.reprice(1.-v['cut']+.001)
        self.assertLess(z.best(self.panel,[self.t],k=2)[0]['margin'],0.)

    def test_exclusion_and_concentration(self):
        self.assertIsNone(z.best(self.panel,[self.t],require=[{'other'}])[0])
        self.assertIsNone(z.best(self.panel,[self.t],exclude=lambda x:x.group==z.CS)[0])
        self.t[-1]['a']=[(900-j,'ECO') for j in range(5)]
        self.assertIsNone(z.best(self.panel,[self.t])[0])

    def test_precision_relaxation(self):
        s=self.rows[:5]+self.rows[6:11]
        upper=sum(x.wear for x in s)/10+1e-8
        t=(.37,upper,*self.t[2:])
        p=z.f.Replay(s,[])
        self.assertIsNone(z.best(p,[t])[0])
        self.assertIsNotNone(z.best(p,[t],centered=True)[0])

    def test_third_alone(self):
        x=z.best(self.panel,[self.t],k=2,rank=3,only_q3=True)[0]
        self.assertAlmostEqual(x['margin'],x['net'][1])
        with self.assertRaises(ValueError):
            z.best(self.panel,[self.t],rank=4,only_q3=True)


if __name__=='__main__':
    unittest.main()
