"""Synthetic transport and virtual clock. No live credentials or API calls."""
from contextlib import ExitStack
from unittest import TestCase, main
from unittest.mock import patch
import json
import ssl
import struct

import feed316 as f

AUG = f.INPUTS[-1]
UMP = f.INPUTS[-2]
AWP = f.OUTPUTS[-4]


class Clock:
    def __init__(self):
        self.now = 1700000000.
        self.shift = 0.
        self.stop = False

    def monotonic(self):
        return self.now

    def time(self):
        return self.now + self.shift

    def wait(self, t):
        self.now += t
        return self.stop

    def is_set(self):
        return self.stop


def sale(i=42, name=AUG, **custom):
    return dict(item_id=str(i), name=name, price=4209, float=.209,
                paint_index=12, paint_seed=19, delivery='instant',
                seller='unused') | custom


def bid(i=23, **custom):
    return dict(id=i, name=AWP, by=f'buyer-{i}', filters=None, game='csgo',
                price=65000-i, amount=9, filled=1) | custom


class TestFeed(TestCase):
    def setUp(self):
        self.clock = Clock()
        self.tap = []
        self.status = []
        self.feed = f.Feed('dummy', self.clock, self.status.append)
        self.page = {AUG: {'listings': [sale(price=1)]}}
        self.units = [sale()]
        self.orders, self.own = [], []
        ctx = ExitStack()
        self.addCleanup(ctx.close)
        ctx.enter_context(patch.object(f, 'time', self.clock))
        ctx.enter_context(patch.object(f.speed, 'mass_info', self.mass))
        ctx.enter_context(patch.object(f.wx, 'request_once', self.get))

    def mass(self, key, catalogue):
        self.assertEqual(tuple(catalogue.values()), f.INPUTS)
        self.tap.append(('mass', self.clock.time()))
        return self.page

    def get(self, key, params, ids, lookup):
        self.assertIsNone(lookup)
        if ids is not None:
            self.assertIsNone(params)
            self.tap.append((tuple(ids), self.clock.time()))
            return self.units
        self.assertEqual(tuple(params['name']), f.OUTPUTS)
        mine = bool(params.get('own'))
        self.tap.append(('own' if mine else 'public', self.clock.time()))
        page = self.own if mine else self.orders
        n = params['skip']
        return page[n:n+100]

    def test_profile_does_not_mutate_the_desktop(self):
        self.assertEqual((len(f.INPUTS), len(f.OUTPUTS)), (20, 12))
        self.assertEqual((len(f.pulse315.P['inputs']), len(f.pulse315.P['outputs'])), (17, 8))
        self.assertEqual(f.P['inputs'][AUG][0], 'CS20')
        self.assertEqual(f.P['inputs'][UMP][0], 'Gallery')
        self.assertNotIn('Falak', str(f.P))

    def test_new_id_between_polls_and_no_price_carry(self):
        first = self.feed.asks()
        row, = first['rows']
        self.assertEqual(row['wear'], struct.unpack('>f', struct.pack('>f', .209))[0])
        self.assertEqual(row['mills'], 4209)
        self.assertEqual(row['delivery'], 'instant')
        self.assertEqual(first['ended']-first['started'], 4.)
        self.page[AUG]['listings'].append(sale(47))
        self.units = [sale(47, price=3800)]
        second = self.feed.asks()
        self.assertEqual([x['id'] for x in second['rows']], ['47'])
        self.assertEqual(second['coverage'][AUG]['accepted'], 1)
        self.assertEqual([t for t, _ in self.tap], ['mass', ('42',), 'mass', ('42', '47')])
        self.assertEqual([u-first['started'] for _, u in self.tap], [0, 4, 8, 12])
        self.assertEqual((first['calls'], second['calls'], self.feed.total_calls), (2, 2, 4))
        self.assertNotIn('unused', json.dumps(second))

    def test_missing_empty_and_sold_have_different_status(self):
        self.page = {AUG: {'listings': []}}
        record = self.feed.asks()
        self.assertEqual(record['calls'], 1)
        self.assertFalse(record['coverage'][AUG]['missing'])
        self.assertTrue(record['coverage'][UMP]['missing'])
        self.page = {AUG: {'listings': [sale()]}}
        self.units = []
        record = self.feed.asks()
        self.assertEqual(record['calls'], 2)
        self.assertEqual(record['rows'], [])
        self.assertEqual(record['coverage'][AUG]['seen'], 1)

    def test_thousand_limit_and_truncated(self):
        self.page = {n: {'listings': [sale(i*50+j+1, n) for j in range(50)]}
                     for i, n in enumerate(f.INPUTS)}
        self.units = []
        record = self.feed.asks()
        queried = self.tap[-1][0]
        self.assertEqual(len(set(queried)), 1000)
        self.assertTrue(all(r['capped'] for r in record['coverage'].values()))
        self.page[AUG]['listings'].append(sale())
        with self.assertRaisesRegex(f.wx.Problem, 'BATCH_SCHEMA'):
            self.feed.asks()

    def test_duplicate_ids_and_missing_availability_metadata(self):
        self.page[AUG]['listings'].extend((sale(41), sale(42, unlock_at=1), sale(44)))
        self.units = [sale(), sale(41), sale(41, delivery='hold'), sale(44, paint_index=4)]
        self.assertFalse(self.feed.asks()['rows'])
        self.assertEqual(self.tap[-1][0], ('41', '44'))

    def test_wrong_grade_lock_bad_price_and_tainted_metadata(self):
        for kw in ({'float': .40}, {'float': float('nan')}, {'price': 4567.0},
                   {'price': True}, {'price': 0}, {'send_until': 4}, {'unlock_at': 1},
                   {'delivery': 'manual'}, {'name': UMP}, {'paint_seed': []}):
            with self.subTest(kw=kw):
                self.units = [sale(**kw)]
                self.assertEqual(self.feed.asks()['rows'], [])

    def test_paginated_bids_and_own_exclusion(self):
        self.orders = [bid(i) for i in range(1, 105)]
        self.own = [bid(1)]
        record = self.feed.bids()
        self.assertEqual(len(record['orders']), 100)
        self.assertTrue(record['truncated'][AWP])
        self.assertEqual(record['orders'][0]['id'], '2')
        self.assertEqual(record['orders'][0]['remaining'], 8)
        self.assertEqual(record['book'][AWP], [(65000-i)/1000 for i in range(2,7)])
        self.assertEqual(record['book'], record['known'])
        self.assertEqual(record['calls'], 3)

    def test_known_buyers_and_bad_orders(self):
        self.orders = [bid(1), bid(2, by='buyer-1'), bid(3, by=None),
                       bid(4, filters={'float_max': .3}), bid(5, amount=1, filled=1)]
        record = self.feed.bids()
        self.assertEqual(record['known'][AWP], [64.999])
        self.assertEqual(record['book'][AWP], [64.999,64.998,64.997])
        self.assertEqual([o['id'] for o in record['orders']], ['1', '2', '3'])

    def test_empty_public_book_does_not_fetch_own(self):
        record = self.feed.bids()
        self.assertEqual(record['orders'], [])
        self.assertEqual(record['calls'], 1)
        self.assertEqual(set(record['book']), set(f.OUTPUTS))

    def test_refuse_duplicates_including_across_pages(self):
        self.orders = [bid(i) for i in range(1,101)] + [bid(3)]
        with self.assertRaisesRegex(f.wx.Problem,'ORDER_DUPLICATE'):
            self.feed.bids()
        self.orders = [bid()]
        self.own = [bid(), bid()]
        with self.assertRaisesRegex(f.wx.Problem,'OWN_INCOMPLETE'):
            self.feed.bids()

    def test_bounded_paging_never_counts_partial_book(self):
        self.orders = [bid(i+1) for i in range(2100)]
        with self.assertRaisesRegex(f.wx.Problem, 'BOOK_LIMIT'):
            self.feed.bids()
        self.assertEqual(len(self.tap), 21)
        self.own = self.orders[:500]
        self.orders = self.orders[:20]
        with self.assertRaisesRegex(f.wx.Problem, 'OWN_INCOMPLETE'):
            self.feed.bids()

    def test_cancel_during_pacing_does_not_send(self):
        self.feed.asks()
        with patch.object(self.clock, 'wait', return_value=True):
            with self.assertRaisesRegex(f.wx.Problem, 'STOPPED'):
                self.feed.bids()
        self.assertEqual(self.feed.total_calls, 2)

    def test_invalid_credentials_and_malformed_pages(self):
        for key in ('', 'bad key', 'abc\n', ' ', 'x'*513, None):
            with self.assertRaisesRegex(f.wx.Problem, 'CREDENTIALS'):
                f.Feed(key, self.clock)
        for page in ({AUG:{'listings':{}}}, {AUG:{'listings':[sale(name=UMP)]}},
                     {AWP:{'listings':[]}}):
            self.page = page
            with self.assertRaisesRegex(f.wx.Problem, 'BATCH_SCHEMA'):
                self.feed.asks()

    def test_limit_aborts_and_applies_across_both_streams(self):
        with patch.object(f.wx, 'request_once', side_effect=f.wx.Limited(414)):
            with self.assertRaises(f.wx.Limited) as fail:
                self.feed.asks()
        self.assertEqual(fail.exception.seconds, 416)
        with self.assertRaises(f.wx.Limited):
            self.feed.bids()
        self.assertEqual(self.feed.total_calls, 2)
        self.clock.wait(416)
        self.assertEqual(self.feed.bids()['calls'], 1)

    def test_sanitized_failures(self):
        for exc, code in ((f.wx.Problem('HTTP_403'), 'HTTP_403'),
                          (f.wx.Problem('url?api=dummy'), 'SCHEMA'),
                          (ssl.SSLError('dummy'), 'TLS'),
                          (TimeoutError('dummy'), 'TIMEOUT'),
                          (ConnectionResetError('dummy'), 'CONNECT'),
                          (ValueError('dummy'), 'SCHEMA')):
            with patch.object(f.speed, 'mass_info', side_effect=exc):
                with self.assertRaisesRegex(f.wx.Problem, '^'+code+'$'):
                    self.feed.asks()
        self.assertNotIn('dummy', str(self.status))
        self.assertNotIn('dummy', repr(self.feed))

    def test_stop_after_first_request(self):
        def stop(*args):
            self.clock.stop = True
            return self.page
        with patch.object(f.speed, 'mass_info', stop):
            with self.assertRaisesRegex(f.wx.Problem,'STOPPED'):
                self.feed.asks()
        self.assertEqual(self.feed.total_calls, 1)

    def test_discard_slow_or_clock_shifted(self):
        def shift(*args):
            self.clock.shift += 20.
            return self.page
        with patch.object(f.speed, 'mass_info', shift):
            with self.assertRaisesRegex(f.wx.Problem,'CLOCK'):
                self.feed.asks()

        def slow(*args):
            self.clock.wait(181.)
            return self.page
        with patch.object(f.speed, 'mass_info', slow):
            with self.assertRaisesRegex(f.wx.Problem,'TOO_SLOW'):
                self.feed.asks()


if __name__ == '__main__':
    main()
