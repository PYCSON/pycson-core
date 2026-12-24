import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json

from test_speed314 import Tape
import core314 as c
import report314 as rr
import speed314 as fast
import trace314 as tr
import window314 as ui


class TestTrace(unittest.TestCase):
    def test_old_source_count_and_removal(self):
        t = Tape()
        cache = {}
        t.run(cache=cache)
        t.groups[c.NAMES['F']]['listings'] = []
        t.second.pop(0)
        t.calls.clear()
        with t.offline():
            r = fast.run_one('fake',lambda _:None,t.clock,cache,'',{},c.FX,0,None,tracking=True)
        self.assertEqual(len(t.calls),6)
        a = r['timing']['old_trace']
        self.assertEqual((a['tried'],a['kept'],len(a['indices'])),(5,4,4))
        self.assertTrue(all(r['offers'][i][0]=='F' for i in a['indices']))
        tr.attach(r,[],c.FX,0)
        base = c.audit([c.offer(*v) for v in r['offers'] if v[0]!='F'],r['bids'])
        self.assertAlmostEqual(base['best']['net'][2],r['trajectory']['without'])
        self.assertNotIn('never-export',json.dumps(r))
        with TemporaryDirectory() as tmp:
            file = rr.write(Path(tmp),'a',[r],c.FX,0)
            again = rr.replay(file,None,c.FX,0,tracking=True)
            self.assertEqual(r['trajectory'],again[0]['trajectory'])
        a['indices'] = [999]
        with self.assertRaises(ValueError):
            tr.attach(r,[],c.FX,0)

    def test_same_or_new(self):
        t = Tape()
        a = t.run()
        b = t.run()
        b['offers'].pop(0)
        b['offers'][0][3] *= .9
        tr.attach(b,[a],c.FX,0)
        self.assertEqual(b['trajectory']['cuts'],1)
        self.assertEqual(b['trajectory']['new'],0)
        d = t.run()
        tr.attach(d,[a,b],c.FX,0)
        self.assertEqual(d['trajectory']['back'],1)
        self.assertNotIn('gain',d['trajectory'])
        self.assertIn('缺少逐件',tr.card([d]))

    def test_seven_no_added_request(self):
        t = Tape()
        with TemporaryDirectory() as folder, t.offline(), patch('prepare314.load',return_value={}):
            events = []
            ui.run(9,'secret-placeholder','',{},c.FX,0,t.clock,lambda *a:events.append(a),
                   folder=Path(folder),tracking=True)
            f = next(Path(folder).glob('check314_*.json'))
            data = json.loads(f.read_text(encoding='utf8'))
            self.assertEqual(len(data['rounds']),7)
            self.assertEqual(len(t.calls),42)
            self.assertNotIn('secret-placeholder',f.read_text(encoding='utf8'))
            self.assertTrue(all(r['trajectory']['gain']==0 for r in data['rounds']))
            self.assertIn('跨轮复盘',f.with_suffix('.html').read_text(encoding='utf8'))
            ui.run(8,'','',{},c.FX,0,t.clock,lambda *_:None,src=f,folder=Path(folder),tracking=True)
            self.assertEqual(len(t.calls),42)
            replay = next(Path(folder).glob('replay314_*.html'))
            self.assertIn('3.14.5',replay.read_text(encoding='utf8'))
