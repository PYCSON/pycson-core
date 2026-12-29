"""Read-only, session-local check of public arrivals outside the discovery list."""
from collections import OrderedDict
from threading import Lock
import time
import feed316 as base
import feed324
import pulse318
from feed324 import INPUTS, OUTPUTS, f

EXTRA=frozenset(f.ST['inputs'])-set(INPUTS)
PROFILE=dict(inputs=f.ST['inputs'],outputs=feed324.PROFILE['outputs'])
if any('falak' in n.lower() for n in PROFILE['inputs']):
    raise ValueError('unexpected input scope')

TARGET=frozenset(n for n,v in PROFILE['inputs'].items() if v[0] in ('CS20','Gallery'))

class Watch:
    """Only the next two eligible ID batches. No private identifiers on disk."""
    def __init__(self):
        self.lock=Lock()
        self.rows=OrderedDict()
        self.new_ids=None
        self.prefix=None

    def open_window(self):
        import waxtapeproof
        with self.lock:
            self.new_ids={}
            self.prefix=waxtapeproof.Prefix()

    def prefix_at(self,cut,end):
        with self.lock:
            if self.prefix is not None:return self.prefix.read(cut,end)

    def consume(self):
        with self.lock:
            self.prefix=None
            fresh,self.new_ids=self.new_ids,None
            return fresh or {}

    def observe(self,event):
        kind=event['kind']
        with self.lock:
            if self.prefix is not None:self.prefix.observe(event)
        if kind in ('lost','clock_gap','disconnected','connecting','subscribed','invalid'):
            with self.lock:
                self.rows.clear()
                self.new_ids=None
            return
        if kind not in ('new','update','removed'):
            return
        key=str(event['id'])
        name=event['name']
        with self.lock:
            if (self.new_ids is not None and kind=='new' and name in TARGET
                and base.obs.numeric(key) and len(key)<=20 and len(self.new_ids)<1000):
                self.new_ids.setdefault(key,(name,event.get('ts')))
            old=self.rows.pop(key,None)
            if (kind=='removed' or name not in EXTRA or not base.obs.numeric(key)
                    or len(key)>20):
                return
            item=pulse318.quote(name,event.get('wear'),event.get('mills'),event.get('delivery'))
            if item is None or (old and old[0].key!=item.key):
                return
            paint=event.get('paint')
            if old and old[1] is not None:
                if paint is not None and paint!=old[1]:
                    return
                paint=old[1]
            self.rows[key]=(item,paint,time.monotonic(),old[3] if old else False)
            while len(self.rows)>4000:
                self.rows.popitem(last=False)

    def pick(self,excluded,available):
        with self.lock:
            now=time.monotonic()
            for key,(_,_,ts,_) in list(self.rows.items()):
                if key in excluded or now-ts>240:
                    del self.rows[key]
            # Checked once first, then first arrival. Price and future scans
            # cannot change an earlier decision to freeze a particular basket.
            order=sorted(self.rows,key=lambda k:(not self.rows[k][3],self.rows[k][2]))
            result={}
            for key in order[:max(available,0)]:
                item,paint,ts,repeat=self.rows.pop(key)
                result[key]=(item,paint)
                if not repeat:
                    self.rows[key]=(item,paint,ts,True)
            return result


class Feed(feed324.Feed):
    __slots__=('watch','focus_pages','targets','by_left','last_asks','scope_left','prev_prices','cur_prices','ask_start_ms','prior_short','prior_pair')
    def __init__(self,key,stop,watch):
        super().__init__(key,stop)
        self.watch=watch
        self.by_left=3
        self.scope_left=1
        self.prev_prices=self.cur_prices=None
        self.ask_start_ms=None
        self.prior_short=None
        self.prior_pair=frozenset()
        self.last_asks=frozenset()
        self.targets=None

    def midpoint(self,targets,fresh,cut):
        # ID set is decided without any knowledge of later quotes. A tape-only
        # item needs a real new event before the cache-adjusted first read.
        for key,(name,ts) in fresh.items():
            if len(targets)>=1000:break
            if type(ts) in (float,int) and 0<ts*1000<=cut:
                targets.setdefault(key,dict(name=name))
        if not targets:return dict(stamp=None,asked=[],rows=[])
        raw=self._request('原料同窗复查',ids=list(targets))
        coverage={r['name']:dict(accepted=0) for r in targets.values()}
        valid=base._listings(raw,targets,coverage,PROFILE)['rows']
        return dict(stamp=getattr(raw,'stamp',None),asked=list(targets),rows=valid)

    def call(self,key,stage,params):
        page=super().call(key,stage,params)
        if self.focus_pages is not None:
            self.focus_pages.append((bool(params.get('own')),getattr(page,'stamp',None),len(page)))
        return page

    def _bid_sample(self):
        # Never add offset pages. A full, short book may trigger a second
        # restricted first page, separately bracketed around the material read.
        from collections import Counter
        import buyer327, waxwire, waxby, waxscope
        self._pages=Counter()
        titles=list(self._profile['outputs'])
        focus=list(waxwire.NAMES)
        base.wx.require(set(focus)<=set(titles))
        rest=[n for n in titles if n not in focus]
        def head(names=focus):
            page=self.call(self._key,'四产物求购首页',dict(name=names,skip=0))
            base.wx.require(len(page)<=100)
            for r in page:
                base.wx.require(r.get('game')=='csgo' and r.get('name') in names
                    and type(r.get('id')) is int and r['id']>0)
            if len({r['id'] for r in page})!=len(page):raise base.wx.Problem('ORDER_DUPLICATE')
            return page
        self.focus_pages=[]
        targets,self.targets=self.targets,None
        # A/B IDs only decide whether the diagnostic can run.
        # Actual eligibility is rechecked on the journal, never inferred here.
        before=self.last_asks
        self.last_asks=frozenset(targets or ())
        import waxrefresh
        preliminary=None
        try:
            initial=head()
            refresh=waxrefresh.request(self,initial)
        finally:
            self.prior_pair=frozenset()
        if refresh:
            self.scope_left-=1
            preliminary=(self.focus_pages,initial)
            self.focus_pages=[]
            initial=head()
        fresh=self.watch.consume()
        own=base.wx.read(self._key,focus,True,self,'排除本人') if initial else []
        pages=self.focus_pages
        tokens=[]
        traces=[[]]
        info=waxwire.collect(pages,initial,{r['id'] for r in own},tokens,traces[0])
        info['basis']='focus_head_pair'
        # No IDs or prices for unidentified orders. Only a necessary count bound.
        info['locked_unidentified']=[[r[0],r[7]] for r in traces[0] if not r[2] and r[8] is True]
        if len(initial)==100:
            # Before filtering, self-removal, or subgroup rereads. Only
            # catalog offsets and integer gross amounts, never raw IDs.
            prices=[r.get('price') for r in initial]
            if all(type(v) is int and 0<v<10**9 for v in prices):
                info['front100']=[[focus.index(r['name']),v] for r,v in zip(initial,prices)]
            else:info['front100']=None
        info['repeat']=None
        excluded={r['id'] for r in own}
        def gross(rows):
            return [[focus.index(r['name']),r['price']] for r in rows] if all(
                type(r.get('price')) is int and 0<r['price']<10**9 for r in rows) else None
        def restricted(names,trace=None):
            self.focus_pages=[]
            data=head(names)
            traces.append([])
            view=waxwire.collect(self.focus_pages,data,excluded,trace,traces[-1])
            if names==focus and target is not None:view['gross']=gross(data)
            return view
        ready=all(stamp for _,stamp,_ in pages)
        import waxreturn
        short=waxwire.short(info)
        prior,self.prior_short=self.prior_short,None
        if ready and self.scope_left:
            self.prior_short=waxreturn.hint(info,traces[0])
            if self.prior_short is not None:
                info['return_hint']=dict(index=self.prior_short,trace=traces[0])
        split=None
        diagnostic=False
        target=None
        dedicated=False
        cut_probe=False
        # Preserve the full-page split path. A separate one-shot probe may test a hidden field.
        if preliminary:
            probe=[]
            old=waxwire.collect(preliminary[0],preliminary[1],excluded,scope=probe)
            info['refresh']=dict(wear_gap=refresh in ('wear_gap','reach_gap','tape_gap'),
                                 tape_gap=refresh=='tape_gap',
                                 reach_gap=refresh=='reach_gap',pages=old['pages'],raw=old['raw'],prior=probe,reads=traces,
                                 mixed=bool(self.cur_prices.keys()-self.prev_prices.keys()))
            # Never fall back to another probe on a miss.
            ready=bool(ready and not short and len(pages)==2 and targets and
                       0<pages[-1][1][1]-self.ask_start_ms<=22000)
        elif (ready and len(initial)==100 and 0<len(short)<4 and len(pages)==2
                and targets is not None and (targets or fresh)):
            names=[focus[i] for i in short]
            if len(short)==1:target=waxscope.target(traces[0],short)
            before=restricted(names)
            split=info['split']=dict(indices=short,before=before,after=None)
            ready=before['pages'][0][1] is not None and not set(short)&set(waxwire.short(before))
        elif short:
            # Prefer the existing string probe. When it cannot explain the
            # shortage, test ONE short product in isolation without joining it.
            if ready and (self.by_left or self.scope_left) and len(pages)==2 and len(before & self.last_asks)>=8:
                cut=pages[0][1][0]-1001
                visible=self.last_asks | {k for k,(_,ts) in fresh.items()
                                          if type(ts) in (int,float) and 0<ts*1000<=cut}
                # A price move on retained IDs may justify the SAME one-shot
                # width diagnostic. No new quota, offset page or changed pacing.
                if (len(visible)>=10 and not visible-before and self.scope_left
                        and len(short)==1 and len(initial)<100 and self.ask_start_ms is not None
                        and 0<=pages[-1][1][1]-self.ask_start_ms<=30000-4000*base._GAP):
                    import waxcut
                    cut_probe=waxcut.preflight(self.prev_prices,self.cur_prices,traces[0],short[0])
                if len(visible)>=10 and (visible-before or cut_probe):
                    diagnostic=bool(not cut_probe and self.by_left and waxby.possible(waxby.pack(tokens)[0]))
                    # Four remaining requests need 16 s of quiet time. The
                    # previous material -> first public gap already cost 4 s.
                    if (not diagnostic and self.scope_left and
                            pages[-1][1][1]-pages[0][1][0]<=30000-5000*base._GAP):
                        target=waxscope.target(traces[0],short)
                        if target is not None:
                            self.scope_left-=1
                            names=[focus[target]]
                            single=restricted(names)
                            dedicated=bool(single['pages'][0][1] and single['pages'][0][2])
            ready=diagnostic or dedicated
            if diagnostic:self.by_left-=1
        if ready:
            if targets is not None:
                info['bridge']=self.midpoint(targets,fresh,pages[0][1][0]-1001)
            if dedicated:
                later=restricted(names)
                last=restricted(focus)
            elif split:split['after']=restricted(names)
            if diagnostic:
                again=[]
                info['repeat']=restricted(focus,again)
                info['format_pair']=waxby.pack(tokens,again)
            elif not dedicated:info['repeat']=restricted(focus)
            if target is not None:
                if split:single,later,last=split['before'],split['after'],info['repeat']
                # Retain BOTH outer books, independently of the single-title reads.
                info['outer_first_prices']=gross(initial)
                info['outer_last']=last
                info['scope']=dict(index=target,reads=waxscope.pack(target,traces),
                    raw=[v['raw'][target] for v in (info,single,later,last)],
                    pages=[v['pages'] for v in (single,later,last)],passive=bool(split))
                if cut_probe:info['scope']['cut_probe']=True
            if (not short and not split and len(pages)==2 and info.get('bridge',{}).get('stamp')
                    and waxreturn.trigger(self,prior,traces[0],traces[1],info['repeat'],targets)):
                # The primary pair and material midpoint are already fixed.
                self.scope_left-=1
                one=restricted([focus[prior]])
                info['return_check']=dict(index=prior,pages=one['pages'],traces=traces)
        self.focus_pages=None
        public=base.wx.read(self._key,focus,False,self,'产物求购',first_page=initial)
        # The existing preview retains all 38 names and its paginated fallback.
        # Combine only self-exclusion for the two remaining public groups.
        active=[]
        for i in range(0,len(rest),17):
            group=rest[i:i+17]
            rows=base.wx.read(self._key,group,False,self,'产物求购')
            if rows:active.extend(group)
            public.extend(rows)
        if active:own.extend(base.wx.read(self._key,active,True,self,'排除本人'))
        data=base._depth(public,own,titles)
        excluded={r['id'] for r in own}
        if preliminary and any(row[1] in excluded for row in probe):raise base.wx.Problem('OWN_INCOMPLETE')
        if ('scope' in info or 'return_check' in info or preliminary) and any(row[1] in excluded for group in traces for row in group):
            raise base.wx.Problem('OWN_INCOMPLETE')
        if diagnostic and any(row[1] in excluded for row in tokens+again):
            raise base.wx.Problem('OWN_INCOMPLETE')
        # A collision across disjoint titles invalidates the scan.
        for view in (info,info['repeat'],split and split['before'],split and split['after']):
            if view and any(row[1] in excluded for row in view['rows']):
                raise base.wx.Problem('OWN_INCOMPLETE')
        data['buyer_trace327']=buyer327.trace(public,excluded,data['orders'],base.wx.eligible)
        if self.scope_left:self.prior_pair=waxrefresh.remember(info,traces)
        data['wax_window']=info
        return data

    def _ask_sample(self):
        import waxcut
        self.ask_start_ms=int(base.time.time()*1000)
        self.prev_prices,self.cur_prices=self.cur_prices,None
        self.targets=None
        self.watch.consume()
        groups=self._request('重新发现挂牌',bulk=True)
        refs,coverage=base._discover(groups,INPUTS)
        if not refs:
            return dict(rows=[],coverage=coverage)
        # Even duplicate or locked discovery IDs must not re-enter via tape.
        seen={str(r.get('item_id','')) for g in groups.values() if g
              for r in (g.get('listings') or [])}
        extra=self.watch.pick(seen,1000-len(refs))
        for key,(item,paint) in extra.items():
            refs[key]=dict(name=item.skin,paint_index=paint)
            line=coverage.setdefault(item.skin,dict(seen=0,accepted=0,capped=False,missing=False))
            line['seen']+=1
        raw=self._request('逐件核验',ids=list(refs))
        # Original screening rejects duplicates, nontradable or locked rows,
        # malformed wear, paint mismatches and absent or invalid prices.
        checked=base._listings(raw,refs,coverage,PROFILE)
        accepted=[]
        for row in checked['rows']:
            anticipated=extra.get(row['id'])
            if anticipated and row['wear']!=anticipated[0].raw:
                coverage[row['name']]['accepted']-=1
                continue
            accepted.append(row)
        self.targets={r['id']:dict(name=r['name']) for r in accepted if r['name'] in TARGET}
        self.cur_prices=waxcut.snapshot(accepted)
        self.watch.open_window()
        return dict(rows=accepted,coverage=coverage)


class Session:
    """A separate instance per recorder run. No cross-session alias cache."""
    def __init__(self):
        self.watch=Watch()
    def Feed(self,key,stop):
        return Feed(key,stop,self.watch)
