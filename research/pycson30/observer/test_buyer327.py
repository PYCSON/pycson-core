"""Synthetic pipeline, no remote service or keys required."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch
import time
import buyer327 as b
import collector
import feed316
import follow325
import journal316 as j
import review327
from test_buyer320 import names


def bid(i,owner='secret-buyer',**kw):
    return dict(name=next(iter(names.values())),game='csgo',id=i,price=52000-i,amount=1,filled=0,
                filters=None,by=owner)|kw


def sample(rows,own=()):
    sensor=follow325.Session().Feed('fixture',Event())
    # Exercise the real pagination and first-page path with the same fixture.
    def page(stage,params):
        group=params['name']
        start=params['skip']
        data=own if params.get('own') else rows
        return [r for r in data if r['name'] in group][start:start+100]
    with patch.object(type(sensor),'_request',side_effect=page):
        return sensor._bid_sample()


class Trace(TestCase):
    def test_accounting(self):
        missing=bid(4);del missing['by']
        rows=[bid(1),bid(2),bid(3,None),missing,bid(5,23),bid(6,''),bid(7,filters={'float_min':.2}),bid(8)]
        data=sample(rows,[rows[7]])
        c=data['buyer_trace327']
        self.assertEqual([c[k] for k in ('public','own_excluded','invalid','conditional','stored','identified','symbols')],[8,1,3,1,3,2,1])
        self.assertEqual([c['by_'+k] for k in b.SHAPES],[1,1,1,4,1,0])
        self.assertNotIn('secret-buyer',json.dumps(c))
        self.assertEqual(len(data['known'][rows[0]['name']]),1)
        self.assertTrue(all(r['buyer'] is None or r['buyer']=='secret-buyer' for r in data['orders']))

    def test_trim(self):
        d=sample([bid(i,None if i<101 else 'secret') for i in range(1,108)])
        c=d['buyer_trace327']
        self.assertEqual((c['eligible_string'],c['trimmed'],c['stored'],c['identified']),(7,7,100,0))

    def test_bad_trace(self):
        c=sample([])['buyer_trace327']
        with self.assertRaises(ValueError):b.checked(dict(c,secret=1),[])
        with self.assertRaises(ValueError):b.checked(dict(c,stored=3),[])

    def run_pipeline(self,buyers,fail=None):
        with TemporaryDirectory() as tmp:
            h=Path(tmp); obs=j.Journal(h,True,60)
            now=time.time()-500
            try:
                for i in range(2):
                    t=now+60*i
                    rows=[bid(1+k*8+r,('example-id-'+str(r) if buyers else None),name=n)
                          for k,n in enumerate(names.values()) for r in range(5)]
                    if i==1 and fail=='handover':rows[0]['by']='other'
                    data=sample(rows)
                    if i==0:data.pop('buyer_trace327')
                    obs.batch([dict(kind='asks',ts=t+1,data=dict(started=t,ended=t+1,rows=[],calls=1,coverage={})),
                               dict(kind='bids',ts=t+6,data=dict(data,started=t+2,ended=t+6,calls=2))])
                    if not i and fail=='gap':obs.batch([dict(ts=t+12,kind='lost',value=1)])
                    obs.batch([dict(ts=t+x,kind='traffic',seen=8,invalid=0) for x in range(1,60,5)])
            finally:obs.close()
            before=(h/j.DB).read_bytes()
            r=review327.run(h)
            self.assertEqual(r['verification_recent']['counts'].get('stress_pass',0),0)
            export=json.loads(j.export(h).read_text('utf8'))
            check=export['last_24h']['buyer327']
            self.assertEqual(check,r['depth_24h'])
            self.assertNotIn('example-id-',json.dumps(export))
            self.assertNotIn('example-id-',json.dumps(r))
            self.assertEqual(before,(h/j.DB).read_bytes())
            self.assertEqual(check['counts']['legacy_scans'],1)
            self.assertEqual(check['raw_public_trace']['public'],20)
            self.assertEqual(check['counts']['stored_ladder_mismatch'],0)
            return check['counts']

    def test_known(self):
        c=self.run_pipeline(True)
        self.assertEqual((c['five_buyers'],c['buyer_compatible']),(8,1))

    def test_null(self):
        c=self.run_pipeline(False)
        self.assertEqual((c['order_compatible'],c['buyer_compatible']),(1,0))

    def test_handover(self):
        c=self.run_pipeline(True,'handover')
        self.assertEqual((c['five_buyers'],c['buyer_compatible']),(8,0))

    def test_gap(self):
        c=self.run_pipeline(True,'gap')
        self.assertEqual((c['gapped'],c['buyer_compatible']),(1,0))

    def test_no_db(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaises(j.UserError):review327.run(Path(tmp))
            self.assertFalse(list(Path(tmp).iterdir()))
