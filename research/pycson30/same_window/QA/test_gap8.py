"""A repeated order table with advancing HTTP Date is not an order event."""
from pathlib import Path
import sys,json,unittest,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import gap8
from test_price_depth import case


def verify(writer):
    cases=[]
    for mode in ('flat','old','edge','tick','untimed','spare','partial','swap','seconds','new','quantity','chain'):
        chain=mode=='chain'
        d,n,ops=case(writer,'gap8_'+mode,3000 if chain else 3800)
        assert d['ev_usd'] is None and not d['execution_verified'] and not d['confirmed_furnaces']
        if chain:
            f=d['follow']
            assert n==16 and f['stop_reason']=='D_observed' and f['exit_rechecks']==2
            evidence=[q['gap_activity'] for q in f['original_eight']]
            assert [q['active_groups'] for q in evidence]==[[5]*4,[0]*4,[5]*4]
        else:
            assert n==8 and not d['paired_windows'] and 'follow' not in d
            assert d['stop_reason']=='below_stage_even_relaxed'
            q=d['repeat8']
            assert q['through_b2']==8 and q['second_depth']==[5]*4
            assert q['same_accounts']==([4,5,5,5] if mode=='swap' else [5]*4)
            g=q['gap_activity']
            evidence=[g]
            expect={'partial':[5,5,0,5],'swap':[4,5,5,5],
                    'seconds':[5]*4,'new':[5]*4,'quantity':[5]*4}.get(mode,[0]*4)
            assert g['active_groups']==expect,(mode,g)
            assert g['all_five_each']==(min(expect)==5)
            if mode=='quantity':assert g['by_product']==[{'quantity':5}]*4
            if mode=='flat':assert q['same_top5']==[5]*4 and g['by_product']==[{'flat':5}]*4
        assert gap8.present(d)
        for g in evidence:
            assert not any(g[k] for k in ('added_samples','whole_book_refresh_proven',
                          'verified_buyers','execution_verified','continuous_presence_proven'))
            assert g['products_with_activity']==sum(v>0 for v in g['active_groups'])
        cases.append(dict(mode=mode,pages=n,groups=[r['active_groups'] for r in evidence]))
    return dict(synthetic=True,market_windows=0,cases=cases,
                writer_sha256=hashlib.sha256(writer.read_bytes()).hexdigest())


class Gap(unittest.TestCase):
    def test_panel(self):
        verify(Path(__file__).resolve().parents[2]/'observer/fixtures/legacy317/journal316.py')

    def test_offsets(self):
        # Extreme offsets of -100 and +999 ms. Both endpoints are excluded.
        a=dict(stamps=[[1000,1100,1000]]*4,stop=1200)
        b=dict(stamps=[[4000,4100,4000]]*4,material_end=500)
        self.assertEqual(gap8.interval(a,b),(2200,3899))
        b['material_end']=3000
        lo,hi=gap8.interval(a,b)
        self.assertGreater(lo,hi)
        b['stamps']=[[4000,4100,6000]]*4
        self.assertIsNone(gap8.interval(a,b))


if __name__=='__main__':
    folder=Path(sys.argv[1]).resolve()
    sys.path.insert(1,str(folder))
    print(json.dumps(verify(folder/'journal316.py'),indent=2))
