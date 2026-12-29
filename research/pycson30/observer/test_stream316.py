"""Offline WebSocket transcripts, including gaps and noisy public feeds."""
from contextlib import nullcontext
import json
import sys
from threading import Event
import unittest
from unittest.mock import Mock, patch

import stream316 as s


OPEN = '0{"sid":"test","pingInterval":25000,"pingTimeout":20000}'
ACK = '40{"sid":"test"}'
NAME = 'StatTrak™ AUG | Death by Puppy (Field-Tested)'
NAMES = frozenset([NAME])


def event(kind='new', **extra):
    item = dict(game='csgo', name=NAME, item_id='1234', price=1200)
    item.update(extra)
    return '42'+json.dumps([kind, item])


class Tape:
    def __init__(self, *packets):
        self.sent, self.stop, self.rows = [], Event(), []
        self.messages = iter(packets)
        self.elapsed = 0

    def recv(self, timeout):
        assert 0 < timeout <= 1
        packet = next(self.messages, None)
        if packet is None:
            self.stop.set()
            raise TimeoutError
        if isinstance(packet, int):
            self.elapsed += packet
            raise TimeoutError
        return packet

    def send(self, message):
        self.sent.append(message)

    def play(self):
        with patch.object(s, 'time') as clock:
            clock.monotonic.side_effect = lambda: self.elapsed
            clock.time.side_effect = lambda: 1_700_000_000. + self.elapsed
            s._serve(self, self.stop, self.rows.append, NAMES)


class TestPublicStream(unittest.TestCase):
    def test_whitelist_minimal_removed_and_heartbeat(self):
        t = Tape(OPEN, ACK, '2',
                 event(float=.22, delivery='instant', paint_index=32,
                       inspect='PRIVATE', steam_id='PRIVATE'),
                 event('update', item_id=1234, price=1165, unlock_at='later'),
                 event('removed', price=None), event(name='Elsewhere'),
                 '42["payment",{"info":"PRIVATE"}]', 5)
        t.play()
        self.assertEqual(t.sent,
                         ['40','42["sub",{"name":"csgo"}]','3'])
        self.assertEqual([r['kind'] for r in t.rows],
                         ['subscribed','new','update','removed','traffic'])
        self.assertNotIn('PRIVATE', str(t.rows))
        self.assertEqual(t.rows[1]['wear'],.22)
        self.assertEqual(t.rows[1]['paint'],32)
        self.assertEqual(t.rows[2]['delivery'],'hold')
        self.assertEqual(t.rows[2]['id'],'1234')
        self.assertEqual(t.rows[2]['mills'],1165)
        self.assertIsNone(t.rows[3]['wear'])
        self.assertIsNone(t.rows[3]['mills'])
        self.assertEqual(t.rows[4]['seen'],4)
        self.assertEqual(t.rows[4]['invalid'],0)

    def test_invalid_cannot_become_prices(self):
        t=Tape(OPEN,ACK,event(price=False),event(price=-10),event(float=1.1),
               event(float=float('nan')),event(item_id='not-an-id'),
               event(price=None),event(game='rust'),event(event='removed'),
               '42["update",null]', '42{', 5, event(price=1), 5)
        t.play()
        self.assertEqual([(x['seen'],x['invalid']) for x in t.rows if x['kind']=='traffic'],
                         [(0,10),(1,0)])
        self.assertEqual(len(t.rows),4)

    def test_stale_stream_with_heartbeats(self):
        t=Tape(OPEN,ACK,25,'2',25,'2',10)
        with self.assertRaisesRegex(s.StreamError,'NO_TRAFFIC'):
            t.play()
        self.assertEqual(t.sent[-2:],['3','3'])

    def test_silent_transport_with_listings(self):
        t=Tape(OPEN,ACK,22,event(),23)
        with self.assertRaisesRegex(s.StreamError,'HEARTBEAT'):
            t.play()

    def test_connection_errors(self):
        for packets in [(12,), ('40',),('0{}',),(OPEN,'44{"message":"PRIVATE"}'),
                        (OPEN,ACK,'41'),(OPEN,ACK,'1'),(OPEN,ACK,b'42[]')]:
            t=Tape(*packets)
            with self.assertRaises(s.StreamError) as cm:
                t.play()
            self.assertNotIn('PRIVATE',str(cm.exception))

    def test_stop_immediately(self):
        t=Tape(OPEN,ACK,event())
        t.stop.set()
        s.listen(t.stop,t.rows.append,NAMES)
        self.assertEqual(t.sent,[])

    def test_offline_marker(self):
        with patch.object(s,'OFFLINE') as marker:
            marker.exists.return_value=True
            with self.assertRaisesRegex(s.StreamError,'OFFLINE_FIXTURE'):
                s.listen(Event(),self.fail,NAMES)

    def test_single_anonymous_transport(self):
        t=Tape(OPEN,ACK,event())
        driver=Mock()
        driver.connect.return_value=nullcontext(t)
        with patch.dict(sys.modules,{'websockets.sync.client':driver}), patch.object(s,'OFFLINE') as marker:
            marker.exists.return_value=False
            s.listen(t.stop,t.rows.append,NAMES)
            self.assertEqual(driver.connect.call_count,1)
            args,opts=driver.connect.call_args
            self.assertEqual(args,('wss://waxpeer.com/socket.io/?EIO=4&transport=websocket',))
            self.assertNotIn('additional_headers',opts)
            self.assertIsNone(opts['ping_interval'])
            self.assertEqual(t.rows[1]['name'],NAME)
            driver.connect.side_effect=OSError('PRIVATE')
            with self.assertRaisesRegex(s.StreamError,'^STREAM_CONNECT$'):
                s.listen(Event(),self.fail,NAMES)


if __name__=='__main__':
    unittest.main()
