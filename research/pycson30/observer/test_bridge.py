"""No market connections. Same mocked catalog and bid tape across trials."""
import json,unittest
from unittest.mock import Mock, patch
from email.utils import formatdate
from threading import Event
import test_wax as t,bridge_probe as p

class Bridge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trials={c:p.run(t,c) for c in p.CASES}

    def test_order_of_reads(self):
        a=self.trials['stable']
        self.assertEqual(a['calls_C'],['public','own','live','public','other','other'])
        self.assertEqual(a['ms'],[17900]*3)
        self.assertEqual(a['accounts'],[[5]*4]*3)
        self.assertTrue(a['mid_stress'])
        self.assertEqual(a['fixed']['retained'],8)
        self.assertEqual(a['fixed']['added'],2)
        self.assertEqual(a['stress234'],[[4.750665,3.843191,2.935716]]*3)

    def test_missing_with_no_event_in_each_round(self):
        for i,c in enumerate(('silent_B','silent_C','silent_D'),1):
            a=self.trials[c]
            self.assertEqual(a['state'],'mid_original_unverified')
            self.assertEqual(a['original'],[10]*i)
            self.assertEqual(a['accounts'],[[5]*4]*i)
            self.assertEqual(a['mid'][-1]['original_ok'],9)
            self.assertEqual(a['fixed'],self.trials['stable']['fixed'])
            self.assertIsNone(a['mid_stress'])
            self.assertIsNone(a['stress234'][-1])

    def test_no_repricing(self):
        self.assertEqual(self.trials['down']['stress234'],self.trials['stable']['stress234'])
        self.assertEqual(self.trials['up']['mid'][-1]['reasons'],dict(price_rose=1))

    def test_declared_profile(self):
        a=self.trials['documented']
        self.assertTrue(a['mid_stress'])
        self.assertEqual([x['seed_unavailable'] for x in a['mid']],[10]*3)
        for case in ('seed','seed_lost','paint_unknown','manual','float','duplicate','locked'):
            a=self.trials[case]
            self.assertEqual(a['state'],'mid_original_unverified')
            self.assertEqual(a['mid'][-1]['original_ok'],9)

    def test_tape(self):
        for c in ('tape','tape_short'):
            a=self.trials[c]
            self.assertTrue(a['mid_stress'])
            self.assertEqual(a['fixed']['tape_only'],1)
            self.assertEqual(a['fixed'],self.trials['tape']['fixed'])
        self.assertEqual(self.trials['tape_missing']['mid'][0]['original_ok'],9)

    def test_time(self):
        for c,state in [('stale','mid_clock_unknown'),('bad_date','mid_date_mismatch'),
                        ('overlap','mid_overlap'),('expired','repeat_outside_30s')]:
            self.assertEqual(self.trials[c]['state'],state)
            self.assertIsNone(self.trials[c]['mid_stress'])

    def test_short_or_consumed(self):
        self.assertEqual(self.trials['under']['calls_C'],['public','own','other','other'])
        self.assertEqual(self.trials['spent_C']['accounts'][-1],[5,5,5,4])
        self.assertEqual(self.trials['spent_C']['state'],'same_order_depth_short')

    def test_window_consumed_once(self):
        feed=t.follow325.Session().Feed('fixture',Event())
        p.scan(t,feed,1,t.T,'tape')
        self.assertIsNone(feed.targets)
        self.assertEqual(feed.watch.consume(),{})
        self.assertIsNone(t.trial().get('midpoint_stress_chain'))

    def test_id_cap_and_future(self):
        feed=t.follow325.Session().Feed('fixture',Event())
        name=next(iter(t.follow325.TARGET))
        targets={str(i):dict(name=name) for i in range(1,1000)}
        fresh={'8888':(name,2),'9999':(name,.9),'7777':(name,.8)}
        with patch.object(type(feed),'_request',return_value=[]) as req:
            b=feed.midpoint(targets,fresh,1000)
        self.assertEqual(len(b['asked']),1000)
        self.assertEqual(b['asked'][-1],'9999')
        self.assertEqual(req.call_count,1)

    def test_real_transport_shape(self):
        for age in (None,'1'):
            resp=Mock(status=200)
            resp.getheader.side_effect=lambda k,*a:formatdate(t.T/1000,usegmt=True) if k=='Date' else age
            resp.read.return_value=json.dumps(dict(success=True,items=[])).encode()
            with patch.object(t.c.http.client,'HTTPSConnection') as client:
                client.return_value.getresponse.return_value=resp
                data=t.c.request_once('fixture',ids=['9007199254740993'])
                args=client.return_value.request.call_args
                self.assertEqual(args.args[0],'POST')
                self.assertEqual(args.args[1].split('?')[0],'/v1/check-availability')
                self.assertEqual(json.loads(args.kwargs['body']),{'item_ids':['9007199254740993']})
                self.assertEqual(data.stamp is None,age is not None)
                self.assertEqual(t.follow325.base._listings(data,{},{} )['rows'],[])
