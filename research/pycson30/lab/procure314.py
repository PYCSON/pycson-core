"""Same-book sourcing experiments. No orders or credentials. Only the native
report is paired. Never merge historical or screenshot rows into client reports.
"""
import argparse
import json
from math import ceil
from pathlib import Path
from collections import Counter, defaultdict
import bridge314 as br
import core314 as c

MIX = 'F3 M6 A1'
BASE = frozenset(c.LOOKUP.values())


def economics(chosen, bids, extra):
    """Recompute both legs from the ten selected offers. Keep order prices gross."""
    if len(chosen)!=10 or len({x[1] for x in chosen})!=10:
        raise ValueError('not ten different signatures')
    groups = Counter(x[0] for x in chosen)
    mean = sum(x[4] for x in chosen)/10
    if max(groups.values())>6 or not max(br.MINIMUM[s] for s in groups)<=mean<.3795:
        raise ValueError('inadmissible mix or float')
    spend = Counter()
    for _,_,v,p,_ in chosen:
        spend[v] += p
    ask = sum(spend.values())
    cost = .99 + extra + sum(br.venue_cost(x) for x in spend.values())
    parts = [[n*bids[s+j][i]/20 for s,n in groups.items() for j in '01'] for i in (1,2)]
    second,third = map(sum,parts)
    peak = max(parts[1])/third
    net2,net3 = second*c.SELL-cost,third*c.SELL-cost
    if peak>.45+1e-9 or any(bids[s+j][2]*.9506*.98<12 for s in groups for j in '01'):
        raise ValueError('output concentration or floor')
    gross = third-ask
    budget = min(third*c.SELL,second*c.SELL-1)
    return dict(mix=' '.join(s+str(groups[s]) for s in br.ce.SERIES if groups[s]),
                venues=dict(Counter(x[2] for x in chosen)),mean=mean,peak=peak,
                ask=ask,third_before=third,gross=gross,exit_drag=third*(1-c.SELL),
                cost=cost,cost_drag=cost-ask,net2=net2,net3=net3,
                margin=min(net2-1,net3),break_even_cost=budget,
                ask_ceiling_before_residual=(budget-.99-extra-c.SITE*len(spend))/c.BUY)


def best(rows, bids, extra, fixed=None):
    if fixed:
        opt=br.solve(rows,bids,fixed)
        if opt is None:
            return None,None
        if not opt['in_band']:
            raise ArithmeticError('relaxed fixed-basket bound only')
    else:
        opt=br.optimize(rows,bids,extra)
        if opt is None:
            return None,None
    result=economics(opt['chosen'],bids,extra)
    target=(result['net3']+extra-opt['ev'] if fixed else result['margin']-opt['upper'])
    if abs(target)>1e-5:
        raise ArithmeticError('objective not reproduced')
    return result,opt['chosen']


def threshold(rows, bids, extra, sites):
    """Smallest uniform cut on selected venues, to one basis point. Re-price all
    offers on each trial. Re-optimize the mix and sites, retaining other quotes."""
    def trial(bps):
        batch=[(s,i,v,p*(1-bps/10000) if v in sites else p,w) for s,i,v,p,w in rows]
        result,_=best(batch,bids,extra)
        return result
    def passes(plan):
        return plan is not None and plan['net3']>1e-8 and plan['net2']>=1
    low,high=0,9999
    if passes(trial(0)):
        return dict(bps=0)
    # Bracket without forcing extreme wear solutions at a near-zero price.
    high=500
    while high<9999 and not passes(trial(high)):
        low,high=high,min(9999,high*2)
    if not passes(trial(high)):
        return None
    while high-low>1:
        middle=(low+high)//2
        if passes(trial(middle)):
            high=middle
        else:
            low=middle
    return dict(bps=high,before=trial(low),after=trial(high))


def history(path, code):
    v='313' if code=='D' else '312'
    raw,_,sig=br.panel(path,v,code)
    names={br.fingerprint(*sig[i]):sig[i][0] for _,i,*_ in raw}
    rows=br.union([(s,br.fingerprint(*sig[i]),t,p,ceil(w*1e9)/1e9) for s,i,t,p,w in raw])
    return rows,names


def limit(rows,names,allowed):
    """Price-ordered top 50 per name per venue. A proxy, not captured API order."""
    groups=defaultdict(list)
    for row in rows:
        if names[row[1]] in allowed:
            groups[row[2],names[row[1]]].append(row)
    return [x for group in groups.values() for x in sorted(group,key=lambda v:(v[3],v[1]))[:50]]


def layers(rows,names,bids,extra,watch=None):
    wax=[x for x in rows if x[2]=='W']
    common={x[1] for x in wax}
    result={}
    def evaluate(label,pool,fixed=False):
        sol,chosen=best(pool,bids,extra)
        if sol is None:
            raise ArithmeticError('missing comparison '+label)
        sol['quotes']=len(pool)
        sol['signatures']=len({x[1] for x in pool})
        sol['products']=dict(Counter(names[x[1]] for x in chosen))
        if fixed:
            sol['fixed']=best(pool,bids,extra,MIX)[0]
        result[label]=sol
        return chosen
    evaluate('wax50',limit(wax,names,BASE))
    evaluate('wax8',[x for x in wax if names[x[1]] in BASE])
    evaluate('wax_all',wax,True)
    evaluate('repriced',[x for x in rows if x[1] in common])
    picked=evaluate('both',rows,True)
    evaluate('market_only',[x for x in rows if x[2]=='Market'])
    evaluate('no_F',[x for x in rows if x[0]!='F'])
    evaluate('both8_50',limit(rows,names,BASE))
    if watch is None:
        watch={names[x[1]] for x in picked}-BASE
    for lab,pool in [('wax',wax),('both',rows)]:
        evaluate(lab+'_watch50',limit(pool,names,watch|BASE))
        evaluate(lab+'_rotate50',limit(pool,names,watch|{c.LOOKUP[k] for k in 'FMPZS'}))
    # Full universe at every step, not just the shortlisted 8 names.
    result['market_cut']=threshold(rows,bids,extra,{'Market'})
    return result,watch


def screens(data,fx):
    if not data or any(tag not in ('F','M') or any(v not in c.DOMESTIC for v in sub)
                       for tag,sub in data.items()):
        raise ValueError('unknown transcription source')
    return br.union([br.live_row(tag,w,v,p,fx)
                     for tag,sub in data.items() for v,lines in sub.items()
                     for p,w in lines])


def run(report, archives=None, pictures=None, index=-1):
    raw,bids,fx,extra=br.read_round(report,index)
    rows=br.union([br.live_row(*r,fx) for r in raw['offers']])
    if not rows or any(x[2]!='W' for x in rows):
        raise ValueError('use a W-only normal report')
    data=dict(fx=fx,extra=extra,native=dict(signatures=len(rows),best=best(rows,bids,extra)[0],
                                         fixed=best(rows,bids,extra,MIX)[0]))
    if archives:
        watch=None
        data['past_asks_later_exits']={}
        for code in 'ABCD':
            prev,names=history(archives[int(code=='D')],code)
            comparison,watch=layers(prev,names,bids,extra,watch)
            data['past_asks_later_exits'][code]=comparison
        data['picked_on_A_with_later_book']=sorted(watch)
    if pictures:
        domestic=screens(json.loads(pictures.read_text()),fx)
        together=br.union(rows,domestic)
        case=dict(quotes=len(domestic),signatures=len({x[1] for x in domestic}),
                  sources=dict(Counter(r[2] for r in domestic)))
        for v in sorted(case['sources']):
            case[v]=best([r for r in together if r[2] in ('W',v)],bids,extra)[0]
        case['all'],chosen=best(together,bids,extra)
        case['fixed']=best(together,bids,extra,MIX)[0]
        case['same_mix_W']=best(rows,bids,extra,case['all']['mix'])[0]
        case['no_F']=best([r for r in together if r[0]!='F'],bids,extra)[0]
        case['no_low_MP9']=best([r for r in together if r[2]=='W' or r[0]!='M' or r[4]>=.25],bids,extra)[0]
        case['drop_each_domestic']=[best([r for r in together if r[1]!=x[1]],bids,extra)[0]['margin']
                                    for x in chosen if x[2]!='W']
        case['cuts']={v:threshold(together,bids,extra,sites)
                      for v,sites in [('all',c.DOMESTIC),('BUFF',{'BUFF'})]}
        data['single_read_asks_later_exits']=case
    return data


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report',type=Path)
    parser.add_argument('--history',nargs=2,type=Path)
    parser.add_argument('--pictures',type=Path)
    parser.add_argument('--index',type=int,default=-1)
    args=parser.parse_args()
    print(json.dumps(run(args.report,args.history,args.pictures,args.index),indent=2,allow_nan=False))
