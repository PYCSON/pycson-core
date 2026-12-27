"""Shadow decisions, persistence, and no post-hoc substitution."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import study316 as s
from test_fit316 import rows,book


def frame(i=0):
    mix=s.fit316.G55
    return dict(sid=1,start_ms=10000+i*60000,end_ms=76000+i*60000,prev_seq=2+2*i,
                seq=4+2*i,rows=rows(mix),book=book(mix),known=book(mix),
                keys=[f'local-{j}' for j in range(10)],gap=False)


def append(j,t,unique=True,gap=False):
    f=frame()
    material=[dict(id=k,name=v[0],wear=v[2],mills=round(1000*v[3]),delivery='instant')
              for k,v in zip(f['keys'],f['rows'])]
    orders=[dict(name=name,id=f'local-order-{i}-{h}',mills=q*1000,remaining=1,
                 buyer=f'local-buyer-{h}' if unique else None)
            for i,(name,ladder) in enumerate(f['book'].items()) for h,q in enumerate(ladder)]
    j.batch([dict(kind='asks',ts=t+1,data=dict(started=t,ended=t+1,rows=material,calls=2,coverage={})),
             dict(kind='bids',ts=t+6,data=dict(started=t+2,ended=t+6,orders=orders,calls=2,
                                            book=f['book'],known=f['known'] if unique else {},truncated={}))])
    if not gap:
        j.batch([dict(ts=t+i,kind='traffic',seen=1,invalid=0) for i in range(1,60,5)])


class StudyTest(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'研究 #1'
        self.path.mkdir()
        self.j=s.j.Journal(self.path,True,60)
        self.addCleanup(self.j.close)

    def test_cannot_substitute_same_skin(self):
        a,state=s.evaluate(frame())
        self.assertTrue(a['screen_pass'])
        f=frame(1)
        f['keys'][0]='other'
        b,_=s.evaluate(f,state)
        self.assertEqual(b['follow'],'unseen')
        self.assertTrue(b['reused'] and b['screen_pass'])
        self.assertFalse(b['confirmed'] or b['onset'])

    def test_next_book_crash(self):
        a,state=s.evaluate(frame())
        f=frame(1)
        for name in f['book']:f['book'][name]=[25,24,23,22,21]
        b,_=s.evaluate(f,state)
        self.assertEqual(b['follow'],'shortfall')
        self.assertFalse(b['confirmed'])
        self.assertTrue(a['screen_pass'])

    def test_no_depth_or_gap(self):
        _,state=s.evaluate(frame())
        b,_=s.evaluate(dict(frame(1),book={}),state)
        self.assertEqual(b['follow'],'exit_unavailable')
        b,_=s.evaluate(dict(frame(1),gap=True),state)
        self.assertFalse(b['screen_pass'] or b['confirmed'])
        self.assertEqual(b['follow'],'gap')
        b,_=s.evaluate(dict(frame(1),sid=2),state)
        self.assertEqual(b['follow'],'no_predecessor')

    def test_charge_worse_price(self):
        a,state=s.evaluate(frame())
        f=frame(1)
        f['rows'][0][3]=3.
        f['rows'][1][3]=5.
        b,_=s.evaluate(f,state)
        self.assertAlmostEqual(b['followup']['cost']-a['plans']['best']['cost'],s.e.BUY)

    def test_restart_and_report(self):
        append(self.j,100)
        append(self.j,160)
        a=s.Replay(self.path)
        report,_=a.step()
        self.assertEqual(report['counters']['onset'],1)
        self.assertEqual(report['counters']['confirmed'],0)
        append(self.j,220)
        with patch.object(s.fit316,'solve',side_effect=AssertionError('unchanged solve')):
            b=s.Replay(self.path)
            again,_=b.step()
            self.assertEqual(again,b.step()[0])
        c=again['counters']
        self.assertEqual((c['bid_samples'],c['pairs'],c['onset'],c['confirmed'],c['buyer_confirmed']),
                         (3,2,1,1,1))
        raw=(self.path/'Reports'/s.SAVE).read_text('utf8')
        self.assertEqual(json.loads(raw),again)
        self.assertNotIn('local-',raw)
        self.assertNotIn('items',raw)
        self.assertNotIn(self.j.alias('item','local-0').hex(),raw)

    def test_unknown_buyers(self):
        for t in (100,160,220):append(self.j,t,unique=False)
        c=s.Replay(self.path).step()[0]['counters']
        self.assertEqual((c['confirmed'],c['buyer_confirmed']),(1,0))

    def test_limited(self):
        with patch.object(s.fit316,'solve',side_effect=s.e.Budget()):
            a,_=s.evaluate(frame())
        self.assertFalse(a['plans'])
        self.assertEqual(a['status'],'limit')

    def test_catch_up(self):
        for i in range(10):append(self.j,100+i*60)
        r=s.Replay(self.path)
        first,more=r.step()
        self.assertTrue(more)
        self.assertEqual(first['counters']['bid_samples'],s.BATCH)
        last,more=r.step()
        self.assertFalse(more)
        self.assertEqual(last['counters']['confirmed'],8)
        self.assertEqual(last['counters']['onset'],1)
