"""Paired synthetic desktop reads with a real temporary journal. No network."""
from anchor8_offline import Probe,simulate,patch,json
from ReviewEight import review
import pagehold


class Books(Probe):
    def setup(self,lots,extra):
        if self.case.startswith('eight'):super().setup(lots,extra)

    def replay(self,root,q):
        r=review(root,1,4)
        assert r['page5']==q.get('page5') and r['independent_samples_added']==0
        assert 'abcdef01' not in json.dumps(r)

    def book(self,j,n,rows):
        if not j:return
        case=self.case
        if case=='jump':
            for r in rows:r['price']=22000
        if n!=2 or case=='stable':return
        q=rows[-1]
        new=[]
        for k in range(20 if case in ('all','jump') else 1):
            r=rows[k] if case in ('all','jump') else q
            new.append(dict(r,id=701+k,price=42000,
                by=f'abcdef01-ff00-4000-aaaa-{701+k:012d}'))
        if case in ('same_user','eight_same'):new[0]['by']=q['by'].upper()
        if case=='same_price':new[0]['price']=q['price']
        if case=='bad_band':new[0]['filters']={'float_max':.16}
        if case=='other_condition':q['filters']={'float_min':.16}
        if case=='lock':q['allow_trade_locked']=True
        if case=='lost':rows.pop()
        if case=='new_key':q['id']=810
        if case=='changed':q['price']-=2
        if case=='filled':q['filled']+=1
        if case=='empty':q['filled']=q['amount']
        if case=='anonymous':q['by']=None
        if case=='identity':q['by']=rows[1]['by']
        if case=='eight_lost':rows.pop()
        rows[:0]=new


def compare(case,enabled):
    probe=Books(case)
    with patch.object(pagehold,'observe',pagehold.observe if enabled else lambda *args:None):
        prev=simulate('late' if case=='late' else 'edge',True,probe=probe)
    q=probe.report['latest']
    assert q['scan']==4 and q['status']!='unknown'
    v=q.get('page5')
    if v:
        assert not prev['pressure'] and not prev['first'] and prev['bracket']==v['items']
        assert not v['verified_buyers'] and not v['ten_locked'] and v['net_ev_usd'] is None
        assert v['original_orders']==[5]*4 and min(v['still_top'])<5
        assert probe.report['first_page5_'+str(v['items'])]==q
        assert ('pressure_only' in v)==(v['items']==10)
        if v['items']==10:
            assert v['pressure_only']['first']==q['wear_screen']['pressure_only']
    return prev,v


if __name__=='__main__':
    positive='eight eight_same ten same_price same_user all jump'.split()
    negative='stable bad_band other_condition lock lost new_key changed filled empty anonymous identity eight_lost mid last price late'.split()
    results={}
    for case in positive+negative:
        old,missing=compare(case,False)
        current,v=compare(case,True)
        assert old==current and not missing and bool(v)==(case in positive),(case,current,v)
        results[case]=dict(baseline=old,page5=v)
    assert results['all']['page5']['outside_top']==[5]*4
    assert results['same_user']['page5']['same_account_other_order']==[0,0,0,1]
    jump=results['jump']['page5']['pressure_only']
    assert not jump['first'][0]['stress_line'] and jump['second'][0]['stress_line']
    assert not jump['both_stressed_6']
    print(json.dumps(results,indent=2))
