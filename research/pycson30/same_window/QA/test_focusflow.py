"""Simulated active vs frozen original top-five bids. No external access."""
import unittest,json
from test_focuspair import paired,rows
import focusflow


def sample():
    a=[dict(r,amount=4) for r in rows()]
    b=[dict(r,filled=3 if i%5==4 else 1) for i,r in enumerate(a)]
    return a,b


def probe(a,b):
    pair=paired(a,b)
    pair['midpoint']=dict(status='visible',base=dict(held=8))
    focusflow.attach(dict(pair4=pair,wear_screen=dict(status='outer_only')))
    return pair


class Flow(unittest.TestCase):
    def test_frozen(self):
        a,b=sample()
        q=probe(a,a)
        self.assertEqual(q['status'],'original_twice')
        self.assertEqual(q['flow4']['status'],'unchanged')
        self.assertNotIn('pressure_only',q['flow4'])

    def test_four_moving(self):
        q=probe(*sample())
        self.assertEqual(q['status'],'terms_short')
        self.assertEqual(q['original_orders'],[4]*4)
        r=q['flow4']
        self.assertEqual(r['original_with_balance'],[5]*4)
        self.assertEqual(r['min_remaining_second'],[1]*4)
        self.assertEqual(r['below_best'],[1]*4)
        self.assertEqual(r['status'],'four_moving')
        self.assertNotIn('pressure_only',r)
        self.assertNotIn('abcdef01',json.dumps(q))
        self.assertNotIn('fill_trace',q)

    def test_partial_and_ties(self):
        a,b=sample()
        b[4]['filled']=1
        a[9]['price']=b[9]['price']=a[5]['price']
        q=probe(a,b)['flow4']
        self.assertEqual(q['status'],'partial')
        self.assertEqual(q['below_best'],[0,0,1,1])

    def test_other_change_disqualifies(self):
        for edit in (dict(amount=5),dict(allow_trade_locked=True),dict(price=30000),
                     dict(id=111),dict(filled=4),dict(filled=0),dict(by=None),
                     dict(filters={'float_max':.8})):
            with self.subTest(edit=edit):
                a,b=sample()
                b[4].update(edit)
                self.assertEqual(probe(a,b)['flow4']['status'],'original_short')

    def test_no_backup_or_new_choice(self):
        a,b=sample()
        b[4]['filled']=4
        b.append(dict(a[4],id=901,by=a[6]['by'],price=33000))
        self.assertEqual(probe(a,b)['flow4']['original_with_balance'],[4,5,5,5])

    def test_shared(self):
        a,b=sample()
        for i in (9,14,19):a[i]['by']=b[i]['by']=a[4]['by']
        self.assertEqual(probe(a,b)['flow4']['active_accounts'],1)

    def test_missing_mid_or_old_record(self):
        pair=paired(*sample())
        report=dict(pair4=pair,wear_screen=dict(status='outer_only'))
        focusflow.attach(report)
        self.assertEqual(pair['flow4']['status'],'materials_unproven')
        pair.pop('flow4')
        focusflow.attach(report)
        self.assertNotIn('flow4',pair)

    def test_bad_count(self):
        pair=paired(*sample())
        pair['fill_trace']['counts'][0][4]=[4,1,4]
        with self.assertRaises(ValueError):focusflow.summarize(pair)
