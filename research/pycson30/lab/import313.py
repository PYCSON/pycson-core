"""Local normalization. Never retain links, account info, platform asset IDs or raw HTTP headers."""
from basket312 import *
from pathlib import Path
from decimal import Decimal
from collections import Counter
import json
def collect(base):
    def data(s):return json.loads((base/(s+'.json')).read_text())
    selected=data('selected')
    hist={}
    for n,i in selected.items():
        j=data('h/'+str(i));assert j['data']['id']==i or int(j['data']['id'])==int(i)
        rows=j['data']['history'];a=[]
        for sale in rows:
            t,v=int(sale[0]),sale[2]
            if v and float(v)>0:a.append([t,int(Decimal(str(v))*1000)])
        hist[n]={'asof':j['time'],'sales':sorted(a,key=lambda r:r[0]),'size':len(rows)}
    dump('sales313',hist)
    lis=[{r['name']:r for r in data('lisprice'+k)}for k in ['','2','3']]
    cst=[data('cst'+k)for k in ['','2','3']]
    def ok(n):
        try:unpack(n);return True
        except (KeyError,ValueError,AssertionError,RuntimeError):return False
    rates={};units={}
    for n in set.intersection(*map(set,lis)):
        ps=[r[n].get('unlocked_price')for r in lis]
        if min(r[n]['count'] for r in lis)>0 and all(ps) and ok(n):rates[n]=round(max(ps)*1000)
    for n in set.intersection(*map(set,cst)):
        s=[r[n] for r in cst]
        if not all(r.get('available_lowest_store_price')and r.get('available_stock') for r in s) or not ok(n):continue
        ps=max(r['available_lowest_store_price']for r in s)
        w={r.get('available_lowest_price_float')for r in s}
        single=all(r['have']==r['available_stock']==r.get('tradable')==1 for r in s)
        units[n]=[round(ps*1000),str(next(iter(w))) if single and len(w)==1 and None not in w else None]
    s=(base/'steam.html').read_text();i=s.index('listings'+chr(92)+'":[');s=json.JSONDecoder().raw_decode('"'+s[i:])[0]
    steam=[]
    for v in json.JSONDecoder().raw_decode(s[s.index('['):])[0]:
        assert v['strSubtotal'].startswith('A$')
        w=next(p['float_value']for p in v['asset']['asset_properties'] if p['propertyid']==2)
        steam.append([v['unPrice']+v['unFee'],w])
    dump('venue313',dict(lis=dict(sorted(rates.items())),store=dict(sorted(units.items())),aud=steam))
    print(len(hist),sum(len(x['sales'])for x in hist.values()),len(rates),len(units),sum(bool(w)for p,w in units.values()),len(steam))
if __name__=='__main__':collect(Path(sys.argv[1]))
