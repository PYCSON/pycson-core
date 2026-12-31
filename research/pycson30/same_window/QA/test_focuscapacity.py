"""Synthetic prefix bounds. No stale accounts are passed to the current book."""
import unittest
from itertools import product
from test_focusbook import order
import focusgroups as g
import focuswear as wear
from focusbook import OUTPUTS,first_page


def inputs(counts,cap):
    return [dict(public=n,accounts=c,before_uuid=c,conditional=0) for n,c in zip(counts,cap)]


class TestCapacity(unittest.TestCase):
    def test_prefix_aliases(self):
        rows=[order(i) for i in range(1,96)]
        rows.extend(order(i,name=OUTPUTS[1]) for i in range(96,101))
        rows[-1]['by']=rows[-2]['by'].upper()
        rows[-1]['filters']={'float_min':.01}
        accepted=[]
        stats=first_page(rows,set(),accepted)
        page,_=wear.page(accepted,b'synthetic')
        cap=g.capacity(page)
        self.assertEqual(cap,[95,4,0,0])
        details=wear.sweep(page,{})
        plan,reason=g.route(stats,details,cap)
        self.assertEqual(plan,[[1,2,3],[0]])
        self.assertEqual(reason['old_slack'],[90,-1])
        self.assertEqual(reason['new_slack'],[84,5])

    def test_edges(self):
        def run(n,c):
            return g.route(inputs(n,c),{'bands':[]},c)
        self.assertIsNone(run([94,5,1,0],[5,4,1,0])[1])  # exact room
        self.assertIsNone(run([95,5,0,0],[5,5,0,0])[1])
        self.assertIsNone(run([100,0,0,0],[4,0,0,0])[1]) # impossible on either page
        self.assertIsNotNone(run([87,9,4,0],[5,0,4,0])[1])
        self.assertEqual(run([94,5,0,0],[5,0,0,0]),(None,None))

    def test_replay(self):
        c=[5,4,0,0]
        prev=dict(focus4=inputs([95,5,0,0],c),wear4={'bands':[]})
        old=[[[2,3],1,2],[[0,1],3,4]]
        new=[[[1,2,3],1,2],[[0],3,4]]
        self.assertEqual(g.trigger(prev,old)['reason'],'row_short')
        with self.assertRaises(ValueError):g.trigger(prev,new)
        prev['capacity4']=c
        self.assertEqual(g.trigger(prev,new)['reason'],'prefix_short')
        with self.assertRaises(ValueError):g.trigger(prev,old)
        for bad in (None,[],[5,True,0,0],[5,3,0,0],[5,5,0,0]):
            with self.assertRaises(ValueError):g.trigger(dict(prev,capacity4=bad),new)

    def test_partitions(self):
        # An independent check over all seven bipartitions. New routing
        # requires both impossibility of the old plan and room in a new one.
        for n in ([95,5,0,0],[5,91,0,4],[80,8,8,4],[3,3,90,4],[0,0,0,100],
                  [8,34,56,2],[19,40,1,40],[0,49,50,1]):
            for c in product(*(range(min(5,num)+1) for num in n)):
                stats=inputs(n,c)
                raw=g.split(stats)
                def fits(split):
                    return all(sum(n[i]+5-c[i] for i in side)<=100 for side in split)
                possible=any(fits([[i for i in range(4) if (mask>>i)&1==v] for v in (0,1)])
                             for mask in range(1,8))
                plan,why=g.route(stats,{'bands':[]},list(c))
                self.assertEqual(bool(why),not fits(raw) and possible)
                self.assertEqual(fits(plan),possible)
                if not why:self.assertEqual(plan,raw)
