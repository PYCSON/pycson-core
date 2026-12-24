"""Conditional trigger prices for three hypothetical Fever inputs. USD order book."""
import argparse
import json
from pathlib import Path
import bridge314 as br
import bundle314 as b
import core314 as c
import procure314 as pp


def historical(old312,old313):
    low = {}
    for code in 'ABCD':
        q,names = pp.history(old313 if code=='D' else old312,code)
        low[code] = {tag:{v:min((p for _,i,t,p,w in q if t==v and names[i]==c.CATALOG[tag]),
                                 default=None) for v in ('W','Market')} for tag in ('B','L')}
    return low


def replay(src):
    r,_,fx,extra = br.read_round(src)
    rows = [c.offer(*row,fx) for row in r['offers']]
    b.attach(r,rows,extra)
    data = r['independent']
    targets = []
    for w in (.2900,.4050):
        for venue in ['W','Market','BUFF']:
            scale = 100 if venue=='BUFF' else 1000
            def test(tick):
                pins = tuple(c.offer('B',w+.0001*j,venue,tick/scale,fx) for j in range(3))
                result = b.solve(rows,r['bids'],extra,pins)
                assert result['complete'] and result['best'] and result['replaced']==0
                p = result['best']
                return {k:v for k,v in p.items() if k!='items'}
            lo,hi = scale//100,20*scale
            assert test(lo)['pass_model'] and not test(hi)['pass_model']
            while hi-lo>1:
                mid = (lo+hi)//2
                if test(mid)['pass_model']:
                    lo = mid
                else:
                    hi = mid
            ref = 8 if venue=='BUFF' else 1.2
            targets.append(dict(venue=venue,first_float=w,each=lo/scale,maximum=test(lo),
                                next_tick=test(hi),illustrative_unit=ref,example=test(round(ref*scale))))
    return dict(hypothetical_only=targets,paired_signal_count=data['triggers'],
                observed_locks=[dict(mix=x['best']['mix'],net=x['best']['net'],complete=x['complete'],
                                     code=b.grade(x['pins'][-1][0]),usd=x['pins'][-1][2]/c.UNIT)
                                for x in data['locks'] if x['best']],
                limits=data['limits'])


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('report',type=Path)
    parser.add_argument('old312',type=Path)
    parser.add_argument('old313',type=Path)
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    result = replay(args.report)
    result['historical_low_not_synchronized'] = historical(args.old312,args.old313)
    args.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf-8')
