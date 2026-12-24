"""Metered, read-only 3.14.1 observer. Never persist request data or raw IDs."""
from collections import Counter
import http.client
import json
import ssl
import time
import urllib.parse

import collector as wx
import observe314 as obs
from core314 import LOOKUP, CATALOG, ROTATE, FEVER, asset


def mass_info(key, catalog=LOOKUP):
    """Name batch is for discovery only. No listing price enters the estimate here."""
    if (wx.root / 'OFFLINE_ONLY').is_file():
        raise wx.Problem('OFFLINE_FIXTURE')
    path = '/v1/mass-info?' + urllib.parse.urlencode({'api':key, 'game':'csgo'})
    body = json.dumps({'name':list(catalog.values()), 'sell':1}).encode('ascii')
    conn = http.client.HTTPSConnection('api.waxpeer.com', context=ssl.create_default_context(), timeout=35)
    try:
        conn.request('POST', path, body, headers={'Accept':'application/json','Content-Type':'application/json'})
        resp = conn.getresponse()
        if resp.status == 429:
            delay = wx.wait_hint(resp)
            try:
                ms = json.loads(resp.read(65536)).get('msBeforeNext')
                if type(ms) is int and ms > 0:
                    delay = max(delay, (ms+999)//1000)
            except (ValueError, AttributeError, OSError, http.client.HTTPException):
                pass
            raise wx.Limited(delay)
        if resp.status != 200:
            raise wx.Problem('HTTP_'+str(int(resp.status)))
        data = resp.read(8000001)
        wx.require(len(data)<=8000000)
        obj = json.loads(data)
        wx.require(type(obj) is dict)
        if obj.get('success') is not True:
            raise wx.Problem('REFUSED')
        groups = obj.get('data')
        if type(groups) is not dict or not set(groups) <= set(catalog.values()):
            raise wx.Problem('BATCH_SCHEMA')
        return groups
    finally:
        conn.close()


def bind(rows, refs):
    """Bind optional discovery wear on pass one. Only matched, complete rows survive."""
    out = {}
    for r in rows:
        i = str(r.get('item_id',''))
        if i not in refs:
            continue
        info = refs[i]
        w = r.get('float')
        try:
            s = obs.skin(info['code'], w)
            if info['w'] is not None and asset(s,w) != asset(s,info['w']):
                continue
        except (ValueError,TypeError):
            continue
        if r.get('paint_index') != info['paint']:
            continue
        out[i] = dict(info, s=s, w=w)
    # Pass the original rows to screen so duplicate IDs are rejected even if
    # the duplicate was invalid. Keep only the rows that passed all checks.
    good = wx.screen(rows, out, out)
    return good, {i:out[i] for i in good}


def batch_seed(key, pace, old):
    catalog = pace.catalog
    try:
        groups = pace.call(key,'一次预搜 8 种材料'+('（Fever 组）' if catalog is FEVER else '（补料组）' if catalog is ROTATE else '（原组）'),mass=True)
    except (ConnectionError,TimeoutError):
        if not getattr(pace,'recover',False):
            raise
        # Only the unauthenticated handshake is tested before changing to the
        # same catalog's existing single-name read. Never retry a rejected HTTP
        # response, a rate limit or a partial second availability pass here.
        from connect314 import probe
        pace.notify('预搜连接中断，检查 Waxpeer 安全连接')
        pace.pause(5)
        probe(pace.stop)
        pace.notify('安全连接通过，改用原组八个名称逐种查询。约需两分钟。')
        groups={}

    missing, fresh = [], {}
    for code,name in catalog.items():
        group = groups.get(name)
        if group is None or (type(group) is dict and group.get('listings') is None):
            missing.append(code)
            continue
        if type(group) is not dict or type(group.get('listings')) is not list:
            raise wx.Problem('BATCH_SCHEMA')
        rows = group['listings']
        if len(rows)>50:
            raise wx.Problem('BATCH_SCHEMA')
        if not rows and group.get('info'):
            missing.append(code)
            continue
        for r in rows:
            if type(r) is not dict or r.get('name')!=name:
                raise wx.Problem('BATCH_SCHEMA')
            i = str(r.get('item_id',''))
            if not obs.numeric(i) or r.get('unlock_at') or r.get('send_until'):
                continue
            if r.get('paint_index') not in (None,obs.PAINT[code]):
                continue
            if i in fresh or (i in old and old[i]['name']!=name):
                raise wx.Problem('BATCH_SCHEMA')
            w = r.get('float')
            if w is not None:
                try:
                    obs.skin(code,w)
                except ValueError:
                    continue
            fresh[i] = dict(name=name, code=code, w=w, seed=None, paint=obs.PAINT[code])
    # Missing group keys are not explicit empty listings. Do not silently
    # count such a name as covered. Fall back for the omitted names only.
    pace.fallback = len(missing)
    if missing:
        pace.ready = max(pace.ready,pace.mass_completed+15)
    for code in missing:
        name = catalog[code]
        for r in pace.call(key,'补查材料 '+code,lookup=name):
            i,w = str(r.get('item_id','')),r.get('float')
            if not obs.numeric(i) or r.get('unlock_at') or r.get('send_until'):
                continue
            try:
                obs.skin(code,w)
            except ValueError:
                continue
            if i in fresh or (i in old and old[i]['name']!=name):
                raise wx.Problem('BATCH_SCHEMA')
            fresh[i] = dict(name=name, code=code, w=w, seed=None, paint=obs.PAINT[code])
    pace.current = set(fresh)
    for i,info in fresh.items():
        prior = old.get(i)
        if prior is not None and prior['w'] is not None:
            s = obs.skin(prior['code'],prior['w'])
            if info['w'] is not None and asset(s,info['w']) != asset(s,prior['w']):
                raise wx.Problem('BATCH_SCHEMA')
            info['w'] = prior['w']
    joined = {i:v for i,v in old.items() if i not in fresh}
    joined.update(fresh)
    return dict(list(joined.items())[-900:])


class Meter(wx.Pace):
    """Measure non-overlapping components of the Waxpeer critical path."""
    def __init__(self,notify,stop,batch=True):
        super().__init__(notify,stop)
        self.begin = time.monotonic()
        self.batch = batch
        self.catalog = LOOKUP
        self.elapsed = Counter()
        self.calls = Counter()
        self.fallback = 0
        self.new = Counter()
        self.bound = {}
        self.rejected = Counter()
        self.old_tried = self.old_kept = 0
        self.current = set()
        self.cache_keys = set()

    def pause(self,seconds,reason=None):
        t = time.monotonic()
        super().pause(seconds,reason)
        self.elapsed['gap' if reason else 'spacing'] += time.monotonic()-t

    def call(self,key,stage,params=None,ids=None,lookup=None,mass=False):
        self.check()
        self.pause(max(0,self.ready-time.monotonic()))
        self.notify(stage)
        kind = ('discover' if mass or lookup is not None else 'availability' if ids is not None
                else 'own' if params.get('own') else 'book')
        self.calls[kind] += 1
        t = time.monotonic()
        try:
            if mass:
                return mass_info(key) if self.catalog is LOOKUP else mass_info(key,self.catalog)
            return wx.request_once(key,params,ids,lookup)
        except wx.Limited as exc:
            raise wx.Limited(max(260,exc.seconds+2),stage) from None
        finally:
            done = time.monotonic()
            self.elapsed[kind] += done-t
            if mass:
                self.mass_completed = done
            self.ready = done + (15 if lookup is not None else 4)

    def discover(self,key,cache):
        refs = batch_seed(key,self,cache) if self.batch else obs.discover(key,self,cache)
        self.old_tried = len(refs.keys()-self.current)
        self.new = Counter(v['name'] for k,v in refs.items() if k not in cache)
        return refs

    def screen(self,rows,refs,turn):
        if not self.batch:
            return wx.screen(rows,refs,refs)
        if turn == 0:
            good, self.bound = bind(rows,refs)
            for row in rows:
                i = str(row.get('item_id',''))
                if i in refs and i not in self.bound:
                    why = ('涂装缺失或不符' if row.get('paint_index') != refs[i]['paint']
                           else '缺磨损' if row.get('float') is None else '重复或其他不符')
                    self.rejected[why] += 1
            refs.update(self.bound)
            return good
        good, second = bind(rows,self.bound)
        live = {asset(v['s'],v['w']) for i,v in second.items() if i in self.current}
        self.old_kept = len(second.keys()-self.current)
        self.cache_keys = {asset(v['s'],v['w']) for i,v in second.items() if i not in self.current} - live
        return good

    def mark(self,field):
        self.elapsed[field] = time.monotonic()-self.begin

    def report(self):
        self.mark('to_result')
        vals = {k:round(self.elapsed[k]*1000,3) for k in
                ('discover','availability','book','own','gap','spacing',
                 'prepared','collect','to_result','match','normalize','optimize','c5_wait')}
        return dict(mode='batch' if self.batch else 'serial',
                    requests={k:self.calls[k] for k in ('discover','availability','book','own')},
                    ms=vals, fallback_names=self.fallback, rejected=dict(self.rejected),
                    new_seeds={k:self.new[n] for k,n in CATALOG.items() if k in LOOKUP or self.new[n]})


def run_one(key,notify,stop,cache,c5key,ids,fx,extra,previous,batch=True,tracking=False,rotate=False,market_key='',recover=False,repair=False):
    import report314
    from connect314 import recollect
    def collect():
        meter = Meter(notify,stop,batch)
        meter.recover = recover
        meter.restart_availability = repair and not c5key and not market_key
        meter.catalog = FEVER if rotate=='fever' else ROTATE if rotate else LOOKUP
        # Only a completed two-pass observation may update the previous cache.
        pending = dict(cache)
        raw = obs.observe(key,notify,stop,pending,c5key,ids,meter=meter,market_key=market_key)
        cache.clear()
        cache.update(pending)
        return meter,raw
    (m,raw),restarts = recollect(collect,notify,stop)
    m.mark('collect')
    notify('正在去重，重算完整成本与第三笔')
    result = report314.review(raw,fx,extra,previous,meter=m)
    result['timing'] = m.report()
    if restarts:
        result['timing']['availability_restarts']=restarts
    if batch:
        best = result['analysis'].get('best')
        used = sum(1 for k,v,*_ in best['items'] if v=='W' and k in m.cache_keys) if best else None
        result['timing'].update(rechecked_extra=len(m.cache_keys), extra_used=used)
        if tracking:
            result['timing']['discovery_group']='fever' if m.catalog is FEVER else 'supplement' if rotate else 'base'
            pos = [j for j,(s,w,v,p) in enumerate(result['offers']) if v=='W' and asset(s,w) in m.cache_keys]
            result['timing']['old_trace'] = dict(tried=m.old_tried,kept=m.old_kept,indices=pos)
    return result
