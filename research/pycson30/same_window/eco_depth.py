"""Local-only ECO page diagnostics. Never emit buyer links, order IDs or HAR data."""
import base64
from collections import Counter
from datetime import datetime
from email.utils import parsedate_to_datetime
from fractions import Fraction as F
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import re
import sys
from urllib.parse import urljoin

from focuswear import BASE, TRANS, v
from verify import check

HOST='https://www.ecosteam.cn'
PRODUCTS=('格洛克18型（StatTrak™）|大金牙(久经沙场)','M4A1消音版（StatTrak™）|蒸汽波(久经沙场)',
          'AWP（StatTrak™）|野火(久经沙场)','法玛斯（StatTrak™）|纪念碑(久经沙场)')
IDS=('16535','496','23423','8645')
PAGE=re.compile(re.escape(HOST)+r'/goods/730-(16535|496|23423|8645)-1-laypagebuy-0-[01]\.html')
STORE=re.compile(re.escape(HOST)+r'/html/person/store\.html\?UserID=([1-9][0-9]{0,19})')
HEADER=['商品信息','买家','求购数量','求购单价','操作']


def compact(s):
    return ''.join(s.split())


class Table(HTMLParser):
    """Only accept the five labelled columns on the public buy tab."""
    def __init__(self):
        super().__init__()
        self.tables=[]
        self.table=self.row=self.cell=None

    def handle_starttag(self,tag,attrs):
        if tag=='table':
            check(self.table is None)
            self.table=[]
        elif self.table is not None and tag=='tr':
            self.row=[[],[]]
        elif self.row is not None and tag in ('td','th'):
            self.row[0].append('')
            self.cell=len(self.row[0])-1
        elif self.cell==1 and tag=='a':
            self.row[1].append(urljoin(HOST+'/',dict(attrs).get('href') or ''))

    def handle_data(self,text):
        if self.cell is not None:self.row[0][self.cell]+=text

    def handle_endtag(self,tag):
        if tag in ('td','th'):self.cell=None
        if tag=='tr' and self.row is not None:
            cells,links=self.row
            self.table.append(([compact(t) for t in cells],links))
            self.cell=self.row=None
        if tag=='table' and self.table is not None:
            if self.table and self.table[0][0]==HEADER:self.tables.append(self.table[1:])
            self.table=self.cell=self.row=None


def parse(html):
    parser=Table()
    parser.feed(html)
    parser.close()
    check(len(parser.tables)==1 and 1<=len(parser.tables[0])<=20)
    rows=[]
    for cells,links in parser.tables[0]:
        check(len(cells)==5 and cells[4]=='供应')
        shop=STORE.fullmatch(links[0]) if len(links)==1 else None
        rows.append((cells[0],shop[1] if shop else None,cells[2],cells[3]))
    return rows


def screen(i,rows):
    # One unverified display per link. Do not infer remaining volume.
    ctr=Counter()
    book={}
    for title,link,qty,price in rows:
        t=compact(title)
        presale=t.startswith('支持预售')
        t=t.removeprefix('支持预售')
        check(t.startswith(PRODUCTS[i]))
        rest=t[len(PRODUCTS[i]):]
        if presale:
            ctr['presale_excluded']+=1
            continue
        if rest:
            m=re.fullmatch(r'磨损[:：]([01](?:\.[0-9]{1,9})?)-([01](?:\.[0-9]{1,9})?)',rest)
            if not m:
                ctr['unknown']+=1
                continue
            l,h=map(F,m.groups())
            check(0<=l<h<=1)
            a,b=TRANS[i]
            possible=max(BASE[0],(l+v.GUARD-a)/b)<min(BASE[1],(h-v.GUARD-a)/b)
            ctr['conditional_excluded' if possible else 'wear_disjoint']+=1
            continue
        if (not link or not re.fullmatch(r'[1-9][0-9]{0,6}',qty)
                or not re.fullmatch(r'[￥¥][0-9]{1,7}\.[0-9]{2}',price)):
            ctr['unresolved']+=1
            continue
        fen=int(price[1:].replace('.',''))
        check(fen>0)
        ctr['plain_rows']+=1
        book.setdefault(link,set()).add((fen,int(qty)))
    rank=sorted((max(p for p,q in bids) for bids in book.values()),reverse=True)
    return dict(rows=len(rows),excluded_and_plain=dict(ctr),link_groups=len(rank),
                fifth_display_fen=rank[4] if len(rank)>=5 else None),book


def read_entry(entry):
    req=entry['request']
    match=PAGE.fullmatch(req['url'])
    if not match:return None
    res=entry['response']
    check(req['method']=='GET' and res['status']==200 and not res.get('redirectURL'))
    check(not any(entry.get(k) for k in ('_fromCache','_fromDiskCache','_fromServiceWorker','cache')))
    check(not any(res.get(k) for k in ('_fromCache','_fromDiskCache','_fromServiceWorker')))
    stamp=datetime.fromisoformat(entry['startedDateTime'].replace('Z','+00:00'))
    check(stamp.tzinfo is not None and type(entry['time']) in (float,int) and 0<entry['time']<=30000)
    begin=math.floor(stamp.timestamp()*1000)
    end=math.ceil(stamp.timestamp()*1000+entry['time'])
    headers={}
    for h in res['headers']:
        k=h['name'].lower()
        if k in ('date','age','x-cache','cf-cache-status','warning'):
            check(k not in headers)
            headers[k]=h['value'].strip()
    date=parsedate_to_datetime(headers['date'])
    check(date.tzinfo is not None)
    ms=round(date.timestamp()*1000)
    check(ms<=end and ms+1000>begin and headers.get('age','0')=='0' and 'warning' not in headers)
    for k in ('x-cache','cf-cache-status'):
        check(headers.get(k,'MISS').upper() in ('MISS','DYNAMIC','BYPASS'))
    content=res['content']
    check(content['mimeType'].split(';')[0].lower()=='text/html')
    body=content['text']
    if 'encoding' in content:
        check(content['encoding']=='base64')
        body=base64.b64decode(body,validate=True).decode('utf8')
    check(len(body)<=4000000)
    i=IDS.index(match[1])
    summary,book=screen(i,parse(body))
    return begin,end,ms,i,summary,book


def bracket(report,first,second):
    """Only the latest local material frame. Never borrow Waxpeer bids."""
    from focusbook import OUTPUTS
    q=report['latest']
    check(q['products']==list(OUTPUTS) and q['status'] in ('screen_only','depth_unproven'))
    check(q['retained']==8 and q['available_at_B']>=8 and not q['losses'])
    mid=q['pair4']['midpoint']
    check(mid['status']=='visible' and mid['base']['held']==8 and not mid['base']['failed'])
    a,b,c,d,e,h=(q['ask_start_ms'],q['ask_end_ms'],mid['begin'],mid['end'],
                 q['bid_end_ms'],q['watermark_ms'])
    check(all(type(x) is int for x in (a,b,c,d,e,h,q['session'],q['scan'])))
    check(0<a<=b<c<=d<e<h and e-a<=30000)
    check(b<min(min(r[0],r[2]) for r in first) and max(r[1] for r in first)<c)
    check(d<min(min(r[0],r[2]) for r in second) and max(r[1] for r in second)<e)
    return dict(session=q['session'],scan=q['scan'],ask_end_ms=b,midpoint_ms=[c,d],
                observation_end_ms=e,continuous_presence_proven=False)


def diagnose(log,focus=None):
    reads=sorted((r for e in log['log']['entries'] if (r:=read_entry(e)) is not None),
                 key=lambda r:r[0])
    check(len(reads)==8)
    first,second=reads[:4],reads[4:]
    check(max(r[1] for r in first)<second[0][0] and max(r[1] for r in second)-first[0][0]<=30000)
    pairs=[]
    for part in first,second:
        check({r[3] for r in part}==set(range(4)))
        pairs.append(sorted(part,key=lambda r:r[3]))
    result=[]
    for left,right in zip(*pairs):
        check(left[2]+1000<right[2])
        l,r=left[5],right[5]
        common=l.keys()&r.keys()
        # Reject a lower surviving bid as a match for a lost higher one.
        retained=sum(max(l[k])==max(r[k]) for k in common)
        result.append(dict(product=PRODUCTS[left[3]],first=left[4],second=right[4],
                           repeated_links=len(common),same_best_price_and_display_qty=retained,
                           unchanged_visible_book=l==r,
                           times_ms=[list(left[:3]),list(right[:3])]))
    return dict(products=result,matched_clock=bracket(focus,first,second) if focus is not None else None,
                all_four_repeat_five_links=all(
        p['same_best_price_and_display_qty']>=5 for p in result),
        source='eco_display_only',material_window_verified=False,verified_buyers=0,
        original_orders_verified=False,remaining_verified=False,fee_verified=False,
        independent_samples_added=0,net_ev_usd=None)


def main(path,focus=None):
    try:
        check(path.stat().st_size<=64*1024*1024)
        if focus is not None:check(focus.stat().st_size<=8000000)
        report=diagnose(json.loads(path.read_text(encoding='utf-8-sig')),
                        json.loads(focus.read_text(encoding='utf-8-sig')) if focus is not None else None)
    except Exception:
        print('无法核验两遍四页的来源、时序或内容。未确认买家，不输出原始数据。')
        return 1
    print(json.dumps(report,ensure_ascii=True,indent=2))
    return 0


if __name__=='__main__':
    sys.exit(main(*map(Path,sys.argv[1:])) if len(sys.argv) in (2,3) else 2)
