"""Require a full pair of post-trigger observations for the frozen buyer-first basket."""
from collections import Counter
from contextlib import closing
import json
import sqlite3
import time
import select321 as q
from select321 import p,s,pair316,b


class Capture(p.Search):
    def find(self, changes, cash):
        match = super().find(changes,cash)
        if match:
            basket,entry = match
            # Attach to each local choice, so pulse318's original first/peak
            # and tie handling determine the exact ten. Never export this field.
            entry['_held'] = basket
        return match


def replay(prior,frame,events,ask_start,current):
    if not prior.get('reserve'):
        return dict(status='no_base')
    try:
        return p.prev.replay(prior,frame,events,ask_start,current,
                             matcher=Capture(prior,p.f.LIMIT))
    except p.f.e.Budget:
        return dict(status='limit')


def finish(pending,post):
    hit,summary,sid,seq,end = pending
    public = dict(first_check=summary,c_end_ms=end)
    if summary['verdict'] not in ('base_only','stress_pass'):
        return dict(public,status='prior_'+summary['verdict'])
    if post is None:
        return dict(public,status='pending')
    if (post['sid']!=sid or post['prev_seq']!=seq or post['gap'] or
            not 0<post['end_ms']-end<=120000 or post['start_ms']>end):
        return dict(public,status='unpaired_post')
    public['post_end_ms']=post['end_ms']
    # pair316 already intersects C and D by ticket, wear, paint and seed,
    # requires eligible delivery and retains the highest observed price.
    pool=s.index(post['rows'],post['keys'],p.ST)
    held=dict(hit['_held'])
    if len(held)!=10 or len({x.key for x in held.values()})!=10:
        raise ArithmeticError('frozen basket')
    same={k for k,x in held.items() if k in pool and pool[k].key==x.key}
    public['same']=len(same)
    public['higher']=sum(pool[k].price>held[k].price for k in same)
    if len(same)!=10:
        return dict(public,status='not_matched')
    if public['higher']:
        return dict(public,status='price_up')
    # Never lower the frozen bill on a favorable move. C+D do not contain
    # either A or B. Keep the previous B+C gate as an additional condition.
    grade=b.grade(hit,post['known'])
    public['post']=grade
    if 'support_caps' not in grade:
        return dict(public,status='post_'+grade['status'])
    for tag in ('joint_cap','stress_cap'):
        limits=(summary['both_'+tag],grade['support_caps'][tag])
        public['all_'+tag]=None if None in limits else min(limits)
    if grade['status']=='shortfall':
        return dict(public,status='post_shortfall')
    passed=summary['verdict']=='stress_pass' and grade['status']=='stress_pass'
    return dict(public,status='stress_pass' if passed else 'base_only')


def review(path):
    if any('falak' in n.lower() for n in p.ST['inputs']):
        raise ValueError('unexpected input scope')
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        scans = db.execute("SELECT seq,end_ms FROM scan WHERE kind='bids' AND end_ms<=? "
                           "ORDER BY seq DESC LIMIT 1442",(int(time.time()*1000)-12000,)).fetchall()
    counts=Counter(bid_samples=len(scans))
    report=dict(format='confirm322',unit='USD',counts=counts,latest=None,latest_post=None)
    if len(scans)<3:
        return report
    wanted=dict(scans)
    prior=pending=None
    def record(item):
        counts['first']+=1
        counts[item['status']]+=1
        if item['first_check']['verdict']=='stress_pass':
            counts['early_stress']+=1
            if item['status']!='stress_pass':
                counts['early_to_'+item['status']]+=1
        report['latest']=item
        if 'post_end_ms' in item:
            report['latest_post']=item
    for frame in pair316.frames(path,min(wanted.values()),max(wanted.values()),profile=p.ST):
        if frame['seq'] not in wanted:
            continue
        counts['frames']+=1
        if pending is not None:
            record(finish(pending,frame))
            pending=None
        if prior is not None:
            if prior['baseline_status']=='limit':
                counts['baseline_limit']+=1
            else:
                active=dict(frame,book=frame['known'])
                ticks=p.prev.between(path,prior,active,driver=replay)
                counts['interval_'+ticks['status']]+=1
                if 'first' in ticks:
                    summary=q.result(ticks,prior,frame)['first']
                    pending=(ticks['first'],summary,frame['sid'],frame['seq'],frame['end_ms'])
        prior=q.prepare(frame,True)
    if pending is not None:
        record(finish(pending,None))
    return report


if __name__=='__main__':
    home=s.j.home()
    data=review(home/s.j.DB)
    dest=home/'Reports'
    dest.mkdir(exist_ok=True)
    out=dest/'review_confirm322.json'
    tmp=out.with_suffix('.writing')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    tmp.replace(out)
    print(data['counts'])
