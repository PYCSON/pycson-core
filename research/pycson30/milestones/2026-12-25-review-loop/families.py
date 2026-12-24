"""Collapse changes of filler into one risk family. Works from reviewloop output.
Never merge quotes or holdings. A family is a reporting convention only.
"""
import argparse
import json
from pathlib import Path


def families(panels):
    result = {}
    seen = set()
    for panel in panels:
        code = panel['panel']
        for group,row in panel['tiers'].items():
            if (code,group) in seen:
                raise ValueError('duplicate panel and tier')
            seen.add((code,group))
            if row['action'] not in ('missing_depth','watch_below_target'):
                continue
            pressure = row['stress']['one_output_minus_8pct']
            names = tuple(sorted(k for k,v in pressure.items() if v['verdict']=='stopped'))
            # No evidence of common exposure: leave unclassified observations separate.
            key = (group,names,code if not names else '')
            unit = result.setdefault(key,dict(tier=group,exposed_outputs=list(names),observations=[]))
            pick = row['witness']
            unit['observations'].append(dict(panel=code,first=pick['cash'],mix=pick['mix'],
                                             status=row['action']))
    return list(result.values())


if __name__ == '__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('reports',type=Path,nargs='+')
    args=ap.parse_args()
    data=[json.loads(p.read_text(encoding='utf8')) for p in args.reports]
    print(json.dumps(families(data),indent=2,ensure_ascii=False,allow_nan=False))
