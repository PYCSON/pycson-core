"""Test the one-dollar hurdle with at most 10% cheaper materials, then
tighten the newest Classified StatTrak threshold at five-basis-point steps."""
from frontier311 import *
def goal():
    result={}
    for s in HISTORY+LIVE311:
        z=get('front311_'+s);r=result[s]=dict(ten=[],extra=None)
        for g in GROUPS:
            if get('route311_'+s+'_'+g)['d1000']['ub']<=1:continue
            w=z[g]['d1000']
            if w['flag']=='no':continue
            if w['top']['line']<=1:
                w=scenario(s,g,0,1000,False,1)
                if w['flag']=='open':w=close311(s,g,0,1000,False,1)
            assert w['flag']!='open'
            if w['flag']=='yes':
                assert w['top']['line']>1
                r['ten'].append(g)
        if s in LIVE311:
            g='Cla_ST'
            assert g not in r['ten']
            a=200;b=220;top=None
            while b-a>1:
                j=(a+b)//2;w=scenario(s,g,0,5*j,False,1)
                if w['flag']=='open':w=close311(s,g,0,5*j,False,1)
                assert w['flag']!='open'
                if w['flag']=='no':a=j
                else:b=j;top=w['top']
            assert top and top['line']>1 and top['discount']==b*5
            r['extra']=dict(bps=b*5,label=top['label'],ev=top['line'],ask=top['ask'],gross=top['gross'])
        print(s,r,flush=True)
    dump('goal311',result)
if __name__=='__main__':goal()
