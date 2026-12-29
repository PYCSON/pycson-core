"""Compare two independently frozen first candidates. No access to market APIs."""
from collections import Counter
from contextlib import closing
import json
import sqlite3
import time
import buyer320 as b
from buyer320 import p, s, pair316

def prepare(frame, distinct):
    # The initial solve, incumbent bound, anchor search and exit test must all
    # use the same ladder. Do not reuse an order-based pruning threshold.
    active = dict(frame, book=frame['known']) if distinct else frame
    obs,state = s.evaluate(active,None,p)
    p.remember(state,active)
    state['visible'] = frame['known']
    state['baseline_status'] = obs['status']
    return state

def result(ticks, prior, frame):
    out = dict(status=ticks['status'])
    if 'first' not in ticks:
        if 'peak' in ticks:
            out['best_margin'] = ticks['peak']['margin']
        if ticks.get('counts'):
            out['counts'] = ticks['counts']
        return out
    hit = ticks['first']
    entry = b.audit(hit,prior['visible'],frame['known'])
    # In the experimental arm these refer to buyer ladders from the outset.
    entry['selection_outcome'] = entry.pop('order_outcome')
    entry['selection_stress'] = entry.pop('order_stress')
    entry.update(age_ms=hit['age_ms'],outputs=hit['outputs'])
    out['first'] = entry
    return out

def compare(path, states, frame):
    pair = {}
    for mode,prior in states.items():
        active = dict(frame, book=frame['known']) if mode=='buyer_first' else frame
        if prior['baseline_status']=='limit':
            pair[mode] = dict(status='baseline_limit')
        else:
            pair[mode] = result(p.between(path,prior,active),prior,frame)
    return pair

def review(path):
    if any('falak' in n.lower() for n in p.ST['inputs']):
        raise ValueError('unexpected input scope')
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        scans = db.execute("SELECT seq,end_ms FROM scan WHERE kind='bids' AND end_ms<=? "
                           "ORDER BY seq DESC LIMIT 1441",(int(time.time()*1000)-12000,)).fetchall()
    modes = ('order_first','buyer_first')
    totals = Counter(bid_samples=len(scans))
    stats = {m:Counter() for m in modes}
    report = dict(format='select321',unit='USD',counts=totals,arms=stats,latest_candidate=None)
    if len(scans)<3:
        return report
    wanted = dict(scans)
    states = None
    for frame in pair316.frames(path,min(wanted.values()),max(wanted.values()),profile=p.ST):
        if frame['seq'] not in wanted:
            continue
        totals['frames'] += 1
        if states is not None:
            pair = compare(path,states,frame)
            for m,r in pair.items():
                stats[m][r['status']] += 1
                if 'first' in r:
                    stats[m]['first'] += 1
                    stats[m][r['first']['verdict']] += 1
            if any('first' in r for r in pair.values()):
                report['latest_candidate'] = dict(end_ms=frame['end_ms'],**pair)
            if all(r['status']=='ok' for r in pair.values()):
                totals['paired'] += 1
                passed = [m for m in modes if pair[m].get('first',{}).get('verdict')=='stress_pass']
                totals[{0:'neither',1:'only_' + ''.join(passed),2:'both'}[len(passed)]] += 1
        states = {m:prepare(frame,m=='buyer_first') for m in modes}
    return report

if __name__ == '__main__':
    home = s.j.home()
    data = review(home/s.j.DB)
    dest = home/'Reports'
    dest.mkdir(exist_ok=True)
    out = dest/'review_select321.json'
    tmp = out.with_suffix('.writing')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    tmp.replace(out)
    print(data['counts'])
