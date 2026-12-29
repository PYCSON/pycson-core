"""Read-only replay of adjacent local Waxpeer observations.

Only matching *observations* are retained. Even gap=False cannot establish
uninterrupted availability. The local aliases in keys are not for export.
"""
from collections import Counter, deque, namedtuple
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import struct
import zlib

from feed316 import INPUTS, OUTPUTS
from journal316 import UserError

_SPAN = 180_000
_SCAN = namedtuple('_SCAN', 'seq sid start end kind data')
_DELIVERY = ('regular', 'instant')


def _decode(kind, size, packed):
    """Reject partial or corrupt scans, leaving a hole in the sliding window."""
    try:
        decoder = zlib.decompressobj()
        raw = decoder.decompress(packed, 2_000_000)
        if not decoder.eof or decoder.unused_data:
            return None
        data = json.loads(raw)
        rows = data[{'asks': 'rows', 'bids': 'orders'}[kind]]
        if not isinstance(rows, list) or len(rows) != size:
            return None
        by_id = {}
        for row in rows:
            if type(row) is not list or len(row) not in ((7,) if kind == 'asks' else (4, 5)):
                return None
            n, key, price = row[:3]
            if (type(n) is not int or type(price) is not int or not 0 < price < 10**9 or
                    type(key) is not str or len(key) != 32 or key in by_id):
                return None
            if kind == 'asks':
                if type(row[3]) not in (float, int) or not 0 <= row[3] <= 1:
                    return None
                if any(v is not None and type(v) is not int for v in row[4:6]):
                    return None
            else:
                if row[3] is not None and (type(row[3]) is not str or len(row[3]) != 32):
                    return None
                if len(row) == 5 and row[4] is not None and (type(row[4]) is not int or row[4] < 1):
                    return None
            by_id[key] = row
        return by_id
    except (TypeError, ValueError, KeyError, RecursionError, zlib.error):
        return None


def _health(db, span):
    """HTTP failure or a clock jump breaks the pair. Stream evidence is separate."""
    _, start, end = span
    last = None
    gap = False
    sql = 'SELECT ms,kind,value FROM health WHERE sid=? AND ms BETWEEN ? AND ? ORDER BY ms'
    for ts, kind, value in db.execute(sql, span):
        if kind in ('clock_gap', 'http_error', 'cooldown'):
            return None
        if kind in ('connecting', 'subscribed', 'disconnected', 'stream_disabled', 'lost', 'invalid'):
            gap = True
        elif kind == 'traffic':
            # A live subscription reports every 5s. No observed traffic,
            # or a missing report with some scheduling tolerance, is a gap.
            if not value or ts - (start if last is None else last) > 8_000:
                gap = True
            last = ts
    return gap or last is None or end - last > 8_000


def _materials(db, span, names, left, right, inputs=INPUTS):
    keep = {}
    for key, a in left.items():
        b = right.get(key)
        if (not b or a[0] != b[0] or a[3:6] != b[3:6] or names.get(a[0]) not in inputs
                or a[6] not in _DELIVERY or b[6] not in _DELIVERY):
            continue
        keep[key] = max(a[2], b[2])
    if keep:
        sql = ('SELECT item,n,kind,mills,wear,delivery,paint FROM tape '
               'WHERE sid=? AND ms BETWEEN ? AND ?')
        for item, n, kind, price, wear, delivery, paint in db.execute(sql, span):
            key = item.hex()
            if key not in keep:
                continue
            row = left[key]
            if (kind not in ('new', 'update') or n != row[0] or delivery not in _DELIVERY
                    or type(price) is not int or not 0 < price < 10**9
                    or (wear is not None and (not 0 <= wear <= 1
                        or struct.pack('f', wear) != struct.pack('f', row[3])))
                    or (paint is not None and row[4] is not None and paint != row[4])):
                del keep[key]
            else:
                keep[key] = max(keep[key], price)
            if not keep:
                break
    rows = [[names[left[key][0]], 'W', left[key][3], price / 1000]
            for key, price in keep.items()]
    return rows, list(keep)


def _depth(names, left, right, outputs=OUTPUTS):
    prices = {name: [] for name in outputs}
    buyers = {name: {} for name in outputs}
    for key, a in left.items():
        b = right.get(key)
        name, buyer = names.get(a[0]), a[3]
        if not b or name not in prices or a[0] != b[0] or buyer != b[3]:
            continue
        price = min(a[2], b[2])
        prices[name].append(price)
        if buyer is not None:
            group = buyers[name]
            group[buyer] = max(group.get(buyer, 0), price)

    def top(values):
        return [x / 1000 for x in sorted(values, reverse=True)[:5]]

    return ({n: top(p) for n, p in prices.items()},
            {n: top(group.values()) for n, group in buyers.items()})


def frames(path, since_ms=0, until_ms=None, stats=None, *, profile=None):
    """Yield USD frames in the closed interval of the *last* bid's end_ms.

    Counters count scans ending in that interval only. Read at most 180 s of
    preceding context so incremental calls can recover straddling pairs.
    Consume promptly or close the generator to release its WAL snapshot.
    The requested profile selects eligible names. On older databases a
    newly requested output without observations has no usable depth.
    """
    inputs = INPUTS if profile is None else frozenset(profile['inputs'])
    outputs = OUTPUTS if profile is None else tuple(profile['outputs'])
    if stats is None:
        stats = Counter()
    for k in ('scans', 'asks', 'bids', 'pairs', 'rejected'):
        stats.setdefault(k, 0)
    upper = 2**63-1 if until_ms is None else until_ms
    uri = Path(path).resolve().as_uri() + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True, timeout=4)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        if db.execute('PRAGMA user_version').fetchone()[0] != 316:
            raise UserError('只支持 3.16 采集库。')
        names = dict(db.execute('SELECT n,name FROM instrument'))
        recent = deque(maxlen=4)
        # seq is the recorder's append order. Never reorder an interrupted run
        # by wall clock, and never join across absent or filtered-out scans.
        query = ('SELECT seq,sid,start_ms,end_ms,kind,size,packed FROM scan '
                 'WHERE end_ms BETWEEN ? AND ? ORDER BY seq')
        for seq, sid, start, end, kind, size, blob in db.execute(query, (since_ms-_SPAN, upper)):
            recent.append(_SCAN(seq, sid, start, end, kind, _decode(kind, size, blob)))
            if end < since_ms:
                continue
            stats['scans'] += 1
            if kind in ('asks', 'bids'):
                stats[kind] += 1
            if kind != 'bids' or len(recent) != 4:
                continue
            a, b, c, d = recent
            span = (sid, a.start, end)
            valid = (a.seq + 3 == seq and a.start <= a.end <= b.start <= b.end
                     <= c.start <= c.end <= start <= end <= a.start + _SPAN
                     and all(s.sid == sid and s.kind == k and s.data is not None
                             for s, k in zip(recent, ('asks', 'bids', 'asks', 'bids'))))
            gap = _health(db, span) if valid else None
            if gap is None:
                stats['rejected'] += 1
                continue
            rows, keys = _materials(db, span, names, a.data, c.data, inputs)
            book, known = _depth(names, b.data, d.data, outputs)
            stats['pairs'] += 1
            yield dict(sid=sid, seq=seq, prev_seq=b.seq, start_ms=a.start, end_ms=end,
                       rows=rows, keys=keys, book=book, known=known, gap=gap)
