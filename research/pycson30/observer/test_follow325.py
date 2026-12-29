"""In-memory public stream, mocked availability lookup and synthetic private journal."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch
import confirm322
import journal316 as j
import monitor325
import follow325 as m
from feed324 import FOCUS,PROFILE
from follow325 import f

FN=f.e.ST+'UMP-45 | Wild Child (Factory New)'

def quote(i=9999):
    return dict(kind='new',id=str(i),name=FN,ts=170,delivery='instant',mills=1900,wear=.052,paint=12)

def public(r):
    return dict(item_id=r['id'],name=r['name'],float=r['wear'],price=r['mills'],
                delivery=r['delivery'],paint_index=r.get('paint'))

def run(n=2,legacy=False,missing=False):
    inputs=[]
    for name,k,w in [('UMP-45 | Neo-Noir (Well-Worn)',2,.397),
                     ('AUG | Death by Puppy (Field-Tested)',3,.158),
                     ('UMP-45 | Wild Child (Minimal Wear)',5-n,.101),
                     ('UMP-45 | Wild Child (Factory New)',n,.052)]:
        for i in range(k):
            a=dict(quote(80001+len(inputs)),name=f.e.ST+name,wear=w+.0003*i,
                   mills=(4800 if n==2 else 4500) if len(inputs)<10-n else (1900 if n==2 else 1700))
            inputs.append(a)
    assert all(x['name'] in m.INPUTS for x in inputs[:-n])
    mean=sum(f.e.item(f.ST,[r['name'],'W',r['wear'],1]).norm for r in inputs)/f.SCALE
    names=[name for name,(g,a,b,k) in PROFILE['outputs'].items()
           if g in FOCUS and f.e.target.EDGES[k]+.0005<=a+mean*(b-a)<f.e.target.EDGES[k+1]-.0005]
    assert len(names)==6
    visible={r['id']:public(r) for r in inputs}
    groups={}
    for r in inputs[:-n]:
        groups.setdefault(r['name'],dict(listings=[]))['listings'].append(public(r))
    sizes=[]
    def request(stage,bulk=False,ids=None):
        if bulk:
            return groups
        sizes.append(len(ids))
        return [visible[k] for k in ids if not (missing and t==280 and k==inputs[-1]['id'])]
    session=m.Session()
    bus=monitor325.Bus(session)
    feed=m.feed324.Feed('fixture',Event()) if legacy else session.Feed('fixture',Event())
    with TemporaryDirectory() as folder:
        path=Path(folder)/j.DB
        db=j.Journal(Path(folder),True,60)
        try:
            for t in (100,160,220,280):
                with patch.object(type(feed),'_request',side_effect=request) as mock:
                    a=feed._ask_sample()
                    assert mock.call_count==2
                book={name:[54,52,51,50,49] for name in names}
                bids=[dict(name=name,id=f'bid-{i}-{h}',mills=price*1000,remaining=1,
                           buyer=f'user-{i}-{h}') for i,name in enumerate(names)
                      for h,price in enumerate(book[name])]
                db.batch([dict(kind='asks',ts=t+1,data=dict(a,started=t,ended=t+1,calls=2)),
                          dict(kind='bids',ts=t+6,data=dict(started=t+2,ended=t+6,orders=bids,
                               calls=2,book=book,known=book,truncated={}))])
                db.batch([dict(ts=t+i,kind='traffic',seen=1,invalid=0) for i in range(1,60,5)])
                if t==160:
                    for i,r in enumerate(inputs[-n:]):
                        bus.put(dict(r,ts=170+i))
                        db.batch([bus.q.get_nowait()])
        finally:
            db.close()
        before=path.read_bytes()
        result=confirm322.review(path)
        assert before==path.read_bytes()
        assert not any(k in json.dumps(result) for k in ['user-','bid-','80010','_held'])
        return sizes,result['latest']

class Tracking(unittest.TestCase):
    def test_against_legacy(self):
        for n in (1,2):
            sizes,old=run(n,True)
            self.assertEqual(sizes,[10-n]*4)
            self.assertEqual(old['status'],'prior_unverified_unseen')
            counts,new=run(n)
            self.assertEqual(counts,[10-n,10-n,10,10])
            self.assertEqual(new['first_check']['age_ms'],old['first_check']['age_ms'])
            self.assertEqual(new['first_check']['initial'],old['first_check']['initial'])
            self.assertEqual(new['status'],'stress_pass')
            self.assertEqual(new['same'],10)
            self.assertEqual(new['first_check']['changed'],n)
            self.assertAlmostEqual(new['post']['stress_net'][2],.99*(49*.955647-.99)-1.01*f.old._bill(42200))

    def test_lost_one(self):
        _,h=run(missing=True)
        self.assertEqual(h['same'],9)
        self.assertEqual(h['status'],'not_matched')

    def test_retire(self):
        for change in [dict(kind='removed'),dict(kind='update',wear=None),
                       dict(kind='update',delivery='hold'),dict(kind='update',paint=9),
                       dict(kind='disconnected')]:
            w=m.Watch()
            w.observe(quote())
            w.observe(dict(quote(),**change))
            self.assertFalse(w.pick(set(),5))
        with patch.object(m.time,'monotonic',side_effect=[0,241]):
            w=m.Watch()
            w.observe(quote())
            self.assertFalse(w.pick(set(),5))

    def test_two_attempts(self):
        w=m.Watch()
        w.observe(quote())
        self.assertTrue(w.pick(set(),1))
        w.observe(quote(1222))
        self.assertEqual(list(w.pick(set(),1)),['9999'])
        self.assertEqual(list(w.pick(set(),1)),['1222'])
        self.assertTrue(w.pick(set(),1))
        self.assertFalse(w.pick(set(),1))

    def test_cap(self):
        for size in (0,998,999,1000):
            session=m.Session()
            for i in range(3):
                session.watch.observe(quote(5001+i))
            groups={name:dict(listings=[dict(item_id=str(k+1),name=name)
                     for k in range(i*50,min(size,(i+1)*50))]) for i,name in enumerate(m.INPUTS)}
            with patch.object(m.Feed,'_request',side_effect=[groups,[]]) as request:
                session.Feed('fixture',Event())._ask_sample()
                self.assertEqual(request.call_count,2 if size else 1)
                if size:
                    ids=request.call_args.kwargs['ids']
                    self.assertEqual(len(set(ids)),1000)
                    self.assertEqual(ids[:size],[str(i+1) for i in range(size)])

    def test_recheck(self):
        name=m.INPUTS[0]
        groups={name:dict(listings=[dict(name=name,item_id='77')])}
        a=public(quote())
        for raw in [[a,a],[dict(a,unlock_at=5)],[dict(a,delivery='manual')],
                    [dict(a,float=.055)],[dict(a,paint_index=7)],[],[dict(a,price=2210)]]:
            session=m.Session()
            session.watch.observe(quote())
            with patch.object(m.Feed,'_request',side_effect=[groups,raw]):
                rows=session.Feed('fixture',Event())._ask_sample()['rows']
            self.assertEqual([r['mills'] for r in rows],[2210] if raw and raw[0]['price']==2210 else [])
