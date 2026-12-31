"""Offline paired checks using the actual FocusRecheck desktop writer."""
from recheck_offline import simulate,json,patch
import anchor8


class Probe:
    def __init__(self,case):
        self.case=case

    def replay(self,root,q):
        from ReviewEight import review
        r=review(root,1,4)
        assert r['anchor8']==q.get('anchor8') and not r['independent_samples_added']
        assert 'abcdef01' not in json.dumps(r)
        for session,scan in ((2,4),(1,3),(1,800)):
            try:review(root,session,scan)
            except ValueError:continue
            raise AssertionError('wrong scan accepted')

    def setup(self,lots,extra):
        if self.case=='ten':return
        del lots[8:]
        extra.clear()
        if self.case=='seven':lots.pop()

    def material(self,j,m,rows):
        if not j:return
        if (self.case,m) in [('mid',2),('last',3)]:rows.pop()
        if (self.case,m)==('price',3):rows[0]['price']+=1

    def book(self,j,n,rows):
        if not j:return
        q=rows[-1]
        if self.case=='wear':q['filters']={'float_min':.16,'float_max':.24}
        if self.case=='short':q['by']=None
        if n!=2:return
        if self.case=='blank':q['by']=' '
        if self.case=='duplicate':q.update(id=913,by=rows[-2]['by'].upper())
        if self.case=='refill':q['id']=910
        if self.case=='different':q.update(id=911,by=rows[0]['by'])
        if self.case=='rebind':q.update(by=rows[0]['by'])
        if self.case=='exhausted':q['filled']=q['amount']
        if self.case=='limit':q['filters']={'float_max':.201}
        if self.case=='lock':q['allow_trade_locked']=True
        if self.case=='quote':q['price']-=1
        if self.case=='seed':q['filters']={'paint_seeds':[2]}


def run(case,enabled):
    probe=Probe(case)
    with patch.object(anchor8,'attach',anchor8.attach if enabled else lambda *a:None):
        r=simulate('edge' if case!='late' else 'late',True,probe=probe)
    q=probe.report['latest']
    assert q['scan']==4
    return dict(previous=r,anchor8=q.get('anchor8'),
                first=probe.report.get('first_anchor8',{}).get('scan'))


def main():
    out={}
    for case in 'ok wear short blank duplicate refill different rebind exhausted limit lock quote seed mid last price late seven ten'.split():
        a,b=run(case,False),run(case,True)
        assert a['previous']==b['previous'] and not a['first'] and not a['anchor8']
        r=b['previous']
        assert bool(r['pressure'])==bool(r['first'])==(case=='ten'),(case,b)
        assert bool(b['first'])==(case in ('ok','wear')),(case,b)
        v=b['anchor8']
        if case in ('short','mid','last','price','late','seven','rebind','ten'):
            assert v is None,(case,b)
        else:
            assert r['bracket']==8 and v['net_ev_usd'] is None and not v['verified_buyers']
            assert v['unchanged_top_orders']==[5,5,5,5 if b['first'] else 4],(case,b)
            assert not v['ten_locked'] and v['first']==[5]*4
            if case not in ('ok','wear'):assert v['normalized_mean']==out['ok']['anchor8']['normalized_mean']
        out[case]=b
    print(json.dumps(out,indent=2))


if __name__=='__main__':main()
