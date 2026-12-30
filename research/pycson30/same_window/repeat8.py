"""Optional B-only repeat with 8 or 9 unchanged inputs, never a ten-item sample."""
import sqlite3
from collections import Counter
import accountcheck, cue, identity, paired, screenproof, source8
from verify import check


def compare(first,second,pinned):
    clock=paired.timecheck(first,second)
    if not clock['compatible']:return dict(status='clock_conflict')
    a,b=clock['local_gap_ms']
    lo,hi=clock['offset_range_ms']
    early,late=clock['server_gap_ms']
    # Intersection over ALL offsets consistent with both sets of HTTP Dates.
    start,end=max(a,early-lo),min(b,late-hi)
    if start>=end:return dict(status='no_common_gap')
    if (second['audit']['order_clock']['status']!='bounded' or
            second['audit'].get('supply_pages')!=[True]*4):
        return dict(status='fields_unknown')
    rounds=[first,second]
    links=identity.Links(rounds)
    bad=paired.conflicts(*rounds)
    bad |= accountcheck.collisions(rounds,links,bad)
    current=next(books for a,z,books in paired.freeze(second,exclude=bad,accept=source8.complete)
                 if a<=pinned['x']<z)
    current_depth=list(map(len,links.reduce(current)))
    same_accounts=[]
    depth=[]
    causes=[]
    for fixed,page,book in zip(pinned['books'],second['pages'],current,strict=True):
        # Equality requires an actual account. A shared shop only reduces depth.
        before={r['user'] for r,m in fixed}
        same_accounts.append(len({links.group[r['user']] for r,m in book if r['user'] in before}))
        seen={}
        for row,meta in paired.by_order(page):
            key=row['oid']
            seen[key]=(row,meta) if key not in seen else None
        keep=[]
        drops=Counter()
        for row,meta in fixed:
            item=seen.get(row['oid'])
            why=paired.reason(row,meta,item,bad)
            if not why:
                r,m=item
                if m.get('shop')!=meta.get('shop'):why='shop_changed'
                elif not m.get('supply_match') or not paired.aligned(r,m):why='fields'
            if why:drops[why]+=1
            else:keep.append(item)
        n=len(links.reduce([keep])[0])
        if n<len(keep):drops['merged']=len(keep)-n
        depth.append(n)
        causes.append(dict(drops))
    return dict(status='same_orders_twice' if min(depth)==5 else 'lost_orders',
                second_depth=current_depth,same_accounts=same_accounts,
                same_top5=depth,drops=causes,common_gap_ms=end-start,x_screen=str(pinned['x']),
                x_ge=pinned['band'][0],x_lt=pinned['band'][1])


class Observed(source8.Observed):
    frozen8=None
    second8=None

    def first(self,body):
        reply=super().first(body)
        if self.waiting_source is None:return reply
        _,data=self.waiting_source
        if data.get('stop_reason')!='material_drop' or not self.use_fields:return reply
        fixed={}
        try:
            with cue.read(self.path) as db:
                q=source8.inspect(db,self,preview=fixed)
            if q['status']!='screen_only' or q['through_b1'] not in (8,9):return reply
            # Require all the frozen physical buckets to survive. No later fills.
            if len(fixed['base'])!=q['through_b1']:return reply
            first=self.left
            duration=first['stop']-first['stamps'][0][0]
            if max(self.after,self.now())+duration+400>fixed['deadline']:return reply
        except (cue.Stop,sqlite3.Error,ValueError,OSError,OverflowError):
            return reply
        self.frozen8=fixed
        self.state='pinned'
        data['repeat8']=dict(status='incomplete',added_samples=0,execution_verified=False,
                             verified_buyers=0,net_ev_usd=None,continuous_presence_proven=False)
        return dict(ok=True,again=True,after=self.after)

    def finish(self,body):
        if self.frozen8 is None:return super().finish(body)
        check(self.state=='pinned')
        second=paired.decode(body,self.pin,self.now())
        screenproof.pin_mode(second,self.left)
        paired.timecheck(self.left,second)
        _,data=self.waiting_source
        view=paired.base_view(self.left,second)
        view['segments']=data['exit_observation']['segments']
        data['exit_observation']=view
        self.second8=second
        self.state='finished'
        # This is never the ten-item endpoint. Preserve its paired_windows=0.
        return dict(ok=True,matched=False,more=False)

    def check_source(self,data):
        if self.second8 is None:return super().check_source(data)
        fixed=self.frozen8
        fixed['stop']=self.second8['stop']
        report=data['repeat8']
        report['status']='unverified'
        proof=source8.measure(self,repeat=fixed)
        report.update(proof)
        if proof['status']=='retained':
            if proof['through_b2']!=len(fixed['base']):
                report['status']='original_changed'
            else:
                report['status']='unverified'
                report.update(compare(self.left,self.second8,fixed))
        # Read B1 independently. Do not wait again if the stream stopped.
        with cue.read(self.path) as db:
            return source8.inspect(db,self) or dict(status='no_post_traffic')


def present(report):
    text=source8.present(report)
    q=report.get('repeat8')
    if not q:return text
    if 'same_top5' in q:
        return text+' 复读合格账号组数为 '+' / '.join(map(str,q['second_depth']))+'。原买单两遍均符合条件的账号组数为 '+' / '.join(map(str,q['same_top5']))+'。未证实连续有效或实收。'
    return text+' 原材料或两遍求购未通过联合核对，详见 repeat8。'
