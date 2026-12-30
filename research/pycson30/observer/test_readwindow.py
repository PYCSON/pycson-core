"""Only instrumented transports. No credentials or external traffic."""
import unittest
from unittest.mock import Mock,patch
import collector as c


def reply(status=200,*,length=0,close=False):
    response=Mock(status=status,length=length,will_close=close)
    response.read.return_value=b'{"success":true,"orders":[]}'
    response.getheader.side_effect=lambda name,default=None:'70' if name=='Retry-After' else default
    return response


class Window(unittest.TestCase):
    def setUp(self):
        self.conn=self.enter_patch(c.http.client,'HTTPSConnection')
        self.enter_patch(c.ssl,'create_default_context')
        self.client=self.conn.return_value

    def enter_patch(self,mod,name):
        p=patch.object(mod,name)
        self.addCleanup(p.stop)
        return p.start()

    def read(self):
        return c.request_once('offline-fixture',dict(name=['synthetic']))

    def test_reuse_only_in_scope(self):
        self.client.getresponse.side_effect=[reply() for _ in range(5)]
        self.read()
        with c.read_window() as state:
            self.read()
            self.read()
            self.assertEqual((state['opens'],state['reads']),(1,2))
        with c.read_window():self.read()
        self.read()
        self.assertEqual(self.conn.call_count,4)
        self.assertEqual(self.client.request.call_count,5)
        self.assertEqual(self.client.close.call_count,4)

    def test_close_on_stop(self):
        self.client.getresponse.return_value=reply()
        with self.assertRaises(InterruptedError),c.read_window():
            self.read()
            raise InterruptedError
        self.client.close.assert_called_once()
        self.assertIsNone(c._window.get())

    def test_nonpersistent(self):
        self.client.getresponse.side_effect=[reply(close=True),reply()]
        with c.read_window() as state:
            self.read()
            self.read()
            self.assertEqual(state['opens'],2)

    def test_connection_lost_no_retry(self):
        self.client.getresponse.side_effect=[reply(),ConnectionResetError()]
        with self.assertRaises(ConnectionResetError),c.read_window():
            self.read()
            self.read()
        self.assertEqual(self.client.request.call_count,2)
        self.assertEqual(self.conn.call_count,1)
        self.client.close.assert_called_once()

    def test_rate_limit(self):
        self.client.getresponse.side_effect=[reply(),reply(429)]
        with self.assertRaises(c.Limited) as err,c.read_window():
            self.read()
            self.read()
        self.assertEqual(err.exception.seconds,70)
        self.assertEqual(self.client.request.call_count,2)
        self.client.close.assert_called_once()

    def test_incomplete_frame(self):
        self.client.getresponse.return_value=reply(length=5)
        with self.assertRaises(c.Problem),c.read_window():self.read()
        self.client.close.assert_called_once()
