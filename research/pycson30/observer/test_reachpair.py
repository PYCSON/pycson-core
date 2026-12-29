"""Synthetic only. Exercise Feed -> local journal -> desktop B/C/D."""
import itertools,json,unittest
from fractions import Fraction as F
from unittest.mock import patch
import test_weargap as w
import waxrefresh


class Reach(w.Scenario):
    def item(self,row,n,k,count):
        row=super().item(row,n,k,count)
        if self.kind=='high':
            row['float']=round((.386 if k<4 else .1544)+k*.00001,6)
        return row

    def book(self,t,rows,n,mode):
        super().book(t,rows,n,mode)
        # Common exit bands below, above, inside-but-unresolved and
        # inside-and-immediately-usable, respectively.
        a,b,c,d={'high':(.374,.378,.256,.259),
                 'inner':(.254,.260,.174,.178),
                 'usable':(.290,.295,.197,.203)}.get(self.kind,(.223,.230,.153,.158))
        for row in rows:
            if row['id']==105:
                row['filters']={'float_min':a,'float_max':b}
            if row['id']==135:
                row['filters']={'float_min':c,'float_max':d}


def run(case='one',delay=600,old=False):
    with patch.object(w,'Scenario',Reach):
        return w.run(case,delay,old)


CONTROLS=('one','pair','mixed','cut','high','inner','usable')


def oracle():
    # Independent exact enumeration over eight or nine held slots and
    # one/two potential arrivals. No pricing or eligibility inferred.
    name='StatTrak™ UMP-45 | Neo-Noir (Well-Worn)'
    xs=[F(380+j*6,1000) for j in range(12)]
    rows=[[1,j,1,float(x),None,None,'instant'] for j,x in enumerate(xs)]
    outer=waxrefresh.envelope(rows,{1:name})
    values=[]
    for held in (8,9):
        for lots in itertools.combinations(xs,held):
            for extra in itertools.product((0,F(1,4),F(2,5),1),repeat=10-held):
                values.append((sum(lots)+sum(extra))/10)
    assert (min(values),max(values))==outer
    return dict(checked=len(values),outer=list(map(str,outer)),
                outside=sum(not outer[0]<=x<=outer[1] for x in values))


class TestReach(unittest.TestCase):
    def test_bounds(self):
        self.assertEqual(oracle()['outside'],0)
        a,b=F(1,3),F(1,2)
        for lo,hi,expected in ((0,a,False),(a,b,True),(b,1,True),(b+F('1e-30'),1,False)):
            self.assertEqual(waxrefresh.intersects((a,b),lo,hi),expected)
        self.assertIsNone(waxrefresh.envelope([],{}))

    def test_recovery(self):
        for case in (*CONTROLS[:5],'all_allow','missing','blank'):
            d=run(case)
            q=d['B']
            self.assertEqual(q['before_wear'],[5]*4)
            self.assertEqual((q['no_common_wear'],q['min_joint_missing']),(False,0))
            self.assertEqual((q['free_slots'],q['min_missing_in_outer']),(2,2))
            lo,hi=map(F,q['material_outer'])
            if case=='high':self.assertLess(hi,F('.513'))
            else:self.assertGreaterEqual(lo,F('.315'))
            self.assertEqual(q['before'],[4,5,5,4])
            self.assertEqual(q['independent_pair'],[5]*4)
            self.assertEqual(d['original'],[10]*3)
            self.assertEqual(d['spans'],[28200,23600,23600])
            self.assertEqual(d['depth'],[5]*4)
            self.assertTrue(q['accepted'] and d['stress'])
            self.assertFalse(q['anonymous_used'] or d['substitutions'] or d['executed'])
            self.assertIsNone(d['ev'])
            self.assertEqual(d['locked_listing'] is True,case=='all_allow')

    def test_preserve_direct_and_unresolved(self):
        for case in ('inner','usable'):
            d=run(case)
            self.assertEqual(d,run(case,old=True))
            self.assertFalse(d['B'])
            self.assertEqual(bool(d['stress']),case=='usable')
            # Even if admission misfires, reread B from the journal.
            with patch.object(waxrefresh,'request',side_effect=['','reach_gap','','']):
                forced=run(case)
                self.assertIn('refresh_direct_available',forced['skips'])
                self.assertFalse(forced['locked'])

    def test_legacy(self):
        for case in CONTROLS[:5]:
            d=run(case,old=True)
            self.assertEqual((len(d['calls']),d['elapsed']),(6,23600))
            self.assertFalse(d['locked'] or d['stress'])

    def test_veto(self):
        for case in ('weak','bad_owner','wrong_type','seed_filter','expired','three',
                     'mixed_three','duplicate_item','expensive_new'):
            self.assertNotIn('group3',run(case)['calls'],case)
        for case in ('persistent','self','duplicate','qty','terms','drift','price','lost',
                     'changed','late_null','stale','overlap','replaced','wrong_account'):
            d=run(case)
            self.assertFalse(d['B'].get('accepted') or d['stress'],case)
        self.assertTrue(run(delay=857)['stress'])
        self.assertEqual(run(delay=858)['status'],'cut_over_30s')

    def test_frozen(self):
        for case in ('D_swap','late_price','replace_C'):
            d=run(case)
            self.assertTrue(d['B']['accepted'])
            self.assertFalse(d['substitutions'] or d['stress'])
        self.assertEqual(run('D_swap')['depth'],[5,5,5,4])


if __name__=='__main__':
    samples={k:run(k) for k in (*CONTROLS,'D_swap','replace_C','late_price','drift','qty','self','weak')}
    print(json.dumps(dict(synthetic=True,market_windows_added=0,ms_per_request=600,
                          cases=samples,oracle=oracle(),controls={k:run(k,old=True) for k in CONTROLS}),
                     indent=2,sort_keys=True))
