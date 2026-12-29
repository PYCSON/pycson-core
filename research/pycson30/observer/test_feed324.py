"""Synthetic feed and four-round test. No network or private data."""
import unittest
from unittest.mock import patch
from threading import Event
from tempfile import TemporaryDirectory
from pathlib import Path
import json
import feed324 as m
import feed318
import journal316 as j
import confirm322
from feed324 import f

def demo(n=2,extra=True,missing=False,high=False):
    rows=[]
    for base,w,count in [('UMP-45 | Neo-Noir (Well-Worn)',.385,2),
                         ('AUG | Death by Puppy (Field-Tested)',.152,3),
                         ('UMP-45 | Wild Child (Minimal Wear)',.104,5)]:
        for i in range(count):
            rows.append([f.e.ST+base,'W',w+i*.0001,4.5 if len(rows)<10-n else (3.1 if n==2 else 2.)])
    if high:
        for x in rows[-n:]:
            x[2]+=.045
    assert all(x[0] in m.INPUTS for x in rows)
    mean=sum(f.e.item(f.ST,r).norm for r in rows)/f.SCALE
    titles={name for name,(g,a,b,k) in m.PROFILE['outputs'].items()
            if g in m.FOCUS and f.e.target.EDGES[k]+.0005<=a+mean*(b-a)<f.e.target.EDGES[k+1]-.0005}
    if not extra:
        titles.discard(m.EXTRA)
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/j.DB
        db=j.Journal(Path(tmp),True,60)
        asks=[dict(id='local-'+str(i),name=r[0],wear=r[2],mills=round(1000*r[3]),delivery='instant')
              for i,r in enumerate(rows)]
        try:
            for t in (100,160,220,280):
                book={name:([24,23,22,21,20] if 'Vaporwave (Field-Tested)' in name else [54,53,52,51,50]) for name in sorted(titles | {f.e.ST+'M4A1-S | Vaporwave (Field-Tested)',f.e.ST+'M4A1-S | Vaporwave (Minimal Wear)'})}
                known={k:list(v) for k,v in book.items()}
                if t==280 and missing:
                    known[m.EXTRA].pop()
                bids=[dict(name=name,id=f'order-{i}-{h}',mills=price*1000,remaining=1,
                           buyer=f'user-{i}-{h}' if h<len(known[name]) else None)
                      for i,(name,prices) in enumerate(book.items()) for h,price in enumerate(prices)]
                db.batch([dict(kind='asks',ts=t+1,data=dict(started=t,ended=t+1,calls=2,coverage={},
                              rows=asks[:-n] if t<220 else asks)),
                          dict(kind='bids',ts=t+6,data=dict(started=t+2,ended=t+6,orders=bids,
                              calls=2,book=book,known=known,truncated={}))])
                db.batch([dict(ts=t+i,kind='traffic',seen=1,invalid=0) for i in range(1,60,5)])
                if t==160:
                    db.batch([dict(a,kind='new',ts=170+i) for i,a in enumerate(asks[-n:])])
        finally:
            db.close()
        raw=path.read_bytes()
        result=confirm322.review(path)
        assert path.read_bytes()==raw and 'local-' not in json.dumps(result)
        return mean,titles,result

class Coverage(unittest.TestCase):
    def test_bounds(self):
        z=m.bounds()
        self.assertAlmostEqual(z['core_floor'],.375)
        self.assertAlmostEqual(z['other_floor'],.07)
        self.assertTrue(z['min_mean'][5]<z['vapor'][1]<z['min_mean'][6])
        self.assertTrue(z['comm'][0]<z['with_gold'][0]<z['with_gold'][1]<z['comm'][1])
        self.assertLess(z['vapor'][1],8*.375/10)

    def test_collection(self):
        self.assertEqual(set(m.OUTPUTS)-set(feed318.OUTPUTS),{m.EXTRA})
        self.assertEqual(len(m.OUTPUTS),38)
        self.assertEqual(m.INPUTS,feed318.INPUTS)
        self.assertFalse(set(m.OUTPUTS)-j.NAMES)
        self.assertTrue(all('Falak' not in n for n in m.INPUTS))
        with patch.object(m.feed316.wx,'read',return_value=[]) as read:
            m.Feed('fixture',Event())._bid_sample()
            groups=[a.args[1] for a in read.call_args_list]
        self.assertEqual(list(map(len,groups)),[14,14,10])
        self.assertEqual(tuple(sum(groups,[])),m.OUTPUTS)
        self.assertTrue(all(t in groups[0] for t in m.OUTPUTS if f.ST['outputs'][t][0] in m.FOCUS))

    def test_four_scans(self):
        for n in (1,2):
            self.assertEqual(demo(n,extra=False)[2]['counts']['first'],0)
            mean,titles,report=demo(n)
            self.assertEqual(len(titles),6)
            self.assertIn(m.EXTRA,titles)
            self.assertTrue(m.bounds()['with_gold'][0]<mean<m.bounds()['with_gold'][1])
            h=report['latest']
            self.assertEqual(h['status'],'stress_pass')
            self.assertEqual(h['first_check']['changed'],n)
            self.assertEqual(h['same'],10)
            self.assertEqual(h['first_check']['mix'],{'Gallery':2,'CS20':3,'Revolution':5})

    def test_known_depth(self):
        self.assertEqual(demo(missing=True)[2]['latest']['status'],'post_unknown_depth')

    def test_same_price_different_wear(self):
        lo,low_names,l=demo(2)
        hi,high_names,h=demo(2,high=True)
        self.assertEqual(len(high_names),6)
        self.assertEqual(len(low_names ^ high_names),2)
        self.assertGreater(hi,.1505/.597321)
        self.assertLess(lo,.1495/.597321)
        self.assertEqual(l['counts']['stress_pass'],1)
        self.assertEqual(h['counts']['first'],0)
        self.assertAlmostEqual(l['latest']['post']['stress_net'][2],3.9141474041-2.2*1.01*f.e.BUY)
        for bid,cap in [(47,34823),(50,37522)]:
            income=.99*(f.e.SELL*bid-.99)
            self.assertLessEqual(1.01*f.old._bill(6200+cap),income)
            self.assertGreater(1.01*f.old._bill(6201+cap),income)
