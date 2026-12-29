"""Local replay. No remote service, transactions or inference of actual receipt."""
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path
import time

if (Path(__file__).resolve().parent.parent/'observer').is_dir():
    sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'observer'))
import cue,join,readpool,ten,verify,waxscan as wx

ARCHIVE_END=1798417127999
# Delay ALL B starts equally. Never require a successful C or D to admit B.
WAIT_MS=225000
SETTLE_MS=12000
DAY=86400000


def label(pool,previous,names):
    """Label the search copy only. Never count a demoted ID as an arrival."""
    previous_buckets={s[2:] for a in previous.values() if (s:=join.shape(a,names))}
    cuts={}
    roles=[]
    for r in pool:
        a=previous.get(r.key)
        if r.stable:
            if not a or a[0]!=r.n or join.shape(a,names)!=(r.family,r.wear,*r.bucket):
                continue
            if a[2]>r.cost:
                cuts[r.key]=a[2]-r.cost
                r=replace(r,stable=False,source='cut')
        elif a or r.bucket in previous_buckets:
            continue
        roles.append(r)
    return roles,cuts


def pressure(asks,books):
    """Upper bound on captured B plain rows vs B snapshot only. Relax identity,
    wear, overlap, role, concentration, timing and fees. No quantity expansion."""
    if books is None or any(len(b)<5 for b in books):
        return None
    prices=[sorted(r['mills'] for r in asks if r['family']==i) for i in (0,1)]
    options=[]
    for g in range(1,10):
        if len(prices[0])<g or len(prices[1])<10-g:
            continue
        paid=sum(prices[0][:g])+sum(prices[1][:10-g])
        # Units 1/20,000 USD. Compare before rounding.
        diff=[sum(w*b[k]['mills'] for w,b in zip((g,g,10-g,10-g),books))-20*paid
              for k in (2,3,4)]
        options.append((diff,g,paid))
    if not options:
        return None
    d4,g4,c4=max(options,key=lambda x:x[0][2])
    return dict(best_g4=g4,face_floor_mills_at_g4=c4,mixes=len(options),best4_usd=d4[2]/20000,
                best3_usd=max(d[1] for d,g,c in options)/20000,
                stage_excluded=all(d[1]<-20000 for d,g,c in options),
                strict_excluded=all(d[0]<20000 or d[1]<=0 or d[2]<0 for d,g,c in options))


class CutTrack(wx.Track):
    """Only the selection policy changes. Retain clock, fee and recheck machinery."""
    def _select(self,db,pin,t,pool,rows):
        frames,_=cue.material_hash(db,pin.seq)
        names=dict(db.execute('SELECT n,name FROM instrument'))
        a=join.read_frame('asks',*frames[0][5:7])
        roles,cuts=label(pool,a,names)
        if not cuts:
            raise wx.Skip('no_repricing')
        picked=wx.choose(roles,rows,time.perf_counter()+1.2,require_cut=True)
        if not picked:
            raise wx.Skip('no_cut_fit')
        face=sum(r.cost for r in picked)
        g=sum(r.family==0 for r in picked)
        books=wx.ladder(rows,sum(r.wear for r in picked)/10)
        diff=sum(cuts.get(r.key,0) for r in picked)
        ncuts=sum(r.key in cuts for r in picked)
        held=sum(r.stable for r in picked)
        model=wx.calc(books,g,face)
        old=wx.calc(books,g,face+diff)
        self.report['reprice']=dict(held=held,cut=ncuts,other_new=10-held-ncuts,
            gallery=g,cs20=10-g,face_mills=face,observed_saving_mills=diff,
            all_ids_retained=held+ncuts==10,B_model=model,restore_only_cut_prices=old,
            stage_crossed=model['stage'] and not old['stage'],
            stress_crossed=model['stress_line'] and not old['stress_line'])
        if not model['stage']:
            raise wx.Skip('below_stage')
        original={r.key:r for r in pool}
        return tuple(original[r.key] for r in picked)


def trial(db,w):
    t=CutTrack(w['sid'])
    spans=[]
    for i,s in enumerate(w['counts']['stages']):
        if i and not t.locked:
            break
        if s['status'] not in ('ok','over_30s') or not s.get('has_focus'):
            t.report['status']='BCD'[i]+'_missing_fresh_focus'
            break
        t.accept(db,w['seq']+1+i*2)
        if len(t.report['steps'])>i:
            span=t.report['steps'][i]['clock']['last']-s['ask_start_ms']
            spans.append(span)
            if not 0<=span<=30000:
                t.report['status']='BCD'[i]+'_outside_joint_30s'
                break
        if t.done:
            break
    r=t.report
    full=r['status']=='D_observed' and len(spans)==3 and max(spans)<=30000
    return dict(status=r['status'],locked=bool(t.locked),spans_ms=spans,
        depth=(r.get('closest_depth') or {}).get('accounts'),reprice=r.get('reprice'),
        refresh=r.get('refresh'),cut_lock=r.get('cut_lock'),mix_lock=r.get('mix_lock'),
        steps=[{k:s[k] for k in ('round','original','reasons','first_only','no_app','with_app')
                if k in s} for s in r['steps']],
        paired_BCD=full,midpoint_count=r['midpoint_rounds'],
        stage_pressure=full and r['stage_chain'] is True,
        stress_pressure=full and r['stress_chain'] is True,
        common_exit=r.get('common_exit') if full else None,
        six_read_same_order_stress=full and r['same_order_stress_chain'] is True)


def plain_net(books,g,face):
    """Unidentified rows. Only necessary inequalities can be ruled out."""
    weights=(g,g,10-g,10-g)
    revenue=[sum(w*wx.cash(book[k]['mills'],6) for w,book in zip(weights,books))/20
             for k in (2,3,4)]
    spend=wx.purchase_cost(face)
    net=[v-spend for v in revenue]
    return dict(net234_max_usd=[round(float(v),6) for v in net],
                stage_impossible=net[1]<-1,strict_impossible=net[0]<1 or net[1]<=0 or net[2]<0)


def pin_at(db,w,i):
    seq=w['seq']+2*i
    frames,h=cue.material_hash(db,seq)
    return cue.Pin(seq,w['sid'],frames[-1][3],h)


def anonymous(db,w):
    """When strict owner evidence is absent, measure the economics of a cut.
    Uses only B ask-end information for selection. A cross is a *test cue*.
    No synthetic seat, promotion or frozen-sheet fallback.
    """
    stages=w['counts']['stages']
    initial=pin_at(db,w,0)
    frames,_=cue.material_hash(db,initial.seq)
    before=join.read_frame('asks',*frames[0][5:7])
    pool,_=ten.material(db,initial,initial.end)
    roles,cuts=label(pool,before,dict(db.execute('SELECT n,name FROM instrument')))
    if not cuts or sum(r.stable for r in roles)<8:
        return None
    search=ten.Finder(roles)
    best=trial=None
    deadline=time.perf_counter()+.15
    for g in range(1,10):
        picked=search.minimum(g,*wx.BASE,deadline,require_new=True,require_cut=True)
        if not picked: continue
        face=sum(r.cost for r in picked)
        v=plain_net(w['raw'][0],g,face)
        score=(v['net234_max_usd'][1],-face)
        if best is None or score>best:
            best,trial=score,(g,face,picked,v)
    if trial is None:return None
    g,face,picked,v=trial
    saving=sum(cuts.get(r.key,0) for r in picked)
    old=plain_net(w['raw'][0],g,face+saving)
    info=dict(basis='anonymous_pressure_only',gallery=g,cs20=10-g,
              held=sum(r.stable for r in picked),cuts=sum(r.key in cuts for r in picked),
              saving_mills=saving,face_mills=face,restore_only_cuts=old,B=v,
              B_end_ms=w['b'],status='below_stage_bound',observations=[])
    if v['stage_impossible']:return info
    original={r.key:r for r in pool}
    locked=tuple(original[r.key] for r in picked)
    pins=[initial]
    sheets=set()
    for i,s in enumerate(stages):
        if not s['within_30s'] or not w['raw'][i] or min(map(len,w['raw'][i]))<5:
            info['status']='BCD'[i]+'_insufficient'
            return info
        # Old scans lack server clock evidence. Identical four ladders
        # must remain unresolved even when the local timestamp changes.
        packed=db.execute("SELECT size,packed FROM scan WHERE seq=?",(w['seq']+1+2*i,)).fetchone()
        rows=join.read_frame('bids',*packed)
        codes={n for n,title in db.execute('SELECT n,name FROM instrument') if title in readpool.OUTPUTS}
        signature=tuple(sorted(repr(r) for r in rows.values() if r[0] in codes))
        if signature in sheets:
            info['status']='BCD'[i]+'_unchanged_book_unverified'
            return info
        sheets.add(signature)
        if i==0:
            left=ten.survived(db,initial,initial.end,s['bid_end_ms'],locked)['not_invalidated']
        else:
            pins.append(pin_at(db,w,i))
            left=wx.waxhold.recheck(db,pins,initial.end,s['bid_end_ms'],locked)['reobserved_without_invalidation']
        info['observations'].append(dict(phase='BCD'[i],original=left,span_ms=s['span_ms'],
            pressure=plain_net(w['raw'][i],g,face) if left==10 else None))
        if left<10:
            info['status']='BCD'[i]+'_original_lost'
            return info
    info['status']='price_only_replay'
    return info


def sweep(db,since,end):
    latest=end-WAIT_MS
    counts,reasons,trace=Counter(),Counter(),Counter()
    closest=example=best_pressure=locked=None
    near=cue_only=None
    seen=set()
    for w in readpool.frames(db,since,end):
        if w['b']>latest:
            counts['deferred_B']+=1
            continue
        s=w['counts']['stages'][0]
        ticket=(w['b_start'],w['b_end'])
        if ticket in seen:
            counts['duplicate_B']+=1
            continue
        seen.add(ticket)
        counts['B_examined']+=1
        a={r['key']:r for r in w['asks'][0]}
        b=w['asks'][1]
        cut=[a[r['key']]['mills']-r['mills'] for r in b if r['key'] in a
            and all(a[r['key']][k]==r[k] for k in ('bucket','name','paint','seed','wear'))
            and r['mills']<a[r['key']]['mills']]
        counts['B_with_drop']+=int(bool(cut))
        counts['drop_occurrences']+=len(cut)
        if w['raw'][0] is None:
            reasons[s['status']]+=1
            continue
        counts['B_with_book']+=1
        counts['B_scan_30s']+=int(s['within_30s'])
        counts['trace_'+s['trace_status']]+=1
        if s.get('buyer_trace327'):
            trace.update(s['buyer_trace327'])
        gap=sum(max(0,5-n) for n in s['distinct_with_quantity'])
        if closest is None or gap<closest['missing_to_20']:
            closest=dict(missing_to_20=gap,**{k:s[k] for k in
                ('orders','identified','distinct','remaining_known','distinct_with_quantity','span_ms','truncated')})
        p=pressure(b,w['raw'][0])
        if p:
            counts['bound_B']+=1
            counts['strict_excluded_B']+=int(p['strict_excluded'])
            counts['stage_excluded_B']+=int(p['stage_excluded'])
            if not best_pressure or p['best4_usd']>best_pressure['best4_usd']:
                best_pressure=p
        if not s.get('has_focus') and cut and p and not p['stage_excluded'] and s['within_30s'] and cue_only is None:
            try:
                anon=anonymous(db,w)
                if anon:
                    if not anon['B']['stage_impossible']:
                        cue_only=anon
                    elif not near or anon['B']['net234_max_usd'][1]>near['B']['net234_max_usd'][1]:
                        near=anon
            except (cue.Stop,ten.Incomplete,ValueError,ArithmeticError):
                # Never simulate the first price-only hit by skipping a timeout.
                cue_only=dict(status='solver_or_history_incomplete')
        if not s.get('has_focus'):
            reasons['legacy_only']+=1
            continue
        counts['focus_B']+=1
        if locked:
            continue
        result=trial(db,w)
        reasons[result['status']]+=1
        if result['locked'] or result['status']=='solver_limit':
            locked=dict(B_end_ms=w['b'],**result)
        elif result['depth'] is not None:
            score=lambda x:sum(min(5,n) for n in x['depth'])
            if not example or (score(result),bool(result['reprice']))>(score(example),bool(example['reprice'])):
                example=result
    return dict(format='pycson.pricecut.offline.1',begin_exclusive_ms=since,end_inclusive_ms=latest,
        scope='ST Gallery + CS20 FT only. Overlapping B windows are NOT independent.',
        counts=dict(counts),status=dict(reasons),buyer327_B=dict(trace) if trace else None,
        legacy_closest_alias_only=closest,legacy_relaxed=best_pressure,
        legacy_scope='B snapshot stored plain rows only, no costs. No cross-window or conditional exclusion.',
        anonymous_cut_only=cue_only or near,
        closest_focus_unlocked=example,first_lock_or_interruption=locked,
        real_confirmations=0,receipts=0,actual_fee_verified=False,execution_verified=False,
        assumed_cash_model='6pct sale model, 14d carry. No projection to future unlock.')
