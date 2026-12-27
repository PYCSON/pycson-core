"""Synthetic prices only, including missing fourth ranks."""
import unittest
import venue315 as v

A='StatTrak™ AUG | Death by Puppy'
P='StatTrak™ AUG | Momentum'
S={A:(0.,.4),P:(.05,1.)}
G={A:'CS20',P:'Prisma'}


def sample():
    asks=[[A+' (Field-Tested)',format(.21+k*.0001,'.6f'),4,'LIS'] for k in range(6)]
    asks+=[[P+' (Battle-Scarred)',format(.588+k*.0001,'.6f'),5,'Land'] for k in range(4)]
    names=['StatTrak™ '+n for n in ('AWP | Wildfire (Well-Worn)','FAMAS | Commemoration (Field-Tested)',
                                   'M4A4 | The Emperor (Well-Worn)','Five-SeveN | Angry Mob (Field-Tested)')]
    b={n:[(55-r,'venue'+str(r)) for r in range(4)] for n in names}
    return v.intake(asks,G,S,{'LIS','Land'}),b


class TestVenue(unittest.TestCase):
    def test_no_relay_or_volume_cloning(self):
        f=lambda k,n,d='today':{'x':dict(recency=d,orders=[[k,n,104]])}
        p=v.merge([f('CSFloat',52),f('CSFloat',50),f('Steam Market',125),
                   f('Waxpeer',12,'last week')])
        self.assertEqual(p,{'x':{'CSFloat':50}})
        self.assertIsNone(v.score({'x':1},v.rank_sites(p),4,2))

    def test_net_first(self):
        d=v.rank_sites({'x':{'Market.CSGO':31,'ECOSteam':30}})
        self.assertEqual(d['x'][0][1],'ECOSteam')
        self.assertAlmostEqual(v.net('Waxpeer',50),v.s.C.sell*50-.99)

    def test_missing_fourth(self):
        w={'x':.35,'b':.65}
        t={'x':[(35,'k')]*3,'b':[(50,'b')]*4}
        self.assertIsNone(v.score(w,t,40,4))
        n,p=v.missing_floor(w,t,40,4)
        t[n].append((p,'z'))
        self.assertAlmostEqual(v.score(w,t,40,4),0)
        t['b'].pop()
        t['x'].pop()
        self.assertIsNone(v.missing_floor(w,t,40,4))

    def test_invoice(self):
        r,t=sample()
        z=v.search(r,t,4,forced=v.SIX)
        self.assertAlmostEqual(z['spend'],44*1.02*v.s.HOLD)
        self.assertAlmostEqual(z['net'][3],52-44*1.02*v.s.HOLD)
        self.assertAlmostEqual(z['peak'],.30)
        self.assertNotIn('lots',z)
        self.assertIsNone(v.search(v.pad(r,.01),t,4,forced=v.SIX))

    def test_rank_shortage(self):
        r,t=sample()
        next(iter(t.values())).pop()
        self.assertIsNone(v.search(r,t,4))
        self.assertIsNone(v.search(r,t)['net'][3])

    def test_collisions(self):
        r,_=sample()
        old=v.intake([[A+' (Field-Tested)','0.2100',3,'W']],G,S,{'W'})
        self.assertFalse(v.i.unique_to(old,r)[0])
        self.assertEqual(len(v.i.unique_to(r+r,[])[0]),10)

    def test_threshold(self):
        h=1.028*v.i.r.carry(7)
        z=dict(net=[1.,1.2,.5,.1],spend=60,past_cost=4*h,past=1)
        q=v.budget(z)
        self.assertAlmostEqual(q['cap4'],4+.1/h)
        self.assertAlmostEqual(q['cap3'],4+.2/h)
        self.assertLess(q['cap4_down1'],4)

    def test_unpriced(self):
        for k,p in [('market',5),('DMarket',0),('CSFloat',float('inf'))]:
            with self.assertRaises(ValueError):
                v.net(k,p)
        with self.assertRaises(ValueError):
            v.intake([[A+' (Field-Tested)','0.1500',5,'W']],G,S,{'W'})
