from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from unittest import TestCase
import ssl
import time
import json
import connect314 as conn
import flex314 as flex
import speed314
import collector as wx
import watch314 as watch
import window314 as win
import core314 as c
from test_speed314 import Clock
from test_procure314 import RotationTape


class Recovery(TestCase):
    def test_probe_without_request_or_key(self):
        events=[]
        with TemporaryDirectory() as d,patch.object(conn.http.client,'HTTPSConnection') as mock:
            win.run(13,'placeholder-private','',{},7,0,Clock(),lambda k,t:events.append(t),folder=Path(d),tracking=True,recover=True)
            self.assertIn('安全连接通过',''.join(events))
            self.assertNotIn('placeholder-private',str(events)+str(mock.mock_calls))
            mock.return_value.connect.assert_called_once_with()
            mock.return_value.request.assert_not_called()
            mock.return_value.close.assert_called_once_with()
            self.assertFalse(list(Path(d).glob('*')))

    def test_connection_redaction(self):
        events=[]
        with TemporaryDirectory() as d,patch.object(conn.http.client,'HTTPSConnection') as mock:
            mock.return_value.connect.side_effect=ConnectionResetError('hidden')
            win.run(13,'','',{},7,0,Clock(),lambda k,t:events.append(t),folder=Path(d))
            self.assertIn('CONNECT',' '.join(events))
            self.assertNotIn('hidden',str(events))

    def test_serial_recovery_keeps_rotation(self):
        tape=RotationTape()
        with tape.offline(),patch.object(speed314,'mass_info',side_effect=ConnectionResetError),\
                patch.object(conn,'probe') as probe:
            statuses=[]
            value=speed314.run_one('placeholder-private',statuses.append,tape.clock,{},'',{},7.,0.,None,
                                   tracking=True,rotate=True,recover=True)
        probe.assert_called_once()
        self.assertEqual(tape.calls.count('lookup'),8)
        self.assertEqual(tape.calls.count('items'),2)
        self.assertEqual(value['timing']['discovery_group'],'supplement')
        self.assertEqual(value['timing']['requests']['discover'],9)
        self.assertNotIn('placeholder-private',json.dumps(value))
        self.assertTrue(any(x[0] in ('G','T','R') for x in value['offers']))

    def test_rejections_never_fallback(self):
        for error in [wx.Limited(300),wx.Problem('HTTP_403'),ssl.SSLCertVerificationError()]:
            tape=RotationTape()
            with tape.offline(),patch.object(speed314,'mass_info',side_effect=error),\
                 patch.object(conn,'probe') as probe,self.assertRaises(type(error)):
                speed314.run_one('example',lambda _:None,tape.clock,{},'',{},7,0,None,recover=True)
            probe.assert_not_called()
            self.assertFalse(tape.calls)

    def test_stop_on_failed_probe(self):
        tape=RotationTape()
        with tape.offline(),patch.object(speed314,'mass_info',side_effect=TimeoutError),\
             patch.object(conn,'probe',side_effect=ConnectionRefusedError),self.assertRaises(ConnectionRefusedError):
            speed314.run_one('example',lambda _:None,tape.clock,{},'',{},7,0,None,recover=True)
        self.assertFalse(tape.calls)


class Dynamic(TestCase):
    def fixture(self):
        name='violet'
        p=flex.SETS[name]
        n1=next(n for n in p['inputs'] if 'Scaffold (Battle' in n)
        n2=next(n for n in p['inputs'] if 'Praetorian' in n)
        a,b=p['inputs'][n2][1:]
        rows=[]
        for j in range(12):
            raw=.478+j*.0001
            rows.append(dict(item_id=str(700001+j),name=n1 if j<6 else n2,price=1200,delivery='instant',
                             float=raw if j<6 else a+raw*(b-a)))
        books={n:[50.,49.,48.,47.,46.] for n in p['outputs']}
        return p,rows,books

    def test_switch_and_missing(self):
        p,rows,b=self.fixture()
        pool=[flex.m.material(p,r['name'],r['float'],'W',1.2) for r in rows]
        def calc():
            return flex.evaluate('violet',pool,b,{},0)
        a=calc()
        self.assertTrue(a['passed'])
        self.assertFalse(a['best_gate']['known_buyers']['passed'])
        self.assertEqual(a['known_three'],0)
        for n in b:
            if p['outputs'][n][0]=='Wildfire':
                b[n]=b[n][:2]
        self.assertIsNone(calc()['best_third'])
        self.assertFalse(calc()['passed'])

    def test_no_coverage_and_budget(self):
        p,rows,b=self.fixture()
        pool=[flex.m.material(p,r['name'],r['float'],'W',1.2) for r in rows]
        r=flex.evaluate('violet',pool,b,{},0,seconds=0)
        self.assertEqual(r['status'],'budget_limit')
        self.assertFalse(r['passed'])
        partial=flex.evaluate('violet',pool[:9],b,{},0)
        self.assertFalse(partial['passed'])
        self.assertEqual(partial['status'],'insufficient_coverage')

    def test_five_order_roundtrip(self):
        p,rows,b=self.fixture()
        groups={n:{'listings':[r for r in rows if r['name']==n]} for n in p['inputs']}
        clock=Clock()
        def request(key,params,ids,lookup):
            if ids:
                return rows
            if params.get('own'):
                return []
            self.assertLessEqual(len(params['name']),12)
            return [dict(name=n,game='csgo',amount=1,filled=0,filters=None,by=None,
                         price=round(v*1000),id=i*5+j+1)
                    for i,n in enumerate(b) if n in params['name'] for j,v in enumerate(b[n])]
        with patch.object(time,'monotonic',clock.now),patch.object(time,'time',clock.now),\
                patch.object(speed314,'mass_info',return_value=groups),patch.object(wx,'request_once',request):
            d=watch.run('placeholder-private','','violet',0.,lambda _:None,clock,True)
        self.assertTrue(d['result']['passed'])
        self.assertEqual(d['format'],'depth3149')
        self.assertEqual(d['result']['coverage'],[len(b)]*5)
        self.assertIn('第三笔',flex.summary(d))
        self.assertNotIn('placeholder-private',json.dumps(d))
        self.assertNotIn('item_id',json.dumps(d))

    def test_catalog(self):
        for p in flex.SETS.values():
            self.assertEqual(len(p['inputs']),8)
            self.assertNotIn('Falak',str(p))
            self.assertNotIn('Prisma 2',str(p))
            self.assertEqual(set(r[0] for r in p['inputs'].values()),set(r[0] for r in p['outputs'].values()))
            for n,(g,a,b,k) in p['outputs'].items():
                self.assertTrue(n.endswith(' ('+flex.m.GRADES[k]+')'))
