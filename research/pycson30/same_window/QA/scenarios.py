"""Deterministic tests of discrimination only. No file from the market is read."""
from fractions import Fraction as F
import json,sys
import test_pair as b,test_follow as f,test_ten as t
from test_one import T
import follow

def test(case):
    times=[500,7100,60500,120500]
    rounds=[b.decode(b.fixture(T+ms)) for ms in times[:2]]
    for ms in times[2:]:
        end=T+ms-500
        rounds.append(follow.paired.decode(f.sample(end),follow.cue.Pin(3+2*(ms//60000),1,end,b''),end+5000))
    assets=[t.row(i,i%2,3000,F('.34')) for i in range(10)]
    for j,rnd in enumerate(rounds):
        for i,p in enumerate(rnd['pages']):
            rows=p['diagnostic']['rows']
            if case=='rotated_everywhere':
                for q,m in follow.paired.by_order(p):
                    if j:
                        q['user']=format(j*5000+int(q['user'],16),'032x')
                        q['oid']=format(j*5000+int(q['oid'],16),'032x')
                        m['profile']=format(j*5000+int(m['profile'],16),'032x')
            if case=='one_different_leader_each_read':
                # Add a persistent sixth, then rotate the highest. Low persistent
                # sixth becomes the fifth after restricting to returning accounts.
                rows.append(dict(rows[-1],user=format(13000+i,'032x'),oid=format(14000+i,'032x'),fen=15000))
                p['paired'].append(dict(p['paired'][-1],profile=format(15000+i,'032x')))
                rows[0].update(user=format(6000+20*j+i,'032x'),oid=format(7000+20*j+i,'032x'))
                p['paired'][0]['profile']=format(8000+20*j+i,'032x')
    a=follow.measured(rounds,assets)
    q=a['reads'][-1];p=q['recurring_accounts']['pressure']
    return dict(label=case,each_read_depth=q['depth'],common=a['common_account_depth'],
                same_prices_displayed=not any(any(t['price_or_quantity_changed']) for t in a['transitions']),
                full_table_stressed_234=q['pressure']['pressure_stress_234_usd'],
                recurring_only_stressed_234=p and p['pressure_stress_234_usd'],
                stress_all=a['stress_line_all'],recurring_stress_all=a['recurring_stress_line_all'],
                complete_field_depth=q['recurring_field_complete_depth'])

if __name__=='__main__':
    cases=[test(case) for case in ('unchanged','rotated_everywhere','one_different_leader_each_read')]
    assert all(c['same_prices_displayed'] and c['stress_all'] for c in cases)
    assert cases[0]['recurring_stress_all'] and cases[1]['common']==[0]*4
    assert cases[2]['common']==[5]*4 and cases[2]['recurring_only_stressed_234'][2]<0
    print(json.dumps(dict(synthetic=True,real_windows=0,confirmed_furnaces=0,
      comparison='fixed 30 USD face, four product books, four synthetic reads; sensitivity only',cases=cases),
      indent=2))
