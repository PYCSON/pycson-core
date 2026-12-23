"""Locate the first hypothetical incremental drop on changed materials only.
Monotone grid search. A positive result always requires a repriced basket."""
from frontier311 import *
def scan():
    result=[]
    for s in MAP:
        z=get('front311_'+s)
        for g,v in z.items():
            assert v['change1000']['flag']=='no'
            if v['change2000']['flag']=='no':continue
            assert v['change2000']['flag']=='yes'
            for goal in [0,1]:
                tries={}
                def solve(j):
                    if not goal and j==40:r=v['change2000']
                    else:
                        r=scenario(s,g,0,j*50,True,goal)
                        if r['flag']=='open':r=close311(s,g,0,j*50,True,goal)
                    if r['flag']=='open':raise RuntimeError((s,g,j,goal))
                    x=r['top'];tries[j]=x
                    return r['flag']=='yes'
                a=20;b=40
                if not solve(b):continue
                while b-a>1:
                    m=(a+b)//2
                    if solve(m):b=m
                    else:a=m
                p=tries[b];assert p['line']>goal and p['core']==0 and p['changed']>0
                result.append(dict(panel=s,group=g,goal=goal,bps=b*50,count=p['changed'],basis=p['basis'],gross=p['gross'],
                    ask=p['ask'],ev=p['card'],after=p['line'],label=p['label']))
                print(s,g,goal,b*50,p['changed'],round(p['card'],3),round(p['line'],3),flush=True)
    dump('shock311',result)
if __name__=='__main__':scan()
