from diff381 import *
def compare(s):
    m=get('map381_'+s)
    q=public(get(s)['top'])
    ans={}
    for g in GROUPS:
        p=get('radar_noon_'+g+'_one')
        before=material(p['d'])
        gates=paired_rows(p['menu'],before,1000)
        mp=m[g]['to']
        targets={str(mp[int(i)])for i in p['d']if mp[int(i)]}
        changed={str(i)for i in m[g]['new']+m[g]['cuts']}
        a={}
        with gzip.open(LAB/(s+'_'+g+'.tsv.gz'),'rt',encoding='utf8')as f:
            for ln in f:
                i,n,pr,w=ln.strip().split('\t')
                if i in changed or i in targets:
                    x=item('manual',i,i,n,w,int(pr))
                    if safe(x):a[i]=x
        active=[];passed=[];hits=set()
        for r in gates:
            ids=tuple(str(mp[int(i)])for i in r['ids'])
            if all(i in a for i in ids):active.append(dict(r,ids=ids))
        for r,x,y in pair_hits(active,[v for i,v in a.items() if i in changed]):
            ids=tuple(sorted(r['ids']+(x.asset,y.asset)))
            if ids in hits:continue
            hits.add(ids);t=[a[i]for i in ids]
            if evaluate(t,q):
                z=report(t,q)
                if z['extra']>=1 and min(o['q'][0]for o in z['out'])*.98*.97*.98>=12000:passed.append(z)
        ans[g]=dict(rules=len(gates),active=len(active),hits=len(hits),passed=len(passed))
    print(s,{k:sum(v[k]for v in ans.values()) for k in next(iter(ans.values()))},flush=True)
    dump('pairmatch381_'+s,ans)
if __name__=='__main__':
    for s in sys.argv[1:]:
        for _ in range(250):
            if (LAB/('match381_'+s+'_Cla_Normal_one.gz')).is_file():break
            time.sleep(1)
        compare(s)
