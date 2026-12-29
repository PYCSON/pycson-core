"""Serial, read-only Waxpeer samples. Standard library only.

Each asks() rediscovers the cheapest visible page and verifies those IDs.
A missing group is not an empty list. A missing ID is not a sale. Orders
and listings use raw IDs in transit ONLY. Anonymise before storage.
mills is 1/1000 USD. book / known are USD previews of ONE observation.
"""
from collections import Counter
import http.client
import math
import re
import ssl
import time

import collector as wx
import engine315 as engine
import observe314 as obs
import speed314 as speed
import pulse315

# Extend the sampling scope without changing the original 3.15 search.
P = {k: dict(pulse315.P[k]) for k in ('inputs', 'outputs')}
for _grade in ('Battle-Scarred', 'Well-Worn'):
    P['inputs'][f'StatTrak™ UMP-45 | Neo-Noir ({_grade})'] = ('Gallery', 0., 1.)
P['inputs']['StatTrak™ AUG | Death by Puppy (Field-Tested)'] = ('CS20', 0., .4)
for _name, _v in {
    'AWP | Wildfire': ('CS20', .01, .7, 2),
    'FAMAS | Commemoration': ('CS20', 0., .5, 2),
    'Glock-18 | Gold Toof': ('Gallery', 0., .730496, 2),
    'M4A1-S | Vaporwave': ('Gallery', 0., .597321, 2),
}.items():
    P['outputs'][f'StatTrak™ {_name} (Field-Tested)'] = _v
INPUTS = tuple(P['inputs'])
OUTPUTS = tuple(P['outputs'])
_GAP = 4.0  # Quiet period after a request, as in observe314.
_LIMIT = 180.0
_ERRORS = frozenset({'SCHEMA', 'BATCH_SCHEMA', 'REFUSED', 'STOPPED', 'CLOCK',
                     'ORDER_DUPLICATE', 'OWN_INCOMPLETE', 'BOOK_LIMIT',
                     'TOO_SLOW', 'OFFLINE_FIXTURE'})


def _discover(groups, inputs=INPUTS):
    """Discard ambiguous IDs across ALL titles, even if one copy is locked."""
    if type(groups) is not dict or set(groups).difference(inputs):
        raise wx.Problem('BATCH_SCHEMA')
    coverage, refs, seen = {}, {}, set()
    for name in inputs:
        group = groups.get(name)
        if group is not None and type(group) is not dict:
            raise wx.Problem('BATCH_SCHEMA')
        page = group.get('listings') if group else None
        missing = page is None or (page == [] and bool(group.get('info')))
        if page is None:
            page = []
        if type(page) is not list or len(page) > 50:
            raise wx.Problem('BATCH_SCHEMA')
        coverage[name] = dict(seen=len(page), accepted=0, capped=len(page) == 50,
                              missing=missing)
        for r in page:
            if type(r) is not dict or r.get('name') != name:
                raise wx.Problem('BATCH_SCHEMA')
            i = str(r.get('item_id', ''))
            if not obs.numeric(i):
                continue
            if i in seen:
                refs.pop(i, None)
                continue
            seen.add(i)
            if not r.get('unlock_at') and not r.get('send_until'):
                refs[i] = r
    return refs, coverage


def _listings(raw, refs, coverage, profile=P):
    if type(raw) not in (list,wx.TimedPage) or any(type(x) is not dict for x in raw):
        raise wx.Problem('SCHEMA')
    candidates = {}
    for r in raw:
        i = str(r.get('item_id', ''))
        prev = refs.get(i)
        if not prev or r.get('name') != prev['name']:
            continue
        if r.get('game', 'csgo') != 'csgo' or type(r.get('float')) not in (int, float):
            continue
        if not 0 <= r['float'] <= 1 or type(r.get('price')) is not int:
            continue
        paint, seed = r.get('paint_index'), r.get('paint_seed')
        if any(v is not None and (type(v) is not int or not 0 <= v <= 2**31-1)
               for v in (paint, seed)):
            continue
        if any(prev.get(k) is not None and r.get(k) is not None and prev[k] != r[k]
               for k in ('paint_index', 'paint_seed')):
            continue
        candidates[i] = dict(name=r['name'], w=r['float'], paint=paint, seed=seed,
                             delivery=r.get('delivery'))
    # Use ALL rows so duplicates cannot pass even when one copy is invalid.
    valid = wx.screen(raw, candidates, candidates)
    rows = []
    for i, mills in valid.items():
        obj = candidates[i]
        try:
            item = engine.item(profile, [obj['name'], 'W', obj['w'], mills / 1000])
        except (ValueError, TypeError, OverflowError):
            continue
        rows.append(dict(id=i, name=item.skin, wear=item.raw, mills=mills,
                         paint=obj['paint'], seed=obj['seed'], delivery=obj['delivery']))
        coverage[item.skin]['accepted'] += 1
    return dict(rows=rows, coverage=coverage)


def _depth(public, own, outputs=OUTPUTS):
    if len({r['id'] for r in public}) != len(public):
        raise wx.Problem('ORDER_DUPLICATE')
    excluded = {r['id'] for r in own}
    if len(excluded) != len(own):
        raise wx.Problem('OWN_INCOMPLETE')
    by_title = {name: [] for name in outputs}
    for r in public:
        if r['id'] in excluded or not wx.eligible(r) or r['filters'] is not None:
            continue
        by_title[r['name']].append(dict(id=str(r['id']), name=r['name'],
                                         buyer=r['by'], mills=r['price'],
                                         remaining=r['amount']-r['filled']))
    orders, book, known, truncated = [], {}, {}, {}
    for title, group in by_title.items():
        group.sort(key=lambda x: (-x['mills'], x['id']))
        truncated[title] = len(group) > 100
        keep = group[:100]
        orders.extend(keep)
        book[title] = [x['mills']/1000 for x in keep[:5]]
        buyers = {}
        for x in keep:
            if x['buyer'] is not None:
                buyers.setdefault(x['buyer'], x['mills']/1000)
        known[title] = list(buyers.values())[:5]
    return dict(orders=orders, book=book, known=known, truncated=truncated)


class Feed:
    """Reuse one instance serially, including between alternating asks / bids.

    Each method returns UNIX timestamps in seconds and a request count.
    No internal retry. The caller controls backoff. Late, malformed and
    failed pages never return a partial result as a successful snapshot.
    """
    __slots__ = ('_key', '_stop', '_notify', '_ready', '_blocked', '_deadline',
                 '_pages', 'total_calls', '_profile')

    def __init__(self, key, stop, notify=lambda message: None, *, profile=None):
        if (type(key) is not str or not 1 <= len(key) <= 512 or
                not key.isascii() or not key.isprintable() or any(t.isspace() for t in key)):
            raise wx.Problem('CREDENTIALS')
        # 20 x 50 listings fit one 1,000-ID check. Three title batches
        # share a single request budget, clock and cooldown.
        src = P if profile is None else profile
        if (not isinstance(src, dict) or
                any(not isinstance(src.get(side), dict) or not 1 <= len(src[side]) <= limit
                    for side, limit in (('inputs', 20), ('outputs', 42)))):
            raise wx.Problem('BATCH_SCHEMA')
        self._profile = {side: dict(src[side]) for side in ('inputs', 'outputs')}
        self._key, self._stop, self._notify = key, stop, notify
        self._ready = self._blocked = 0.0
        self.total_calls = 0

    def _check(self):
        if self._stop.is_set():
            raise wx.Problem('STOPPED')
        if time.monotonic() >= self._deadline:
            raise wx.Problem('TOO_SLOW')

    def _wait(self):
        self._check()
        delay = self._ready - time.monotonic()
        if delay > 0 and self._stop.wait(delay):
            raise wx.Problem('STOPPED')
        self._check()

    def _request(self, stage, *, bulk=False, params=None, ids=None):
        self._wait()
        self._notify(stage)
        self._check()
        self.total_calls += 1
        try:
            if bulk:
                return speed.mass_info(self._key, dict(enumerate(self._profile['inputs'])))
            return wx.request_once(self._key, params, ids, None)
        finally:
            self._ready = time.monotonic() + _GAP

    def _ask_sample(self):
        refs, coverage = _discover(self._request('重新发现挂牌', bulk=True),
                                   self._profile['inputs'])
        raw = self._request('逐件核验', ids=list(refs)) if refs else []
        return _listings(raw, refs, coverage, self._profile)

    def call(self, key, stage, params):
        """Meter for collector.read. Refuse oversized books instead of
        silently splitting a later follow-up into this observation.
        """
        own = bool(params.get('own'))
        self._pages[own] += 1
        if self._pages[own] > (5 if own else 21):
            raise wx.Problem('OWN_INCOMPLETE' if own else 'BOOK_LIMIT')
        return self._request(stage, params=params)

    def _bid_sample(self):
        self._pages = Counter()
        outputs = list(self._profile['outputs'])
        public, own, active = [], [], []
        for i in range(0, len(outputs), 14):
            group = outputs[i:i+14]
            rows = wx.read(self._key, group, False, self, '产物求购')
            if rows:
                active.append(group)
                public.extend(rows)
        for group in active:
            own.extend(wx.read(self._key, group, True, self, '排除本人'))
        import buyer327
        sample = _depth(public, own, outputs)
        sample['buyer_trace327'] = buyer327.trace(public, {r['id'] for r in own}, sample['orders'], wx.eligible)
        return sample

    def _sample(self, action):
        self._deadline = time.monotonic() + _LIMIT
        self._check()
        remain = self._blocked - time.monotonic()
        if remain > 0:
            raise wx.Limited(math.ceil(remain))
        try:
            self._wait()
            start = time.time()
            ticks = time.monotonic()
            before = self.total_calls
            data = action()
            self._check()
            end = time.time()
            if end < start or abs((end-start)-(time.monotonic()-ticks)) > 2:
                raise wx.Problem('CLOCK')
            data.update(started=start, ended=end, calls=self.total_calls-before)
            return data
        except wx.Limited as exc:
            wait = max(260, math.ceil(exc.seconds)+2)
            self._blocked = time.monotonic()+wait
            raise wx.Limited(wait) from None
        except wx.Problem as exc:
            code = str(exc)
            if code not in _ERRORS and not re.fullmatch(r'HTTP_[1-5][0-9]{2}', code):
                code = 'SCHEMA'
        except ssl.SSLCertVerificationError:
            code = 'TLS_CERT'
        except ssl.SSLError as exc:
            code = 'TLS_CERT' if getattr(exc, 'reason', '') == 'CERTIFICATE_VERIFY_FAILED' else 'TLS'
        except TimeoutError:
            code = 'TIMEOUT'
        except (OSError, http.client.HTTPException):
            code = 'CONNECT'
        except (ValueError, TypeError, OverflowError, KeyError, AttributeError):
            code = 'SCHEMA'
        except Exception:
            code = 'INTERNAL'
        # Do not forward arbitrary API text, credentials, buyers or URLs.
        raise wx.Problem(code) from None

    def asks(self):
        return self._sample(self._ask_sample)

    def bids(self):
        return self._sample(self._bid_sample)
