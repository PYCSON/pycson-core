"""Public, synthetic tests for dispatch and proof of group coverage."""
from itertools import combinations
import unittest
from test_focusbook import order
import focusgroups as g
from focusbook import OUTPUTS


def plan(i,j,n,m):
    a,b=[k for k in range(4) if k not in (i,j)]
    groups=[[i,a],[j,b]]
    counts={i:n,j:m,a:100-n,b:100-m}
    pages=[(group,[order(1+100*k+r,name=OUTPUTS[k]) for k in group for r in range(counts[k])])
           for group in groups]
    return g.classify(pages,set(),[]),[[group,2*t+1,2*t+2] for t,group in enumerate(groups)]


class Third(unittest.TestCase):
    def test_groups(self):
        for i,j in combinations(range(4),2):
            for n in range(95,101):
                for m in range(95,101):
                    stats,t=plan(i,j,n,m)
                    expected=[[k for k in range(4) if k not in (i,j)],[i],[j]]
                    result=g.third_head(stats,t)
                    self.assertEqual(result,expected if min(n,m)>=96 else None)

    def test_proof(self):
        s,t=plan(0,3,100,96)
        src=dict(focus4=s,first_groups=t)
        dest=[[[1,2],20,25],[[0],28,30],[[3],33,37]]
        self.assertEqual(g.trigger(src,dest)['reason'],'two_dominant')
        for bad in (dict(focus4=s),dict(src,first_groups=dest),dict(src,focus4=plan(0,3,95,99)[0])):
            with self.assertRaises(ValueError):g.trigger(bad,dest)
        with self.assertRaises(ValueError):g.trigger(src,dest[::-1])
        with self.assertRaises(ValueError):g.audit(s,[[[1,2],20,25],[[0],25,26],[[3],28,31]])
        self.assertIsNone(g.third_head(s,dest))
        s,t=plan(0,3,99,99)
        s[1]=g.book.first_page([],set())[1]
        self.assertIsNone(g.third_head(s,t))

    def test_two_heads_impossible(self):
        # Sorted runs 100,100,5,5. Every two-way split hides a title.
        for mask in range(1,8):
            heads=[[i for i in range(4) if bool(mask & 1<<i)==side] for side in (True,False)]
            def visible(part):
                return [i for i in part for _ in range([100,100,5,5][i])][:100]
            rows=sum(map(visible,heads),[])
            self.assertLess(min(rows.count(i) for i in range(4)),5)
