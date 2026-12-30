"""Select one active local writer. Only the first eligible B can open BUFF."""
from collections import Counter
import sqlite3,time
import cue, engine, exposure, repeat8, source8, ten
from verify import check

MARKETS=('Market316','Market319','Market320','Market321','Market322','Market323','Market324','Market325')
WAIT=165000  # The installed panel already caps its B-only arm request at 180 s.


def locate(default,now):
    found=[]
    for folder in MARKETS:
        path=default.parent.parent/folder/default.name
        if not path.is_file():continue
        with cue.read(path) as db:
            row=db.execute('select sid,heartbeat_ms,state,with_http from session order by sid desc limit 1').fetchone()
            if not row or row[2]!='running':continue
            if row[1]>now+1500:raise cue.Stop('采集时间异常，已停止。')
            if now-row[1]<=12000:found.append((path,row))
    if len(found)!=1:raise cue.Stop('未找到唯一活跃采集库，未打开求购页。')
    path,row=found[0]
    if not row[3]:raise cue.Stop('仅有公开动态，未打开求购页。')
    return path,row[0]


def choose(db,pin):
    pool,_=ten.material(db,pin,pin.end,supplements=True)
    count=Counter(r.bucket for r in pool)
    base=[r for r in pool if r.base and count[r.bucket]==1]
    return repeat8.pick_eight(base,*exposure.b.bounds(exposure.PR))


class Fixed:
    """One fixed octet and two different physical buckets. Never optimize the octet."""
    def __init__(self,base,pool,before):
        self.visits=0
        self.base=tuple(base)
        used={r.bucket for r in base}
        check(len(base)==len(used)==8 and all(r.base for r in base))
        self.g=sum(r.family==0 for r in base)
        self.total=sum(r.wear for r in base)
        self.spare=[]
        current={r.key:r for r in pool}
        if any(current.get(r.key)!=r for r in base):return
        self.spare=sorted((r for r in pool if r.bucket not in used and
            max(r.since,r.quote_since)<before),key=lambda r:(r.cost,r.key))

    def minimum(self,g,lo,hi,deadline,require_new=True):
        if not self.g<=g<=self.g+2:return None
        best=None
        for i,r in enumerate(self.spare):
            if time.perf_counter()>deadline:raise ten.Incomplete()
            for j in range(i+1,len(self.spare)):
                self.visits+=1
                if self.visits%128==0 and time.perf_counter()>deadline:raise ten.Incomplete()
                s=self.spare[j]
                cost=r.cost+s.cost
                if best and cost>=best[0]:break
                if r.bucket==s.bucket or (r.base and s.base):continue
                if self.g+(r.family==0)+(s.family==0)!=g:continue
                if 10*lo<=self.total+r.wear+s.wear<10*hi:
                    best=cost,r,s
                    break
        return [*self.base,*best[1:]] if best else None


class Observed(repeat8.Observed):
    writer_sid=None
    prelocked8=None
    admission=None

    def arm(self):
        if self.writer_sid is not None:
            with cue.read(self.path) as db:
                if cue.arm(db,self.clock())[1]!=self.writer_sid:
                    raise cue.Stop('采集已重启，请勿跨会话核对。')
        if self.follow and not self.extended:return super().arm()
        reply=self.wait_eight()
        if self.follow and not reply.get('skip'):
            import bridge8
            return bridge8.release(self,reply,Fixed)
        return reply

    def first(self,body):
        reply=super().first(body)
        if reply.get('again') and self.prelocked8 and self.frozen8 is not None:
            import slot8
            return slot8.apply(self,reply)
        return reply

    def wait_eight(self):
        check(self.state=='idle')
        self.state='waiting'
        self.wall=self.clock()
        self.tick=self.mono()
        with cue.read(self.path) as db:
            anchor=cue.arm(db,self.now())
            sid=anchor[1]
            if self.writer_sid is not None:check(self.writer_sid==sid)
            cold=not db.execute("select 1 from scan where sid=? and kind='asks' limit 1",(sid,)).fetchone()
        self.admission=dict(local_checks=0,skipped_before_pages=0,added_samples=0,
                            pinned_before_pages=0,source=self.path.parent.name if self.path.parent.name in MARKETS else 'fixture')
        while self.now()-self.wall<WAIT:
            with cue.read(self.path) as db:
                now=self.now()
                if cue.arm(db,now)[1]!=sid:raise cue.Stop('采集会话已变化，停止。')
                if cold:
                    if now-self.wall>85000:raise cue.Stop('未及时遇到首轮挂牌。')
                    if db.execute("select 1 from scan where sid=? and kind='asks' limit 1",(sid,)).fetchone():
                        cold=False
                        anchor=cue.arm(db,now)
                else:
                    pin=cue.next_pin(db,anchor,now)
                    if pin:
                        self.pin=pin
                        self.gate=engine.preflight(db,pin)
                        self.admission['local_checks']+=1
                        eight=choose(db,pin) if self.gate['status']=='request_depth' else None
                        latest=self.now()
                        if latest-pin.end>5000 or latest-self.wall>=WAIT:
                            raise cue.Stop('预筛超时，未开页。')
                        if eight:
                            self.prelocked8=tuple(eight)
                            self.admission.update(pinned_before_pages=8,
                                pinned_mills=sum(q.cost for q in eight),gallery=sum(q.family==0 for q in eight),
                                b_end_ms=pin.end,release_ms=latest)
                            self.state='armed'
                            return dict(ok=True,end=pin.end)
                        self.admission['skipped_before_pages']+=1
                        anchor=(pin.seq,sid,now)
            self.sleep(.20)
        if not self.pin:raise cue.Stop('未及时取得完整材料窗口。')
        self.state='skipped'
        self.gate=dict(self.gate,status='no_fixed_eight')
        self.record('skip',dict(material_end=self.pin.end,gate=self.gate,exit_pages=0))
        return dict(ok=True,skip=True)

    def fixed_decision(self,lots,frozen,cut,require_new,links):
        if self.follow:
            import bridge8
            if not self.use_fields or not bridge8.complete_read(self.left):
                return dict(status='no_ten',stage_or_better=False,reason='unverified_fields'),None
            frozen=bridge8.book_at_first(self.left,links)
        finder=Fixed(self.prelocked8,lots,self.left['stamps'][0][0])
        return ten.decide(lots,frozen,cut,require_new=True,links=links,finder=finder)

    def rejection(self,label,audit):
        reason=super().rejection(label,audit)
        if self.prelocked8 is None:return reason
        import bridge8
        proof=bridge8.verify_books(self.rounds,self.locked)
        self.chain.setdefault('original_eight',[]).append(dict(proof,through=label))
        if reason:return reason
        if not self.use_fields or proof['status']!='stage':return label+'_live8_'+proof['status']
        return None

    def depth_after_price_stop(self,data):
        # Reject the ten permanently. Preserve its mean solely as a fixed
        # coordinate for the eight-item buyer test, never for a second search.
        if (data.get('stop_reason') not in ('field_below_stage','below_stage_even_relaxed',
                                             'first_identity_stage') or
            not self.prelocked8 or not self.locked or not self.use_fields):
            return False
        import bridge8
        if not bridge8.complete_read(self.left):return False
        check(len(self.locked)==10 and tuple(self.locked[:8])==self.prelocked8)
        check(max(max(r.since,r.quote_since) for r in self.locked)<self.left['stamps'][0][0])
        return True

    def record(self,kind,data):
        if self.admission is not None:
            data['live8']=dict(self.admission)
            if kind=='result' and self.depth_after_price_stop(data):
                data['live8'].update(depth_after_price_stop=True,follow_allowed=False)
                # Defer writing just as for an eight-only screen. Keep the
                # original request mode so all B1 quantity diagnostics survive.
                self.waiting_source=(kind,data)
                return
            # A separate ten-item result can bypass repeat8. Still audit the
            # original eight at the end of the first pass, without delaying C/D.
            if kind=='result' and hasattr(self,'right') and hasattr(self,'left'):
                try:
                    with cue.read(self.path) as db:
                        result=source8.inspect(db,self) or dict(status='no_post_traffic')
                except (cue.Stop,sqlite3.Error,ValueError,OSError,OverflowError):
                    result=dict(status='unverified')
                data['live8']['first_pass']=result
        return super().record(kind,data)
