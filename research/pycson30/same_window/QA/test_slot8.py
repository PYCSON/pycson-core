"""Synthetic end-to-end control and deterministic clock phase enumeration."""
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import birthwindow
import gap8
import live8
import paired
import slot8
from test_price_depth import case


def sweep(start,stride,latency):
    stamps=[[a,a+latency,a//1000*1000] for a in range(start,start+4*stride,stride)]
    return dict(stamps=stamps,stop=stamps[-1][1]+145,material_end=1000)


def phases():
    rows=[]
    for stride,latency in [(1445,100),(1800,250),(2000,100),(2100,500),(2400,700)]:
        waits=[]
        before=after=lost=cap=0
        for phase in range(1000):
            a=sweep(3000+phase,stride,latency)
            base=a['stop']+2000
            p=slot8.plan(a,2600+phase,base,a['stop'],30000)
            wait=p['extra_wait_ms']
            cap+=p['reason']=='wait_cap'
            assert 0<=wait<=1000
            def covered(delay):
                b=sweep(base+delay+400,stride,latency)
                return birthwindow.opportunities(gap8.interval(a,b))['whole_seconds']>0
            old,new=covered(0),covered(wait)
            before+=old
            after+=new
            lost+=old and not new
            if wait:
                waits.append(wait)
                assert not p['projected_before'] and p['projected_after']==1
                lo,hi=paired.offset(a['stamps'])
                assert not birthwindow.opportunities((a['stop']+hi+1,base+wait+lo-2))['whole_seconds']
                assert new
        rows.append(dict(stride_ms=stride,latency_ms=latency,phases=1000,
                         before=before,after=after,lost=lost,waited=len(waits),
                         capped=cap,max_extra_ms=max(waits,default=0)))
    assert all(r['lost']==0 for r in rows) and any(r['after']>r['before'] for r in rows)
    return rows


def verify(writer):
    scenarios=[]
    for mode,legacy in [('slow',True),('slow',False),('slow_flat',False),('flat',False)]:
        if legacy:
            with patch.object(slot8,'apply',lambda session,reply:reply):
                d,n,ops=case(writer,'gap8_'+mode,3800)
        else:
            d,n,ops=case(writer,'gap8_'+mode,3800)
        q=d['repeat8']
        g=q['gap_activity']
        schedule=q.get('second_timing')
        assert ops==['/arm','/first','/finish'] and n==8
        assert q['through_b2']==8 and q['same_accounts']==[5]*4 and q['second_depth']==[5]*4
        assert q['same_top5']==[4 if mode=='slow' else 5]*4
        assert d['stop_reason']=='below_stage_even_relaxed' and 'follow' not in d
        assert not d['paired_windows'] and not d['confirmed_furnaces'] and d['ev_usd'] is None
        assert not any(g[k] for k in ('added_samples','whole_book_refresh_proven',
                                      'verified_buyers','execution_verified','continuous_presence_proven'))
        assert g['active_groups']==[int(mode=='slow' and not legacy)]*4
        if legacy:
            assert g['whole_second_slots']==0 and g['by_product']==[{'untimed_replacement':1,'flat':4}]*4
        elif mode.startswith('slow'):
            assert schedule['extra_wait_ms']==855 and g['whole_second_slots']==2
        else:
            assert schedule is None
        scenarios.append(dict(mode=mode,legacy=legacy,pages=n,retained=q['through_b2'],
                              timing=schedule,slots=g['whole_second_slots'],groups=g['active_groups']))
    for legacy in (True,False):
        with patch.object(slot8,'apply',(lambda session,reply:reply) if legacy else slot8.apply):
            d,n,_=case(writer,'gap8_slow_lost',3800)
        q=d['repeat8']
        assert n==8 and q['through_b2']==(8 if legacy else 7)
        assert ('gap_activity' in q)==legacy
        assert not d['paired_windows'] and 'follow' not in d and not d['confirmed_furnaces']
        scenarios.append(dict(mode='lost',legacy=legacy,pages=n,retained=q['through_b2'],
                              status=q['status']))
    return dict(synthetic=True,market_windows=0,cases=scenarios,simulation=phases(),
                writer_sha256=hashlib.sha256(writer.read_bytes()).hexdigest())


class Timing(unittest.TestCase):
    def test_loopback(self):
        self.assertIn('Market325',live8.MARKETS)
        verify(Path(__file__).resolve().parents[2]/'observer/fixtures/legacy317/journal316.py')

    def test_guard(self):
        a=sweep(13460,2000,100)
        def plan(end=38000,now=19705):
            return slot8.plan(a,13060,21705,now,end)
        self.assertEqual(plan(now=22100)['extra_wait_ms'],460)
        self.assertEqual(plan(now=22560)['reason'],'already_covered')
        self.assertEqual(plan(29205)['remaining_margin_ms'],0)
        self.assertEqual(plan(29204)['reason'],'insufficient_budget')
        self.assertEqual(plan(29204)['extra_wait_ms'],0)
        a['stamps'][1][2]+=3000
        self.assertEqual(plan()['reason'],'clock_conflict')

    def test_ten_unchanged(self):
        writer=Path(__file__).resolve().parents[2]/'observer/fixtures/legacy317/journal316.py'
        with patch.object(slot8,'apply',side_effect=AssertionError):
            d,n,_=case(writer,'gap8_chain',3000)
        self.assertEqual((n,d['follow']['stop_reason']),(16,'D_observed'))


if __name__=='__main__':
    folder=Path(sys.argv[1]).resolve()
    sys.path.insert(1,str(folder))
    print(json.dumps(verify(folder/'journal316.py'),indent=2))
