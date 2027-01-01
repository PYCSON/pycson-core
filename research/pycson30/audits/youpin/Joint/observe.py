"""One public, anonymous browser observation. No order submission or API replay."""
import argparse
import asyncio
from collections import Counter
from fractions import Fraction as F
import json
import math
from itertools import combinations
from pathlib import Path
import time

if __package__:
    from .rank_limit import evaluate
else:
    from rank_limit import evaluate

HERE = Path(__file__).resolve().parent
WAX = ['https://waxpeer.com/'+s+'/item' for s in (
    'stattrak-aug-death-by-puppy-field-tested', 'stattrak-ump-45-neo-noir-well-worn')]
UU = ['https://www.youpin898.com/market/goods-list?gameId=730&listType=20&templateId='+s
      for s in ('109917', '109937', '50146', '2137')]
PC = 'https://api.youpin898.com/api/youpin/bff/trade/purchase/order/getTemplatePurchaseOrderListPC'
WAX_JS = (HERE/'wax.js').read_text(encoding='utf8')
TABLE = (HERE.parent/'Panel/display.js').read_text(encoding='utf8').split('const Display=')[0]
LOCAL = '\n'.join((HERE.parent/'Panel'/f).read_text(encoding='utf8')
                  for f in ('audit.js', 'display.js', 'pc.js', 'four.js')) + '\n' + (HERE/'local.js').read_text(encoding='utf8')


def now():
    return time.time_ns()//1000000


class Stop(Exception):
    pass


def check(condition, reason):
    if not condition:
        raise Stop(reason)


def anchor(books, saved=None):
    ids = [r[0] for book in books for r in book]
    check(len(ids) == len(set(ids)), 'duplicate_listing')
    result = []
    for i, n in enumerate((2, 6)):
        counts = Counter(row[1] for row in books[i])
        valid = sorted((r for r in books[i] if r[3] and counts[r[1]] == 1), key=lambda r:r[1])
        # Never select a substitute, even if cheaper.
        if saved is None:
            check(len(valid) >= n, 'short_anchor')
            result.append(valid[:n])
        else:
            result.append([r for r in saved[i] if r in valid])
    return result


def outer(pins):
    # Conditional relaxation only: +/- one unit of displayed wear. Both missing
    # items may take any normalized wear between minimum allowed and 1.
    def total(delta):
        return sum(F(max(w+delta, (1500,3800)[i]), (4000,10000)[i])
                   for i, rows in enumerate(pins) for _,w,*_ in rows)
    return (total(-1)+2*F(3,8))/10, (total(1)+2)/10


def clip(bands, pins):
    lo, hi = outer(pins)
    out = []
    for a,b in bands:
        x,y = max(F(*a),lo),min(F(*b),hi)
        if x < y:
            out.append([str(x),str(y)])
    return out


def supplements(history, pins, purchases=None):
    """First-read pairs only. Preserve listing, price, wear, and delivery on both rechecks."""
    pinned = {r[0] for rows in pins for r in rows}
    keep = []
    for i in range(2):
        common = None
        for read in history:
            counts = Counter(r[1] for r in read[i])
            valid = {tuple(r) for r in read[i] if r[3] and counts[r[1]] == 1 and r[0] not in pinned}
            common = valid if common is None else common & valid
        keep.extend((i, r[1], r[2]) for r in sorted(common))
    n = len(keep)
    report = dict(retained_extras=n, pairs=n*(n-1)//2)
    if report['pairs'] > 512:
        return dict(report, status='too_many_pairs'), None
    base = [(i, r[1], r[2]) for i, rows in enumerate(pins) for r in rows]
    targets = []
    for pair in combinations(keep, 2):
        # Normalized mean in units of 1/200000. Enclose +/- one display tick.
        ten = base + list(pair)
        endpoints = [[sum((w+sign)*(5,2)[i] for i,w,_ in ten), 200000] for sign in (-1,1)]
        targets.append(endpoints)
        if purchases is not None:
            purchases.append((sum(i for i,_,_ in ten), sum(p for _,_,p in ten)))
    return dict(report, status='evaluated' if targets else 'no_pair'), targets


def sequence(phases, begin):
    last = begin
    for phase, n in zip(phases, (2,4,2,4,2)):
        check(len(phase)==n and all(last < a <= b for a,b in phase), 'stage_overlap')
        last = max(b for a,b in phase)
        check(last-begin <= 30000, 'outside_30s')


async def navigate(page, url):
    response = await (page.reload(wait_until='domcontentloaded') if page.url == url else
                      page.goto(url, wait_until='domcontentloaded'))
    check(response and response.status == 200 and response.url == page.url == url, 'navigation')
    check(not await page.locator('iframe[src*="captcha" i]:visible, input[type=password]:visible').count(),
          'access_prompt')


async def material(page, i):
    await navigate(page, WAX[i])
    handle = await page.wait_for_function(WAX_JS, arg=i, polling=80, timeout=6000)
    data = await handle.json_value()
    return [data['origin'],now()], validate_rows(data,page,i)


def validate_rows(data,page,i):
    check(isinstance(data,dict) and type(data.get('rows')) is list,'material_shape')
    rows = data['rows']
    check(page.url==WAX[i] and len(rows)<=200 and all(
        len(r)==4 and type(r[0]) is str and r[0].isascii() and r[0].isdigit()
        and 1<=len(r[0])<=25 and type(r[1]) is int and (1500,3800)[i]<=r[1]<(3800,4500)[i]
        and type(r[2]) is int and 0<r[2]<100000000 and type(r[3]) is bool
        for r in rows), 'material_shape')
    return rows


async def watch_frame(page,i,origin):
    # Read the same document locally. No navigation or resubmission of listing identifiers.
    data = await page.evaluate(WAX_JS,i)
    check(data and data.get('origin')==origin,'material_document_changed')
    return validate_rows(data,page,i)


async def watched(pages,pins,history,out,opening,operation):
    """Surround a whole wave, including waits for the network and between reads."""
    origins = [a for a,_ in opening]
    report = dict(samples=[], max_gap_ms=0, completed=False)
    out.setdefault('material_watch',[]).append(report)
    check(len(pages)==len(origins)==2,'watch_pages')

    async def sample():
        a=now()
        books=await parallel(watch_frame(page,i,origins[i]) for i,page in enumerate(pages))
        b=now()
        samples=report['samples']
        # Each page was read somewhere within [a,b]. Bound the largest possible gap.
        previous=samples[-1][0] if samples else a
        check(a >= (samples[-1][1] if samples else a) and b>=a,'clock_step')
        report['max_gap_ms']=max(report['max_gap_ms'],b-previous)
        counts=list(map(len,anchor(books,pins)))
        samples.append([a,b,*counts])
        check(counts==[2,6],'originals_interrupted')
        check(report['max_gap_ms']<=1000,'watch_gap')
        # Apply the extra checks to supplements too, including wear collisions.
        history.append(books)

    await sample()
    await asyncio.sleep(.005)
    start=now()
    check(start>report['samples'][-1][1],'watch_overlap')
    task=asyncio.create_task(operation())
    try:
        while True:
            done,_=await asyncio.wait([task],timeout=.2)
            if done:
                result=task.result()
                break
            await sample()
        end=now()
        await asyncio.sleep(.005)
        await sample()
        check(report['samples'][-1][0]>end>=start,'watch_overlap')
        report.update(wave_ms=[start,end],completed=True)
        return result
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task,return_exceptions=True)


async def book(page, i, local, begin):
    # A new page per read prevents late events crossing into another round.
    matches = []
    def observe(request):
        if request.method == 'POST' and request.url == PC:
            matches.append(request)
    page.on('request', observe)
    async with page.expect_response(lambda r:r.url==PC and r.request.method=='POST', timeout=15000) as event:
        await navigate(page, UU[i])
    rsp = await event.value
    check(rsp.status==200 and not rsp.from_service_worker and
          rsp.headers.get('content-type','').split(';')[0].lower()=='application/json', 'access_or_format')
    req = rsp.request
    check(req.frame==page.main_frame and not req.redirected_from, 'request_origin')
    payload = await rsp.body()
    await rsp.finished()
    check(len(payload)<=524288 and req.post_data and len(req.post_data)<8192, 'unbound_body')
    tm = req.timing
    check(tm['responseEnd'] >= 0 and tm['startTime']>0, 'missing_time')
    clock = dict(startedDateTime=math.floor(tm['startTime']), time=math.ceil(tm['responseEnd'])+1,
                 response=dict(headers=[h for h in await rsp.headers_array()
                                        if h['name'].lower() in ('age','date')]))
    handle = await page.wait_for_function('i=>{'+TABLE+'\nreturn monumentTable(i,true)}',
                                          arg=i, polling=80, timeout=2800)
    table = await handle.json_value()
    at = now()
    check(len(matches)==1 and matches[0]==req and page.url==UU[i], 'ambiguous_request')
    request = dict(method='POST',url=PC,postData=dict(text=req.post_data))
    summary = await local.evaluate('x=>accept(x)', dict(i=i,request=request,body=payload.decode('utf8'),
                                   clock=clock,table=table,at=at,begin=begin))
    return [table['origin'],at],summary


async def parallel(tasks):
    group = [asyncio.create_task(t) for t in tasks]
    try:
        return await asyncio.gather(*group)
    finally:
        for t in group:
            t.cancel()
        await asyncio.gather(*group,return_exceptions=True)


async def once(browser, context, *, debug_fixture=False):
    out = dict(format='eight_four_1', stages=[], checks=[], reads=[], verified_buyers=0,
               eligible_windows=0, locked=False, ev=None, fees_verified=False)
    isolated = await browser.new_context(offline=True)
    try:
        local = await isolated.new_page()
        await local.add_script_tag(content=LOCAL)
        mats = [await context.new_page() for _ in WAX]
        exits = [[await context.new_page() for _ in UU] for _ in range(2)]
        begin = out['begin'] = now()
        mono = time.monotonic()
        pins = None
        history = []
        async def run():
            nonlocal pins
            for j in range(5):
                await asyncio.sleep(0.025)
                if j%2:
                    async def wave():
                        return await parallel(book(p,i,local,begin) for i,p in enumerate(exits[j//2]))
                    results = await watched(mats,pins,history,out,out['stages'][-1],wave)
                    before,*_,after=out['material_watch'][-1]['samples']
                    check(all(before[1]<a<=b<after[0] for (a,b),_ in results),'watch_overlap')
                else:
                    results = await parallel(material(p,i) for i,p in enumerate(mats))
                out['stages'].append([r[0] for r in results])
                values = [r[1] for r in results]
                if j%2:
                    out['reads'].append(values)
                    check(not any(r['filtered_or_extra'] for r in values), 'filtered_or_extra')
                    check(all(r['clock'] for r in values), 'unbound')
                    check(all(r['match']=='matched' for r in values), 'display_unbound')
                    await parallel(p.close() for p in exits[j//2])
                else:
                    seen = anchor(values,pins)
                    history.append(values)
                    out['checks'].append(list(map(len,seen)))
                    check(list(map(len,seen))==[2,6], 'originals_changed')
                    if pins is None:
                        pins = seen
                sequence(out['stages'],begin)
                check(abs((time.monotonic()-mono)*1000-(now()-begin)) < 100, 'clock_step')
            purchases = []
            report, targets = supplements(history, pins, purchases)
            audit = await local.evaluate('b=>finishBatch(b)', dict(begin=begin, targets=targets))
            ranks = audit.pop('pendingRanks', None)
            alternatives = [
                ('grouped', audit.pop('pendingGroups', None), 'repeat_accounts_group_only_zero_exit_fees'),
                ('with_ties', audit.pop('pendingTies', None), 'conditional_tied_label_join_only_zero_exit_fees'),
                ('with_decrease', audit.pop('pendingSensitivity', None),
                 'hypothetical_reconciled_decrease_included_zero_exit_fees')]
            out['four'] = audit
            check('unique' in audit, audit['status'])
            out['ten'] = report
            if targets is not None:
                check('ten' in audit, 'missing_ten_counts')
                report.update(audit.pop('ten'))
                check(ranks is not None, 'missing_ranks')
                limits = evaluate(purchases, ranks)
                check(limits['supported_pairs'] == report['unique']['joint_support'], 'rank_mismatch')
                report['rank_limit'] = limits
                grouped = alternatives[0][1]
                for mode, sensitivity, scope in alternatives:
                    check(sensitivity is not None, 'missing_sensitivity')
                    alt = evaluate(purchases, sensitivity)
                    alt['scope'] = scope
                    check(alt['supported_pairs'] == report[mode]['joint_support']
                          >= limits['supported_pairs'], 'sensitivity_mismatch')
                    check(all(b is not None for a, b in zip(ranks, sensitivity) if a is not None),
                          'lost_stable_pair')
                    if mode == 'with_ties':
                        # Check the SAME ten and seats, not just aggregate counts.
                        check(all(g is not None and all(v <= cap for row, upper in zip(t, g)
                                                       for v, cap in zip(row, upper))
                                  for t, g in zip(sensitivity, grouped) if t is not None), 'tie_overflow')
                    report[mode].update(
                        extra_pairs=alt['supported_pairs']-limits['supported_pairs'],
                        repriced_pairs=sum(a is not None and a != b for a, b in zip(ranks, sensitivity)),
                        rank_limit=alt)
            out['outer_unique'] = clip(audit['unique'],pins)
            out['outer_grouped'] = clip(audit['grouped'],pins)
            if not out['outer_grouped']:
                out['status'] = 'no_numeric_overlap'
            elif targets is None:
                out['status'] = 'too_many_pairs'
            elif not targets:
                out['status'] = 'no_retained_pair'
            elif report['unique']['joint_support']:
                out['status'] = 'conditional_candidates'
            elif report['grouped']['joint_support']:
                out['status'] = 'ties_only'
            else:
                out['status'] = 'no_whole_order_support'
        await asyncio.wait_for(run(),30)
    except Stop as exc:
        out['status'] = str(exc)
    except asyncio.TimeoutError:
        out['status'] = 'outside_30s'
    except Exception as exc:
        if debug_fixture:
            raise
        # Never serialize exception text, responses, URLs with identifiers or credentials.
        out['status'] = 'page_timeout' if type(exc).__name__=='TimeoutError' else 'unsupported'
    finally:
        await isolated.close()
    return out


async def main(channel):
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(channel=channel,headless=False)
        try:
            ctx = await browser.new_context(accept_downloads=False,viewport={'width':1440,'height':940})
            data = await once(browser,ctx)
        finally:
            await browser.close()
    dest = HERE/('eight_four_'+str(time.time_ns())+'.json')
    with dest.open('x',encoding='utf8') as f:
        json.dump(data,f,indent=2)
    print(data['status'],dest.name)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--browser',choices=['msedge','chrome','chromium'],default='msedge')
    try:
        asyncio.run(main(parser.parse_args().browser))
    except Exception:
        raise SystemExit('Browser unavailable. Check local Python, Playwright and browser installation.')
