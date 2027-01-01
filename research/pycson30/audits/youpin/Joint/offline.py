"""Local Chromium + synthetic network/DOM. All requests fulfilled or aborted in memory."""
import asyncio
from email.utils import formatdate
import json
import argparse
import time
from collections import Counter

from observe import WAX, UU, PC, Stop, once, sequence, anchor


def check_safety():
    for times,reason in [([[[101,102],[101,103]],[[103,104]]*4],'stage_overlap'),
                         ([[[101,102],[101,30101]]],'outside_30s')]:
        try:
            sequence(times,100)
        except Stop as e:
            assert str(e)==reason
        else:
            raise AssertionError(reason)
    try:
        anchor([[['1',2000,500,True]]*2,[]])
    except Stop as e:
        assert str(e)=='duplicate_listing'
    else:
        raise AssertionError('listing')
    return ['stage_overlap','outside_30s','duplicate_listing']


def wax(i,change):
    title=['StatTrak™ AUG | Death by Puppy (Field-Tested)','StatTrak™ UMP-45 | Neo-Noir (Well-Worn)'][i]
    html = f'<h1>{title}</h1><div class="sale-rows-list">'
    for k in range(8):
        n = str(70000000000+i*10+k)
        if change=='extras' and k>=[2,6][i]:
            n = str(71000000000+i*10+k)
        if change=='replace' and k==0:
            n = str(79999999999-i)
        price='3.98' if change=='reprice' and k==0 else '4.99'
        minutes='5m' if change=='delay' and k==0 else '1m'
        html+=f'''<div class="sale-order-row"><a href="{WAX[i]}?id={n}"></a>
        <div>{['FT','WW'][i]}</div><div>0.{[2010,3910][i]+k}</div>
        <div>${price}</div><div>{minutes}</div><button aria-label="Add to cart"></button></div>'''
    return html+'</div>'


def request_body(i,scenario):
    data=dict(templateId=int(UU[i].split('=')[-1]),pageIndex=1,pageSize=30)
    if i==1 and scenario=='filtered':
        data['minAbrade']=0.20
    if i==1 and scenario=='extra':
        data['unrecognized']='PRIVATE'
    return json.dumps(data)


def offer(i,scenario,reading=1):
    id_=int(UU[i].split('=')[-1])
    title=['格洛克 18 型','M4A1消音版','AWP','法玛斯'][i]+'（StatTrak™） | '+['大金牙','蒸汽波','野火','纪念碑'][i]+' (久经沙场)'
    data=[dict(templateId=id_,userId=84000000+k,purchaseNo=str(8800000000000000000+k),
               purchasePrice=855+k,surplusQuantity=1,minAbrade=0.15,maxAbrade=0.38)
          for k in range(5)]
    # Both reads carry the same unresolved condition or inconsistent account.
    if i==0 and scenario=='condition_gold':
        data[-1]['conditions']={'pattern':'PRIVATE'}
    if i==0 and scenario=='unknown_gold':
        data[-1]['unrecognizedConstraint']='PRIVATE'
    if i==2 and scenario=='conflict_fire':
        data[-1]['buyerId']=data[0]['userId']
    if i==2 and scenario=='text_fire':
        data[-1]['abradeText']='PRIVATE'
    if scenario in ('separate','stacked','partial_band'):
        data=[dict(data[0], userId=84000000+k, purchaseNo=str(8800000000000000000+i*100+k),
                   purchasePrice=p) for k,p in enumerate((420,410,400,390,300,200,100))]
        if scenario=='stacked':
            data[1]['userId']=data[2]['userId']=data[0]['userId']
        if scenario=='partial_band':
            data[0]['userId']=data[4]['userId']
            data[0]['maxAbrade']=0.16
    if i==1 and scenario.startswith('prefix_'):
        data=[dict(data[0],userName='PRIVATE'+str(k),userId=84000010+k,
                   purchaseNo=str(8800000000000000010+k),purchasePrice=p)
              for k,p in enumerate((951,941,941,921,881,861))]
        if scenario!='prefix_clean':
            data[1]['userId']=data[0]['userId']
            data[1]['userName']=data[0]['userName']
        if scenario=='prefix_text':
            for r in data:
                del r['minAbrade'],r['maxAbrade']
                r['abradeText']='PRIVATE'
        if reading==2:
            data.reverse()
    if i in (1,2) and scenario=='dual_rank':
        for j in range(i+1):
            data.append(dict(data[0],userName='PRIVATE'+str(j),purchasePrice=900,
                             userId=84000010+j,purchaseNo=str(8800000000000000010+j)))
        if reading==2:
            data.reverse()
    if i==2 and scenario.startswith('join_'):
        for k,r in enumerate(data):
            r['userName']='PRIVATE'+str(k)
            if k<3:
                r['purchasePrice']=900
        if scenario=='join_collision':
            data[0]['userName']=data[1]['userName']
        if scenario=='join_repeat':
            data[0]['userId']=data[1]['userId']
        if scenario=='join_missing':
            del data[0]['userId']
        if scenario=='join_band':
            data[0]['maxAbrade']=0.16
        if reading==2:
            if scenario=='join_switch':
                data[0]['userId']=84000097
            if scenario=='join_replace':
                data[0]['purchaseNo']='8800000000000000099'
            data.reverse()
    if i==3 and scenario.startswith('balance_'):
        if scenario=='balance_same':
            data.append(dict(data[0],purchaseNo='8800000000000000017',purchasePrice=900))
            data[0]['userId']=data[1]['userId']
            data[-1]['userId']=data[1]['userId']
        if scenario=='balance_rank':
            data.append(dict(data[0],purchaseNo='8800000000000000018',purchasePrice=900))
        row=data[-1]
        row.update(purchaseNum=3,supplyQuantity=reading-1,surplusQuantity=4-reading)
        if reading==2:
            if scenario=='balance_edit':
                row.update(purchaseNum=2,supplyQuantity=0)
            if scenario=='balance_owner':
                row['userId']=84000097
            if scenario=='balance_terms':
                row['unknownCondition']='PRIVATE'
            if scenario=='balance_wear':
                row['maxAbrade']=0.16
        if scenario=='balance_out':
            row['maxAbrade']=0.16
    if i==1:
        if scenario=='gap':
            for r in data:
                r.update(minAbrade=0.249,maxAbrade=0.252)
        if scenario=='relay':
            # Fifth account changes precisely at .24705 after guarding.
            data.append(dict(data[4],userId=84000005,purchaseNo='8800000000000000005',
                             purchasePrice=860,minAbrade=0.24655,maxAbrade=0.24775))
            data[4]['maxAbrade']=0.24755
        if scenario=='ties':
            data[0]['purchasePrice']=856
        if scenario=='repeat':
            data[0]['userId']=84000001
        if scenario=='unreachable':
            for r in data:
                r['maxAbrade']=0.20
        if scenario=='text_only':
            for r in data:
                del r['minAbrade'],r['maxAbrade']
                r['abradeText']='PRIVATE'
        if scenario=='anonymous':
            for r in data:
                del r['userId']
    body={'data':{'purchaseOrderResponseList':data}}
    request=request_body(i,scenario)
    html=f'''<div role="tab" aria-selected="true">当前求购</div><div role="tabpanel">
    <table><thead><tr><th>饰品</th><th>买家</th><th>数量</th><th>求购单价</th><th>操作</th></tr></thead>
    <tbody><tr><td>...</td></tr></tbody></table></div><script>
    fetch("{PC}",{{method:"POST",body:JSON.stringify({request})}}).then(r=>r.json()).then(b=>{{
    document.querySelector('tbody').innerHTML=b.data.purchaseOrderResponseList.map(r=>
    '<tr><td>{title}</td><td>'+(r.userName??'PRIVATE')+'</td><td>x '+r.surplusQuantity+'</td><td>¥'+r.purchasePrice+'</td><td>供应</td></tr>').join('');
    }})</script>'''
    return html,body


async def simulate(browser,case):
    ctx=await browser.new_context(service_workers='block', accept_downloads=False,
                                  viewport={'width':1440,'height':940})
    cnt=Counter()
    # A browser request must be fulfilled by this fixture or aborted. Never
    # forward any navigation, even an unexpected background resource.
    if case not in CASES:
        raise ValueError('unknown offline case')
    async def fixture(route):
        req=route.request
        u=req.url
        cnt[u]+=1
        if u in WAX:
            j=cnt[u]
            change=case if (j==2 and case!='delay') or (j==3 and case=='delay') else ''
            html=wax(WAX.index(u),change)
        elif u in UU:
            if cnt[u]==2:
                await asyncio.sleep(1.05)
            html=offer(UU.index(u),case)[0]
        elif u==PC:
            i=UU.index(req.frame.url)
            await route.fulfill(json=offer(i,case,cnt[req.frame.url])[1],headers={
                'Access-Control-Allow-Origin':'https://www.youpin898.com',
                'date':formatdate(time.time(),usegmt=True),'age':'300' if case=='stale' else '0'})
            return
        else:
            await route.abort()
            return
        await route.fulfill(content_type='text/html; charset=utf-8',body=html)
    await ctx.route('**/*',fixture)
    await ctx.set_offline(True)
    try:
        z=await once(browser,ctx,debug_fixture=True)
        print(case,z['status'],z['checks'],cnt[PC],flush=True)
        if case=='ok':
            assert z['checks']==[[2,6]]*3 and len(z['stages'])==5, z
            assert len(z['reads'])==2 and all(len(group)==4 for group in z['reads']), z
            assert all(r['positive']==5 and r['clock'] and r['match']=='matched'
                       for group in z['reads'] for r in group), z
            assert all(x['stats']['unique_display_codes']==5 for x in z['four']['items']), z
            assert z['outer_unique'] and not z['eligible_windows'], z
        assert all(x not in json.dumps(z) for x in ('PRIVATE','7000000000','880000000000','8400000'))
        assert z['ev'] is None and z['locked'] is False and not z['verified_buyers']
        check_diagnostic(case,z)
        if case in ('replace','reprice','stale','filtered','extra'):
            assert cnt[PC]==4, z
        else:
            assert cnt[PC]==8, z
        if case=='unreachable':
            assert z['four']['unique'] and not z['outer_unique']
        return z['status']
    finally:
        await ctx.close()


BLOCKS={'condition_gold':(0,'terms'),'unknown_gold':(0,'other'),
        'text_fire':(2,'terms'),'conflict_fire':(2,'account')}
CASES={**{s:'no_numeric_overlap' for s in BLOCKS},'prefix_clean':'ties_only','prefix_repeat':'ties_only','prefix_text':'no_numeric_overlap',
       'dual_rank':'conditional_candidates','join_ok':'ties_only','join_collision':'ties_only',
       **{'join_'+s:'no_numeric_overlap' for s in ('repeat','switch','replace','missing','band')},
       **{'balance_'+s:'no_numeric_overlap' for s in
          ('down','edit','owner','terms','same','wear','out')},
       'balance_rank':'conditional_candidates','separate':'conditional_candidates','stacked':'conditional_candidates',
       'partial_band':'conditional_candidates','ok':'conditional_candidates','gap':'no_whole_order_support',
       'extras':'no_retained_pair','relay':'no_whole_order_support','replace':'originals_changed',
       'reprice':'originals_changed','delay':'originals_changed','ties':'ties_only',
       'repeat':'no_numeric_overlap','unreachable':'no_numeric_overlap',
       'anonymous':'no_numeric_overlap','stale':'unbound','text_only':'no_numeric_overlap',
       'filtered':'filtered_or_extra','extra':'filtered_or_extra'}


def check_diagnostic(case,z):
    assert z['status']==CASES[case], z
    if case in BLOCKS:
        i,reason=BLOCKS[case]
        stats=z['four']['items'][i]['stats']
        assert stats['numeric_screen']==dict(before_accounts=5,after_accounts=4,blocked_rows={reason:1})
        assert z['ten']['pairs']==28
        for mode in ('unique','grouped','with_ties','with_decrease'):
            assert not z['ten'][mode]['joint_support']
            assert z['ten'][mode]['best_min_depth']==4
        assert not z['ten']['rank_limit']['supported_pairs']
    if case=='ok':
        watches=z['material_watch']
        assert len(watches)==2 and len(watches[1]['samples'])>=3
        for wave,stage in zip(watches,z['stages'][1::2]):
            a,b=wave['wave_ms']
            samples=wave['samples']
            assert samples[0][1]<a<=b<samples[-1][0]
            assert all(a<=start<=end<=b for start,end in stage)
            assert wave['completed'] and wave['max_gap_ms']<=1000
            assert all(r[2:]==[2,6] for r in samples)
    assert not any(w in json.dumps(z) for w in ('pendingRanks','pendingTies','pendingGroups','group_ranks','pendingSensitivity','tie_ranks','labels','whole_band','purchasePrice'))
    if 'ten' in z and 'unique' in z['ten']:
        bounds=z['ten']['rank_limit']
        assert bounds['supported_pairs']==z['ten']['unique']['joint_support']
        if not bounds['supported_pairs']:
            assert bounds['limits']=={}
        tie=z['ten']['with_ties']
        assert bounds['supported_pairs']<=tie['joint_support']<=z['ten']['grouped']['joint_support']
        assert tie['rank_limit']['supported_pairs']==tie['joint_support']
        relaxed=z['ten']['grouped']
        assert relaxed['joint_support']==relaxed['rank_limit']['supported_pairs']
        if case.startswith('prefix_'):
            stats=z['four']['items'][1]['stats']
            pressure=stats['account_pressure']
            repeat=case!='prefix_clean'
            text_only=case=='prefix_text'
            assert pressure['rows']==6 and pressure['unmatched']==[0,0]
            assert pressure['accounts']==6-int(repeat)
            assert [r['tied_shared_accounts'] for r in pressure['residual234']]==[int(repeat)]*3
            losses=[r['drop_fen'] for r in pressure['residual234']]
            assert losses==([2000,4000,2000] if repeat else [0,0,0])
            assert stats['closed_tie_rows']==(0 if text_only else 2)
            assert relaxed['joint_support']==tie['joint_support']==(0 if text_only else 28)
            assert not bounds['supported_pairs']
            print('prefix control',case,losses,relaxed['joint_support'],flush=True)
        elif case=='dual_rank':
            assert [r['stats']['closed_tie_rows'] for r in z['four']['items']]==[0,2,3,0]
            assert tie['extra_pairs']==0 and tie['repriced_pairs']==28
            assert bounds['limits']['stage']['gross234_cny']==[857,856,855]
            stage=tie['rank_limit']['limits']['stage']
            g=stage['gallery']
            expected=[round((10*a+g*b+(10-g)*c)/20,5)
                      for a,b,c in zip([857,856,855],[859,858,857],[900,859,858])]
            assert stage['gross234_cny']==expected
            print('dual rank control',g,bounds['limits']['stage']['gross234_cny'],expected,flush=True)
        elif case.startswith('join_'):
            assert all(r[2]['tie_matched_rows']==(0 if case=='join_collision' else 3) for r in z['reads'])
            assert z['four']['items'][2]['stats']['closed_tie_rows']==(3 if case=='join_ok' else 0)
            assert not bounds['supported_pairs']
            if case=='join_collision':
                assert relaxed['extra_pairs']==28 and not tie['extra_pairs']
            assert tie['extra_pairs']==(28 if case=='join_ok' else 0)
            assert tie['best_min_depth']==(5 if case=='join_ok' else 2)
            print('tied control',case,z['ten']['unique']['best_min_depth'],
                  tie['best_min_depth'],tie['extra_pairs'],flush=True)
        else:
            assert not tie['extra_pairs'] and not tie['repriced_pairs']
        alt=z['ten']['with_decrease']
        assert alt['rank_limit']['supported_pairs']==alt['joint_support']
        if case.startswith('balance_'):
            primary=z['ten']['unique']
            assert all(group[3]['reconciled_positive']==1 for group in z['reads'])
            assert all(group[0]['reconciled_positive']==0 for group in z['reads'])
            assert primary['joint_support']==(28 if case=='balance_rank' else 0)
            assert alt['extra_pairs']==(28 if case=='balance_down' else 0)
            assert alt['repriced_pairs']==(28 if case=='balance_rank' else 0)
            assert alt['best_min_depth']==(5 if case in ('balance_down','balance_rank') else 4)
            if case=='balance_rank':
                assert bounds['limits']['stage']['gross234_cny'][1]==856
                assert alt['rank_limit']['limits']['stage']['gross234_cny'][1]==856.20
            print('balance control',case,primary['best_min_depth'],alt['best_min_depth'],
                  alt['extra_pairs'],alt['repriced_pairs'],flush=True)
        else:
            assert not alt['extra_pairs'] and not alt['repriced_pairs']
    if case in ('separate','stacked','partial_band'):
        expected={'separate':[400,390,300],'stacked':[300,200,100],'partial_band':[390,300,200]}
        limits=bounds['limits']
        assert bounds['supported_pairs']==28 and limits['stage']['purchase_cents']==4990
        assert limits['stage']['gross234_cny']==expected[case], bounds
        assert (limits['stage']['fx_approx']>7)==(case=='separate')
        print('synthetic price comparison',case,limits['stage']['gross234_cny'],
              limits['stage']['fx_approx'],flush=True)
    if case in ('ok','gap','extras','relay','ties','repeat','anonymous','text_only'):
        t=z['ten']
        assert t['pairs']==(0 if case=='extras' else 28), t
        assert t['unique']['joint_support']==(28 if case=='ok' else 0), t
        assert t['grouped']['joint_support']==(28 if case in ('ok','ties') else 0), t
        if case=='relay':
            assert t['unique']['best_min_depth']==4 and z['outer_unique'], z
        if case=='gap':
            assert t['unique']['product_support']==[28,0,28,28], t
        if case=='extras':
            assert t['status']=='no_pair', t
    if case in ('extra','filtered'):
        assert len(z['reads'])==1 and len(z['reads'][0])==4 and 'four' not in z
        assert [p['filtered_or_extra'] for p in z['reads'][0]]==[False,True,False,False]
        assert z['reads'][0][1]['linked_accounts']==5
    if case=='text_only':
        assert all(r[1]['text_only_positive']==5 for r in z['reads'])
        stats=z['four']['items'][1]['stats']
        assert stats['text_without_range_codes']==5 and stats['numeric_range_codes']==0
    if case in ('anonymous','repeat','ok'):
        expected={'anonymous':0,'repeat':4,'ok':5}[case]
        assert all(r[1]['linked_accounts']==expected for r in z['reads'])
    assert 'PRIVATE' not in json.dumps(z)


async def main():
    from playwright.async_api import async_playwright
    print('SYNTHETIC ONLY',check_safety())
    async with async_playwright() as pw:
        parser=argparse.ArgumentParser()
        parser.add_argument("--browser", choices=["msedge","chrome","chromium"],default="msedge")
        browser=await pw.chromium.launch(channel=parser.parse_args().browser)
        print('Chromium',browser.version)
        try:
            for case,expected in CASES.items():
                status=await simulate(browser,case)
                assert status==expected,case
        finally:
            await browser.close()
    print('PASS')


if __name__=='__main__':
    asyncio.run(main())
