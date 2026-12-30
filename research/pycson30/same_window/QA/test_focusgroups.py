"""No cross-page rescues. Test title partitions and time boundaries."""
import unittest
from test_focusbook import order
import focusgroups as g
from focusbook import OUTPUTS,first_page


class Groups(unittest.TestCase):
    def test_trigger(self):
        stats=first_page([order(i) for i in range(1,101)],set())
        self.assertEqual(g.split(stats),[[1,2,3],[0]])
        stats[0]['public']=99
        self.assertIsNone(g.split(stats))
        self.assertIsNone(g.split([dict(public=25)]*4))

    def test_disjoint(self):
        a=[order(i) for i in range(1,101)]
        b=[order(i,name=OUTPUTS[3]) for i in range(101,201)]
        stats=g.classify([([0],a),([1,2,3],b)],{101},[])
        self.assertTrue(g.audit(stats,[[[0],1,2],[[1,2,3],3,4]]))
        self.assertEqual(stats[-1]['accounts'],99)
        for trace in (None,[[[0],1,2],[[1,2,3],2,4]],[[[0],1,2],[[0,1,2,3],3,4]],
                      [[[0,3],1,2],[[1,2],3,4]]):
            with self.assertRaises(ValueError):g.audit(stats,trace)

    def test_reject_duplicate_or_misrouted(self):
        for b in (order(2),order(1,name=OUTPUTS[1])):
            with self.assertRaises(ValueError):
                g.classify([([0],[order(1)]),([1,2,3],[b])],set(),[])
