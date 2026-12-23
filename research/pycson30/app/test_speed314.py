"""No credential or network required. Run using python -B test_speed314.py."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
import random
import time
from contextlib import contextmanager

import core314 as c
import observe314 as obs
import report314 as reports
import collector as wx
import window314 as ui
import speed314 as fast


class Clock:
    def __init__(self):
        self.sec = 1800000000.
        self.stopped = False

    def now(self):
        return self.sec

    def is_set(self):
        return self.stopped

    def wait(self,n):
        self.sec += n
        return self.stopped


class Tape:
    """Two availability passes with deliberately synthetic transport time."""
    def __init__(self, per=5, orders=4, latency=.5, seed=1):
        self.clock = Clock()
        self.seconds = latency
        self.groups = {}
        items = []
        self.calls = []
        self.missing = set()
        rng = random.Random(seed)
        for code,name in c.LOOKUP.items():
            self.groups[name] = {'listings':[]}
            lo,hi = {'F':(.45,.63), 'P':(.38,.45),'H':(.07,.15)}.get(code,(.16,.37))
            for j in range(per):
                i = len(items)+10**17
                p = rng.randint(2100,7000) if code!='F' else rng.randint(14100,18100)
                row = dict(item_id=str(i),name=name,paint_index=obs.PAINT[code],
                           float=rng.uniform(lo,hi),price=p,delivery='instant')
                self.groups[name]['listings'].append(dict(name=name,item_id=i,price=1,by='never-export'))
                items.append(row)
        self.first=items
        self.second=[dict(x) for x in items]
        self.passes=0
        self.orders=[dict(name=c.BOOKS[j%12],game='csgo',amount=2,filled=0,filters=None,
                          id=j+1,by='never-export',price=135000-j)
                     for j in range(orders*12)]

    def mass(self,key):
        self.calls.append('bulk')
        self.clock.wait(self.seconds)
        return {k:v for k,v in self.groups.items() if k not in self.missing}

    def request(self,key,params=None,ids=None,lookup=None):
        self.clock.wait(self.seconds)
        if lookup is not None:
            self.calls.append('lookup')
            return [dict(r) for r in self.first if r['name']==lookup][:50]
        if ids is not None:
            self.calls.append('items')
            source = self.second if self.passes%2 else self.first
            self.passes+=1
            allowed=set(ids)
            return [dict(r) for r in source if r['item_id'] in allowed]
        self.calls.append('own' if params.get('own') else 'book')
        return [] if params.get('own') else [r for r in self.orders if r['name'] in params['name']][params['skip']:params['skip']+100]

    @contextmanager
    def offline(self):
        with patch.object(wx,'request_once',self.request),patch.object(fast,'mass_info',self.mass), \
             patch.object(time,'time',self.clock.now),patch.object(time,'monotonic',self.clock.now):
            yield

    def run(self,batch=True,cache=None):
        with self.offline():
            return fast.run_one('not-a-key',lambda x:None,self.clock,{} if cache is None else cache,
                                '',{},c.FX,0,None,batch)


class TestFast(unittest.TestCase):
    def test_same_data_legacy_and_fast(self):
        for n in [1,4,9,17,25]:
            slow=Tape(orders=n)
            fast_tape=Tape(orders=n)
            x=slow.run(False)
            y=fast_tape.run()
            legacy=Tape(orders=n)
            with legacy.offline():
                z=reports.review(obs.observe('dummy',lambda s:None,legacy.clock,{}),c.FX,0)
            for field in ('clock','timing'):
                x.pop(field)
                y.pop(field)
                z.pop(field,None)
            self.assertEqual(x,y)
            self.assertEqual(y,z)
            self.assertEqual(slow.calls,legacy.calls)
            self.assertEqual(len(slow.calls)-len(fast_tape.calls),7)
            self.assertAlmostEqual(slow.clock.sec-fast_tape.clock.sec,119.5)

    def test_large_page_and_replay(self):
        t=Tape(per=50,orders=12,seed=2)
        serial=t.run(False)
        batch=t.run()
        self.assertEqual(serial['analysis'],batch['analysis'])
        self.assertEqual(batch['analysis']['unique'],400)
        self.assertEqual(batch['timing']['ms']['to_result'],53000)

    def test_scheduled_seconds(self):
        for batch,expected,n in ((False,157,13),(True,41,6)):
            for pages in (1,2,3):
                t=Tape(orders=(4,12,20)[pages-1],latency=0)
                r=t.run(batch)
                self.assertEqual(len(t.calls),n+2*(pages-1))
                self.assertEqual(r['timing']['ms']['to_result'],1000*(expected+8*(pages-1)))
                self.assertEqual(r['timing']['ms']['gap'],25000)
                self.assertEqual(r['timing']['requests']['book'],2*pages)

    def test_reprice_and_delist(self):
        t=Tape()
        for j in (0,1):
            t.second[j]['price'] = 1000 if j==0 else 99000
        t.second.pop(2)
        t.second[2]['float']+=.00000008
        t.second[3]['paint_index']+=1
        r=t.run()
        self.assertEqual(len(r['offers']),37)
        self.assertEqual(r['offers'][0][3],t.first[0]['price']/1000)
        self.assertEqual(r['offers'][1][3],99)
        self.assertEqual(r['seen'],[40,37])
        self.assertTrue(all(v is None for v in [r['analysis']['known_only_same_plan']]))

    def test_missing_depth(self):
        t=Tape()
        t.orders=[x for x in t.orders if x['name']!=c.BOOKS[0]]
        r=t.run()
        self.assertIsNone(r['probe']['net'][2])
        self.assertEqual(r['analysis']['missing'],['F0'])
        self.assertIsNone(r['analysis']['six'])
        self.assertNotIn('F',r['analysis']['best']['mix'])

    def test_missing_discovery_name(self):
        t=Tape()
        t.missing.add(c.NAMES['F'])
        r=t.run()
        self.assertEqual(r['timing']['fallback_names'],1)
        self.assertEqual(t.calls[:2],['bulk','lookup'])
        self.assertEqual(len(r['offers']),40)
        self.assertEqual(r['timing']['ms']['prepared'],31000)

    def test_mixed_bad_rows_and_duplicates(self):
        t=Tape()
        t.first[0].pop('float')
        t.first[1]['unlock_at']='lock'
        t.first[2].pop('paint_index')
        t.first.append(t.first[3])
        t.first[4]['delivery']='manual'
        r=t.run()
        self.assertEqual(len(r['offers']),35)
        self.assertEqual(sum(r['timing']['rejected'].values()),6)
        self.assertTrue(all(row[0]!='F' for row in r['offers']))

    def test_ambiguous_and_unexpected(self):
        t=Tape()
        t.groups[c.NAMES['F']]['listings'][0]['name']='wrong name'
        with self.assertRaises(wx.Problem):
            t.run()
        self.assertEqual(t.calls,['bulk'])

    def test_no_price_carry(self):
        t=Tape()
        cache={}
        t.run(cache=cache)
        t.groups[c.NAMES['F']]['listings']=[]
        t.first=[r for r in t.first if r['name']!=c.NAMES['F']]
        r=t.run(cache=cache)
        self.assertEqual(r['searched'],40)
        self.assertEqual(len(r['offers']),35)
        self.assertEqual(sum(r['timing']['new_seeds'].values()),0)

    def test_cached_extra_must_still_pass_both_reads(self):
        t=Tape()
        cache={}
        t.run(cache=cache)
        t.groups[c.NAMES['F']]['listings']=[]
        t.second.pop(0)
        r=t.run(cache=cache)
        self.assertEqual(r['timing']['rechecked_extra'],4)
        self.assertEqual(sum(1 for v in r['offers'] if v[0]=='F'),4)
        self.assertEqual(sum(1 for v in r['analysis']['best']['items'] if v[0][0]=='F'),
                         r['timing']['extra_used'])

    def test_7_rounds_compatible(self):
        t=Tape(per=2)
        with TemporaryDirectory() as folder,t.offline():
            ui.run(5,'dummy','',{},c.FX,0,t.clock,lambda *a:None,folder=Path(folder))
            path=next(Path(folder).glob('check314_*.json'))
            results=json.loads(path.read_text())['rounds']
            self.assertEqual(len(results),7)
            self.assertEqual(results[-1]['clock'][0]-results[0]['clock'][0],3600)
            self.assertEqual(len(reports.replay(path,None,c.FX,0)),7)

    def test_deadline_and_quota_after_success(self):
        t=Tape(orders=175)
        with self.assertRaises(wx.Stale):
            t.run()
        t=Tape(per=2)
        mass=t.mass
        def handler(key):
            if t.calls:
                raise wx.Limited(350)
            return mass(key)
        t.mass=handler
        with TemporaryDirectory() as folder,t.offline():
            ui.run(5,'dummy','',{},c.FX,0,t.clock,lambda *a:None,folder=Path(folder))
            path=next(Path(folder).glob('check314_*.json'))
            self.assertEqual(len(json.loads(path.read_text())['rounds']),1)

    def test_endpoint_and_limits(self):
        with patch('speed314.http.client.HTTPSConnection') as conn,TemporaryDirectory() as d, \
             patch.object(wx,'root',Path(d)):
            call=conn.return_value
            resp=call.getresponse.return_value
            resp.status=200
            resp.read.return_value=b'{"success":true,"data":{}}'
            self.assertEqual(fast.mass_info('dummy'),{})
            self.assertEqual(conn.call_args.args[0],'api.waxpeer.com')
            m,path,body=call.request.call_args.args
            self.assertEqual((m,path.split('?')[0]),('POST','/v1/mass-info'))
            self.assertEqual(json.loads(body),dict(name=list(c.LOOKUP.values()),sell=1))
            resp.status=429
            resp.getheader.return_value='370'
            resp.read.return_value=b'{"msBeforeNext":390010}'
            with self.assertRaises(wx.Limited) as err:
                fast.Meter(lambda x:None,threading.Event()).call('dummy','only',mass=True)
            self.assertEqual(err.exception.seconds,393)
            resp.status=302
            with self.assertRaises(wx.Problem):
                fast.mass_info('dummy')
            (Path(d)/'OFFLINE_ONLY').touch()
            with self.assertRaisesRegex(wx.Problem,'OFFLINE_FIXTURE'):
                fast.mass_info('dummy')
            self.assertEqual(call.request.call_count,3)

    def test_window_writes_no_secrets_and_replays(self):
        for mode in (4,6):
            t=Tape()
            with t.offline(),TemporaryDirectory() as d:
                out=[]
                ui.run(mode,'not-a-key','',{},c.FX,0,t.clock,lambda k,v:out.append(v),folder=Path(d))
                path=next(Path(d).glob('check314_*.json'))
                txt=path.read_text()+path.with_suffix('.html').read_text(encoding='utf8')+str(out)
                for private in ('not-a-key','never-export',t.first[0]['item_id'],'item_id','?api='):
                    self.assertNotIn(private,txt)
                self.assertIn('本轮分段计时',txt)
                a=json.loads(path.read_text())['rounds'][0]
                replay=reports.replay(path,None,c.FX,0)
                self.assertEqual(json.loads(json.dumps(replay[0]['analysis'])),a['analysis'])
                self.assertNotIn('timing',replay[0])

    def test_stop_and_429_no_partial_export(self):
        for stopped in [True,False]:
            t=Tape()
            t.clock.stopped=stopped
            with t.offline(),TemporaryDirectory() as d,patch.object(fast,'mass_info',side_effect=wx.Limited(320)) as mass:
                out=[]
                ui.run(4,'unused','',{},c.FX,0,t.clock,lambda k,v:out.append(v),folder=Path(d))
                self.assertFalse(list(Path(d).iterdir()))
                self.assertEqual(mass.call_count,int(not stopped))
                self.assertIn('STOPPED' if stopped else '322',str(out))

if __name__=='__main__':
    unittest.main()
