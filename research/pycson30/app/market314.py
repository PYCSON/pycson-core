"""Optional USD inventory read. Never persist a raw response, credential or identifier."""
from collections import Counter
import http.client
import json
import re
import ssl
import time
from urllib.parse import urlencode

import collector as wx
import core314 as c

NAMES = {v:k for k,v in c.CATALOG.items() if k!='F'}
CAP = 50*len(NAMES)
PATH = '/api/v2/search-list-items-by-hash-name-all'
SIZE = 4_000_000


def fetch(key,names=None):
    if (wx.root/'OFFLINE_ONLY').is_file():
        raise wx.Problem('OFFLINE_FIXTURE')
    c.check(type(key) is str and 0<len(key)<=512)
    names=list(NAMES if names is None else names)
    c.check(1<=len(names)<=50)
    query = urlencode({'key':key,'list_hash_name[]':names,'with_alfaskins':0},doseq=True)
    conn = http.client.HTTPSConnection('market.csgo.com',timeout=12,context=ssl.create_default_context())
    try:
        conn.request('GET',PATH+'?'+query,headers={'Accept':'application/json','Cache-Control':'no-cache'})
        response = conn.getresponse()
        if response.status!=200:
            raise wx.Problem('MARKET_HTTP_'+str(response.status))
        c.check(int(response.getheader('Age','0'))==0)
        body = response.read(SIZE+1)
        c.check(len(body)<=SIZE)
        return json.loads(body)
    finally:
        conn.close()


def digits(v, zero=False):
    c.check(type(v) in (str,int) and re.fullmatch('(?:0|[1-9][0-9]{0,23})',str(v)))
    c.check(zero or int(v)>0)
    return str(v)


def parse(payload,profile=None):
    from observe314 import skin, PAINT
    if type(payload) is not dict or payload.get('success') is not True:
        raise wx.Problem('MARKET_REFUSED')
    if payload.get('currency')!='USD':
        raise wx.Problem('MARKET_CURRENCY')
    book = payload['data']
    c.check(type(book) is dict and set(book)<=set(NAMES if profile is None else profile["inputs"]))
    rows = []
    ids, assets = Counter(),Counter()
    for name,offers in book.items():
        code = NAMES[name] if profile is None else name
        c.check(type(offers) is list and len(offers)<=50)
        for x in offers:
            if type(x) is not dict or x.get('source')!='STEAM':
                continue
            try:
                e = x['extra']
                i,a = digits(x['id']),digits(e['asset'])
                ids[i]+=1
                assets[a]+=1
                if profile is None and str(e.get('paintindex',PAINT[code]))!=str(PAINT[code]):
                    continue
                if not 90<=float(e['percent_success'])<=100:
                    continue
                raw = e['float']
                c.check(type(raw) is float or (type(raw) is str and re.fullmatch(r'0[.][0-9]{8,24}',raw)))
                w = float(raw)
                if profile is None:
                    tag = skin(code,w)
                    key = c.asset(tag,w)
                else:
                    from target314 import material
                    tag = name
                    key = (material(profile,name,w,'Market',1.)[1],digits(e.get('paintindex',0),True))
                milli = int(digits(x['price']))
                c.check(10<=milli<=100_000_000)
                signature = (i,a,digits(x['class']),digits(x['instance'],True),code,key)
                rows.append((signature,(tag,w,milli)))
            except (KeyError,TypeError,ValueError,OverflowError):
                continue
    return {k:v for k,v in rows if ids[k[0]]==assets[k[1]]==1}


def read(key):
    start = time.time()
    try:
        data = parse(fetch(key))
    except wx.Problem:
        raise
    except (ValueError,KeyError,TypeError,OverflowError,AttributeError):
        raise wx.Problem('MARKET_SCHEMA') from None
    except Exception:
        raise wx.Problem('MARKET_CONNECT') from None
    return start,time.time(),data


def validate(clock, metadata, items):
    from observe314 import validate as check_clock
    check_clock(clock)
    stamps = metadata['passes']
    c.check(type(stamps) is list and len(stamps)==2)
    for j,(a,b,m,n) in enumerate(stamps):
        c.check(all(c.real(t,clock[2*j],clock[2*j+1]) for t in (a,b,m,n)))
        c.check(a<=b and m<=n and abs(a-m)<=5 and max(b,n)-min(a,m)<=30)
    seen = metadata['seen']
    c.check(type(seen) is list and len(seen)==2 and all(type(x) is int and 0<=x<=CAP for x in seen))
    c.check(len(items)<=min(seen) and len(set(c.asset(s,w) for s,w,v,p in items))==len(items))
    c.check(all(s!='F' and v=='Market' and c.real(p,.01,1e5) and abs(p*1000-round(p*1000))<1e-7
                for s,w,v,p in items))
    return dict(passes=[list(x) for x in stamps],seen=list(seen),kept=len(items))


def pair(clock, reads):
    (a,b,m,n,first),(d,e,u,v,last) = reads
    offers = {}
    for k,(s,w,p) in first.items():
        if k in last:
            price = max(p,last[k][2])/1000
            if k[-1] not in offers or price<offers[k[-1]][3]:
                offers[k[-1]] = [s,w,'Market',price]
    rows = list(offers.values())
    meta = dict(passes=[[a,b,m,n],[d,e,u,v]],seen=[len(first),len(last)])
    try:
        return rows,validate(clock,meta,rows)
    except ValueError:
        raise wx.Problem('MARKET_CLOCK') from None
