"""Synthetic data only. Production parser and receiver, local temporary WAL."""
import contextlib,io,json,unittest
from functools import lru_cache
import test_ready as base

@lru_cache(None)
def run(k):
    z=base.h.f.Series()
    with contextlib.redirect_stdout(io.StringIO()):
        try:return base.scenario(z,{'lost':'dLost','nine':'nine'}.get(k,'sparse'),'event_'+k)
        finally:z.doCleanups()

def cuts(k):
    return run(k)['follow']['book_events']['cuts']

from unittest.mock import patch
from copy import deepcopy
import hashlib
MODES=('good server buyer editIn editBefore tick thin mixed nine lost new newOld newOther up fee shop early edge missing '
       'channel cool born frozen condition otherType oldD merge recycled').split()

def wire(k):
    return base.observations('later_event_'+k,6460,4580,0)

def replay(data):
    z=base.h.f.Series()
    with patch.object(base,'observations',return_value=data),contextlib.redirect_stdout(io.StringIO()):
        try:return base.scenario(z,'sparse','event_good')
        finally:z.doCleanups()

def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()

class Event(unittest.TestCase):
    def test_cause_not_identified(self):
        self.assertEqual(wire('server'),wire('buyer'))
        for k in ('server','buyer'):
            self.assertEqual(run(k)['follow']['unit_span']['cuts'][-1]['excluding_coincident_ticks']['seats'],20)
            for row in cuts(k)[1:]:
                self.assertEqual(row['including_tick_only']['seats'],20)
                self.assertEqual(row['new_or_price']['depth'],[0]*4)
                self.assertIsNone(row['new_or_price']['conditional'])
    def test_cannot_date_the_edit(self):
        self.assertEqual(wire('editIn'),wire('editBefore'))
        self.assertEqual(cuts('editIn'),cuts('editBefore'))
        self.assertEqual(cuts('editIn'),cuts('good'))
    def test_change_and_reversal(self):
        c,d=cuts('good')[1:]
        self.assertEqual(c['page_rows'][2],dict(down=1,born=5))
        self.assertEqual(cuts('up')[1]['page_rows'][2]['up'],1)
        self.assertNotEqual(c['new_or_price']['conditional'],d['new_or_price']['conditional'])
        self.assertTrue(d['new_or_price']['conditional']['pressure_line_stress'])
        self.assertFalse(d['new_only']['conditional']['pressure_line'])
        self.assertEqual(d['new_only']['conditional']['pressure_stress_234_usd'][-1],-2.466658)
        self.assertEqual(d['new_or_price']['conditional']['pressure_stress_234_usd'][-1],1.596586)
        self.assertEqual(cuts('thin')[2]['new_only']['seats'],19)
        self.assertIsNone(cuts('thin')[2]['new_only']['conditional'])
        self.assertEqual(cuts('thin')[2]['new_or_price']['seats'],20)
        self.assertEqual(cuts('tick')[2]['new_or_price'],d['new_only'])
    def test_new_orders(self):
        self.assertEqual(cuts('new')[1]['new_only']['depth'],[6]*4)
        self.assertEqual(cuts('mixed')[1]['page_rows'][2]['explicit'],3)
        self.assertEqual(cuts('merge')[1]['new_or_price']['depth'][2],5)
        self.assertEqual(cuts('recycled')[1]['new_only']['depth'][2],6)
        self.assertEqual(cuts('recycled')[2]['new_or_price']['depth'][2],5)
    def test_no_repair(self):
        for k in 'newOld newOther fee shop early edge missing channel cool born frozen condition otherType'.split():
            with self.subTest(k=k):
                self.assertEqual([c['new_or_price']['depth'][2] for c in cuts(k)],[6,5,5])
        self.assertEqual([x['new_or_price']['depth'][2] for x in cuts('oldD')],[6,6,5])
        self.assertEqual(cuts('oldD')[:2],cuts('good')[:2])
        self.assertEqual(len(cuts('lost')),2)
        self.assertEqual(run('lost')['follow']['stop_reason'],'D_original_missing')
        self.assertEqual(run('nine')['first_decision']['pressure_example']['support_plan'],'9+1')
        self.assertEqual(run('good')['first_decision']['pressure_example']['support_plan'],'8+2')
    def test_tag_scope_legacy_and_unobserved_time(self):
        x=deepcopy(wire('good'))
        def focus(n):return x[n]['record']['pages'][2]['paired'][4]
        self.assertNotEqual(focus(1)['tag'],focus(2)['tag'])
        self.assertEqual(focus(1)['rp'],focus(2)['rp'])
        del focus(2)['rp']
        self.assertEqual(replay(x)['follow']['book_events']['cuts'][1]['new_or_price']['depth'][2],5)
        for b in x:
            for p in b['record']['pages']:
                for m in p['paired']:m.pop('rp',None)
        old=replay(x)
        new=deepcopy(run('good'))
        new['follow'].pop('book_events')
        self.assertEqual(old,new)
    def test_nonpromotion(self):
        for k in MODES:
            d=run(k);f=d['follow'];z=f['book_events']
            self.assertFalse(f['confirmed_furnaces'] or f['execution_verified'])
            self.assertIsNone(d['ev_usd'])
            self.assertFalse(any(z[a] for a in ('actor_identified','price_change_time_proven','expiry_inferred',
                            'added_samples','execution_verified','used_for_selection','confirmed_buyers')))
            self.assertNotIn('"rp"',json.dumps(d))
            self.assertNotIn(wire('good')[0]['record']['pages'][2]['paired'][4]['rp'],json.dumps(z))

if __name__=='__main__':
    assert wire('server')==wire('buyer')
    print(json.dumps(dict(synthetic=True,real_windows_added=0,indistinguishable_wire_sha256=digest(wire('server')),
        price_time_witness=dict(edit_before_ms=-6000,edit_inside_ms=1654,unrelated_tick_ms=1654,
            left=digest(wire('editBefore')),right=digest(wire('editIn'))),
        scenarios={k:dict(summary=run(k)['follow']['book_events'],stop=run(k)['follow']['stop_reason'],
            decision_sha256=digest(run(k)['first_decision'])) for k in MODES}),sort_keys=True,indent=2))
