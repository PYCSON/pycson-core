"""Private 316 sidecar. One passive BUFF capture only. Never treats URLs or order IDs as buyers."""
import hashlib,json,sys,os,math,sqlite3,zlib,re
from contextlib import closing
from fractions import Fraction as F
from pathlib import Path
from collections import Counter
from itertools import chain
from datetime import datetime,timezone

BASE=Path(__file__).resolve().parent
DB=Path(os.environ.get('LOCALAPPDATA') or Path.home())/'PYCSON'/'Market316'/'observations316.sqlite3'
PROFILES=[('ST_Gallery_CS20',[968397,968438,773774,773764],['Gallery','CS20'],'StatTrak™ ',[2,2,2,2]),
          ('Normal_Gallery_Revolution',[968374,968415,921432,921542],['Gallery','Revolution'],'',[4,3,4,4])]
CAT=json.loads((BASE/'catalog.json').read_text(encoding='utf8'))
GRADES=['Factory New','Minimal Wear','Field-Tested','Well-Worn','Battle-Scarred']
EDGES=list(map(F,['0','.07','.15','.38','.45','1']))
GUARD=F('.0005')
CARRY=1+F('.05')*14/365
FX=F('6.6994')
def check(t):
    if not t:raise ValueError('inconsistent capture')
def number(n):return type(n)is int and 0<n<10**14
def alias(x):return type(x)is str and re.fullmatch('[a-f0-9]{32}',x)
def uniq(entries):
    r=dict(entries);check(len(r)==len(entries));return r

def profile_info(pr):
    key,gs,families,prefix,grades=pr
    lo,hi=F(0),F(1)
    labels={}
    for gid,k,(base,a,b) in zip(gs,grades,chain(*(CAT[t]['outputs']for t in families)),strict=True):
        a,b=F(str(a))/100,F(str(b))/100
        lo=max(lo,(EDGES[k]+(GUARD if k else 0)-a)/(b-a))
        hi=min(hi,(EDGES[k+1]-(GUARD if k<4 else 0)-a)/(b-a))
        labels[gid]=prefix+base+' ('+GRADES[k]+')'
    check(lo<hi)
    return labels,[str(lo),str(hi)]

def payouts(fen):
    # Sell fee rounded up to fen. Withdrawal rounded up to whole yuan as a reserve.
    after=fen-(fen*15+999)//1000
    cash=F(after,100)-math.ceil(F(after,10000))
    return (cash*F('.99')/FX-1)*F('.99')
def caps(ranked,offset=0):
    # offset 1 is a separate diagnostic for an unidentified potential own account.
    if min(map(len,ranked))<5+offset:return []
    result=[]
    net=[[payouts(v) for v in book[2+offset:5+offset]]for book in ranked]
    if min(b[1] for b in net)<12:return []
    for left in range(1,10):
        w=[F(left,20)]*2+[F(10-left,20)]*2
        rev=[sum(a*b[i]for a,b in zip(w,net))for i in range(3)]
        peak=max(a*b[0]/(rev[1]+a*(b[0]-b[1])) for a,b in zip(w,net))
        if peak>F('.45'):continue
        face=(min(rev[0]-1,rev[1]-F('0.0000002'),rev[2])/F('1.01')/CARRY-F('.35'))/F('1.039')
        if face>0:result.append(dict(collection_counts=[left,10-left],face_cap_mills=math.floor(1000*face),
          post_removal_expected_receipts_usd=[round(float(t),6)for t in rev],max_share=round(float(peak),6)))
    return result

def ask_context(path,first,last,pr,limits):
    # Timing link only. The cost relaxation allows ANY ten B rows, including
    # duplicates, with neither persistence nor wear constraints. Never a recipe.
    if not path or not path.is_file():return {'status':'no_local_db'}
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=2))as db:
        db.execute('pragma query_only=on');db.execute('pragma trusted_schema=off');db.execute('begin')
        if db.execute('pragma user_version').fetchone()!=(316,):return {'status':'unsupported_db'}
        hits=db.execute("select seq,sid,end_ms from scan where kind='asks' and end_ms between ? and ?",(last-30000,first)).fetchall()
        if len(hits)!=1:return {'status':'ambiguous_or_missing_B'}
        seq,sid,t=hits[0]
        frame=db.execute("select seq,sid,kind,start_ms,end_ms from scan where seq between ? and ? order by seq",(seq-2,seq+1)).fetchall()
        if len(frame)!=4 or [x[2]for x in frame]!=['asks','bids','asks','bids'] or any(r[1]!=sid for r in frame):
            return {'status':'incomplete_AB'}
        times=[t for r in frame for t in r[3:]]
        until=max(last,times[-1])
        if (times!=sorted(times) or until-times[0]>180000 or
            db.execute('select 1 from scan where seq>? and start_ms<=? limit 1',(seq+1,last)).fetchone()):
            return {'status':'clock_or_gap'}
        if db.execute("select 1 from health where sid=? and ms between ? and ? and kind in ('clock_gap','http_error','cooldown','disconnected','lost','invalid','stream_disabled') limit 1",
              (sid,times[0],until)).fetchone():return {'status':'health_gap'}
        size,packed=db.execute("select size,packed from scan where seq=?",(seq,)).fetchone()
        dec=zlib.decompressobj();body=dec.decompress(packed,2000000)
        check(dec.eof and not dec.unused_data)
        rows=json.loads(body,object_pairs_hook=uniq)['rows']
        check(len(rows)==size)
        names=dict(db.execute('select n,name from instrument'))
        target={pr[3]+base:i for i,group in enumerate(pr[2]) for base,a,b in CAT[group]['inputs']}
        pool=[[],[]]
        for r in rows:
            check(len(r)==7 and number(r[2]) and r[0] in names)
            family=target.get(names[r[0]].rsplit(' (',1)[0])
            if family is not None:pool[family].append(r[2])
        for col in pool:col.sort()
        if not any(pool):return dict(status='no_matching_material_grade',B_ask_seq=seq)
        counts=Counter()
        for limit in limits:
            a,b=limit['collection_counts']
            if len(pool[0])<a or len(pool[1])<b:counts['insufficient_rows']+=1;continue
            bound=sum(pool[0][:a])+sum(pool[1][:b])
            limit['optimistic_B_face_mills']=bound
            counts['cost_excludes_mix' if bound>limit['face_cap_mills'] else 'unresolved']+=1
        return dict(status='timing_only',B_ask_seq=seq,ms_after_B_end=last-t,B_rows_per_collection=list(map(len,pool)),mixes=dict(counts))

def connect_bcd(path,windows):
    """Time and integrity evidence only. Require three unique consecutive materials and A."""
    if not path or not path.is_file():return dict(status='no_local_db')
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=2))as db:
        db.execute('pragma query_only=on');db.execute('pragma trusted_schema=off');db.execute('begin')
        if db.execute('pragma user_version').fetchone()!=(316,):return dict(status='unsupported_db')
        links=[]
        for first,last in windows:
            hits=db.execute("select seq,sid,end_ms from scan where kind='asks' and end_ms between ? and ?",(last-30000,first)).fetchall()
            if len(hits)!=1:return dict(status='ambiguous_or_unmatched',linked_prefix=len(links))
            links.append(hits[0])
        b,sid,_=links[0]
        if [(x[0],x[1])for x in links]!=[(b+2*i,sid)for i in range(3)]:return dict(status='nonconsecutive')
        scans=db.execute('select seq,sid,start_ms,end_ms,kind,size,packed from scan where seq between ? and ? order by seq',(b-2,b+5)).fetchall()
        if len(scans)!=8:return dict(status='incomplete_scans')
        for i,(seq,s,a,z,k,n,packed) in enumerate(scans):
            if (seq!=b-2+i or s!=sid or k!=('asks','bids')[i%2] or a>z or
                i and scans[i-1][3]>a or i>=3 and z-scans[i-3][2]>180000):
                return dict(status='broken_timeline')
            dec=zlib.decompressobj();body=dec.decompress(packed,2000000)
            check(dec.eof and not dec.unused_data)
            rows=json.loads(body,object_pairs_hook=uniq)['rows' if k=='asks' else 'orders']
            check(type(rows)is list and len(rows)==n and len({r[1]for r in rows})==n)
            for r in rows:
                check(type(r)is list and len(r)in ((7,)if k=='asks'else(4,5))and number(r[2])and alias(r[1]))
        if any(not scans[i][5] for i in [0,2,4,6]):return dict(status='empty_asks')
        first=scans[0][2];end=max(scans[-1][3],windows[-1][1])
        for (_,t),(seq,_,_) in zip(windows,links):
            if db.execute("select 1 from scan where seq>? and kind='asks' and start_ms<=? limit 1",(seq,t)).fetchone():
                return dict(status='overlap_next_scan')
        if db.execute("select 1 from health where sid=? and ms between ? and ? and kind in ('clock_gap','http_error','cooldown','connecting','subscribed','disconnected','lost','invalid','stream_disabled') limit 1",(sid,first,end)).fetchone():
            return dict(status='health_gap')
        times=[first]
        for t,v in db.execute("select ms,value from health where sid=? and ms between ? and ? and kind='traffic' order by ms",(sid,first,end)):
            if not v:return dict(status='stream_gap')
            times.append(t)
        times.append(end)
        if len(times)<3 or max(v-u for u,v in zip(times,times[1:]))>8000:return dict(status='stream_gap')
        return dict(status='timing_only',asks=[r[0]for r in links],ms_after_asks=[t-x[2] for (_,t),x in zip(windows,links)])

def track_books(books):
    # books in arrival order. Freeze the best B order per account, then top five, before C/D.
    def top(rows):
        best={}
        for u,o,p,q in rows:
            if u not in best or p>best[u][1]:best[u]=(o,p)
        return best
    first=top(books[0])
    frozen=sorted(first,key=lambda u:-first[u][1])[:5]
    account=[top(v) for v in books]
    exact=[{(u,o):(p,q) for u,o,p,q in v}for v in books]
    common=set.intersection(*(set(a)for a in account))
    orders=set.intersection(*(set(a)for a in exact))
    stable={}
    for pair in orders:
        u=pair[0]
        stable[u]=max(stable.get(u,0),min(a[pair][0] for a in exact))
    account_floor=sorted((min(a[u][1]for a in account)for u in common),reverse=True)
    exact_floor=sorted(stable.values(),reverse=True)
    fixes=[];ret=[]
    for k in [1,2]:
        left=0;prices=[]
        for u in frozen:
            o,p=first[u]
            q=exact[k].get((u,o),(0,0))[0]
            left+=int(q>=p)
            prices.append(q)
        fixes.append(left);ret.append(prices)
    pinned=[min(first[u][1],ret[0][i],ret[1][i])for i,u in enumerate(frozen)]
    return dict(per_round=[len(x)for x in account],common_accounts=len(common),
        common_accounts_same_order=len(stable),common_order_count=len(orders),
        common_order_remaining_units=sum(min(e[pair][1]for e in exact)for pair in orders),
        original_top5_at_B_price_CD=fixes,original_top5_held_both=sum(p==first[u][1]for u,p in zip(frozen,pinned)),
        B_top5_fen=[first[u][1]for u in frozen],fixed_order_floor_in_B_order_fen=pinned,
        account_floor_fen=account_floor[:6],order_floor_fen=exact_floor[:6])

def repeated_caps(tables,pr):
    # Independent per-time account ladders. A mix must pass the original gates in all rounds.
    # Freeze collection counts, never assert the ten materials have been seen.
    all_caps=[]
    for table in tables:
        levels=[]
        for g in pr[1]:
            by={}
            for u,o,p,q in table[g]:by[u]=max(by.get(u,0),p)
            levels.append(sorted(by.values(),reverse=True))
        all_caps.append({v['collection_counts'][0]:v['face_cap_mills'] for v in caps(levels)})
    return [dict(collection_counts=[i,10-i],face_caps_mills=[c.get(i) for c in all_caps],
            all_three_cap_mills=min(c[i]for c in all_caps) if all(i in c for c in all_caps)else None)
        for i in sorted(all_caps[0])]

def analyze_bcd(d,db_path):
    check(d['execution_verified'] is False and type(d.get('synthetic',False))is bool)
    out=dict(synthetic=d.get('synthetic',False),kind='bcd_account_evidence_only',
        buyer_confirmation=False,execution_verified=False,matched_materials=False,
        confirmed_furnaces=0,ev_usd=None,own_account_excluded=False)
    check(number(d['start'])and number(d['stop'])and d['start']<=d['stop']<=d['start']+365000)
    if d['reason']!='complete' or d['partial'] or len(d['rounds'])!=3:
        return dict(out,status='incomplete_bcd')
    out['field_audit']=[]
    tables=[];windows=[];owner={};prev_dt=0;closed=d['start']-1
    for fr in d['rounds']:
        pp=fr['pages'];check(type(pp)is list and len(pp)==4)
        first=min(p['stamp'][0]for p in pp);last=max(p['stamp'][1]for p in pp)
        dates=[p['stamp'][2]for p in pp]
        check(fr['from']==first and first>closed and min(dates)>prev_dt and number(fr['closed']))
        if windows:check(30000<=first-windows[-1][0]<=180000)
        prev_dt=max(dates);closed=fr['closed']
        check(last-300<=closed<=last+5000 and closed<=d['stop'])
        single=analyze(dict(format='pycson.buff.passive.1',reason='complete',execution_verified=False,
                        start=first,stop=closed,pages=pp,synthetic=out['synthetic']))
        check(single['status']in ('conditional_only','below_five'))
        out['field_audit'].append(single['field_audit'])
        if tables:check(single['group']==out['group'])
        else:out.update({k:single[k] for k in ('group','names','normalized_wear_guard')})
        table={p['goods']:p['lines']for p in pp}
        for g,rr in table.items():
            for u,o,p,q in rr:check(owner.setdefault(o,(g,u))==(g,u))
        tables.append(table);windows.append((first,last))
    pr=next(p for p in PROFILES if p[0]==out['group'])
    details=[track_books([x[g]for x in tables])for g in pr[1]]
    out['by_title']=details
    out['per_round_conditional_caps']=repeated_caps(tables,pr)
    out['group_clock_ms']=[list(v)for v in windows]
    out['per_round_account_depth_ok']=all(min(x['per_round'])>=5 for x in details)
    out['accounts_per_title']=[v['common_accounts_same_order']for v in details]
    out['clock_link']=connect_bcd(None if out['synthetic']else db_path,windows)
    # Source timestamps, not filenames, export times, page order or fresh pseudonyms.
    signature=[sorted((p['goods'],p['stamp'])for p in fr['pages'])for fr in d['rounds']]
    out['window_key']=hashlib.sha256(json.dumps(signature,separators=(',',':')).encode()).hexdigest()
    out['rounds_observed']=3
    out['grouped_window_count']=1
    status='account_order_continuity_only'
    if any(min(x['per_round'])<5 for x in details):status='below_five'
    elif any(x['common_accounts']<5 for x in details):status='account_turnover'
    elif min(out['accounts_per_title'])<5:status='order_turnover'
    elif any(x['original_top5_held_both']<5 for x in details):status='b_top5_repriced_or_lost'
    # Keep the B leader removed. No ex-post substitution or re-ranking across buyers.
    if all(v['original_top5_held_both']==5 for v in details):
        out['conditional_B_price_caps']=caps([x['B_top5_fen']for x in details])
    return dict(out,status=status)

def diagnostics(page):
    """Only evidence. This function never supplies prices to caps() or to the same-order replay."""
    stats=page['stats']
    n=stats['rows'];u=stats['unique_raw']
    bad=stats['conditioned']+stats['unknown_condition']
    check(bad<=n)
    lo=max(0,u-bad-stats['price_invalid']-stats['inactive_or_unknown'])
    hi=min(u,n-bad,n-stats['price_invalid'],n-stats['inactive_or_unknown'])
    check(0<=lo<=hi)
    result=dict(goods=page['goods'],unconditioned_visible_account_bounds=[lo,hi],
        strict_accounts=len({r[0]for r in page['lines']}),diagnostic_only=True)
    if 'diagnostic' not in page:
        return dict(result,format='aggregate_only',unverified_prices_fen=None)
    diag=page['diagnostic']
    check(diag['v']==1 and type(diag['rows'])is list and len(diag['rows'])==n)
    reasons=Counter();visible={};seen=set();strict=[];profiles=Counter();fields={k:Counter()for k in ('num','real','frozen','created','expiry')}
    def read_count(r,k):
        typ,value=r[k]
        check(typ in ('integer','decimal','missing','null','blank','object','boolean','array','string','number'))
        if typ in ('integer','decimal'):
            check(type(value)is int and 0<=value<=1000000)
            label=typ+('_positive' if value else '_zero')
        else:
            check(value is None);label=typ
        fields[k][label]+=1
        return value
    def read_clock(r,k):
        typ,unit,state=r[k]
        check(typ in ('integer','decimal','missing','null','blank','object','boolean','array','string','number'))
        check(unit in ('unknown','s','ms','zero','other') and state in ('unknown','expired','near','future','ahead','past'))
        if state!='unknown':check(typ in ('integer','decimal')and unit in ('s','ms'))
        fields[k][typ+'_'+unit+'_'+state]+=1
        return state
    cond_bad=cond_unknown=quantity_bad=time_bad=0
    for row in diag['rows']:
        user,oid,p=row['user'],row['oid'],row['fen']
        check((user is None or alias(user))and (oid is None or alias(oid)))
        check(type(p)is int and 0<=p<=999999999 and type(row['active'])is bool)
        check((user is not None)==(row['uid_shape']=='valid'))
        if user:seen.add(user)
        num,real,frozen=(read_count(row,k)for k in ('num','real','frozen'))
        created,expiry=(read_clock(row,k) for k in ('created','expiry'))
        linked=row['link']
        check(linked in ('linked','no_uid','key_only','map_missing','map_null','map_type','key_missing','entry_type','nested_empty','mismatch'))
        profiles[linked]+=1
        cond=row['cond'][0]
        check(cond in ('none','wear','unknown','multiple_or_other','other'))
        cond_bad+=cond not in ('none','unknown');cond_unknown+=cond=='unknown'
        qty=bool(num and real and real<=num and frozen==0)
        alive=created=='past'and expiry=='future'
        check(row['qty_ok']is qty and row['time_ok']is alive)
        quantity_bad+=not qty;time_bad+=not alive
        if not (user and p and row['active']and cond=='none'):continue
        visible[user]=max(p,visible.get(user,0))
        flags=[]
        if num is None:flags.append('num_unknown')
        elif num==0:flags.append('num_zero')
        if real is None:flags.append('real_unknown')
        elif real==0:flags.append('real_zero')
        elif num is not None and real>num:flags.append('real_gt_num')
        if frozen is None:flags.append('frozen_unknown')
        elif frozen:flags.append('frozen_positive')
        if linked!='linked':flags.append('profile_'+linked)
        if created!='past':flags.append('created_'+created)
        if expiry!='future':flags.append('expiry_'+expiry)
        if not oid:flags.append('id_unknown')
        reasons.update(flags)
        if not flags:strict.append([user,oid,p,real])
    check(lo<=len(visible)==diag['visible']<=hi and len(seen)==u)
    check(cond_bad==stats['conditioned'] and cond_unknown==stats['unknown_condition'])
    check(quantity_bad==stats['invalid_quantity'] and time_bad==stats['expired_or_unknown'])
    check(profiles['linked']==stats['profile_linked'] and page['lines']==strict)
    return dict(result,format='per_order',visible_accounts=len(visible),
        unverified_prices_fen=sorted(visible.values(),reverse=True),fields=fields,
        profiles=profiles,overlapping_reasons_visible_rows=reasons)

def analyze(d,db_path=None):
    if d['format']=='pycson.buff.bcd.1':return analyze_bcd(d,db_path)
    check(d['format']=='pycson.buff.passive.1' and d['execution_verified'] is False)
    test=d.get('synthetic',False)
    check(type(test)is bool)
    check(number(d['start']) and number(d['stop']) and 0<=d['stop']-d['start']<=125000)
    out=dict(synthetic=test,kind='account_evidence_only',buyer_confirmation=False,execution_verified=False,
      matched_materials=False,confirmed_furnaces=0,ev_usd=None)
    pages=d['pages']
    check(type(pages)is list and len(pages)<=4)
    if not pages:return dict(out,status='no_orders_read')
    pr=next((x for x in PROFILES if pages[0]['goods']in x[1]),None)
    check(pr)
    labels,band=profile_info(pr)
    by={};orders=set();times=[];server=[]
    for page in pages:
        g=page['goods']
        check(type(g)is int and g in labels and g not in by)
        a,b,dt=page['stamp']
        check(all(map(number,[a,b,dt]))and d['start']<=a<=b<=d['stop']+300 and b-a<=15000 and a-3000<=dt<=b+2000 and dt%1000==0)
        times.extend([a,b]);server.append(dt)
        st=page['stats']
        check(all(type(x)is int and 0<=x<=100 for x in st.values()))
        check(sum(st['uid_'+t]for t in ['missing','null','blank','type','invalid','valid'])==st['rows'])
        check(st['rows']>=st['uid_valid']>=st['unrestricted']>=st['admissible']==len(page['lines']))
        check(st['uid_valid']>=st['profile_linked']>=st['admissible'])
        by[g]={}
        for u,o,p,q in page['lines']:
            check(alias(u) and alias(o) and o not in orders and number(p) and p<=999999999 and number(q))
            orders.add(o);by[g][u]=max(by[g].get(u,0),p)
        check(st['unique_raw']>=st['unique_unrestricted']>=len(by[g]))
    first,last=min(times),max(times)
    out.update(group=pr[0],names=list(labels.values()),normalized_wear_guard=band,
       span_ms=last-first,utc_first=datetime.fromtimestamp(first/1000,timezone.utc).isoformat(),
       accounts_per_title=[len(by[g])if g in by else None for g in labels],
       distinct_accounts_in_group=len(set().union(*(set(v) for v in by.values()))))
    out['stage_counts']=[dict(goods=p['goods'],**{k:p['stats'][k] for k in
       ('rows','uid_valid','profile_linked','unique_raw','unique_unrestricted','conditioned',
        'unknown_condition','invalid_quantity','expired_or_unknown','inactive_or_unknown','admissible')}) for p in pages]
    out['field_audit']=[diagnostics(p)for p in pages]
    if d['reason']=='single_page':
        check(len(pages)==1)
        return dict(out,status='single_page_only')
    if len(by)!=4 or d['reason']!='complete':return dict(out,status='incomplete')
    if last-first>30000 or max(server)-min(server)>30000:return dict(out,status='outside_30s')
    ranked=[sorted(by[g].values(),reverse=True)for g in labels]
    if min(map(len,ranked))<5:return dict(out,status='below_five')
    limits=caps(ranked)
    out.update(status='conditional_only',withdraw_first_then_ranks_234_fen=[r[2:5]for r in ranked],
        fee_scenario_caps=limits,extra_one_removed_sensitivity=caps(ranked,1),
        own_account_excluded=False,fees_settled=False)
    out['clock_link']=ask_context(None if test else db_path,first,last,pr,limits)
    return out

if __name__=='__main__':
    try:
        if len(sys.argv)!=2:raise ValueError()
        p=Path(sys.argv[1]);check(p.stat().st_size<1500000)
        d=json.loads(p.read_text(encoding='utf8'),object_pairs_hook=uniq)
        print(json.dumps(analyze(d,DB),indent=2,ensure_ascii=False))
    except (AttributeError,ValueError,OSError,TypeError,IndexError,KeyError,sqlite3.Error,zlib.error,OverflowError,RecursionError):
        raise SystemExit('无法核验。仅接受本轮面板导出的单个脱敏 JSON 及可选的本机 316 库。')
