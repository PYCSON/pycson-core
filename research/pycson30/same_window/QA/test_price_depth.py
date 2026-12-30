"""Synthetic price-only controls. No market data, credentials or external traffic."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import live8
import paired
import ready_writer
import test_one


class Prior(live8.Observed):
    def depth_after_price_stop(self,data):
        return False


def case(writer,mode,mills,driver=live8.Observed):
    def lots():
        return [dict(r,mills=mills) for r in test_one.materials()]
    with patch.object(ready_writer,'materials',lots),contextlib.redirect_stdout(io.StringIO()):
        return ready_writer.run(writer,mode,driver)


def verify(writer):
    cases=[]
    for mode,mills in [('normal',3610),('normal',3800),('bridge_swap',3800),
                       ('bridge_base_lost',3800)]:
        d0,n0,_=case(writer,mode,mills,Prior)
        d,n,ops=case(writer,mode,mills)
        assert n0==4 and 'repeat8' not in d0
        assert n==8 and ops==['/arm','/first','/finish'],ops
        # Per-session salts can change the order of equal-price materials.
        for report in (d,d0):
            report['first_decision']['pressure_example']['rows'].sort(key=lambda r:json.dumps(r,sort_keys=True))
        assert d['first_decision']==d0['first_decision']
        assert d['quantity_check']==d0['quantity_check']
        assert d['stop_reason']==d0['stop_reason']==(
            'field_below_stage' if mills==3610 else 'below_stage_even_relaxed')
        assert not d['live8']['follow_allowed'] and d['live8']['depth_after_price_stop']
        assert 'follow' not in d and not d['paired_windows'] and 'ten_window' not in d
        assert not d['confirmed_furnaces'] and d['ev_usd'] is None and not d['execution_verified']
        q=d['repeat8']
        p=d['first_decision']['pressure_example']
        assert not p['pressure_stage'] and p['pressure_234_usd'][1]<-1
        assert p['normalized_mean']==q['pinned_x']
        assert q['pinned_mills']==8*mills and q['pinned_count']==8
        assert not q['added_samples'] and not q['verified_buyers'] and q['net_ev_usd'] is None
        assert '未过收益条件' in paired.present(d)
        if mode=='bridge_base_lost':
            assert q['status']=='support_short' and q['through_b2']==7
            assert 'same_accounts' not in q
        else:
            assert q['through_b2']==8 and q['second_depth']==[5]*4
            assert q['same_accounts']==q['same_top5']==([4,5,5,5] if mode=='bridge_swap' else [5]*4)
            assert q['x_screen']==p['normalized_mean']
        cases.append(dict(mode=mode,mills=mills,before_pages=n0,after_pages=n,
            price_stop=d['stop_reason'],retained=q['through_b2'],same_accounts=q.get('same_accounts'),
            same_orders=q.get('same_top5'),decision_unchanged=True,paired_windows=d['paired_windows']))
    return dict(synthetic=True,market_windows=0,cases=cases,
                writer_sha256=hashlib.sha256(writer.read_bytes()).hexdigest())


class PriceDepth(unittest.TestCase):
    def test_rejection_stays_final(self):
        verify(Path(__file__).resolve().parents[2]/'observer/fixtures/legacy317/journal316.py')


if __name__=='__main__':
    folder=Path(sys.argv[1]).resolve()
    sys.path.insert(1,str(folder))
    print(json.dumps(verify(folder/'journal316.py'),indent=2))
