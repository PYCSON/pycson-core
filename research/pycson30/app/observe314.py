"""Read-only observation. Lookup is a seed, never an executable observation."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from collections import Counter
import csv
import gzip
import http.client
import io
import json
import re
import ssl
import time
import urllib.parse

import collector as wx
from core314 import CATALOG, LOOKUP, NAMES, BOOKS, DOMESTIC, FX, check, real, asset, offer

BJ = timezone(timedelta(hours=8))
COLUMNS = 'round,venue,skin,first_bjt,first_cny,first_float,second_bjt,second_cny,second_float'
CROSS_COLUMNS = 'round,venue,currency,skin,first_bjt,first_price,first_float,second_bjt,second_price,second_float'
PAINT = dict(D=1207,E=1207,B=1208,L=1208,G=1038,T=1046,R=691,F=1463, M=1037, P=1037, Z=1172, A=690, S=705, H=970, K=1194)


def label(t):
    return datetime.fromtimestamp(t, BJ).strftime('%Y-%m-%d %H:%M:%S')


def skin(code, w):
    check(code in CATALOG and real(w, 0, 1))
    for ft,ww in (('M','P'),('D','E'),('B','L')):
        if code in (ft,ww):
            check((w >= .38) == (code==ww))
            code=ft
            break
    asset(code, w)
    return code


def numeric(v):
    return bool(re.fullmatch('[1-9][0-9]{0,23}', str(v)))


class Spaced(wx.Pace):
    def call(self, key, stage, params=None, ids=None, lookup=None):
        self.check()
        self.pause(max(0, self.ready-time.monotonic()))
        self.notify(stage)
        try:
            return wx.request_once(key, params, ids, lookup)
        except wx.Limited as e:
            raise wx.Limited(max(260, e.seconds+2), stage) from None
        finally:
            self.ready = time.monotonic() + (15 if lookup is not None else 4)


def discover(key, pace, old):
    fresh = {}
    for code, name in LOOKUP.items():
        for r in pace.call(key, '预搜材料 '+code, lookup=name):
            i, w = str(r.get('item_id')), r.get('float')
            if not numeric(i) or r.get('unlock_at') or r.get('send_until'):
                continue
            try:
                s = skin(code, w)
            except ValueError:
                continue
            info = dict(name=name, w=w, seed=None, paint=PAINT[code], s=s)
            if i in fresh or (i in old and old[i] != info):
                raise wx.Problem('SCHEMA')
            fresh[i] = info
    # No price carry-over. Cached IDs are invitations to check availability only.
    return dict(list({**{i:v for i,v in old.items() if i not in fresh}, **fresh}.items())[-900:])


def c5page(key, item_id):
    if (wx.root/'OFFLINE_ONLY').is_file():
        raise wx.Problem('OFFLINE_FIXTURE')
    check(numeric(item_id))
    conn = http.client.HTTPSConnection('openapi.c5game.com', context=ssl.create_default_context(), timeout=12)
    try:
        path = '/merchant/market/v2/products/list?' + urllib.parse.urlencode({'app-key': key})
        body = json.dumps(dict(itemId=int(item_id), delivery=1, pageNum=1, pageSize=20)).encode()
        conn.request('POST', path, body=body, headers={'Content-Type':'application/json',
                     'Accept':'application/json', 'Accept-Encoding':'gzip'})
        response = conn.getresponse()
        if response.status == 429:
            raise wx.Limited(max(260, wx.wait_hint(response)+2), 'C5')
        if response.status != 200:
            raise wx.Problem('C5_HTTP_'+str(int(response.status)))
        data = response.read(4000001)
        check(len(data) <= 4000000)
        enc = (response.getheader('Content-Encoding') or 'identity').lower()
        if enc == 'gzip':
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as f:
                data = f.read(4000001)
        elif enc != 'identity':
            raise wx.Problem('C5_ENCODING')
        check(len(data) <= 4000000)
        blob = json.loads(data)
        if blob.get('success') is not True:
            raise wx.Problem('C5_REFUSED')
        rows = blob['data']['list']
        check(type(rows) is list and len(rows) <= 20)
        return rows
    finally:
        conn.close()


def read_c5(key, ids, stop):
    found = {}
    for j, (code, item_id) in enumerate(ids.items()):
        if stop.is_set() or (j and stop.wait(2)):
            raise wx.Problem('STOPPED')
        check(code in CATALOG)
        rows = c5page(key, item_id)
        for row in rows:
            info = row.get('assetInfo') or {}
            pid, sid = str(row.get('productId')), str(info.get('assetId'))
            if not numeric(pid) or not numeric(sid) or info.get('paintIndex') != PAINT[code]:
                continue
            if code not in LOOKUP and row.get('marketHashName') != CATALOG[code]:
                continue
            if row.get('delivery') != 1 or row.get('marketHashName', CATALOG[code]) != CATALOG[code]:
                continue
            if str(row.get('itemId', item_id)) != str(item_id):
                continue
            w, p = float(info['floatWear']), float(row['price'])
            s = skin(code, w)
            check(real(p, .01, 100000) and (pid, sid) not in found)
            found[pid, sid] = (s, w, p)
    return found


def c5result(a, b):
    return [[s, w, 'C5', max(p, b[k][2])] for k, (s, w, p) in a.items()
            if k in b and (s, w) == b[k][:2]]


def orderbook(first, second, own):
    bids, distinct, counts = {}, {}, {}
    for j, name in enumerate(BOOKS):
        code = list(NAMES)[j//2]+str(j%2)
        known, anon = wx.partition([r for r in first if r['name']==name],
                                   [r for r in second if r['name']==name], own, {})
        known = [r for r in known if r['filters'] is None]
        anon = [r for r in anon if r['filters'] is None]
        bids[code] = sorted([r['price'] for r in known+anon], reverse=True)[:3]
        buyers = {}
        for r in known:
            buyers.setdefault(r['buyer'], r['price'])
        distinct[code] = sorted(buyers.values(), reverse=True)[:3]
        counts[code] = [len(known), len(anon)]
    return bids, distinct, counts


def validate(clock):
    check(len(clock)==4 and all(real(t, 1e9, 4e9) for t in clock))
    a, b, c, d = clock
    check(a <= b and b+12 <= c <= d and d-a <= 180)


def observe(key, notify, stop, cache, c5key='', ids=None, meter=None, market_key=''):
    import market314 as market
    check(not market_key or market_key not in (key,c5key))
    ids = ids or {}
    check(bool(key) and bool(ids)==bool(c5key) and len(set(ids.values()))==len(ids))
    pace = meter or Spaced(notify, stop)
    fresh = meter.discover(key, cache) if meter else discover(key, pace, cache)
    delay = max(0, pace.ready-time.monotonic())
    notify(f"预搜结束。约 {delay:.0f} 秒后同步 1/2，可先记录第一次国内报价。")
    pace.pause(max(0, pace.ready-time.monotonic()))
    if meter:
        meter.mark('prepared')
    clock, asks, books, cn = [], [], [], []
    base = time.monotonic()
    pace.deadline = base+180
    other = []
    with ThreadPoolExecutor(max_workers=2) as executor:
        for j in range(2):
            pace.check()
            clock.append(time.time())
            header = f'同步 {j+1}/2 · {label(clock[-1])[11:]}'
            notify(header+' · 请刷新国内在售页')
            if ids:
                job = executor.submit(read_c5, c5key, ids, stop)
            if market_key:
                if not fresh:
                    raise wx.Problem('MARKET_NO_WAX')
                task = executor.submit(market.read,market_key)
                start = time.time()
            from connect314 import availability
            offers = availability(pace,key,header+' · 逐件复核',list(fresh)) if fresh else []
            if market_key:
                other.append((start,time.time(),*task.result()))
            tick = time.monotonic()
            asks.append(meter.screen(offers, fresh, j) if meter else wx.screen(offers, fresh, fresh))
            if meter:
                meter.elapsed['match'] += time.monotonic()-tick
            books.append(wx.read(key, BOOKS, False, pace, header+' · 买单'))
            if ids:
                t_cn = time.monotonic()
                cn.append(job.result())
                if meter:
                    meter.elapsed['c5_wait'] += time.monotonic()-t_cn
            if not j:
                clock.append(time.time())
                pace.pause(25, '两次核验间隔')
        own = {r['id'] for r in wx.read(key, BOOKS, True, pace, '排除本人买单')}
    clock.append(time.time())
    pace.check()
    validate(clock)
    check(abs(clock[-1]-clock[0]-(time.monotonic()-base)) < 2)
    tick = time.monotonic()
    a, b = asks
    items = [[r['s'], r['w'], 'W', max(a[i], b[i])/1000] for i, r in fresh.items() if i in a and i in b]
    if ids:
        items.extend(c5result(*cn))
    bids, strict, counts = orderbook(*books, own)
    if meter:
        meter.elapsed['match'] += time.monotonic()-tick
    meta = {}
    if market_key:
        more,meta['market'] = market.pair(clock,other)
        items.extend(more)
    cache.clear()
    cache.update(fresh)
    return dict(clock=clock, offers=items, bids=bids, distinct=strict, counts=counts,
                c5=bool(ids), searched=len(fresh), seen=[len(a), len(b)], **meta)


def manual(path, rounds):
    result = [[] for _ in rounds]
    check(path.stat().st_size <= 2000000)
    def stamp(s):
        return datetime.strptime(s, '%Y-%m-%d %H:%M:%S').replace(tzinfo=BJ).timestamp()
    with path.open(encoding='utf-8-sig', newline='') as f:
        data = csv.reader(f)
        columns=next(data)
        legacy=columns==COLUMNS.split(',')
        check(legacy or columns==CROSS_COLUMNS.split(','))
        for fields in data:
            if legacy:
                index,venue,s,t,p,w,u,q,v=fields
                currency='CNY'
            else:
                index,venue,currency,s,t,p,w,u,q,v=fields
            n = int(index)-1
            check(0 <= n < len(rounds))
            check((venue in DOMESTIC and currency=='CNY') or
                  (venue=='Market' and currency=='USD'))
            a, b, c, d = rounds[n]['clock']
            validate((a,b,c,d))
            first, last = stamp(t), stamp(u)
            # Every source brackets the same two-pass gap. No use of nearby
            # screenshots without dates and seconds, or only one reading.
            check(first <= b and last >= c and max(d,last)-min(a,first) <= 180)
            check(all(re.fullmatch(r'0\.[0-9]{8,24}', val) for val in (w,v)))
            check(asset(skin(s,float(w)),float(w))==asset(skin(s,float(v)),float(v)))
            check(all(real(float(x), .01, 100000) for x in (p, q)))
            result[n].append([skin(s,float(w)), float(w), venue, max(float(p),float(q)),first,last])
    check(any(result))
    for r, additions in zip(rounds,result):
        a,b,c,d = r['clock']
        check(max([d]+[t[-1] for t in additions])-min([a]+[t[-2] for t in additions]) <= 180)
        keys = [(asset(s, w), venue) for s, w, venue, *_ in r['offers']+additions]
        check(len(set(keys)) == len(keys))
    return result
