"""B-only first read. Check the original A/B support after local tape catches up."""
from collections import Counter
from itertools import pairwise
import sqlite3

import accountcheck, calibration, cue, identity, join, paired, ten


def envelope(wears):
    """Outer bound only. Two unobserved slots can contribute at most two."""
    x=sorted(wears)
    if len(x)<8:return None
    return sum(x[:8])/10,(sum(x[-8:])+2)/10


def complete(row,m):
    return m.get('supply_match') and m.get('shop') and paired.aligned(row,m)


def common(r,span,freeze=None):
    links=identity.Links([r])
    bad=paired.conflicts(r)
    bad |= accountcheck.collisions([r],links,bad)
    choices=[]
    for a,b,books in paired.freeze(r,exclude=bad,accept=complete):
        # [a,b) intersects the closed outer bound. A single band for all four.
        if a>span[1] or span[0]>=b:continue
        groups=links.reduce(books)
        depth=list(map(len,groups))
        need=[max(0,5-k) for k in depth]
        choices.append(((sum(need),max(need),a),dict(depth=depth,deficit=need,
                        x_ge=str(a),x_lt=str(b)),groups))
    if not choices:return dict(status='wear_disjoint')
    rank,best,groups=min(choices,key=lambda x:x[0])
    if freeze is not None and not any(best['deficit']):
        freeze.update(books=[g[:5] for g in groups],x=max(span[0],rank[-1]),band=(best['x_ge'],best['x_lt']))
    return dict(best,status='below_five' if any(best['deficit']) else 'screen_only')


def inspect(db,s,*,preview=None,repeat=None):
    r,pin=s.left,s.pin
    now=s.now()
    if cue.arm(db,now)[1]!=pin.sid:return dict(status='session_changed')
    frames,key=cue.material_hash(db,pin.seq)
    stop=repeat['stop'] if repeat else r['stop']
    lo,hi=paired.offset(r['stamps'])
    if (key!=pin.key or frames[-1][1]!=pin.sid or frames[-1][3]!=pin.end
        or not frames[-1][2]<=pin.end<=r['stamps'][0][0]<=stop<=min(now,frames[-1][2]+30000)
        or lo>hi or r['audit']['order_clock']['status']!='bounded'):
        return dict(status='timing_unknown')
    if not r.get('supply_mode') or r['audit'].get('supply_pages')!=[True]*4:
        return dict(status='quantity_unknown')
    # A scan or a database heartbeat is not a stream watermark. Wait for a
    # positive traffic event strictly later than the last page in this session.
    marker=db.execute("""select min(h.ms) from health h join session s on s.sid=h.sid
        where h.sid=? and h.kind='traffic' and h.value>0 and h.ms>?
        and h.ms<=s.heartbeat_ms""",(pin.sid,stop)).fetchone()[0]
    # A preview only decides whether a second observation is worthwhile.
    # Never treat an unbracketed preview as evidence.
    if preview is not None:marker=now
    elif marker is None:return None
    start=frames[0][2]
    times=[start]
    for t,k,v in db.execute("""select ms,kind,value from health where sid=?
          and ms between ? and ? order by ms""",(pin.sid,start,marker)):
        if k in join.BAD or (k=='traffic' and (type(v)!=int or v<=0)):
            return dict(status='stream_interrupted')
        if k=='traffic':times.append(t)
    if preview is not None:
        if len(times)<2 or now>frames[-1][2]+30000:return dict(status='no_traffic')
        times.append(now)
    gap=max(b-a for a,b in pairwise(times))
    if gap>8000:return dict(status='stream_gap',max_gap_ms=gap)
    if repeat:
        base=repeat['base']
    elif getattr(s,'prelocked8',None) is not None:
        base=s.prelocked8
    else:
        lots,_=ten.material(db,pin,pin.end,supplements=True)
        base=[q for q in lots if q.base]
    lost=ten.losses(db,pin,pin.end,now if preview is not None else stop,base)
    buckets={}
    for q in base:
        if q.key not in lost:buckets.setdefault(q.bucket,set()).add(q.wear)
    wears=[next(iter(x)) for x in buckets.values() if len(x)==1]
    info=dict(initial_buckets=len({q.bucket for q in base}),through_b1=len(wears),
              lost_listings=dict(Counter(lost.values())),span_ms=stop-frames[-1][2],
              watermark_lag_ms=marker-stop,max_gap_ms=gap)
    span=envelope(wears)
    if repeat:info['through_b2']=info.pop('through_b1')
    if span is None:return dict(info,status='support_short')
    if repeat:
        return dict(info,status='retained')
    if preview is not None:
        preview['base']=[q for q in base if q.key not in lost]
        preview['deadline']=frames[-1][2]+30000
    return dict(info,outer_mean=list(map(str,span)),**common(r,span,preview))


def measure(s,repeat=None):
    # Never hold a read transaction while the original writer catches up.
    for i in range(35):
        with cue.read(s.path) as db:
            result=inspect(db,s,repeat=repeat)
        if result is not None:return result
        if i<34:s.sleep(.25)
    return dict(status='no_post_traffic')


class Observed(calibration.Observed):
    waiting_source=None

    def record(self,kind,data):
        if (kind=='result' and not self.follow and hasattr(self,'left')
                and not hasattr(self,'right') and 'exit_observation' in data):
            self.waiting_source=(kind,data)
            return
        if (kind=='result' and not self.follow and 'original_ten_check' in data
                and self.locked and hasattr(self,'right') and self.left.get('supply_mode')):
            import tenwindow
            q=dict(status='unverified')
            if data.get('paired_windows') and self.use_fields:
                try:
                    with cue.read(self.path) as db:
                        q=tenwindow.assess(db,self)
                except (cue.Stop,sqlite3.Error,ValueError,OSError,OverflowError,StopIteration):
                    pass
            data['ten_window']=dict(q,added_samples=0,verified_buyers=0,execution_verified=False,
                continuous_presence_proven=False,net_ev_usd=None,fee_scenario_only=True)
        return super().record(kind,data)

    def check_source(self,data):
        return measure(self)

    def flush_source(self):
        # The panel has already received its stop reply. Save one report only.
        if self.waiting_source is None:return
        kind,data=self.waiting_source
        self.waiting_source=None
        result=dict(status='unverified')
        try:
            print('本轮读页已结束，正在核对本机材料动态，请等待报告保存。',flush=True)
            result=self.check_source(data)
        except (cue.Stop,sqlite3.Error,ValueError,OSError,OverflowError):
            pass
        finally:
            # Preserve the panel evidence even on an interrupted local check.
            data['support8']=dict(result,added_samples=0,verified_buyers=0,
                execution_verified=False,net_ev_usd=None)
            super().record(kind,data)


def present(report):
    text=calibration.present(report)
    q=report.get('support8')
    if not q:return text
    if 'through_b1' not in q:return text+' 四页期间的底料与买单未能共同核实。'
    text+=f" 首读结束时仍未见失效的底料有 {q['through_b1']} 件。"
    if 'depth' in q:
        text+=' 磨损预筛后四页账号数为 '+' / '.join(map(str,q['depth']))+'，仅供初筛。'
    return text
