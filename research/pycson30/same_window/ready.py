"""Read-only admission from a committed material prefix. No market client."""
from itertools import pairwise
import time
import bands,cue,exposure,follow,join,ten
from verify import check

# Required sleeps in Panel/panel.js, before any request, parsing, or local work.
PAGE_DISPLAY=145
PAGE_GAP=800
PASS_GAP=2000
PASS_MIN=4*PAGE_DISPLAY+3*PAGE_GAP
B_MIN=2*PASS_MIN+PASS_GAP

def possible(lots,seconds=.22):
    """Existence only. Do not pick a recipe or assume an exit book here."""
    if (len({q.bucket for q in lots})<10 or
        len({q.bucket for q in lots if q.base})<8 or
        all(q.base for q in lots)):
        return False
    lo,hi=bands.bounds(exposure.PR)
    deadline=time.perf_counter()+seconds
    f=ten.Finder(lots)
    try:
        for g in range(1,10):
            if time.perf_counter()>deadline:raise ten.Incomplete()
            if f.minimum(g,lo,hi,deadline,require_new=True,witness=True):
                return True
    except ten.Incomplete:
        return None
    return False

def continuous(db,pin,cut):
    times=[pin.end]
    for t,k,val in db.execute('select ms,kind,value from health where sid=? and ms between ? and ? order by ms',
                            (pin.sid,pin.end,cut)):
        if k in join.BAD or (k=='traffic' and not val):return False
        if k=='traffic':times.append(t)
    return all(y-x<=8000 for x,y in pairwise(times+[cut]))

def schedule(scan_start,release,request,stop,now):
    """Predict only with observed B1 timings. Hard stop stays scan_start + 30 s."""
    end=scan_start+30000
    check(scan_start<=release<=request<stop<=end)
    # Use the old 400 ms navigation allowance, or observed delay if longer.
    span=stop-request
    available=end-max(now,stop+PASS_GAP)
    reserve=max(PASS_MIN,span+max(400,request-release))
    return dict(first_ms=span,first_request_after_gate_ms=request-release,
        second_budget_ms=available,second_reserve_ms=reserve,pace_margin_ms=available-reserve,
        allow_second=available>=reserve,estimate_only=True)

class Gated(follow.Series):
    """The old B-only path is unchanged. B/C/D gates on actual material."""
    extended=False
    def arm(self):
        reply=super().arm()
        if not self.follow or reply.get('skip'):return reply
        pin=self.pin
        with cue.read(self.path) as db:
            frames,key=cue.material_hash(db,pin.seq)
            check(key==pin.key)
            start=frames[2][2]
        self.deadline=start+30000
        # An already installed panel checks that arm returns within 6.5s.
        until=self.deadline-B_MIN if self.extended else min(self.deadline-B_MIN,pin.end+5800)
        trace=self.gate['before_pages']=dict(scan_ms=pin.end-start,min_b_sleeps_ms=B_MIN,
             read_only=True,extended_clock=self.extended,probes=0,selection='B1',replacement_allowed=False)
        last=None
        def stop(reason):
            trace.update(status=reason,elapsed_ms=self.now()-start)
            self.state='skipped'
            self.record('skip',dict(material_end=pin.end,gate=self.gate,exit_pages=0))
            return dict(ok=True,skip=True)
        while True:
            cut=self.now()
            if cut>until:return stop('no_time_for_pair' if not trace['probes'] else 'no_fit_in_time')
            check(cut>=pin.end)
            with cue.read(self.path) as db:
                self._live(db)
                if not continuous(db,pin,cut):return stop('feed_gap')
                # Skip identical prefixes without re-running the optimizer.
                mark=db.execute('select max(seq) from tape where sid=? and ms between ? and ?',
                                (pin.sid,frames[0][3],cut)).fetchone()
                if mark!=last:
                    lots,counts=ten.material(db,pin,cut,supplements=True)
                    last=mark
                    trace.update(probes=trace['probes']+1,distinct=counts['distinct_buckets'],
                                 retained=counts['retained_buckets'],
                                 repriced=sum(r.cut_mills>0 for r in lots))
                    found=possible(lots)
                    if found is None:return stop('wear_search_incomplete')
                    if found:
                        release=self.now()
                        if release>until:return stop('no_time_for_pair')
                        # A frozen pool, not a provisional choice. Later rows can only
                        # invalidate the eventual B1 choice, never improve it.
                        self.pool=(tuple(lots),counts)
                        self.release=release
                        self.origin=cut
                        trace.update(status='ready',prefix_lag_ms=cut-pin.end,
                            released_after_scan_ms=release-start,remaining_ms=self.deadline-release)
                        if self.extended:reply.update(released=release,until=self.deadline)
                        if self.extended and trace['repriced']:
                            self.preview_pages=[]
                            reply['preview']=True
                        return reply
            now=self.now()
            if now>=until:return stop('no_fit_in_time')
            self.sleep(min(200,until-now)/1000)

    def record(self,kind,data):
        if self.follow and data.get('stop_reason') in ('prefix_bound','no_common_five','no_ten'):
            import depthloss
            depthloss.attach(self,data)
        return super().record(kind,data)

    def early_check(self,first):
        stamp=first['stamps'][0][0]
        if stamp<self.release:return 'before_material'
        if first['stop']>self.deadline:return 'batch_elapsed'
        check(self.origin<=self.release)
        return self.pace(first)

    def pace(self,first):
        z=schedule(self.deadline-30000,self.release,first['stamps'][0][0],first['stop'],self.now())
        self.gate['before_pages']['pace']=z
        return None if z['allow_second'] else 'time_budget'

    def verify_first(self,first):
        q=self.gate['before_pages']
        last=max(max(r.since,r.quote_since) for r in self.locked)
        check(last<=self.origin and 8<=sum(r.base for r in self.locked)<=9)
        q.update(last_quote_lag_ms=last-self.pin.end,
                 first_request_after_last_quote_ms=first['stamps'][0][0]-last)
        with cue.read(self.path) as db:
            self._live(db)
            if not continuous(db,self.pin,first['stop']):return 'feed_gap'
            z=q['at_first']=ten.survived(db,self.pin,self.origin,first['stop'],self.locked)
        return 'first_lost' if z['not_invalidated']!=10 else self.pace(first)

    def finish(self,body):
        if self.follow:
            check(self.state=='pinned')
            stop=body['record']['stop']
            q=self.gate['before_pages']
            q.update(second_stop_after_scan_ms=stop-self.deadline+30000,slack_ms=self.deadline-stop)
            if stop>self.deadline:
                # Retain B1 timing diagnostics, never count a late B2.
                self.abort_b('batch_elapsed')
                return dict(ok=True,matched=False,more=False,reason='batch_elapsed')
        return super().finish(body)

    def abort_b(self,reason):
        q=self.gate['before_pages']
        q['status']=reason
        self.state='skipped'
        if hasattr(self,'left') and hasattr(self,'ten'):
            from paired import base_view
            data=dict(format='pycson.ten.1',gate=self.gate,first_decision=self.ten,
                exit_observation=base_view(self.left),material_end=self.pin.end,stop_reason=reason,
                paired_windows=0,material_check={'status':'not_tested'},fee_scenario_only=True)
            self.record('result',data)
        else:
            self.record('skip',dict(material_end=self.pin.end,gate=self.gate,exit_pages=None,
                 stop_reason=reason,paired_windows=0,material_check={'status':'not_tested'}))
