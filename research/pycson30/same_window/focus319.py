"""Opt-in four-output desktop feed. Requires the unmodified 3.19 desktop package."""
import json,secrets,focuswear
import sys
from collections import Counter
from functools import partial
from pathlib import Path
from types import SimpleNamespace
import focusbook as audit
import focusgroups,focusarrival

ROOT=Path(__file__).resolve().parent.parent/'desktop319'
if ROOT.is_dir():sys.path.insert(0,str(ROOT))
import feed319 as feed
import panel319 as panel
import study319 as study

wide318=True


def bind(j,bus):
    # Preserve the rotating collector's cursor and original cooldown/locking.
    row=j.db.execute('select v from setting where k=?',(feed.CURSOR,)).fetchone()
    pos=int(row[0]) if row else 0
    if not 0<=pos<10**12:raise feed.journal.UserError('原进度异常，停止。')
    hints=focusarrival.bind(bus,audit.INPUTS) if Focus.pair_enabled else None
    return SimpleNamespace(Feed=partial(Focus,hints=hints,item_alias=j.alias,start=pos,bus=bus,sid=j.sid))


focuswear.check(tuple(focuswear.v.profile_info(focuswear.exposure.PR)[0].values())==audit.OUTPUTS)


class Focus(feed.Feed):
    pair_enabled=False
    triple_enabled=False
    floor_enabled=False
    close_enabled=False
    recheck_enabled=False

    def spacing(self):
        if self.triple_enabled and self.pair_enabled and len(self.groups or ())==3:
            return 3.0
        return feed.base._GAP

    def _request(self,stage,**kwargs):
        # This desktop sets _ready after a successful serial read. Never
        # shorten an exception path, Retry-After, or a longer cooldown.
        result=super()._request(stage,**kwargs)
        if self.spacing()==3.0 and feed.base._GAP==4.0:
            now=feed.base.time.monotonic()
            if self._ready<=now+4.0:self._ready=now+3.0
        return result


    def __init__(self,*args,item_alias=None,hints=None,**kwargs):
        self.hints=hints
        self.item_alias=item_alias
        super().__init__(*args,**kwargs)

    def asks(self):
        data=super().asks()
        if self.recheck_enabled:self.ask_calls=data["calls"]
        if self.hints:
            self.hints.reset(None if self.groups else data['ended'],self.open_epoch)
        return data

    def _ask_sample(self):
        self.arrivals=None
        self.groups=getattr(self,'next_groups',None) if self.pair_enabled else None
        self.next_groups=None
        self.recheck=0
        pending=getattr(self,'pending_recheck',None)
        self.pending_recheck=None
        if self.recheck_enabled and not self.groups:
            import focusrecheck
            self.recheck=focusrecheck.step(pending,feed.base.time.time(),self.epoch())
            if self.recheck:self.previous_ms=feed.journal.ms(pending[1])
        if not self.groups and not self.recheck:return super()._ask_sample()
        # Spend the discovery slot on a second group. Reuse IDs only. The
        # first call in this bracket MUST return fresh price and item data.
        refs={r['id']:dict(name=r['name'],paint_seed=r['seed'],paint_index=r['paint'])
              for r in self.material}
        extra=self.hints.take(feed.base.time.time(),self.epoch(),refs) if self.hints else {}
        refs.update({key:dict(name=r['name'],paint_index=r.get('paint')) for key,r in extra.items()})
        coverage={n:dict(seen=sum(r['name']==n for r in refs.values()),
                         accepted=0,capped=False,missing=True) for n in audit.INPUTS}
        raw=self._request('原批逐件重查',ids=list(refs))
        result=feed.base._listings(raw,refs,coverage,self._profile)
        if extra:self.arrivals=focusarrival.screen(result,extra,self.item_alias)
        return result

    def heads(self,stage):
        pages=[]
        trace=[]
        for group in self.groups or [list(range(4))]:
            self._wait()
            begin=feed.journal.ms(feed.base.time.time())
            page=self.public_head([audit.OUTPUTS[i] for i in group],stage)
            trace.append([group,begin,feed.journal.ms(feed.base.time.time())])
            pages.append((group,page))
        rows=[r for group,page in pages for r in page]
        if len({r['id'] for r in rows})!=len(rows):raise feed.base.wx.Problem('ORDER_DUPLICATE')
        return pages,rows,trace

    def public_head(self,names,stage):
        wx=feed.base.wx
        page=self.call(self._key,stage,dict(name=names,skip=0))
        if len(page)>100 or any(type(r.get('id')) is not int or r['id']<=0
                                or r.get('game')!='csgo' or r.get('name') not in names for r in page):
            raise wx.Problem('SCHEMA')
        if len({r['id'] for r in page})!=len(page):raise wx.Problem('ORDER_DUPLICATE')
        return page

    def paired_page(self,names,public,own,left,bounds):
        import focuspair,focusmid
        wx=feed.base.wx
        now=feed.base.time.time
        ms=feed.journal.ms
        if not self.completed or len(self.material)<8:return dict(status='no_anchor')
        if not focuswear.sweep(left,{})['bands']:
            import focusfloor
            if not self.floor_enabled or not focusfloor.probe_needed(focusfloor.curve(left)):
                return dict(status='first_short')
        extra=len(self.groups or [None])-1
        if (sum(self._pages.values())+2+extra>feed.MAX_BID_CALLS or self._pages[True]>=5
            or now()+(3+extra)*self.spacing()>=self.open_start+30):
            return dict(status='budget')
        self._wait()
        begin=ms(now())
        raw=self._request('原材料中点复核',ids=[r['id'] for r in self.material])
        finish=ms(now())
        if now()+(2+extra)*self.spacing()>=self.open_start+30:return dict(status='budget')
        mid=focusmid.capture(self.material,raw,self.item_alias,ms(self.open_start),begin,finish)
        self._wait()
        start=ms(now())
        if start<=bounds[1]+1000:return dict(status='clock_or_cache')
        pages,second,trace=self.heads('原四品复读')
        end=ms(now())
        if end>ms(self.open_start)+30000:return dict(status='late')
        own2=wx.read(self._key,names,True,self,'复核本人')
        initial={r['id'] for r in own}
        excluded=initial|{r['id'] for r in own2}
        if (excluded-initial).intersection(r['id'] for r in public):
            return dict(status='self_changed')
        accepted=[]
        stats=focusgroups.classify(pages,excluded,accepted)
        right,_=focuswear.page(accepted,self._wear_salt)
        comparison=focuspair.compare(left,right,page_check=self.close_enabled)
        if self.floor_enabled and comparison['status']=='read_twice':
            import focusfloor
            comparison['retention']=focusfloor.curve(right,left)
        if self.close_enabled and comparison['status']=='read_twice':
            # Keep the original spacing, including time spent on own-order pages.
            # Only a completed check inside the original 30 s counts.
            if now()+self.spacing()<self.open_start+30:
                self._wait()
                tail=ms(now())
                if end<tail<ms(self.open_start)+30000:
                    raw=self._request('复读后原件核验',ids=[r['id'] for r in self.material])
                    comparison['closing']=focusmid.capture(
                        self.material,raw,self.item_alias,ms(self.open_start),tail,ms(now()))
        return dict(comparison,bounds=[*bounds,start,end],second_page=stats,midpoint=mid,
                    second_groups=trace if self.groups else None)

    def profile(self):
        self.active=('SCla',.415,audit.INPUTS,audit.OUTPUTS)
        return feed.plan.parts(self.active,0)

    def advance(self,overflow=False):
        # A missing exit is a reason to keep observing this exact pair.
        if overflow:self.clean=0

    def _bid_sample(self):
        self._pages=Counter()
        wx=feed.base.wx
        names=list(audit.OUTPUTS)
        begin=feed.journal.ms(feed.base.time.time())
        if self.pair_enabled:
            pages,public,self.trace=self.heads('四品求购首页')
        else:
            public=wx.read(self._key,names,False,self,'四品求购')
            pages=[(list(range(4)),public[:100])]
        finish=feed.journal.ms(feed.base.time.time())
        own=wx.read(self._key,names,True,self,'排除本人') if public else []
        accepted=[]
        stats=focusgroups.classify(pages,{r['id'] for r in own},accepted)
        if not hasattr(self,'_wear_salt'):self._wear_salt=secrets.token_bytes(32)
        self._pending_wear=focuswear.page(accepted,self._wear_salt)
        # Never promote an unrecognised account, a later page or an unknown
        # schema to named depth in the parent replay. Keep anonymous prices separate.
        rows=[]
        for i,r in enumerate(public):
            if not wx.eligible(r):continue
            known=((self.pair_enabled or i<100) and audit.shape(r)=='uuid' and not set(r)-audit.FIELDS
                   and type(r.get('allow_trade_locked')) is bool and r['amount']<=250
                   and r['price']<10**9)
            rows.append(dict(r,by=r['by'].lower() if known else None))
        if len({r['id'] for r in public})!=len(public):raise wx.Problem('ORDER_DUPLICATE')
        book=feed.base._depth(rows,own,names)
        if self.pair_enabled:
            for group,page in pages:
                if len(page)==100:
                    for i in group:book['truncated'][names[i]]=True
            self._pair=self.paired_page(names,public,own,self._pending_wear[0],(begin,finish))
        book['trace']=stats
        return book

    def bids(self):
        # Keep the material anchor on its own request. Scope reuse to the
        # following paced reads so even a cancelled round closes it.
        wx=feed.base.wx
        if self.pair_enabled and self.groups and hasattr(wx,'read_window'):
            with wx.read_window() as link:
                data=super().bids()
            if link['reads']:
                data['scope319']['link_counts']=[link['reads'],link['opens']]
        else:
            data=super().bids()
        current,counts=self._pending_wear
        prior,previous=getattr(self,'_wear_prior',(None,{}))
        stats=data['trace']
        ranges=()
        if (self.pair_enabled and not self.groups and len(self.material)>=10
            and sum(s['public'] for s in stats)==100 and min(s['public'] for s in stats)>=5):
            import focusrange
            ranges=focusrange.live(self.material)
        details=focuswear.sweep(current,previous,ranges=ranges)
        self._wear_prior=([feed.journal.ms(data[k]) for k in ('started','ended')],current)
        data['scope319'].update(adaptive=False,early='',focus4=data.pop('trace'),
                                wear4=dict(details,counts=counts,prior=prior))
        if self.pair_enabled:
            # Persist the decision rule in new paired scans only. Replaying an
            # earlier session must not silently change the original ten.
            data['scope319']['wear4']['selection_rule']=focuswear.RULE
            if self.floor_enabled and not details.get('conflict'):
                import focusfloor
                data['scope319']['wear4']['first_curve']=focusfloor.curve(current)
            if self.close_enabled:data['scope319']['require_close']=True
            data['scope319']['pair4']=self._pair
            if self.groups:
                data['scope319']['first_groups']=self.trace
                if self.triple_enabled and len(self.material)>=8 and not details.get('conflict'):
                    self.next_groups=focusgroups.third_head(stats,self.trace)
                if self.arrivals:data['scope319']['arrivals']=self.arrivals
            elif len(self.material)>=8:
                scope=data['scope319']
                cap=focusgroups.capacity(current)
                self.next_groups,change=focusgroups.route(scope['focus4'],details,cap)
                if change:scope['capacity4']=cap
        if self.recheck_enabled:
            import focusrecheck
            span=feed.journal.ms(data['ended'])-feed.journal.ms(self.open_start)
            if self.recheck:
                data['scope319']['recheck']=[self.recheck,self.previous_ms]
                if self.arrivals:data['scope319']['arrivals']=self.arrivals
            # Arm only after both sides of a normal round completed. The next
            # attempt consumes the arm even on failure or a reconnect.
            if (not self.groups and not self.next_groups and len(self.material)>=8
                and self.open_epoch==self.epoch() and self.recheck<3
                and focusrecheck.slow(span,self.ask_calls+data['calls'])):
                self.pending_recheck=(self.recheck,self.open_start,self.open_epoch)
        return data


class Replay(study.Replay):
    def __init__(self,folder):
        super().__init__(folder)
        self.last=None
        self.candidate=None
        self.held8=self.held10=self.anchor8=self.wear=self.paired=self.paired_ten=self.grouped=self.arrival_ten=self.flow=self.flow_ten=self.near=None

    def observe(self):
        if not self.path.exists():return
        with audit.cue.read(self.path) as db:
            row=db.execute('select max(sid) from session').fetchone()[0]
            if self.last and self.last['session']!=row:self.last=self.candidate=self.held8=self.held10=self.anchor8=self.wear=self.paired=self.paired_ten=self.grouped=self.arrival_ten=self.flow=self.flow_ten=self.near=None
            pos=self.last['scan'] if self.last else 0
            if self.last and self.last['status']=='waiting_traffic':pos-=1
            scans=db.execute("select seq from scan where sid=? and kind='bids' and seq>? order by seq limit 8",
                             (row,pos)).fetchall()
            current=self.last
            candidate=self.candidate
            wear=self.wear
            held={8:self.held8,10:self.held10}
            anchor=self.anchor8
            near=self.near
            paired=self.paired
            paired_ten=self.paired_ten
            grouped=self.grouped
            arrival_ten=self.arrival_ten
            flow,flow_ten=self.flow,self.flow_ten
            for seq, in scans:
                try:
                    q=audit.assess(db,seq)
                except (audit.cue.Stop,ValueError,KeyError,TypeError,OverflowError):
                    q=dict(session=row,scan=seq,status='unknown')
                if q is None:continue
                if "page5" in q:
                    count=q["page5"]["items"]
                    if not held[count]:held[count]=q
                if not anchor and q.get("anchor8",{}).get("status")=="same_five":anchor=q
                if (not near and q.get('b_depth',{}).get('missing_total')==1
                    and 'unchanged_top5' in q['b_depth']):near=q
                progress=q.get('pair4',{}).get('flow4',{})
                if progress.get('status')=='four_moving':
                    if not flow:flow=q
                    if not flow_ten and 'pressure_only' in progress:flow_ten=q
                if q.get("first_groups"):grouped=q
                if q.get('pair4',{}).get('status')=='original_twice' and 'midpoint' in q['pair4']:
                    if (arrival_ten is None and q.get('arrivals',{}).get('selected')
                        and q['pair4']['support']=='ten'):arrival_ten=q
                    if not paired:paired=q
                    if not paired_ten and q['pair4']['support']=='ten':paired_ten=q
                current=q
                if not wear and q.get('wear_screen',{}).get('status')=='ten_screen':wear=q
                if q['status']=='screen_only' and not candidate:candidate=q
        if not current or current==self.last:return
        out=self.folder/'Reports'
        out.mkdir(exist_ok=True)
        dest=out/f'focus4_{row}.json'
        tmp=dest.with_suffix('.writing')
        report=dict(latest=current,first_screen=candidate,first_wear_ten=wear,independent_samples_asserted=0,
                    fee_scenarios_bps=[200,600],withdrawal_verified=False)
        if near:report["first_near4"]=near
        if anchor:report["first_anchor8"]=anchor
        self.anchor8=anchor
        self.held8,self.held10=held[8],held[10]
        for count,record in held.items():
            if record:report[f"first_page5_{count}"]=record
        self.near=near
        if arrival_ten:report['first_arrival_ten']=arrival_ten
        if flow:report['first_flow4']=flow
        if flow_ten:report['first_flow_ten']=flow_ten
        if paired_ten:report['first_pair_ten']=paired_ten
        if paired:report['first_pair4']=paired
        if grouped:report["last_grouped"]=grouped
        tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
        tmp.replace(dest)
        self.paired_ten=paired_ten
        self.flow,self.flow_ten=flow,flow_ten
        self.grouped=grouped
        self.arrival_ten=arrival_ten
        self.last,self.candidate,self.wear,self.paired=current,candidate,wear,paired

    def step(self,stop=None):
        self.observe()
        report,more=super().step(stop)
        return (dict(report,focus=self.last) if report else report),more


def display(report,backlog=False,wide=True):
    title,text=panel.display(report,backlog,wide)
    q=(report or {}).get('focus')
    if not q:return '等四品','暂缺本次四品数据。下方是原回放。\n'+text
    depth=' / '.join(map(str,q.get('depth',[]))) or '未知'
    label='初筛通过' if q['status']=='screen_only' else '待核验'
    if Focus.pair_enabled:
        label='原单复见' if q.get('pair4',{}).get('status')=='original_twice' else '双读待核验'
    detail=q.get('wear_screen',{}).get('status','未核对')
    held=f"原八件留存 {q.get('retained','未知')}"
    closing=q.get('pair4',{}).get('closing')
    if closing:
        held=f"末次原底料 {closing.get('base',{}).get('held','未知')}/8  {closing['status']}"
    return label,(f"含限磨单的十件初筛   {detail}   下列账号数仅计无条件单。\n"
                  f"四品首屏账号组   {depth}    {held}    {q['status']}\n"
                  "顺序为 Gold Toof、Vaporwave、Wildfire、Commemoration。仅初筛。下方为原研究估值。\n"+text)


class Research(panel.Research):
    version='3.19 四品'
    model=sys.modules[__name__]
    feed_module=sys.modules[__name__]
    def __init__(self,root):
        super().__init__(root)
        self.file_note.configure(text='只观察画廊与 CS20。报告自动存入 Market319 / Reports / focus4_会话号.json。')


if __name__=='__main__':
    if sys.argv[1:] in (['--pair'],['--triple'],['--floor'],['--close'],['--recheck']):
        Focus.pair_enabled=True
        Focus.recheck_enabled=sys.argv[1:]==['--recheck']
        Focus.close_enabled=Focus.recheck_enabled or sys.argv[1:]==['--close']
        Focus.floor_enabled=Focus.close_enabled or sys.argv[1:]==['--floor']
        Focus.triple_enabled=Focus.floor_enabled or sys.argv[1:]==['--triple']
        Research.version='3.19 四品同窗双读'+(' · 三组' if Focus.triple_enabled else '')
        if Focus.close_enabled:Research.version+=' · 末次复核'
        if Focus.recheck_enabled:Research.version+=' · 逐件起查'
    panel.ui.main(Research)
