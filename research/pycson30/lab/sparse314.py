"""No Arabesque. Measure observed low quotes separately from synthetic discounts."""
from collections import defaultdict, Counter
from itertools import combinations_with_replacement
from pathlib import Path
import json
import argparse

import bridge314 as br
import procure314 as pp
import core314 as c
import ceiling314 as ce

GROUPS = 'MZAKH'


def anomalies(rows):
    """Cheap side of a 5%+ spread for the same base skin and float32."""
    shared = defaultdict(list)
    for row in rows:
        shared[row[1]].append(row)
    flags = set()
    common = 0
    for quotes in shared.values():
        if len(quotes) > 1:
            common += 1
            high = max(x[3] for x in quotes)
            flags.update(x[1:3] for x in quotes if x[3] <= high*.95)
    return common, flags


def free_upper(rows, bids, extra):
    """Allow k new items of ANY of five collections with ZERO price, wear,
    and site charge. Relax minimum wear, floor and concentration for both upper
    bounds. Even the remaining 10-k may use the cheapest site per signature.
    """
    estimate = ce.lower(rows,ce.BASE,extra)
    records = {k:{'third':-1e9,'margin':-1e9} for k in range(1,4)}
    revenue = {s:[sum(bids[s+j][r] for j in '01')*c.SELL/20 for r in (1,2)]
               for s in GROUPS}
    cache = {}
    for mix in ce.patterns(GROUPS):
        second, third = (sum(revenue[s][r]*n for s,n in mix) for r in (0,1))
        for k, out in records.items():
            for gifts in combinations_with_replacement([s for s,n in mix],k):
                paid = tuple((s,n-gifts.count(s)) for s,n in mix if n!=gifts.count(s))
                if min(n for s,n in paid)<0:
                    continue
                if paid not in cache:
                    cache[paid] = estimate(paid)
                cost = cache[paid]
                out['third'] = max(out['third'], third-cost)
                out['margin'] = max(out['margin'], min(second-1,third)-cost)
    return records


def run(rows, bids, extra):
    rows = [x for x in rows if x[0] in GROUPS]
    common, flags = anomalies(rows)
    result = dict(quotes=len(rows),signatures=len({x[1] for x in rows}),
                  overlap=common,cheaper=dict(Counter(x[1] for x in flags)))
    for obj in [3,'gate']:
        plan = br.optimize(rows,bids,extra,objective=obj)
        result[str(obj)] = br.summary(plan)
    result['perfect_new_upper'] = free_upper(rows,bids,extra)
    if common:
        result['spread_limits'] = {}
        for k in range(4):
            plan = br.optimize(rows,bids,extra,flagged=flags,limit=k)
            hits = sum(x[1:3] in flags for x in plan['chosen'])
            assert hits<=k
            result['spread_limits'][k] = dict(margin=plan['margin'],third=plan['net'][2],
                                              count=hits,mix=plan['mix'])
        assert result['spread_limits'][0]['margin']<=result['gate']['margin']+1e-6
    result['discounts'] = {}
    for k in [1,2,3]:
        rec = br.markdown(rows,bids,extra,k)
        half = br.optimize(rows,bids,extra,slots=k,discount=.5)
        rec['half'] = br.summary(half)
        result['discounts'][k] = rec
    return result


def main():
    parser = argparse.ArgumentParser()
    for name in ['report','old312','old313','out']:
        parser.add_argument(name,type=Path)
    args = parser.parse_args()
    r,bids,fx,extra = br.read_round(args.report)
    out = {'paired':{},'historical_supply_later_bids':{}}
    for code in 'WABCD':
        if code=='W':
            rows = br.union([br.live_row(*x,fx) for x in r['offers']])
            target = out['paired']
        else:
            rows,_ = pp.history(args.old313 if code=='D' else args.old312,code)
            target = out['historical_supply_later_bids']
        target[code] = run(rows,bids,extra)
        args.out.write_text(json.dumps(out,indent=2,allow_nan=False)+'\n',encoding='utf-8')
        print(code, 'done',flush=True)


if __name__=='__main__':
    main()
