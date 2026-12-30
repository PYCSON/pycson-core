"""Synthetic routing decisions only. No transported orders."""
import unittest
from fractions import Fraction
from itertools import product
import focusgroups as g


def stats(public,depth):
    return [dict(public=n,accounts=d) for n,d in zip(public,depth)]


def plan(public,depth):
    return g.split(stats(public,depth),dict(closest=depth,bands=[]))


class Split(unittest.TestCase):
    def test_only_when_capped_and_short(self):
        a=stats([85,5,5,5],[85,5,5,4])
        self.assertIsNone(g.split(a))
        self.assertIsNone(g.split(a,dict(conflict=True)))
        self.assertIsNone(g.split(a,dict(closest=[85,5,5,5],bands=[{}])))
        self.assertIsNone(plan([84,5,5,5],[84,5,5,4]))
        self.assertEqual(plan([85,5,5,5],[85,5,5,4]),[[3],[0,1,2]])
        self.assertEqual(plan([85,5,5,5],[85,5,4,4]),[[2,3],[0,1]])
        self.assertEqual(plan([100,0,0,0],[100,0,0,0]),[[1,2,3],[0]])

    def test_replay_cannot_substitute_groups(self):
        prev=dict(focus4=stats([85,5,5,5],[85,5,5,4]),
                  wear4=dict(closest=[85,5,5,4],bands=[]))
        trace=[[[3],1,2],[[0,1,2],3,4]]
        self.assertEqual(g.trigger(prev,trace)['reason'],'eligible_short')
        with self.assertRaises(ValueError):g.trigger(prev,trace[::-1])
        with self.assertRaises(ValueError):g.trigger(dict(prev,first_groups=trace),trace)
        with self.assertRaises(ValueError):g.trigger(dict(prev,wear4=dict(closest=[85,5,5,3],bands=[])),trace)

    def test_all_partitions(self):
        for counts in ([85,5,5,5],[5,5,5,85],[25]*4,[30,17,46,7]):
            for depth in product((0,3,4,5),repeat=4):
                if min(depth)==5:continue
                groups=plan(counts,depth)
                self.assertEqual(sorted(sum(groups,[])),list(range(4)))
                def score(parts):
                    ratios=[]
                    for group in parts:
                        need=sum(5-depth[i] for i in group)
                        if need:ratios.append(Fraction(100-sum(counts[i] for i in group),need))
                    return min(ratios)
                self.assertEqual(score(groups),max(score([[j for j in range(4) if b[j]==v]
                                 for v in (0,1)]) for b in product((0,1),repeat=4) if 0<sum(b)<4))
