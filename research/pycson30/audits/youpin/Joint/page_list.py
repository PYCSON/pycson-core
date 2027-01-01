"""One anonymous first-page test. The two reads never constitute two samples."""
import argparse
import asyncio
from collections import Counter
from email.utils import format_datetime, parsedate_to_datetime
from fractions import Fraction as F
from http.client import HTTPSConnection
import json
import re
import time

if __package__:
    from . import observe as obs
else:
    import observe as obs

HOST = 'api.youpin898.com'
PATH = '/api/youpin/bff/trade/purchase/order/getTemplatePurchaseOrderPageList'
IDS = (109917, 109937, 50146, 2137)
NAMES = tuple(a+'（StatTrak™） | '+b+' (久经沙场)' for a, b in zip(
    ('格洛克 18 型','M4A1消音版','AWP','法玛斯'), ('大金牙','蒸汽波','野火','纪念碑')))
HASH = tuple('StatTrak™ '+x+' (Field-Tested)' for x in
             ('Glock-18 | Gold Toof','M4A1-S | Vaporwave','AWP | Wildfire','FAMAS | Commemoration'))
FLOATS = ((0,730496),(0,597321),(10000,690000),(0,500000))
check = obs.check


def fetch(i):
    """Fixed list query only. No shared session, credentials, redirects or retries."""
    body = json.dumps(dict(pageIndex=1, pageSize=100, showMaxPriceFlag=False, templateId=IDS[i]))
    con = HTTPSConnection(HOST, timeout=5)
    try:
        con.request('POST', PATH, body, {'Content-Type':'application/json', 'Accept':'application/json'})
        with con.getresponse() as r:
            check(r.status == 200, 'access_or_http')
            check(r.headers.get_content_type() == 'application/json', 'non_json')
            check(r.headers.get_all('Age', []) in ([], ['0']) and
                  'hit' not in r.headers.get('X-Cache','').lower() and
                  r.headers.get('CF-Cache-Status','').lower() not in ('hit','stale','updating'),
                  'cached')
            dates = r.headers.get_all('Date', [])
            check(len(dates) == 1, 'date_missing')
            raw = r.read(524289)
            check(len(raw) <= 524288, 'size')
            return dates[0], raw
    finally:
        con.close()


def distinct(pairs):
    check(len(pairs) == len(dict(pairs)), 'duplicate_field')
    return dict(pairs)


def number(x, places=0):
    if type(x) not in (int,str):
        return None
    if not re.fullmatch(r'(0|[1-9][0-9]{0,24})'+(rf'(?:\.[0-9]{{1,{places}}})?' if places else ''), str(x)):
        return None
    return int(F(x)*10**places)


def shape(r, k):
    if k not in r:
        return 'missing'
    if r[k] is None or isinstance(r[k], str) and not r[k].strip():
        return 'empty'
    return 'numeric' if number(r[k]) else 'other'


def volume(r):
    q = number(r.get('surplusQuantity'))
    if not q or q > 999 or any(k in r for k in (
            'remainingQuantity','remainingCount','remainNum','remainingNum','surplusNum','residueNum','quantity')):
        return False
    n, d = (number(r.get(k)) for k in ('purchaseNum','supplyQuantity'))
    if 'purchaseNum' in r and (n is None or not q <= n <= 999):
        return False
    if 'supplyQuantity' in r and (d is None or d+q > 999 or (n is not None and d+q != n)):
        return False
    return True


def wear_state(r):
    # Uninterpreted text, state or additional constraints must not enable numeric support.
    understood = {'userId','purchaseNo','purchasePrice','surplusQuantity','purchaseNum','supplyQuantity',
                  'commodityName','commodityTemplateId','templateId','marketHashName','market_hash_name',
                  'userName','autoReceived','isRankFirst','minAbrade','maxAbrade','fadeText','abradeText'}
    if set(r)-understood:
        return 'extra_fields',None
    if any(k in r and r[k] not in (None,'') for k in
           ('abradeText','fadeText')):
        return 'text_terms',None
    if 'minAbrade' not in r or 'maxAbrade' not in r:
        return 'missing',None
    lo, hi = (number(r.get(k),9) for k in ('minAbrade','maxAbrade'))
    if lo is not None and hi is not None and 0 <= lo < hi <= 10**9:
        a,b = max(150000000,lo)+500000, min(380000000,hi)-500000
        if a<b:
            return 'numeric',(a,b)
    return 'invalid_or_outside',None


def usable_id(r, uid):
    return all(k not in r or number(r[k])==uid for k in
               ('buyerId','buyerUserId','purchaseUserId','user_id','buyer_id'))


def decode(i, raw):
    # Decimal lexemes remain exact. Explicitly keyed tuples stay in process memory.
    data = json.loads(raw.decode('utf8'), object_pairs_hook=distinct, parse_float=str,
                      parse_constant=lambda _:check(False,'nonfinite'))
    check(type(data) is dict and type(data.get('code')) is int and data['code']==0
          and data.get('success') is not False and not data.get('error'), 'platform_or_access')
    box = data.get('data')
    check(type(box) is dict and not {'response','purchaseOrderResponseList'}.intersection(box), 'unknown_shape')
    rows = box.get('responseList')
    check(type(rows) is list and len(rows)<=100, 'unknown_shape')
    for r in [box]+rows:
        check(type(r) is dict and all(k not in r or number(r[k]) == IDS[i]
              for k in ('templateId','commodityTemplateId')) and
              all(k not in r or r[k]==HASH[i] for k in ('marketHashName','market_hash_name'))
              and ('commodityName' not in r or r['commodityName'] in (NAMES[i],HASH[i])), 'product_conflict')
    orders = Counter(number(r.get('purchaseNo')) for r in rows)
    echoes = {number(r.get(k)) for r in rows for k in
              ('purchaseNo','orderNo','purchaseOrderNo','orderId','purchaseOrderId','id')}
    summary = dict(rows=len(rows), user=dict(Counter(shape(r,'userId') for r in rows)),
                   order=dict(Counter(shape(r,'purchaseNo') for r in rows)),
                   explicit_positive=sum(volume(r) for r in rows),
                   text_terms=sum(any(r.get(k) not in ('',None) for k in ('abradeText','fadeText')) for r in rows),
                   filtered_user={}, echoes=0, accounts=0, linked=0, numeric_linked=0)
    users,wear = Counter(),Counter()
    quotes, linked, prices = set(), {}, []
    for r in rows:
        p = number(r.get('purchasePrice'),2)
        if not volume(r) or not p or p>=10**10 or 'unitPrice' in r:
            continue
        state,limits = wear_state(r)
        wear[state] += 1
        prices.append(p)
        users[shape(r,'userId')] += 1
        uid, oid = number(r.get('userId')), number(r.get('purchaseNo'))
        if not uid or not usable_id(r,uid):
            continue
        if uid in echoes:
            summary['echoes'] += 1
            continue
        # No order key is required to diagnose repeat accounts. Never use that path for ranks.
        sig = json.dumps(r,sort_keys=True,ensure_ascii=True)
        quotes.add((uid,p,sig))
        if oid and orders[oid]==1 and any(k in r for k in (
                'commodityName','templateId','commodityTemplateId','marketHashName','market_hash_name')):
            linked[oid] = uid,p,sig,limits
    summary.update(filtered_wear=dict(wear),filtered_user=dict(users),accounts=len({v[0] for v in quotes}),
                   linked=len(linked),numeric_linked=sum(v[3] is not None for v in linked.values()))
    cutoff = sorted(prices,reverse=True)[3] if len(prices)>=4 else None
    return summary,(quotes,linked,cutoff)


def compare(a,b):
    quotes = a[0] & b[0]
    same = [v for k,v in a[1].items() if v==b[1].get(k)]
    cutoff = a[2]
    def high(values):
        return len({v[0] for v in values if v[1]>=cutoff}) if cutoff else None
    numeric = [(u,p,span) for u,p,_,span in same if span is not None]
    return dict(repeat_accounts=len({v[0] for v in quotes}), repeat_orders=len(same),
                order_accounts=len({v[0] for v in same}), high_accounts=high(quotes),
                high_order_accounts=high(same), high_numeric_accounts=high(numeric),
                numeric_accounts=len({v[0] for v in numeric})), (numeric,cutoff)


def joint(history,pins,books):
    purchases = []
    result, targets = obs.supplements(history,pins,purchases)
    if not targets:
        return result
    passes, ladders, high4, both = [0]*4, [], 0, 0
    for low,high in targets:
        rows = []
        for i, (offers,cutoff) in enumerate(books):
            offset,scale = FLOATS[i]
            a,b = [(offset+scale*F(*x))*1000 for x in (low,high)]
            best = {}
            for u,p,(start,end) in offers:
                if start<=a and b<end:
                    best[u]=max(best.get(u,0),p)
            if i==1:
                four = cutoff is not None and sum(p>=cutoff for p in best.values())>=4
                high4 += int(four)
            if len(best)>=5:
                passes[i]+=1
                rows.append(sorted(best.values(),reverse=True)[2:5])
        ladders.append(rows if len(rows)==4 else None)
        both += int(len(rows)==4 and four)
    limit = obs.evaluate(purchases,ladders)
    limit['scope']='page_list_numeric_repeated_order_candidates_only_zero_exit_fees'
    return dict(result,product_support=passes,m4_high_four_pairs=high4,high_four_and_all_five=both,
                conditional_limit=limit)


def server_time(s):
    try:
        stamp=parsedate_to_datetime(s)
        check(format_datetime(stamp,usegmt=True)==s,'invalid_date')
        return int(stamp.timestamp())*1000
    except (TypeError, ValueError, OverflowError):
        raise obs.Stop('invalid_date') from None


async def run(pages=None):
    full = pages is not None
    order = (1,0,2,3) if full else (1,)
    out = dict(format='page_list_1',mode='joint' if full else 'm4_only',
               begin=obs.now(),stages=[],reads=[],checks=[],verified_buyers=0,
               eligible_windows=0,locked=False,ev=None,fees_verified=False)
    previous = {}
    pins,history = None,[]
    mono = time.monotonic()
    last = None
    offset = [-5000,5000]

    def timing():
        t=obs.now()
        check(abs((time.monotonic()-mono)*1000-(t-out['begin']))<100,'clock_step')
        check(t-out['begin']<=30000,'outside_30s')
        return t

    async def cycle():
        nonlocal last,pins
        for stage in (range(5) if full else (1,3)):
            await asyncio.sleep(.025)
            stamps=[]
            out['stages'].append(stamps)
            if not stage%2:
                values=await obs.parallel(obs.material(p,i) for i,p in enumerate(pages))
                stamps.extend(r[0] for r in values)
                rows=[r[1] for r in values]
                found=obs.anchor(rows,pins)
                out['checks'].append(list(map(len,found)))
                check(out['checks'][-1]==[2,6],'originals_changed')
                pins=pins or found
                history.append(rows)
            else:
                async def wave():
                    nonlocal last
                    for i in order:
                        if last is not None:
                            await asyncio.sleep(max(0,2-(time.monotonic()-last)))
                        last=time.monotonic()
                        start=timing()
                        entry=dict(product=i,start=start)
                        out['reads'].append(entry)
                        date,body=await asyncio.to_thread(fetch,i)
                        end=timing()
                        entry['end']=end
                        stamps.append([start,end])
                        report,private=decode(i,body)
                        entry.update(report)
                        t=entry['date_ms']=server_time(date)
                        offset[0]=max(offset[0],t-end)
                        offset[1]=min(offset[1],t+999-start)
                        check(offset[0]<=offset[1],'date_conflict')
                        if i in previous:
                            check(previous[i][0][0]<t,'date_not_advanced')
                        previous.setdefault(i,[]).append((t,private))
                        if not entry['accounts']:
                            raise obs.Stop('no_account_rows')
                if full:
                    await obs.watched(pages,pins,history,out,out['stages'][-2],wave)
                else:
                    await wave()
            timing()
            if full:
                obs.sequence(out['stages'],out['begin'])
            else:
                check(stamps[0][0]>(out['stages'][-2][-1][1] if stage==3 else out['begin']),
                      'stage_overlap')
        pairs=[compare(previous[i][0][1],previous[i][1][1]) for i in sorted(order)]
        out['repeat']=[r[0] for r in pairs]
        if full:
            out['ten']=joint(history,pins,[r[1] for r in pairs])
        out['status']='joint_diagnostic' if full else 'm4_diagnostic'
    try:
        await asyncio.wait_for(cycle(),30)
    except obs.Stop as exc:
        out['status']=str(exc)
    except asyncio.TimeoutError:
        out['status']='outside_30s' if time.monotonic()-mono>=30 else 'read_timeout'
    except OSError:
        out['status']='network_or_tls'
    except Exception:
        out['status']='unsupported'
    out['end']=obs.now()
    return out


async def main(args):
    if args.joint:
        from playwright.async_api import async_playwright
        async with async_playwright() as pw:
            browser=await pw.chromium.launch(channel=args.browser,headless=False)
            try:
                ctx=await browser.new_context(accept_downloads=False,viewport={'width':1440,'height':940})
                result=await run([await ctx.new_page() for _ in obs.WAX])
            finally:
                await browser.close()
    else:
        result=await run()
    path=obs.HERE/('page_list_'+str(time.time_ns())+'.json')
    with path.open('x',encoding='utf8') as f:
        json.dump(result,f,indent=2)
    print(result['status'],path.name)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--joint',action='store_true')
    parser.add_argument('--browser',choices=['msedge','chrome','chromium'],default='msedge')
    try:
        asyncio.run(main(parser.parse_args()))
    except Exception:
        raise SystemExit('Could not start or write local report.')
