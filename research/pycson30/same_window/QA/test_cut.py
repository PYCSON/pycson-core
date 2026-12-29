"""Synthetic B/C/D using both real SQLite writer versions and the JS panel."""
import contextlib,io,json,unittest
from pathlib import Path
import ready_writer

CASES=('one','two','mix','snapshot','later','recover','rise_C','lost_D','three','relist','bounce')
WRITERS=('legacy317','base327')

def run(writer,case):
    path=Path(__file__).resolve().parents[2]/'observer'/'fixtures'/writer/'journal316.py'
    with contextlib.redirect_stdout(io.StringIO()):
        d,n=ready_writer.run(path,'cut_'+case)
    f=d.get('follow',{})
    a=d.get('first_decision',{}).get('pressure_example',{})
    q=d['gate']['before_pages']
    cuts=f.get('account_trace',{}).get('cuts',[])
    return dict(depth=[c['groups_by_product'] for c in cuts],pages=n,stop=f.get('stop_reason') or d.get('stop_reason') or q['status'],
        plan=a.get('support_plan'),retained=a.get('retained'),face_mills=a.get('face_mills'),
        cuts=a.get('repriced_count'),saved_mills=a.get('cut_saving_mills'),
        before_first_ms=q.get('first_request_after_last_quote_ms'),
        paired=d.get('paired_windows',0),CD=f.get('exit_rechecks',0),
        trace=[c['locked_face_mills'] for c in cuts],
        field_stage=f.get('field_chain_stage'))

def report():
    runs=[{case:run(writer,case) for case in CASES} for writer in WRITERS]
    assert runs[0]==runs[1]
    return dict(synthetic=True,real_windows=0,real_ev=None,writers=list(WRITERS),cases=runs[0])

if __name__=='__main__':
    print(json.dumps(report(),indent=2,sort_keys=True))

class PriceCut(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        current=report()
        cls.cases=current['cases']
        expected=json.loads(Path(__file__).with_name('cut_result.json').read_text())
        if current!=expected['current']:
            raise AssertionError('cut comparison changed')

    def test_cut_only(self):
        for case in ('one','two','snapshot','later','mix'):
            d=self.cases[case]
            self.assertEqual((d['stop'],d['pages'],d['paired'],d['CD']),('D_observed',16,1,2))
            self.assertEqual(d['depth'],[[5]*4]*3)
            self.assertTrue(d['field_stage'])
            self.assertGreater(d['before_first_ms'],0)
            self.assertEqual(d['retained'],9 if case=='mix' else 10)
            self.assertEqual(d['cuts'],2 if case=='two' else 1)
            self.assertEqual(d['saved_mills'],270*d['cuts'])
            pair=case in ('two','mix')
            self.assertEqual(d['plan'],'8+2' if pair else '9+1')
            self.assertEqual(d['trace'],[29460 if pair else 29730]*3)

    def test_no_admission(self):
        for case in ('three','bounce','relist'):
            d=self.cases[case]
            self.assertEqual((d['pages'],d['stop']),(0,'no_fit_in_time'))

    def test_no_rescue(self):
        for case,n,stop in [('recover',4,'first_lost'),('rise_C',8,'C_original_missing'),
                            ('lost_D',12,'D_original_missing')]:
            d=self.cases[case]
            self.assertEqual((d['pages'],d['stop']),(n,stop))
            self.assertFalse(d['field_stage'])

    def test_minimum_vs_exhaustive(self):
        from test_ten import row,ten,F,inf,Random,combinations
        from dataclasses import replace
        rng=Random(301230)
        for _ in range(80):
            lots=[]
            for i in range(13):
                role=rng.randrange(6)
                r=row(i,i%2,rng.randrange(1,5000),F(rng.randrange(15,55),100),
                      role!=0,i if i!=12 else 2)
                lots.append(replace(r,cut_mills=70 if role==1 else 0,gated=True))
            expected={}
            for c in combinations(lots,10):
                if len({r.bucket for r in c})!=10:continue
                if sum(not r.stable or r.cut_mills>0 for r in c) not in (1,2):continue
                if not 3<=sum(r.wear for r in c)<4:continue
                g=sum(r.family==0 for r in c)
                expected[g]=min(expected.get(g,inf),sum(r.cost for r in c))
            finder=ten.Finder(lots)
            for g in range(1,10):
                pick=finder.minimum(g,F(3,10),F(4,10),inf,require_new=True)
                self.assertEqual(sum(r.cost for r in pick) if pick else None,expected.get(g))
