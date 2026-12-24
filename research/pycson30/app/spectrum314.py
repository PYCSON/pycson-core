"""Three optional single-window measurements with real depth only.
The price limit is a counterfactual, never a quote or a trading action.
"""
from collections import Counter
from datetime import datetime
from html import escape
from pathlib import Path
import collector as wx
import core314 as c
import target314 as m

S,W,E,B='Spectrum','Wildfire','eSports 2013','Bravo'
OUT={
    S:[('AWP | Fever Dream',0,.55),('CZ75-Auto | Xiangliu',0,.56),('M4A1-S | Decimator',0,.85)],
    W:[('AWP | Elite Build',0,1),('Desert Eagle | Kumicho Dragon',0,.76),('Nova | Hyper Beast',0,.60)],
    E:[('AK-47 | Red Laminate',.06,.80),('AWP | BOOM',.06,.28)],
    B:[('AWP | Graphite',0,.12),('P2000 | Ocean Foam',0,.12),('P90 | Emerald Dragon',.06,.52)]
}
MATERIAL={
    'u':(S,'UMP-45 | Scaffold',0,1),
    'm':(S,'M249 | Emerald Poison Dart',0,.45),
    'x':(S,'XM1014 | Seasons',0,.50),
    'l':(S,'MAC-10 | Last Dive',0,.52),
    'p':(W,'MAG-7 | Praetorian',0,.45),
    't':(W,'Five-SeveN | Triumvirate',0,.61),
    'd':(E,'Sawed-Off | Orange DDPAT',.06,.80),
    'b':(B,'USP-S | Overgrowth',.06,.80),
}
INPUTS={'sw11':'u4 u3 p2 u2 t2 m0 m1 m2','outers11':'u3 u4 p2 m1 x2 l2 d2 d3',
        'bravo11':'u3 u4 p2 m2 d3 d2 b2 t2'}
TITLES={'sw11':'第一组 · Spectrum + Wildfire · 6 个产物的所有磨损档',
        'outers11':'第二组 · 加入 eSports 2013 · 双件配平',
        'bravo11':'第三组 · 加入 eSports 2013 和 Bravo · 单件与双件配平'}
PROBES={'sw11':[('主档',.498,{S:6,W:4}),('五五对照',.495,{S:5,W:5}),
                ('四六对照',.632,{S:4,W:6}),('高磨备选',.807,{S:6,W:4}),
                ('低磨备选',.249,{S:6,W:4})],
        'outers11':[('主档',.498,{S:6,W:4}),('双件',.3793,{S:6,W:2,E:2})],
        'bravo11':[('主档',.498,{S:6,W:4}),('单件',.4989,{S:6,W:3,E:1}),
                   ('两系列各一件',.498,{S:6,W:2,E:1,B:1})]}


def title(skin,k):
    return 'StatTrak™ '+skin+' ('+m.GRADES[k]+')'


def profile(label):
    inputs={}
    for code,digit in INPUTS[label].split():
        g,name,a,b=MATERIAL[code]
        inputs[title(name,int(digit))]=(g,a,b)
    outputs={}
    low,high=(0.,1.) if label=='sw11' else (.30,.53)
    for g in dict.fromkeys(rec[0] for rec in inputs.values()):
        for name,a,b in OUT[g]:
            for k in range(5):
                if max(a+(b-a)*low,m.EDGES[k]+(m.GUARD if k else 0.))<min(
                        a+(b-a)*high,m.EDGES[k+1]-(m.GUARD if k<4 else 0.)):
                    outputs[title(name,k)]=(g,a,b,k)
    return dict(group='Res_ST',inputs=inputs,outputs=outputs,required=(S,W))


def corners(p,mean,mix):
    outs={n:v for n,v in p['outputs'].items() if v[0] in mix and
          m.EDGES[v[3]]<=v[1]+(v[2]-v[1])*mean<m.EDGES[v[3]+1]}
    c.check(Counter(v[0] for v in outs.values())==Counter({g:len(OUT[g]) for g in mix}))
    lo,hi=m.limits({'outputs':outs})
    c.check(lo<=mean<hi)
    return dict(outputs=outs,allocation=mix),lo,hi


def cap_for_picks(case,picks,book,extra):
    """Reprice only observed E / B items under their original site fees."""
    legs=[i for i,x in enumerate(picks) if x[0] in (E,B)]
    c.check(1<=len(legs)<=2)
    mark=m.mark(case,picks,book,extra)
    if mark['missing'] or mark['peak']>.45 or mark['minimum']<12:
        return None
    def net(factor):
        revised=[x[:3]+(x[3]*factor,)+x[4:] if j in legs else x for j,x in enumerate(picks)]
        return m.mark(case,revised,book,extra)
    if not net(0.)['passed']:
        return None
    low,high=0.,1.
    if mark['passed']:
        low=1.
    else:
        for _ in range(48):
            mid=(low+high)/2
            if net(mid)['passed']:
                low=mid
            else:
                high=mid
    original=sum(picks[i][3] for i in legs)
    return dict(observed_total=original,boundary=low*original,discount=1.-low,
                observed_net=mark['net'],legs=legs,picks=[[x[5],x[2],x[3],x[4]] for x in picks])


def examine(label,rows,orders,extra,stop=None):
    p=profile(label)
    book={n:q[:3] for n,q in orders.items()}
    out=[]
    for tag,mean,mix in PROBES[label]:
        if stop and stop.is_set():
            raise wx.Problem('STOPPED')
        case,lo,hi=corners(p,mean,mix)
        names=case['outputs']
        missing=[n for n in names if len(book.get(n,[]))<3]
        low=[n for n in names if n not in missing and book[n][2]*.9506*.98<12.]
        record=dict(tag=tag,mix=mix,interval=[lo,hi],titles=list(names),missing=missing,
                    below_floor=low,observed=None,conditional=None)
        out.append(record)
        if missing:
            record['status']='missing_depth'
            continue
        chosen=m.plan(rows,mix,lo,hi,extra,budget=35000)
        record['search_complete']=chosen['complete']
        pick=chosen['chosen']
        if pick:
            record['observed']=m.mark(case,pick,book,extra)
        record['status']=('below_floor' if low else 'limited' if not chosen['complete']
                          else 'no_basket' if not pick else 'candidate' if record['observed']['passed']
                          else 'below_gate')
        if low or not ({E,B}&mix.keys()):
            continue
        # Real wear, distinct physical items. Pay zero for the two anchor groups
        # only in the search for inexpensive support. Re-check using full prices.
        trial=[x[:3]+(0.,)+x[4:] if x[0] in (E,B) else x for x in rows]
        free=m.plan(trial,mix,lo,hi,extra,budget=35000)
        record['support_complete']=free['complete']
        index={(x[1],x[2]):x for x in sorted(rows,key=lambda x:-x[3])}
        candidates=[]
        for selected in (pick,free['chosen']):
            if selected:
                original=[index[x[1],x[2]] for x in selected]
                v=cap_for_picks(case,original,book,extra)
                if v:
                    candidates.append(v)
        record['conditional']=min(candidates,key=lambda v:v['discount'],default=None)
    return out


def render(data):
    def money(x):
        return '缺' if x is None else f'{x:.3f}'
    def table(headers,lines):
        return ('<div><table><thead><tr>'+''.join('<th>'+escape(x)+'</th>' for x in headers)+
                '</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+escape(x)+'</td>' for x in row)+
                '</tr>' for row in lines)+'</tbody></table></div>')
    codes={'missing_depth':'缺第三笔','below_floor':'低于回款线','limited':'搜索未完',
           'no_basket':'未配齐','candidate':'模型候选','below_gate':'未通过'}
    import flex314
    result=data['result']
    overview='<p>'+escape(flex314.summary(data))+'</p>'
    compare=[]
    for label,choice in [('第三笔净额最高',result['best_third']),('回款与集中度合格后',result['best_gate'])]:
        if not choice:
            continue
        net=choice['net']
        description=' + '.join(f'{g} × {n}' for g,n in choice['mix'].items())
        funding=' + '.join(f'{g} × {n}' for g,n in choice['venues'].items())
        compare.append([label, description,funding,money(choice['cost']),*map(money,net),
                        money(max(0.,-1.-net[2])), '通过' if choice['passed'] else '未通过'])
    if compare:
        overview+=table(['已找到的组合','配比','采购站点','总成本','第一笔净额','第二笔净额',
                         '第三笔净额','距亏 1 美元还差','综合检查'],compare)
        overview+='<p>两行可能是同一炉。W 代表 Waxpeer。距目标的差值仅衡量金额。综合检查还要求单项回款和集中度合格。搜索未完时，已找到的组合只供对照。</p>'
    cases=[]
    for v in data['routes']:
        mark=v['observed']
        terms=v['conditional']
        cases.append([v['tag'],' + '.join(f'{n} × {k}' for n,k in v['mix'].items()),
                      codes[v['status']],money(mark['net'][1]) if mark else '—',
                      money(mark['net'][2]) if mark else '—',
                      money(terms['boundary']) if terms else '—'])
    books=data['orders']
    ladder=[[n]+[money(q[j] if j<len(q) else None) for j in (0,1,2,4)]+
             ['缺第三笔' if len(q)<3 else '低于回款线' if q[2]*.9506*.98<12 else '达回款线']
             for n,q in books.items()]
    return ('''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>PYCSON 3.14.11</title><style>body{font:16px/1.7 system-ui,sans-serif;color:#16344a;margin:4% auto;max-width:1100px;padding:1em}
div{overflow:auto}table{border-collapse:collapse;width:100%;white-space:nowrap}th,td{padding:9px;text-align:left;border-bottom:1px solid #c5d8df}
th{background:#124a50;color:white}h2{color:#066051}tr:nth-child(even){background:#f1f6f8}</style>'''
            +'<h1>PYCSON 3.14.11</h1><p>'+escape(TITLES[data['profile']])+'　'+escape(data['bjt'][0])+
            '　｜　美元 / 炉</p><p>各方案使用当轮双读。第二笔至少赚 1 美元，第三笔严格为正，同时检查最低回款和集中度。</p>'+
            '<h2>当前挂牌动态配平</h2>'+overview+
            '<h2>指定配比与产物档位</h2>'+table(['档位','配比','结果','第二笔净额','第三笔净额','假设补料合计临界价'],cases)+
            '<p>临界价只适用于同一份 JSON 中 conditional 对应的材料、平台与磨损。它可与原价最优组合不同。等于临界价可能仍不通过。横线代表无可报告的试算。搜索未完时只展示已找到的候选。</p>'+
            '<h2>各产物无条件买单</h2>'+table(['StatTrak 产物与档位','第一笔','第二笔','第三笔','第五笔','单项检查'],ladder)+
            '<p>每个出口第三笔乘 0.9506 × 0.98 至少 12 美元。匿名订单无法证明买家独立。仅做模型核验，未下单。</p>')


def measure(key,other,label,extra,folder,notify,stop):
    import watch314 as watch
    from connect314 import recollect
    from health314 import preflight
    from rotate314 import save
    folder=Path(folder)
    preflight(folder)
    def collect():
        return watch.run(key,other,label,extra,notify,stop,dynamic=True,diagnostic=True)
    data,restarts=recollect(collect,notify,stop)
    data.update(format='depth31411',availability_restarts=restarts)
    path=folder/('depth31411_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json')
    if path.exists():
        raise FileExistsError()
    save(path,data)
    try:
        with path.with_suffix('.html').open('x',encoding='utf8') as h:
            h.write(render(data))
    except OSError:
        return '已保存 '+path.name+'。HTML 写入失败。'
    import flex314
    return flex314.summary(data)+'\n已保存 '+path.name+' 和同名 HTML。'


if __name__=='__main__':
    import watch314
    watch314.main(dynamic=True,rotation=(TITLES,measure),spectrum=True)
