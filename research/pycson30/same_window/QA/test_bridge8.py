"""One local request, virtual BUFF responses, disposable original writer."""
import contextlib
import hashlib
import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import live8
import ready_writer
import repeat8


def verify(writer):
    cases=[]
    for mode,driver,pages,end in (
        ('bridge_swap',repeat8.Observed,16,'D_observed'),
        ('bridge_swap',live8.Observed,8,'B_live8_buyer_gap'),
        ('normal',live8.Observed,16,'D_observed'),
        ('cut_snapshot',live8.Observed,16,'D_observed'),
        ('chain8',live8.Observed,8,'material_drop'),
        ('withdraw',live8.Observed,4,'first_lost'),
        ('cut_rise_C',live8.Observed,8,'C_original_missing'),
        ('cut_lost_D',live8.Observed,12,'D_original_missing'),
    ):
        with contextlib.redirect_stdout(io.StringIO()):
            d,n,ops=ready_writer.run(writer,mode,driver)
        control=driver is repeat8.Observed
        follow=d.get('follow',{})
        stop=follow.get('stop_reason',d.get('stop_reason'))
        assert (n,stop)==(pages,end),(mode,n,stop)
        assert not d['execution_verified'] and not d['confirmed_furnaces'] and d['ev_usd'] is None
        case=dict(mode=mode,control=control,pages=n,stop=stop)
        cases.append(case)
        if control:continue
        q=d['live8']
        assert q['pinned_before_pages']==8 and not q['added_samples']
        assert q['route']==('depth_only' if mode=='chain8' else 'fixed_chain')
        if mode=='chain8':
            assert d['repeat8']['through_b2']==8 and not follow
            continue
        if mode=='withdraw':
            assert not follow
            continue
        proof=follow['original_eight']
        assert [z['through'] for z in proof]==list('BCD')[:n//4-1]
        assert q['first_pass']['through_b1']==8
        reads=proof[-1]['reads']
        assert [r['label'] for r in reads]==['B1','B2','C','D'][:n//4]
        case.update(current=[r['current'] for r in reads],used=[r['used'] for r in reads])
        if mode=='bridge_swap':
            assert all(r['current']==[5]*4 and r['used']==[4,5,5,5] and
                       r['pressure'] is None for r in reads)
            assert not follow['field_chain_stage'] and not follow['exit_rechecks']
        elif end=='D_observed':
            nine=mode=='cut_snapshot'
            price=29730 if nine else 29460
            assert d['first_decision']['pressure_example']['base_count']==8+int(nine)
            assert all(z['status']=='stage' and z['locked_mills']==price and
                       not z['execution_verified'] for z in proof)
            assert all(min(r['used'])==5 and r['pressure']['pressure_stage'] and
                       len(r['pressure']['pressure_stress_234_usd'])==3 for r in reads)
            assert follow['exit_rechecks']==2 and not follow['CD_verified']
            for step in follow['steps']:
                post=step['postcheck']
                assert post['reobserved_without_invalidation']==10 and post['substitutions']==0
                assert post['locked_face_mills']==price
            case.update(locked_mills=price,rechecks=2)
        else:
            assert not follow['field_chain_stage'] and not follow['observation_complete']
    return dict(synthetic=True,writer_sha256=hashlib.sha256(writer.read_bytes()).hexdigest(),
                market_windows=0,cases=cases)


class Bridge(unittest.TestCase):
    def test_original_eight(self):
        writer=Path(__file__).resolve().parents[2]/'observer/fixtures/legacy317/journal316.py'
        verify(writer)


if __name__=='__main__':
    folder=Path(sys.argv[1]).resolve()
    sys.path.insert(1,str(folder))
    print(json.dumps(verify(folder/'journal316.py'),indent=2))
