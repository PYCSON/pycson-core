"""Use the real report writer on generated inputs only."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import ready_writer
import ReviewReports as rr


class Reports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.samples=[]
        for w in ('legacy317','base327'):
            writer=Path(__file__).resolve().parents[2]/'observer'/'fixtures'/w/'journal316.py'
            with redirect_stdout(StringIO()):
                cls.samples.append([ready_writer.run(writer,'cut_prefix_'+k)[0]
                                    for k in ('qty0shift','qty0fee','qty3','qty0')])

    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir=Path(tmp.name)
        self.good,self.low,self.single,self.partial=self.samples[0]

    def write(self,k,d):
        (self.dir/f'one_{k}.json').write_text(json.dumps(d),encoding='utf8')

    def test_writers(self):
        for good,low,single,partial in self.samples:
            result=rr.inspect(good)
            self.assertEqual(result['status'],'paired_display')
            self.assertEqual(result['paired_depth'],[[5,5,6,6]]*2)
            self.assertEqual([r['non_nominal'] for r in result['pages']],[0,1,0,0])
            other=rr.inspect(low)
            self.assertEqual([r['non_nominal'] for r in other['pages']],[1,0,0,0])
            for q in (result,other):
                self.assertEqual(q['non_nominal_rows'],1)
                self.assertEqual([r['positive_display'] for r in q['pages']],[5,6,6,6])
                self.assertEqual([r['unique_raw'] for r in q['pages']],[6]*4)
                self.assertEqual([r['zero_supply'] for r in q['pages']],[1,0,0,0])
            self.assertEqual(rr.inspect(low)['status'],'below_five')
            self.assertEqual(rr.inspect(low)['paired_depth'][0],[4,6,6,6])
            self.assertEqual(rr.inspect(single)['status'],'first_only')
            self.write('short',partial)
            self.assertEqual(rr.scan(self.dir)['counts'],{'partial':1})
        self.assertEqual(rr.inspect(self.samples[0][0]),rr.inspect(self.samples[1][0]))

    def test_local_index(self):
        self.assertEqual(rr.update(self.dir)['files'],0)
        self.write('z',self.good)
        self.write('a (1)',self.good)
        self.assertEqual(rr.update(self.dir)['new_intervals'],1)
        self.assertEqual(rr.update(self.dir)['counts'],dict(copies=1,paired_display=1))
        self.assertEqual(rr.update(self.dir)['new_paired_display'],0)
        self.write('variant',self.low)
        q=rr.update(self.dir)
        self.assertEqual(q['counts'],dict(copies=1,overlap=1))
        self.assertEqual(q['new_intervals'],0)
        self.assertFalse(any(x in json.dumps(q) for x in ('window_key','_fen','price','profile','user','oid')))
        self.write('during_C',{'material_end':self.good['material_end']+60000,'exit_pages':0})
        self.write('later',{'material_end':self.good['material_end']+300000,'exit_pages':0})
        q=rr.update(self.dir)
        self.assertEqual(q['new_intervals'],1)
        self.assertEqual(len(q['windows']),2)
        self.assertEqual(q['counts'],dict(copies=1,overlap=1,partial=1))
        self.assertEqual(rr.update(self.dir)['new_intervals'],0)

    def test_old(self):
        d=deepcopy(self.good)
        del d['first_counters']
        q=rr.inspect(d)
        self.assertEqual(q['non_nominal_rows'],1)
        self.assertTrue(all(p['non_nominal'] is None and p['uid'] is None for p in q['pages']))

    def test_evidence_loss(self):
        for f in (lambda d:d['exit_observation']['second'].update(window_key='other'),
                  lambda d:d['follow']['B_clock'].update(scan_start_ms=d['material_end']-16000),
                  lambda d:d['original_ten_check'].update(not_invalidated=9),
                  lambda d:d['original_ten_check']['reads'][0]['current_aligned']['identity']['aligned'].update(depth=[True]*4),
                  lambda d:d['exit_observation']['first']['order_screen']['pages'][0].update(kind='legacy'),
                  lambda d:d.update(synthetic=True),
                  lambda d:d['first_counters'][1].update(fees={'nominal':6}),
                  lambda d:d['exit_observation']['first']['pages'][0]['stamp'].__setitem__(0,d['material_end'])):
            d=deepcopy(self.good)
            f(d)
            self.write('case',d)
            self.assertEqual(rr.scan(self.dir)['counts'],dict(insufficient=1))
        (self.dir/'one_case.json').write_text('{"a":1,"a":2}')
        self.assertEqual(rr.scan(self.dir)['counts'],dict(unreadable=1))


if __name__=='__main__':
    unittest.main()
