"""Synthetic controls for one shared normalized average, without market access."""
import sys,json,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import focuswear as f, focusbook as b
from fractions import Fraction as F

def rows():
    return [dict(id=j+1,name=b.OUTPUTS[j//5],by=f'abcdef01-1234-4321-abcd-{j:012d}',
                 game='csgo',price=36000-j%5,amount=2,filled=1,filters=None,
                 allow_trade_locked=False) for j in range(20)]

def screen(items):
    accepted=[]
    b.first_page(items,set(),accepted)
    return f.page(accepted,b'offline')

class TestWear(unittest.TestCase):
    def test_fifth(self):
        a=rows()
        a[4]['filters']={'float_min':.28,'float_max':.31}
        page,counts=screen(a)
        data=f.sweep(page,page)
        self.assertNotIn('abcdef01',json.dumps(data))
        d,=data['bands']
        self.assertEqual(d['same_terms'],[5]*4)
        self.assertEqual(d['min_remaining'],1)
        self.assertEqual(F(d['lo'])*f.TRANS[0][1],F('.2805'))
        self.assertEqual(F(d['hi'])*f.TRANS[0][1],F('.3095'))
        self.assertEqual(counts['wear'],[1,0,0,0])
        a[4]['by']=a[3]['by'].upper()
        cur,_=screen(a)
        self.assertEqual(f.sweep(cur,{}),dict(closest=[4,5,5,5],bands=[]))
        self.assertTrue(f.sweep(cur,page)['conflict'])

    def test_filters(self):
        for flt in [{},False,{'float_min':True},{'float_max':0.19},
                    {'paint_seeds':[]},{'float_min':.1,'stickers':[]},
                    {'float_min':.28,'float_max':.281},{'float_max':'0.33'}]:
            a=rows()
            a[4]['filters']=flt
            cur,_=screen(a)
            self.assertFalse(f.sweep(cur,{})['bands'],flt)

    def test_no_carry(self):
        a=rows()
        orig,_=screen(a)
        for change in [dict(by=None),dict(amount=1),dict(price=False),dict(new_field=0)]:
            a[4]=rows()[4]|change
            cur,_=screen(a)
            self.assertFalse(f.sweep(cur,orig)['bands'])
        for change in [dict(amount=3,filled=2),dict(filters={'float_max':.99}),
                       dict(price=29000),dict(allow_trade_locked=True)]:
            a[4]=rows()[4]|change
            cur,_=screen(a)
            d,=f.sweep(cur,orig)['bands']
            self.assertEqual(d['repeat'],[5]*4)
            self.assertEqual(d['same_terms'],[4,5,5,5])

    def test_one_owner_best_only(self):
        a=rows()
        a.append(a[0]|dict(id=99,price=45000,filters={'float_max':.30}))
        cur,_=screen(a)
        first,second=f.sweep(cur,{})['bands']
        self.assertEqual(first['depth'],[5]*4)
        self.assertEqual(first['prices'][0],[45000,35999,35998,35997,35996])
        self.assertEqual(second['prices'][0][0],36000)
        self.assertEqual(first['hi'],second['lo'])

    def test_fee_controls(self):
        a=rows()
        cur,_=screen(a)
        p=f.sweep(cur,{})['bands'][0]['prices']
        conservative=f.pressure(p,5,29828,6)
        self.assertEqual(conservative['net234'],[.285772,.284864,.283957])
        self.assertEqual(conservative['stress234'],[-.028242,-.029150,-.030057])
        self.assertFalse(conservative['line'])
        self.assertTrue(f.pressure(p,5,29828,2)['stress_line'])
        self.assertFalse(f.pressure([[90000]*5]+p[1:],9,29828,2)['controls'])
