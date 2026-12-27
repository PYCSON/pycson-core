"""Synthetic journal round-trip tests. No network, trading or real identifiers."""
from collections import Counter
from pathlib import Path
import sqlite3
import tempfile
import unittest

from feed316 import INPUTS, OUTPUTS
from journal316 import DB, Journal, UserError
from pair316 import frames


def ask(i, price=1234, **kw):
    return dict(dict(name=INPUTS[0], id=str(i), mills=price, wear=.24, paint=20,
                     seed=17, delivery='regular'), **kw)


def bid(i, price=12030, buyer='a', name=OUTPUTS[0]):
    return dict(name=name, id=str(i), buyer=buyer, mills=price, remaining=7)


class Replay(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / '目录 #1%'
        self.folder.mkdir()
        self.path = self.folder / DB
        self.j = Journal(self.folder, True, 60)
        self.addCleanup(self.j.close)

    def sample(self, t, rows=None, orders=None):
        a = dict(rows=[ask(1)] if rows is None else rows, coverage={},
                 calls=2, started=t, ended=t+1)
        b = dict(orders=[bid(1)] if orders is None else orders,
                 book={OUTPUTS[0]: [100.]}, known={OUTPUTS[0]: [100.]},
                 truncated={}, calls=2, started=t+2, ended=t+4)
        self.j.batch([dict(kind='asks', ts=t+1, data=a), dict(kind='bids', ts=t+4, data=b)])

    def heartbeat(self):
        self.j.batch([dict(ts=t, kind='traffic', seen=10, invalid=0) for t in range(102, 165, 5)])

    def test_intersection(self):
        self.sample(100, [ask(i) for i in range(1, 10)],
                    [bid(1, 9000), bid(2, 8000), bid(3, 7000, None),
                     bid(4), bid(5), bid(6), bid(7), bid(8), bid(9, buyer=None)])
        self.sample(160, [ask(1, 1717), ask(2, 1199, delivery='instant'),
                          ask(3, seed=15), ask(4, paint=None), ask(5, wear=.241),
                          ask(6, name=INPUTS[1]), ask(7, delivery='manual'), ask(8, delivery='unknown'),
                          ask(10)], [bid(1, 7500), bid(2, 8100), bid(3, 7100, None),
                                    bid(4, buyer='b'), bid(5, name=OUTPUTS[1]), bid(6, buyer=None),
                                    bid(8), bid(9, buyer='b'), bid(10)])
        self.heartbeat()
        stats = Counter()
        f, = frames(self.path, stats=stats)
        self.assertEqual(stats, Counter(scans=4, asks=2, bids=2, pairs=1, rejected=0))
        self.assertEqual(f['rows'], [[INPUTS[0], 'W', .24, 1.717], [INPUTS[0], 'W', .24, 1.234]])
        self.assertEqual(f['keys'], [self.j.alias('item', i).hex() for i in (1, 2)])
        self.assertFalse(f['gap'])
        self.assertEqual(f['book'][OUTPUTS[0]], [12.03, 8., 7.5, 7.])
        self.assertEqual(f['known'][OUTPUTS[0]], [12.03])
        for side in ('book', 'known'):
            self.assertEqual(set(f[side]), set(OUTPUTS))
            self.assertTrue(all(not f[side][n] for n in OUTPUTS[1:]))

    def test_reprice_and_drop_through_last_bid_end(self):
        rows = [ask(i) for i in range(1, 8)]
        self.sample(100, rows)
        self.sample(160, rows)
        self.j.batch([dict(dict(ask(i, 3570), kind='update', ts=ts), **kw) for i, ts, kw in (
            (1, 164, {}), (1, 158, {'mills': 999}), (2, 103, {'kind': 'removed'}),
            (2, 120, {'kind': 'new'}), (3, 163, {'delivery': 'hold'}),
            (4, 161, {'paint': 57}), (5, 162, {'wear': .32}),
            (6, 160, {'name': INPUTS[1]}), (7, 165, {}))])
        f, = frames(self.path)
        self.assertEqual([r[3] for r in f['rows']], [3.57, 1.234])
        self.assertTrue(f['gap'])

    def test_gap_flags_and_hard_rejection(self):
        self.sample(100)
        self.sample(160)
        self.heartbeat()
        for kind in ('lost', 'invalid', 'disconnected', 'stream_disabled', 'subscribed',
                     'http_error', 'clock_gap'):
            with self.subTest(kind=kind):
                self.j.batch([dict(kind=kind, value=2, ts=120)])
                stats = Counter()
                out = list(frames(self.path, stats=stats))
                if kind in ('http_error', 'clock_gap'):
                    self.assertEqual((out, stats['rejected']), ([], 1))
                else:
                    self.assertTrue(out[0]['gap'])
                with self.j.db:
                    self.j.db.execute('DELETE FROM health WHERE kind=?', (kind,))
        with self.j.db:
            self.j.db.execute('DELETE FROM health WHERE ms=127000')
        self.assertTrue(next(frames(self.path))['gap'])

    def test_incremental_and_consistent_wal(self):
        for t in (100, 160, 220):
            self.sample(t)
        it = frames(self.path)
        self.assertEqual(next(it)['seq'], 4)
        self.sample(280)
        self.assertEqual([x['seq'] for x in it], [6])
        stats = Counter()
        f, = frames(self.path, 224000, 224000, stats)
        self.assertEqual((f['prev_seq'], f['seq'], f['start_ms'], f['end_ms']),
                         (4, 6, 160000, 224000))
        self.assertEqual((stats['scans'], stats['pairs']), (1, 1))
        self.assertFalse(list(frames(self.path, 224001, 283999)))
        self.assertEqual([x['seq'] for x in frames(self.path)], [4, 6, 8])

    def test_time_bound_and_empty(self):
        for t in (100, 276, 453):
            self.sample(t, [], [])
        stats = Counter()
        f, = frames(self.path, stats=stats)
        self.assertEqual((f['seq'], f['rows'], f['keys'], stats['rejected']), (4, [], [], 1))

    def test_bad_scans_cannot_bridge(self):
        self.sample(100)
        self.sample(160)
        self.sample(220)
        for mutation in ('sid=2', "kind='asks'", 'size=15', "packed=x'00'", 'start_ms=1'):
            with self.subTest(mutation=mutation):
                self.j.db.execute('UPDATE scan SET '+mutation+' WHERE seq=4')
                self.j.db.commit()
                self.assertFalse(list(frames(self.path)))
                with self.j.db:
                    self.j.db.execute('DELETE FROM scan WHERE seq>=3')
                self.sample(160)
                self.sample(220)
        with self.j.db:
            self.j.db.execute('DELETE FROM scan WHERE seq IN (3,4)')
        self.assertFalse(list(frames(self.path)))

    def test_unknown_and_missing_db(self):
        other = self.folder / 'absent.db'
        with self.assertRaises(sqlite3.OperationalError):
            list(frames(other))
        self.assertFalse(other.exists())
        sqlite3.connect(other).close()
        with self.assertRaises(UserError):
            list(frames(other))

    def test_top_five_uses_distinct_known_buyers(self):
        orders = [bid(i, 1000+i, str(i//2)) for i in range(12)]
        self.sample(100, orders=orders)
        self.sample(160, orders=orders[::-1])
        f, = frames(self.path)
        self.assertEqual(f['book'][OUTPUTS[0]], [1.011, 1.010, 1.009, 1.008, 1.007])
        self.assertEqual(f['known'][OUTPUTS[0]], [1.011, 1.009, 1.007, 1.005, 1.003])


if __name__ == '__main__':
    unittest.main()
