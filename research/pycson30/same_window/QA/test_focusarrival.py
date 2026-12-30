"""Scheduling only. No live API, logs or accounts."""
import unittest
from types import SimpleNamespace
from focusarrival import Hints,screen,report


def event(key=1,**kw):
    return dict(name='a',kind='new',ts=101,id=str(key),wear=.3,mills=100,delivery='instant')|kw


class Arrival(unittest.TestCase):
    def setUp(self):
        self.h=Hints(('a','b'))
        self.h.reset(100,2)
    def test_scope(self):
        h=self.h
        for i,r in enumerate((dict(ts=100),dict(ts=105),dict(name='c'),dict(delivery='hold'),
                              dict(kind='update'),dict(delivery='manual'),{})):
            h.observe(event(i+1,**r))
        self.assertEqual(list(h.take(105,2,{})),['7'])
        self.assertEqual(h.take(106,2,{}),{})
    def test_removal_duplicate_and_orphan(self):
        for kind in ('new','removed','update'):
            self.h.reset(100,2)
            self.h.observe(event())
            self.h.observe(event(kind=kind,ts=102,wear=.4))
            self.h.observe(event(kind='update',ts=103))
            self.assertEqual(self.h.take(105,2,{}),{})
    def test_updates(self):
        self.h.observe(event())
        self.h.observe(event(kind='update',ts=103,mills=8))
        self.assertEqual(self.h.take(105,2,{})['1']['mills'],8)
    def test_boundaries(self):
        for now,epoch,count in ((251,2,1),(102,3,1),(120,2,513),(100,2,1)):
            self.h.reset(100,2)
            for i in range(count):self.h.observe(event(i+1))
            self.assertEqual(self.h.take(now,epoch,{}),{})
    def test_no_eviction(self):
        refs={str(i):dict(name='a') for i in range(1,50)}
        for i in range(1,100):self.h.observe(event(i,mills=100-i))
        self.h.observe(event(101,name='b'))
        self.assertEqual(set(self.h.take(110,2,refs)),{'99','101'})
        self.assertEqual(len(refs),49)
    def test_replay(self):
        lot=SimpleNamespace(key='x')
        frames=[[0]*5+['a',0],None,[0]*5+['b',0]]
        trace=dict(requested=1,accepted=['x'])
        read=lambda _,k,p:{'x':1} if k=='b' else {}
        self.assertEqual(report(trace,frames,[],[lot],read)['selected'],1)
        with self.assertRaises(ValueError):report(trace,frames,[lot],[],read)
        with self.assertRaises(ValueError):report(trace,frames,[],[],lambda *a:{'x':1})
        with self.assertRaises(ValueError):report(trace,frames,[],[],lambda *a:{})
    def test_screen(self):
        data=dict(rows=[event(1,paint=4),event(2,wear=.4),event(3,mills=600)],
                  coverage={'a':{'accepted':3}})
        hints={str(i):event(i,paint=3) for i in (1,2)}
        hints['3']=event(3)
        self.assertEqual(screen(data,hints,lambda *a:b'abc')['accepted'],['616263'])
        self.assertEqual(data['coverage']['a']['accepted'],1)
        self.assertEqual(data['rows'][0]['mills'],600)
