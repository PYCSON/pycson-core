import queue, ssl, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import patch
import feed317, monitor316 as m, panel316 as panel, journal316 as j
class Signal(threading.Event):
    def __init__(self,n):
        super().__init__()
        self.n=n
        self.waits=[]
    def wait(self,sec):
        self.waits.append(sec)
        if len(self.waits)>=self.n:self.set()
        return self.is_set()
class Recovery(unittest.TestCase):
    def simulate(self,errors,n=7):
        stop=Signal(n)
        bus=m.Bus()
        def call(*args,**kwargs):
            ex=next(it,None)
            if ex:raise ex
            return {}
        it=iter(errors)
        with patch.object(feed317.Feed,'_ask_sample',side_effect=call),patch.object(feed317.Feed,'_bid_sample',side_effect=call):
            m.snapshots('unit_dummy',60,0,stop,bus,feed317)
        events=list(bus.q.queue)
        self.assertNotIn('unit_dummy',repr(events))
        return stop.waits,[(e['reason'],e['value']) for e in events if e['kind']=='http_error'],[e['reason'] for e in events if e['kind']=='fetching']
    def test_cap(self):
        w,e,f=self.simulate([ssl.SSLError('unit_dummy')]*6)
        self.assertEqual(w,[60,120,300])
        self.assertEqual(e, [('TLS',s) for s in (60,120,300,0)])
    def test_cert(self):
        self.assertEqual(self.simulate([ssl.SSLCertVerificationError('unit_dummy')])[:2],([],[('TLS_CERT',0)]))
    def test_stop(self):
        self.assertEqual(self.simulate([ssl.SSLError('unit_dummy')],1)[2],['asks'])
    def test_book_failure_restarts_pair(self):
        w,e,f=self.simulate([None,ssl.SSLError(),None,None,ssl.SSLError()],3)
        self.assertEqual(f,['asks','bids','asks','bids','asks'])
        self.assertEqual(e,[('TLS',60),('TLS',60)])
    def test_auth(self):
        for reason in ('HTTP_401','HTTP_403','REFUSED'):
            self.assertEqual(self.simulate([m.wx.Problem(reason)])[:2],([] ,[(reason,0)]))
    def test_lock(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            stop=threading.Event()
            out=queue.Queue()
            class Fast:
                def is_set(self):return stop.is_set()
                def wait(self,n):
                    if n==15:released.wait(3)
                    else:stop.set()
                    return stop.is_set()
            released=threading.Event()
            with j.sole_writer(folder/'analysis'):
                t=threading.Thread(target=panel.worker,args=(folder,Fast(),out),daemon=True)
                t.start()
                self.assertEqual(out.get(timeout=2)[0],'等待研究窗口')
            released.set()
            self.assertEqual(out.get(timeout=2)[0],'等待买单快照')
            t.join(2)
            self.assertFalse(t.is_alive())
