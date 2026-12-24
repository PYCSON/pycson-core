"""Counterfactual spread caps. Read one panel at a time. Never pool across dates."""
import argparse
from pathlib import Path
import json

import bridge314 as br
import procure314 as pp
import sparse314 as sp


def audit(rows,bids,extra):
    rows = [x for x in rows if x[0] in sp.GROUPS]
    common, flags = sp.anomalies(rows)
    report = {}
    if common:
        gate = br.optimize(rows,bids,extra)
        # If a witness only uses n specials, limits >=n achieve the unrestricted optimum.
        size = sum(x[1:3] in flags for x in gate['chosen'])
        curve = []
        for k in range(size+1):
            p = br.optimize(rows,bids,extra,flagged=flags,limit=k)
            assert sum(x[1:3] in flags for x in p['chosen'])<=k
            curve.append(p['margin'])
        assert abs(curve[-1]-gate['margin'])<1e-6
        assert all(b>=a-1e-6 for a,b in zip(curve,curve[1:]))
        report['limit_0_to_witness'] = curve
        report['wax_gate'] = br.optimize([x for x in rows if x[2]=='W'],bids,extra)['margin']
    for k in [2,3]:
        plan = br.optimize(rows,bids,extra,objective=3,slots=k,discount=.50)
        report[str(k)+'_half_third'] = br.summary(plan)
    return report


def main():
    parser = argparse.ArgumentParser()
    for name in ['report','old312','old313','out']:
        parser.add_argument(name,type=Path)
    args = parser.parse_args()
    r,bids,fx,extra = br.read_round(args.report)
    result = {'paired_W':audit(br.union([br.live_row(*x,fx) for x in r['offers']]),bids,extra)}
    for code in 'ABCD':
        rows,_ = pp.history(args.old313 if code=='D' else args.old312,code)
        result['historical_supply_later_bids_'+code] = audit(rows,bids,extra)
        print(code,'done',flush=True)
    args.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf-8')


if __name__=='__main__':
    main()
