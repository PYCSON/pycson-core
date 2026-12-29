"""Offline audit of the first 3.19 event candidate, never the later peak."""
from collections import Counter
from contextlib import closing
import json
import sqlite3
import time
import pulse319 as p
import study316 as s
import pair316
import fit317 as f


def grade(hit, known):
    # pair316._depth keeps one best persistent order per visible buyer
    # per title, ignores unknown buyers, then takes the top five.
    titles = [n for pair in hit['outputs'].values() for n in pair]
    depths = [len(known.get(n, ())) for n in titles]
    if min(depths) < 5:
        return dict(status='unknown_depth', missing=sum(5-d for d in depths))
    cash = f.proceeds(p.ST, known)  # ranks 3,4,5, after dropping strongest
    base = f.recompute(hit['mix'], hit['outputs'], cash, 0.)
    if base is None:
        return dict(status='exit_guard')
    cost = hit['cost']
    net = [v-cost for v in base['net']]
    stress = [v-1.01*cost for v in base['net']]
    caps = f.caps(round(hit['anchor_face']*1000), base)
    status = ('shortfall' if f.old._margin(net)<0 else
              'stress_shortfall' if f.old._margin(stress)<0 else 'stress_pass')
    return dict(status=status, net=net, stress_net=stress, support_caps=caps)


def audit(hit, before, after):
    result = dict(mix=hit['mix'], changed=hit['changed'], cost=hit['cost'],
                  support=hit['support_face'], anchors=hit['anchor_face'],
                  order_outcome=hit['outcome'], order_stress=hit.get('stress_reseen',False),
                  initial=grade(hit,before))
    # Only these paths passed the actual ticket identity, price and timing checks.
    if hit['outcome'] not in ('reseen','depth','shortfall'):
        return dict(result, verdict='unverified_'+hit['outcome'])
    result['following'] = grade(hit,after)
    pair = [result['initial'],result['following']]
    if all('support_caps' in x for x in pair):
        for key in ('joint_cap','stress_cap'):
            caps = [x['support_caps'][key] for x in pair]
            result['both_'+key] = None if None in caps else min(caps)
    for label,item in zip(('initial','following'),pair):
        if item['status'] in ('unknown_depth','exit_guard','shortfall'):
            return dict(result,verdict=label+'_'+item['status'])
    return dict(result,verdict='stress_pass' if all(x['status']=='stress_pass' for x in pair)
                else 'base_only')


def review(path):
    if any('falak' in n.lower() for n in p.ST['inputs']):
        raise ValueError('unexpected input scope')
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        scans = db.execute("SELECT seq,end_ms FROM scan WHERE kind='bids' AND end_ms<=? "
                           "ORDER BY seq DESC LIMIT 1441",(int(time.time()*1000)-12000,)).fetchall()
    counts = Counter(bid_samples=len(scans))
    report = dict(format='buyer320',unit='USD',counts=counts,latest_first=None)
    if len(scans)<3:
        return report
    wanted = dict(scans)
    prior = None
    for frame in pair316.frames(path,min(wanted.values()),max(wanted.values()),profile=p.ST):
        if frame['seq'] not in wanted:
            continue
        counts['frames'] += 1
        ticks = p.between(path,prior,frame)
        counts[ticks['status']] += 1
        if 'first' in ticks:
            item = audit(ticks['first'],prior['visible'],frame['known'])
            counts['first'] += 1
            counts[item['verdict']] += 1
            if item['order_stress']:
                counts['order_stress'] += 1
                if item['verdict'] != 'stress_pass':
                    counts['order_stress_unconfirmed'] += 1
            report['latest_first'] = dict(item,end_ms=frame['end_ms'])
        _,prior = s.evaluate(frame,prior,p)
        p.remember(prior,frame)
        prior['visible'] = frame['known']
    return report


if __name__ == '__main__':
    home = s.j.home()
    data = review(home/s.j.DB)
    dest = home/'Reports'
    dest.mkdir(exist_ok=True)
    out = dest/'review_buyer320.json'
    tmp = out.with_suffix('.writing')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    tmp.replace(out)
    print(data['counts'])
