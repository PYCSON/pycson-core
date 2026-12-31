"""Synthetic controls for fixed-eight buyer evidence."""
from types import SimpleNamespace
from fractions import Fraction as F
import unittest
from test_focuswear import rows,screen
import anchor8 as a
import focusbook,focusfloor,focuswear,focuspair


def base(family=0):
    return [SimpleNamespace(bucket=i,wear=F('.4'),family=family,base=True) for i in range(8)]


def band(lo,hi):
    return dict(lo=lo,hi=hi,depth=[5]*4)


def experiment(edit=lambda b:None):
    first,second=rows(),rows()
    edit(second)
    left,right=screen(first)[0],screen(second)[0]
    wear=focuswear.sweep(left,{})
    wear.update(first_curve=focusfloor.curve(left))
    info=focuspair.compare(left,right)
    info.update(bounds=[1000,1100,2300,2400],second_page=focusbook.first_page(second,set()),
                retention=focusfloor.curve(right,left))
    route=dict(wear4=wear,pair4=info)
    report=dict(retained=8,wear_screen=dict(status='outer_only',min_mean='79/200'),
                first_page=focusbook.first_page(first,set()),bid_start_ms=1000,bid_end_ms=2400,
                b_depth=dict(status='no_material_pair'),
                pair4=dict(status='outer_only',midpoint=dict(status='visible'),
                           closing=dict(bracketed_items=8),second_page=info['second_page']))
    return report,route


class Anchor(unittest.TestCase):
    def test_primary_only(self):
        # Eight CS20 require at least one Gallery input, minimum .38, not .375.
        tiny=[band('.395','.3955')]
        self.assertIsNone(a.choose(base(1),tiny))
        self.assertEqual(a.choose(base(),tiny),(F('.395'),F('.3955')))
        self.assertIsNone(a.choose(base(),[band('.31','.395')]))

    def test_preceding_splits(self):
        single=a.choose(base(),[band('.4','.5')])
        self.assertEqual(single,a.choose(base(),[band('.4','.43'),band('.43','.5')]))
        self.assertEqual(a.choose(base(),[band('.4','.42'),band('.43','.45')]),
                         (F('.4'),F('.42')))
        with self.assertRaises(ValueError):
            a.choose(base(),[band('.4','.44'),band('.43','.45')])

    def test_never_switch(self):
        def extra(page):
            page.append(dict(page[-1],id=250,by=page[0]['by'],filters={'float_max':.22},price=50000))
        results=[]
        for args in ((),(extra,)):
            report,route=experiment(*args)
            a.attach(report,route,base())
            results.append(report['anchor8'])
        self.assertEqual(results[0]['normalized_mean'],results[1]['normalized_mean'])
        self.assertEqual(results[0]['status'],'same_five')
        self.assertNotIn('pressure_only',results[0])

    def test_no_fallback(self):
        for key,change in [('wear_screen',dict(status='supplement_lost')),
                           ('b_depth',dict(status='short')),
                           ('pair4',dict(closing={})),('pair4',dict(midpoint=dict(status='base_short')))]:
            report,route=experiment()
            report[key].update(change)
            a.attach(report,route,base())
            self.assertNotIn('anchor8',report)

    def test_retention_and_cache(self):
        for field in ('counts','clock','trace'):
            report,route=experiment()
            info=route['pair4']
            if field=='counts':info['retention'][0][2][3]=4
            if field=='clock':info['bounds'][2]=2100
            if field=='trace':info['bands'][0]['fill_trace']['counts'][3][4]=[2,1,2]
            with self.assertRaises(ValueError):a.attach(report,route,base())
            self.assertNotIn('anchor8',report)
