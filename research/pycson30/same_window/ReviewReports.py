"""Local one_*.json triage. No network, no database, no order identifiers."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

GOODS = [968397, 968438, 773774, 773764]
INDEX = 'pycson_observations.json'
ERRORS = (ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError, OverflowError)


def require(test):
    if not test:
        raise ValueError('incomplete evidence')


def number(x, low=0, high=100):
    require(type(x) is int and low <= x <= high)
    return x


def stamp(x):
    return number(x, 10**12, 10**13-1)


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def enrich(left):
    # Called after the last available decision. Only aggregate counters leave memory.
    out = []
    for p in left['pages']:
        rows = p['diagnostic']['rows']
        out.append(dict(goods=p['goods'], fees=dict(Counter(m['fee'] for m in p['paired'])),
                        uid=dict(Counter(r['uid_shape'] for r in rows))))
    return out


def histogram(counts, keys, total):
    require(type(counts) is dict and counts.keys() <= set(keys))
    require(sum(number(n) for n in counts.values()) == total)
    return counts


def sweep(a):
    pages = a['pages']
    require([p['goods'] for p in pages] == GOODS)
    t = []
    for p in pages:
        lo, hi, date = map(stamp, p['stamp'])
        require(lo <= hi <= lo+15000 and lo-3000 <= date <= hi+2000 and date%1000 == 0)
        require(not t or lo > t[-1][1])
        t.append([lo, hi, date])
    key = digest([sorted(zip(GOODS, t))])
    require(key == a['window_key'])
    return t


def summarize(first, extra):
    rows = []
    if extra is not None:
        require([p['goods'] for p in extra] == GOODS)
    fee_sum = Counter()
    for j, (p, s) in enumerate(zip(first['pages'], first['stages'], strict=True)):
        require(s['goods'] == p['goods'])
        n = number(s['rows'])
        valid = number(s['uid_valid'], 0, n)
        one = dict(goods=GOODS[j], stamp=p['stamp'], rows=n, unknown_id=n-valid,
                   unique_raw=number(s['unique_raw'], 0, valid),
                   conditioned=number(s['conditioned'], 0, n),
                   unknown_condition=number(s['unknown_condition'], 0, n),
                   positive_display=number(p['shown_positive'], 0, n),
                   unattributed=number(p['shown_unattributed'], 0, n),
                   uid=None, non_nominal=None)
        if extra is not None:
            q = extra[j]
            one['uid'] = histogram(q['uid'], ('missing','null','blank','type','invalid','valid'), n)
            require(one['uid'].get('valid',0) == valid)
            fee = histogram(q['fees'], ('nominal','zero','unknown','other'), n)
            fee_sum.update(fee)
            one['non_nominal'] = n-fee.get('nominal',0)
        rows.append(one)
    fees = first['fee_observations']
    require(type(fees) is dict and fees.keys() <= {'nominal','zero','unknown','other'})
    total = sum(r['rows'] for r in rows)
    require(sum(number(v,0,400) for v in fees.values()) == total)
    if extra is not None:
        require(fee_sum == Counter(fees))
    return rows, total-fees.get('nominal',0)


def paired_depth(d, end, a, b):
    e, r = d['exit_observation'], d['original_ten_check']
    clock = d['follow']['B_clock']
    start = stamp(clock['scan_start_ms'])
    require(start <= end <= a[0][0] and a[-1][1] < b[0][0] and b[-1][1] <= start+30000)
    require(clock['conservative_30s'] is True and clock['scan_end_ms'] == end and
            clock['last_response_ms'] == e['last_ms'] == b[-1][1] and
            e['span_ms'] == b[-1][1]-a[0][0] and e['clock']['compatible'] is True)
    require(max(z-y for x,y,z in a+b) <= min(z+999-x for x,y,z in a+b))
    require(number(d['paired_windows']) == 1 and d['material_count_possible'] is True and
            d['fee_scenario_only'] is True and d['material_check']['status'] == 'AB_clock_only')
    require(r['replacement_allowed'] is False and
            r['original_count'] == r['not_invalidated'] == 10 and stamp(r['through_ms']) >= b[-1][1])
    plan = d['first_decision']['pressure_example']
    require(plan['support_plan'] in ('8+2','9+1') and
            number(plan['gallery'],1,9)+number(plan['cs20'],1,9) == 10)
    require(len(r['reads']) == 2)
    for field in ('first','second'):
        require(e[field]['order_clock']['status']=='bounded')
    depths = []
    for read, audit in zip(r['reads'], (e['first'],e['second'])):
        require(audit['supply_pages'] == [True]*4 and all(v is True for v in audit['supply_pages']))
        depth = read['current_aligned']['identity']['aligned']['depth']
        require(len(depth) == 4)
        for n, screen, stage, p in zip(depth,audit['order_screen']['pages'],audit['stages'],audit['pages'],strict=True):
            s = screen['supply']
            require(screen['kind'] == 'keyed' and s['display_model_supported'] is True and
                    stage['goods'] == p['goods'])
            require(number(n) <= min(number(s['profile_ids']),number(s['positive_display']),
                                     number(stage['unique_raw']),number(p['shown_positive'])))
        depths.append(depth)
    if min(map(min,depths)) >= 5:
        require(r['recheck_basis']=='aligned_now' and d['first_decision']['basis']=='aligned_now')
    return depths


def inspect(d):
    end = stamp(d['material_end'])
    e = d['exit_observation']
    require(d['format']=='pycson.ten.1' and d.get('synthetic',False) is False and
            d['execution_verified'] is False and e['goods']==GOODS)
    a = sweep(e['first'])
    key = e['first']['window_key']
    require(e['window_key']==key==d.get('primary_sample_key',key))
    require(end <= a[0][0] == e['start_ms'] and a[-1][1] <= end+30000)
    rows, gap = summarize(e['first'], d.get('first_counters'))
    out = dict(material_end_ms=end, pages=rows, non_nominal_rows=gap,
               status='first_only', paired_depth=None)
    if max(z-y for x,y,z in a)>min(z+999-x for x,y,z in a):
        out['status']='insufficient'
        return out
    qty = d.get('quantity_check',{})
    trace = qty.get('pages',[])
    if len(trace)==4 and all(q.get('goods')==g and q.get('status')=='matched'
                             for q,g in zip(trace,GOODS)):
        for row,q in zip(rows,trace):
            row['zero_supply'] = number(q['zero'],0,row['rows'])
    if e.get('second') is not None:
        out['status'] = 'insufficient'
        try:
            b = sweep(e['second'])
            depth = paired_depth(d,end,a,b)
            out.update(paired_depth=depth,status='paired_display' if min(map(min,depth))>=5 else 'below_five')
            out['refresh_proven'] = False
            out['fees_settled'] = False
            out['remaining_verified'] = False
        except ERRORS:
            pass
    return out


def interval(d):
    end = stamp(d['material_end'])
    lo, hi = end, end
    chain = d.get('follow') or {}
    if chain.get('B_clock'):
        lo = min(lo,stamp(chain['B_clock']['scan_start_ms']))
    e = d.get('exit_observation') or {}
    if e:
        hi = max(hi,stamp(e['last_ms']))
        for audit in (e.get('first'),e.get('second')):
            if audit:
                for page in audit['pages']:
                    lo = min(lo,stamp(page['stamp'][0]))
                    hi = max(hi,stamp(page['stamp'][1]))
    for step in chain.get('steps',[]):
        hi = max(hi,stamp(step['scan_end_ms']))
        if step.get('exit_audit'):
            hi = max(hi,stamp(step['exit_audit']['pages'][-1]['stamp'][1]))
    require(hi-lo <= 600000)
    return lo,hi


def unique(pairs):
    d = dict(pairs)
    require(len(d)==len(pairs))
    return d


def scan(folder):
    files = sorted(folder.glob('one_*.json'))
    counts = Counter()
    records = {}
    for path in files:
        try:
            require(not path.is_symlink() and path.is_file() and path.stat().st_size <= 16*1024*1024)
            d = json.loads(path.read_bytes(),object_pairs_hook=unique)
            fingerprint = digest(d)
            if fingerprint in records:
                counts['copies'] += 1
                continue
            lo, hi = interval(d)
            try:
                row = inspect(d)
            except ERRORS:
                row = dict(status='partial' if 'exit_observation' not in d else 'insufficient')
            records[fingerprint] = (lo,hi,row)
        except ERRORS + (OSError,):
            counts['unreadable'] += 1
    groups = []
    for lo,hi,row in sorted(records.values(),key=lambda x:x[:2]):
        if groups and lo <= groups[-1][1]:
            groups[-1][1] = max(hi,groups[-1][1])
            groups[-1][2].append(row)
        else:
            groups.append([lo,hi,[row]])
    windows = []
    for lo,hi,rows in groups:
        # Never select a successful version or combine evidence across overlapping chains.
        status = rows[0]['status'] if len(rows)==1 else 'overlap'
        counts[status] += 1
        windows.append(dict(interval_ms=[lo,hi],status=status,observations=rows))
    return dict(format='pycson.reports.1',files=len(files),counts=dict(counts),
                windows=windows,source_verified=False,execution_verified=False,confirmed_furnaces=0)


def update(folder):
    folder = Path(folder)
    require(folder.is_dir())
    target = folder/INDEX
    result = scan(folder)
    prior = []
    if target.exists():
        old = json.loads(target.read_bytes())
        require(old['format']==result['format'])
        for x,y in old['seen_ms']:
            require(stamp(x)<=stamp(y))
            prior.append([x,y])
    fresh = cursor = 0
    spans = []
    for w in result['windows']:
        x,y = w['interval_ms']
        while cursor<len(prior) and prior[cursor][1]<x:
            cursor += 1
        w['new_interval'] = cursor==len(prior) or prior[cursor][0]>y
        fresh += int(w['new_interval'])
        spans.append([x,y])
    merged = []
    for a,b in sorted(prior+spans):
        if merged and a<=merged[-1][1]:
            merged[-1][1] = max(b,merged[-1][1])
        else:
            merged.append([a,b])
    result.update(seen_ms=merged,new_intervals=fresh,
                  new_paired_display=sum(w['new_interval'] and w['status']=='paired_display'
                                         for w in result['windows']))
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as f:
        f.write(json.dumps(result,ensure_ascii=False,indent=2).encode())
    os.replace(f.name,target)
    return result


def message(r):
    c = r['counts']
    note = ''
    if r['windows'] and r['windows'][-1]['status'] != 'overlap':
        last = r['windows'][-1]['observations'][0]
        if last.get('paired_depth'):
            note += '\n最近一组两遍各产物账号数 ' + str(last['paired_depth'])
        if last.get('pages'):
            gaps = [p['non_nominal'] for p in last['pages']]
            note += '\n首遍各产物费用不符或未知的行数 ' + (str(gaps) if None not in gaps else
                '无法逐品定位，合计 ' + str(last['non_nominal_rows']))
    return (f"本目录报告 {r['files']} 份，新时间段 {r['new_intervals']} 个。"
            f" 其中两遍显示深度达标 {r['new_paired_display']} 个。当前目录两遍四品均有五个账号的显示深度记录 {c.get('paired_display',0)} 个，"
            f"不足五个账号 {c.get('below_five',0)} 个，首遍或部分页 {c.get('first_only',0)+c.get('partial',0)} 个，"
            f"证据不足 {c.get('insufficient',0)} 个，重复副本 {c.get('copies',0)} 份，"
            f"重叠待核 {c.get('overlap',0)} 组，无法读取 {c.get('unreadable',0)} 份。"
            "未验证来源、实收或解锁时价格。"+note)


if __name__ == '__main__':
    if len(sys.argv)>1:
        print(message(update(sys.argv[1])))
    else:
        import tkinter as tk
        from tkinter import filedialog, messagebox
        root = tk.Tk()
        root.withdraw()
        path = Path(__file__).resolve().parent/'Reports'
        if not path.is_dir():
            path = filedialog.askdirectory(title='选择已有的 same_window/Reports')
        if path:
            try:
                messagebox.showinfo('PYCSON',message(update(path))+'\n'+INDEX)
            except ERRORS + (OSError,):
                messagebox.showerror('PYCSON','未能生成索引，请检查目录权限和已有索引。')
