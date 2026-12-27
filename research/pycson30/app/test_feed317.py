"""Offline transport + journal tests. No requests or live identifiers."""
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import feed316 as old
import feed317 as new
import journal316 as journal
import pair316
from test_feed316 import Clock, bid, sale


class Feed317Tests(unittest.TestCase):
    def setUp(self):
        ctx = ExitStack()
        self.addCleanup(ctx.close)
        self.clock = Clock()
        self.calls = []
        self.feed = new.Feed('dummy', self.clock)
        self.batches = [new.OUTPUTS[i:i+14] for i in range(0, len(new.OUTPUTS), 14)]
        ctx.enter_context(patch.object(old, 'time', self.clock))
        self.bulk = ctx.enter_context(patch.object(old.speed, 'mass_info'))
        self.http = ctx.enter_context(patch.object(old.wx, 'request_once'))

    def test_catalog(self):
        self.assertEqual((len(new.INPUTS), len(new.OUTPUTS)), (20, 37))
        self.assertEqual((len(old.INPUTS), len(old.OUTPUTS)), (20, 12))
        self.assertLessEqual(set(old.OUTPUTS), set(new.OUTPUTS))
        self.assertLessEqual(set(new.INPUTS + new.OUTPUTS), journal.NAMES)
        groups = {}
        for name, (g, low, high, k) in new.PROFILE['outputs'].items():
            groups.setdefault(g,set()).add(name.rsplit(' (', 1)[0])
            self.assertEqual(name.rsplit(' (', 1)[1][:-1],old.engine.target.GRADES[k])
        self.assertEqual(len(groups),13)
        self.assertEqual({len(v) for v in groups.values()}, {2})
        self.assertEqual(set(groups), {v[0] for v in new.PROFILE['inputs'].values()})
        self.assertIn('StatTrak™ UMP-45 | Wild Child (Minimal Wear)', new.INPUTS)
        for n in ('Glock-18 | Gold Toof (Well-Worn)', 'AK-47 | Asiimov (Well-Worn)',
                  'M4A1-S | Vaporwave (Field-Tested)', 'AWP | Neo-Noir (Field-Tested)'):
            self.assertIn('StatTrak™ '+n, self.batches[0])
        for side, size in (('inputs',21),('outputs',43)):
            invalid = {**new.PROFILE, side: dict.fromkeys(range(size))}
            with self.assertRaisesRegex(old.wx.Problem,'BATCH_SCHEMA'):
                old.Feed('dummy',self.clock,profile=invalid)

    def request(self, key, params, ids, lookup):
        if ids is not None:
            return [self.listing]
        group = tuple(params['name'])
        self.calls.append((group, bool(params.get('own')), self.clock.time()))
        i = self.batches.index(group)
        title = group[1]
        return [bid(10*i+j+1,name=title) for j in range(1 if params.get('own') else 7)]

    def test_replay_legacy_and_new(self):
        name = 'StatTrak™ UMP-45 | Momentum (Field-Tested)'
        self.listing = sale(name=name)
        self.http.side_effect = self.request
        self.bulk.return_value = {name: {'listings':[self.listing]}}
        with TemporaryDirectory() as path:
            log = journal.Journal(Path(path),True,60)
            try:
                for n in range(2):
                    asks = self.feed.asks()
                    bids = self.feed.bids()
                    self.assertEqual(tuple(self.bulk.call_args.args[1].values()), new.INPUTS)
                    self.assertEqual(len(asks['rows']),1)
                    self.assertEqual(bids['calls'],6)
                    self.assertEqual(len(bids['orders']),18)
                    self.assertFalse({r['id'] for r in bids['orders']} & {'1','11','21'})
                    log.batch([dict(kind=k,ts=v['ended'],data=v)
                               for k,v in (('asks', asks), ('bids', bids))])
            finally:
                log.close()
            db = Path(path)/journal.DB
            frame, = pair316.frames(db,profile=new.PROFILE)
            self.assertEqual(frame['rows'][0][0],name)
            self.assertEqual(set(frame['book']),set(new.OUTPUTS))
            self.assertEqual(frame['known'][self.batches[0][1]], [64.998,64.997,64.996,64.995,64.994])
            legacy, = pair316.frames(db)
            self.assertFalse(legacy['rows'])
            self.assertEqual(set(legacy['book']),set(old.OUTPUTS))
        self.assertEqual([(g,o) for g,o,t in self.calls],
                         [(g,o) for o in (False,True) for g in self.batches]*2)
        self.assertTrue(all(y[2]-x[2]>=4 for x,y in zip(self.calls,self.calls[1:])))

    def test_no_partial_book_and_global_limits(self):
        self.http.side_effect = [[], [], old.wx.Limited(300)]
        with self.assertRaises(old.wx.Limited):
            self.feed.bids()
        with self.assertRaises(old.wx.Limited):
            self.feed.asks()
        self.assertEqual(self.feed.total_calls,3)
        self.clock.wait(303)
        def page(key, params, ids, lookup):
            if not params.get('own'):
                return [bid(self.batches.index(tuple(params['name']))+1, name=params['name'][0])]
            return [bid(i+1, name=params['name'][0]) for i in range(params['skip'],225)][:100]
        self.http.side_effect = page
        with self.assertRaisesRegex(old.wx.Problem,'OWN_INCOMPLETE'):
            self.feed.bids()
        self.assertEqual(self.feed.total_calls,3+3+5)

    def test_duplicate_order_across_batches(self):
        self.http.side_effect = [[bid(5,name=g[0])] for g in self.batches] + [[],[],[]]
        with self.assertRaisesRegex(old.wx.Problem,'ORDER_DUPLICATE'):
            self.feed.bids()


if __name__ == '__main__':
    unittest.main()
