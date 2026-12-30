"""Synthetic first-page identity and cache boundary controls."""
import json
import unittest
from types import SimpleNamespace
from fractions import Fraction as F
from test_focuswear import rows,screen
import focusbook
import focuspair


def paired(one,two,second=2100):
    a,_=screen(one)
    b,_=screen(two)
    data=focuspair.compare(a,b)
    assert 'abcdef01' not in json.dumps(data)
    data.update(second_page=focusbook.first_page(two,set()),bounds=[1000,1099,second,2300])
    return focuspair.assess(data,1000,2300,[SimpleNamespace(wear=F('.2'))]*8,dict(status='outer_only'))


class TestPaired(unittest.TestCase):
    def test_cache(self):
        self.assertEqual(paired(rows(),rows(),2099)['status'],'clock_or_cache')
        q=paired(rows(),rows())
        self.assertEqual(q['cache_clearance_ms'],1)
        self.assertEqual(q['original_orders'],[5]*4)
        self.assertEqual(q['increased_filled'],[0]*4)
        self.assertNotIn('pressure_only',q)
        self.assertFalse(q['execution_verified'])

    def test_cross_product(self):
        a=rows()
        for i,r in enumerate(a):r['by']=a[i%5]['by']
        q=paired(a,a)
        self.assertEqual(q['distinct_across_four'],5)
        self.assertEqual(q['original_accounts'],[5]*4)

    def test_no_rescue(self):
        a=rows()
        a.append(dict(a[4],price=31000,by=a[5]['by'],id=21))
        b=[r for r in a if r['id']!=5]
        q=paired(a,b)
        self.assertEqual(q['second_top'],[5]*4)
        self.assertEqual(q['original_accounts'],[4,5,5,5])
        self.assertEqual(q['status'],'buyer_short')

    def test_no_wear_switch(self):
        a=rows()
        a[4]['filters']={'float_max':.27}
        a.append(dict(a[4],id=21,filters={'float_min':.27}))
        q=paired(a,[r for r in a if r['id']!=5])
        self.assertEqual(q['status'],'buyer_short')

    def test_multiple_orders_one_buyer(self):
        a=rows()
        a.append(dict(a[4],price=39000,id=21))
        q=paired(a,rows())
        self.assertEqual(q['original_accounts'],[5]*4)
        self.assertEqual(q['original_orders'],[4,5,5,5])
        self.assertEqual(q['status'],'terms_short')
