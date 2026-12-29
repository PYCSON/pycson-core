"""Read committed Market316 scans. Pass a snapshot from cue.read(path).

Intervals are HTTP scan intervals, never order creation or execution times.
Rows and aliases are private to the local caller. Export aggregate counts only.
Adjacent sliding windows reuse scans and are not independent observations.
Legacy buyer tokens are opaque strings, not proof of stable account IDs.
"""
from functools import lru_cache
import json
import zlib

import join
import verify as v

OUTPUTS = tuple('StatTrak™ ' + title + ' (Field-Tested)' for title in (
    'Glock-18 | Gold Toof', 'M4A1-S | Vaporwave', 'AWP | Wildfire', 'FAMAS | Commemoration'))
_BAD = (ValueError, TypeError, IndexError, KeyError, OverflowError, zlib.error, RecursionError)


def _health(db, sid, start, end):
    last, signal = start, False
    for t, kind, value in db.execute(
            'SELECT ms,kind,value FROM health WHERE sid=? AND ms BETWEEN ? AND ? ORDER BY ms,seq',
            (sid, start, end)):
        if kind in join.BAD:
            return 'health_gap'
        if kind == 'traffic':
            if type(value) is not int or value <= 0 or t-last > 8000:
                return 'traffic_gap'
            last, signal = t, True
    if not signal or end-last > 8000:
        return 'traffic_gap'
    return None


def _asks(rows, names):
    lots = []
    for r in rows.values():
        shape = join.shape(r, names)
        if not shape:
            continue
        family, _, skin, bits = shape
        lots.append(dict(key=r[1], family=family, name=names[r[0]], mills=r[2],
                         wear=str(r[3]), bucket=(skin, bits), paint=r[4], seed=r[5]))
    return lots


def _trace(meta):
    """3.27 all-product totals. This never grants buyer or timing eligibility."""
    if 'buyer_trace327' not in meta:
        return 'missing', None
    try:
        import buyer327
    except ImportError:
        return 'unavailable', None
    try:
        data = meta['buyer_trace327']
        if type(data) is not dict:
            return 'invalid', None
        c = buyer327.checked(data, meta['orders'])
        # Also enforce the eligibility identities from buyer327.trace on read.
        if (sum(c['eligible_'+tag] for tag in buyer327.SHAPES) != c['eligible']
                or any(c['eligible_'+tag] > c['by_'+tag] for tag in buyer327.SHAPES)
                or c['eligible_null'] + c['eligible_string'] != c['eligible']
                or not 0 <= c['eligible_string'] - c['identified'] <= c['trimmed']):
            return 'invalid', None
    except _BAD:
        return 'invalid', None
    return 'ok', c


def _bids(rows, names, packed):
    # Both writers retain order aliases, a nullable buyer token and
    # remaining quantity. The older four-field form has no quantity proof.
    books = [[] for _ in OUTPUTS]
    bad_buyer = bad_qty = exhausted = 0
    for r in rows.values():
        name = names[r[0]]
        if name not in OUTPUTS:
            continue
        buyer = r[3]
        if buyer is not None and (not v.alias(buyer) or buyer == '0'*32):
            buyer = None
            bad_buyer += 1
        remaining = r[4] if len(r) == 5 else None
        if type(remaining) is int and remaining <= 0:
            exhausted += 1
            continue
        if remaining is not None and not v.number(remaining):
            remaining = None
            bad_qty += 1
        books[OUTPUTS.index(name)].append(dict(buyer=buyer, mills=r[2], remaining=remaining))
    for book in books:
        book.sort(key=lambda x: -x['mills'])
    # read_frame has already checked the decompression bound and uniqueness.
    meta = json.loads(zlib.decompressobj().decompress(packed, 2_000_000))
    trace_status, trace = _trace(meta)
    codes = {name:str(n) for n, name in names.items()}
    truncated = meta.get('truncated', {})
    capped = [truncated.get(codes.get(name)) if isinstance(truncated, dict) else None for name in OUTPUTS]
    report = dict(orders=list(map(len, books)), identified=[], distinct=[], remaining_known=[],
                  trace_status=trace_status, buyer_trace327=trace, has_focus='wax_window' in meta,
                  distinct_with_quantity=[], malformed_buyer=bad_buyer, malformed_quantity=bad_qty,
                  exhausted=exhausted, truncated=[bool(x) if type(x) in (bool,int) and x in (0,1) else None for x in capped])
    for book in books:
        ids = [r['buyer'] for r in book if r['buyer'] is not None]
        report['identified'].append(len(ids))
        report['distinct'].append(len(set(ids)))
        report['remaining_known'].append(sum(r['remaining'] is not None for r in book))
        report['distinct_with_quantity'].append(len({r['buyer'] for r in book
             if r['buyer'] is not None and r['remaining'] is not None}))
    return books, report


def frames(db, since_ms, end_ms):
    """Yield each B once, including partial windows. Never seek replacement C/D.

    A and B are continuous asks linked by a committed bids scan. Missing
    observation is None. An observed book without rows has four empty lists.
    within_30s uses the entire ask start to bid finish, not the idle gap.
    has_focus only signals metadata presence. For actual typed validation use
    observer.waxscan.Track. buyer_trace327 covers ALL titles, not the four
    selected ones. Summing symbols counts per-sheet tokens, not unique owners.
    """
    if db.execute('PRAGMA user_version').fetchone()[0] != 316:
        raise ValueError('wrong_schema')
    names = dict(db.execute('SELECT n,name FROM instrument'))

    @lru_cache(8)
    def scan(seq):
        hit = db.execute('SELECT sid,start_ms,end_ms,kind,size,packed FROM scan WHERE seq=?',
                         (seq,)).fetchone()
        if not hit:
            return None
        sid, start, end, kind, size, packed = hit
        if type(start) is not int or type(end) is not int or start > end or kind not in ('asks', 'bids'):
            return 'invalid_scan'
        if end > end_ms:
            return None
        try:
            rows = join.read_frame(kind, size, packed)
            if any(r[0] not in names for r in rows.values()):
                return 'unknown_instrument'
            body = _asks(rows, names) if kind == 'asks' else _bids(rows, names, packed)
        except _BAD:
            return 'invalid_payload'
        return sid, start, end, kind, size, body

    def failure(row, sid, kind, earliest):
        if row is None:
            return 'unobserved'
        if isinstance(row, str):
            return row
        if row[0] != sid:
            return 'session_changed'
        if row[3] != kind:
            return 'sequence_gap'
        if row[1] < earliest:
            return 'clock_overlap'
        if kind == 'asks' and not row[4]:
            return 'empty_asks'
        return None

    for seq, sid in db.execute("SELECT seq,sid FROM scan WHERE kind='asks' AND end_ms>? AND end_ms<=? ORDER BY seq",
                               (since_ms, end_ms)):
        a, middle, b = [scan(i) for i in (seq-2,seq-1,seq)]
        if (failure(a,sid,'asks',0) or failure(middle,sid,'bids',a[2]) or
            failure(b,sid,'asks',middle[2]) or b[2] <= a[2] or b[2]-a[1] > 150000 or
            _health(db,sid,a[1],b[2])):
            continue
        asks, raw = [[r.copy() for r in a[5]], None, None, None], [None]*3
        times, stages = [a[2],None,None,None], []
        blocked = False
        last = middle[2]
        for i, label in enumerate('BCD'):
            stage = dict(stage=label,status='unobserved',ask_start_ms=None,ask_end_ms=None,
                         trace_status='unobserved',buyer_trace327=None,has_focus=None,
                         bid_start_ms=None,bid_end_ms=None,span_ms=None,gap_ms=None,
                         within_30s=False,orders=None,identified=None,distinct=None,
                         remaining_known=None,distinct_with_quantity=None)
            stages.append(stage)
            if blocked:
                stage['status']='previous_gap'
                continue
            q = scan(seq+2*i)
            reason = failure(q,sid,'asks',last)
            if not reason and i and not 0 < q[2]-times[i] <= 85000:
                reason = 'late_scan'
            if not reason and i:
                reason = _health(db,sid,a[1],q[2])
            if reason:
                stage['status']=reason
                blocked=True
                continue
            times[i+1]=q[2]
            asks[i+1]=[r.copy() for r in q[5]]
            stage.update(ask_start_ms=q[1],ask_end_ms=q[2],ask_rows=q[4],usable_asks=len(q[5]))
            bid = scan(seq+2*i+1)
            reason = failure(bid,sid,'bids',q[2])
            if not reason:
                books, info = bid[5]
                stage.update(bid_start_ms=bid[1],bid_end_ms=bid[2],span_ms=bid[2]-q[1],
                             gap_ms=bid[1]-q[2],bid_rows=bid[4],
                             **{k:v.copy() if isinstance(v,(list,dict)) else v for k,v in info.items()})
                reason = _health(db,sid,a[1],bid[2])
            if reason:
                stage['status']=reason
                blocked=True
                continue
            last=bid[2]
            raw[i]=[[r.copy() for r in book] for book in books]
            stage.update(status='ok' if stage['span_ms']<=30000 else 'over_30s',
                         within_30s=stage['span_ms']<=30000)
        seen = [s for s,r in zip(stages,raw) if r is not None]
        traced = [s for s in seen if s['trace_status']=='ok']
        totals = ({k:sum(s['buyer_trace327'][k] for s in traced)
                   for k in traced[0]['buyer_trace327']} if traced else None)
        counts = dict(stages=stages,sheets=len(seen),
                      trace_sheets=len(traced), trace_labels=[s['stage'] for s in traced],
                      buyer_trace327=totals,trace_scope='all_titles_per_scan_sum',
                      focus_sheets=sum(s['has_focus'] for s in seen),
                      raw_buyer_basis='opaque_stored_tokens_only',
                      within_30s=sum(s['within_30s'] for s in stages),
                      orders=sum(sum(map(len,r)) for r in raw if r is not None),
                      gaps=[s['stage']+'_'+s['status'] for s in stages if s['status'] not in ('ok','over_30s')],
                      execution_verified=False)
        yield dict(sid=sid, seq=seq, a=times[0], b=times[1], c=times[2], d=times[3],
                   b_start=b[1], b_end=b[2], asks=asks, raw=raw, counts=counts)
