from search37 import *
# K equals buffered outlay. More capital cannot improve one-turn return.
# If K<5 upper bound only (minimum required), exit gate handled separately.
def after(g):
    a={x.asset:x for x in fetch(g) if independent(x)}
    top=get('market')['top'];z={}
    for sell,d in [(2,63659),(6,101877)]:
        if sell==6 and z['2']['upper_usd'] is not None and z['2']['upper_usd']<=1.35:continue
        r=solve(list(a.values()),public(top),up=70170,down=d,nodes=80000,guard=500,regional_limit=25000)
        r.pop('missing_quotes');v=r.pop('best')
        if v:
            ten=[a[x['asset']]for x in v['inputs']]
            p=calc(ten,public(top));net=sum(x['p']*x['q'][0]/1000 for x in p['out'])
            u=sum(x.price for x in ten)/1000;cost=u*1.03
            h=1-sell/100;fees=Fees(sale=sell/100,slip=.03)
            vv=dict(g=[net,net],ask=u,prices=[[o['p'],o['q'][0]/1000]for o in p['out']])
            flow=budget(vv,max(5,cost),1,fees);risk=paths(vv,max(5,cost),1,fees)
            assert abs(flow['cash']-v['ev_usd']+1.35+.054*max(0,5-cost))<1e-7
            r.update(p=dict(ids=p['ids'],label=p['label'],out=p['out'],gross=net,ask=u,peak=max(o['p']*o['q'][0]/1000 for o in p['out'])/net,
                 margin=p['margin'],flow=flow,risk=risk,ev=v['ev_usd']-1.35,cut=flow['cash']/(h*.97*.985*net)))
        z[str(sell)]=r;dump('net_'+g,z)
        print(g,sell,r['status'],round(r['upper_usd']-1.35,5)if r['upper_usd']!=None else None,round(r['p']['flow']['cash'],5)if v else 'no',r.get('p',{}).get('label'),flush=True)
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=2)as p:list(p.map(after,sorted(get('market')['live'])))
