"""Recorder integration with simulated inputs. No sockets or account required."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Timer
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import monitor316 as m
import journal316 as j

NAME=m.feed316.INPUTS[0]
TARGET=m.feed316.OUTPUTS[0]


def quote(kind='new',mills=3995):
    return dict(kind=kind,ts=time.time(),name=NAME,id='private-listing',mills=mills,
                wear=.4,delivery='regular',inspect='private-link')


def data(**kw):
    return dict(started=time.time()-.01,ended=time.time(),calls=2,**kw)


def asks():
    return data(rows=[quote()],coverage={NAME:dict(seen=1,accepted=1,capped=False,missing=False)})


def bids():
    return data(orders=[dict(id='private-order',name=TARGET,buyer='private-buyer',
                             mills=50005,remaining=2)],
                truncated={TARGET:False},book={TARGET:[50.005]},known={TARGET:[50.005]})


class Monitor(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)/'观测 316'
        self.folder.mkdir()
        self.stop=Event()

    def test_catalog(self):
        self.assertEqual(len({v[0] for v in j.SCOPE.values()}),13)
        self.assertTrue(set(m.feed316.INPUTS+m.feed316.OUTPUTS)<=j.NAMES)
        self.assertEqual(len(j.NAMES),630)

    def test_lock(self):
        with j.sole_writer(self.folder):
            with self.assertRaises(j.UserError):
                with j.sole_writer(self.folder):pass
        with j.sole_writer(self.folder):pass

    def test_resume_and_gap(self):
        a=j.Journal(self.folder,False,60)
        a.batch([quote(),quote('update',3000),m.mark('disconnected'),quote('update',2000)])
        self.assertEqual(a.stats['drops'],1)
        ident=a.alias('item','private-listing')
        a.db.close()
        b=j.Journal(self.folder,False,60)
        self.addCleanup(b.close)
        self.assertEqual(b.alias('item','private-listing'),ident)
        self.assertEqual(b.before['saved'],3)
        b.batch([quote('update',1000),quote('removed',None)])
        self.assertEqual(b.db.execute('select state from session where sid=1').fetchone()[0],'interrupted')
        self.assertEqual([x[0] for x in b.db.execute('select change_mills from tape order by seq')],
                         [None,-995,None,None,None])

    def test_rollback(self):
        a=j.Journal(self.folder,True,60)
        with self.assertRaises(ValueError):
            a.batch([m.mark('asks',data=asks()),quote(),dict(quote(),name='invalid')])
        a.close(False)
        b=j.Journal(self.folder,True,60)
        self.addCleanup(b.close)
        self.assertFalse(b.before)
        self.assertEqual(a.sid+1,b.sid)
        self.assertEqual(b.db.execute('select count(*) from scan').fetchone()[0],0)

    def test_overflow(self):
        bus=m.Bus()
        for _ in range(bus.q.maxsize+3):bus.put(quote())
        self.assertEqual(bus.dropped,3)
        bus.q.get()
        bus.put(quote())
        self.assertTrue(bus.q.queue[-1]['after_loss'])
        a=j.Journal(self.folder,False,60)
        self.addCleanup(a.close)
        a.batch([quote(),m.mark('lost',value=bus.dropped),quote('update',5)])
        self.assertFalse(a.stats['drops'])
        self.assertEqual(a.stats['lost'],3)

    def test_run_export_and_privacy(self):
        def play(stop,put,names):
            put(m.mark('subscribed'))
            put(quote())
            put(m.mark('traffic',seen=8,invalid=1))
            stop.wait(5)
        complete=[]
        def send(info):
            complete.append(info)
            if info['session'] and info['bids']:self.stop.set()
        timer=Timer(6,self.stop.set)
        timer.start()
        try:
            with patch.object(m.stream316,'listen',play),patch.object(m.feed316,'Feed') as cls, patch.object(m.stream316,'OFFLINE',self.folder/'no'):
                cls.return_value.asks.return_value=asks()
                cls.return_value.bids.return_value=bids()
                m.run(self.folder,'private-dummy',60,self.stop,send)
        finally:timer.cancel()
        self.assertEqual(complete[-1]['seen'],8)
        self.assertEqual(complete[-1]['bids'],1)
        self.assertNotIn('private-',str(complete))
        result=j.export(self.folder)
        summary=json.loads(result.read_text('utf8'))
        self.assertEqual(summary['total']['saved'],1)
        self.assertEqual(summary['last_24h']['scans'],{'asks':1,'bids':1})
        with ZipFile(next(result.parent.glob('research*.zip'))) as z:
            for name in z.namelist():self.assertNotIn(b'private-',z.read(name))
            ident=json.loads(z.read('events.jsonl'))[4]
            buy,sell=[json.loads(row)[-1] for row in z.read('scans.jsonl').splitlines()]
            self.assertEqual(buy['rows'][0][1],ident)
            self.assertEqual(sell['orders'][0][-1],2)
            self.assertEqual(list(sell['known'].values()),[[50005]])
        self.assertNotIn(b'private-',(self.folder/j.DB).read_bytes())

    def test_depth_summary_distinguishes_visible_buyers(self):
        a=j.Journal(self.folder,True,60)
        self.addCleanup(a.close)
        seen=bids()
        seen['book'][TARGET]=[4,4,3,2]
        seen['known'][TARGET]=[4,3,2]
        a.batch([m.mark('bids',data=seen),m.mark('bids',data=bids())])
        summary=json.loads(j.export(self.folder).read_text('utf8'))
        d=summary['last_24h']['depth_by_title'][TARGET]
        self.assertEqual(d,dict(samples=2,orders3=1,orders4=1,buyers3=1,buyers4=0))

    def test_cooldown_persists(self):
        stop=self.stop
        class StopBus:
            messages=[]
            def put(self,item):
                self.messages.append(item)
                if item['kind']=='http_error':stop.set()
        bus=StopBus()
        with patch.object(m.feed316,'Feed') as cls:
            cls.return_value.asks.side_effect=m.wx.Limited(400)
            m.snapshots('dummy',60,0,stop,bus)
        a=j.Journal(self.folder,True,60)
        a.batch(bus.messages)
        a.close()
        b=j.Journal(self.folder,True,60)
        self.addCleanup(b.close)
        self.assertGreater(b.cooldown,j.ms(time.time()+380))
        self.assertEqual(b.before['http_error'],1)

    def test_late_export_does_not_remove_history(self):
        a=j.Journal(self.folder,True,60)
        self.addCleanup(a.close)
        a.batch([dict(quote(),ts=time.time()-90000)])
        result=json.loads(j.export(self.folder).read_text('utf8'))
        self.assertFalse(result['last_24h']['events'])
        self.assertEqual(result['total']['saved'],1)
        self.assertEqual(a.db.execute('select count(*) from tape').fetchone()[0],1)

    def test_unknown_errors_are_redacted(self):
        self.assertEqual(m.safe_error(m.wx.Problem('private-data')),'INTERNAL')
        self.assertEqual(m.safe_error(ValueError('private-data')),'INTERNAL')


if __name__=='__main__':unittest.main()
