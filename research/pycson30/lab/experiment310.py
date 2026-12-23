"""Price comparison with change quotas. Inputs never leave the local replay."""
from deck39 import *
from itertools import chain
from hashlib import sha256
NEW=['base310','next310','last310']
MAP.update(next310='map310_next310',last310='map310_last310')
PRE={'next310':'base310','last310':'next310','future39':'market39','later381':'noon',
    'ahead':'pulse','final38':'pulse','hold38':'pulse'}
def model(k):
    # Amounts in dollars. 3% procurement reserve is common to all.
    if k=='card'or k.startswith('new'):return float(A),float(R)*.98,float(FIX)
    if k=='bank':return 1.03*1.015*float(CARRY),float(R)*.98,float(FIX)
    return 1.03*float(CARRY),.9506*.98*.99*(.995 if k=='friction'else 1),(.50 if k=='friction'else 0)
def calc310(s,g,restrict=None,suffix=''):
    banned=[str(i) for i,c in enumerate(groups(g.split('_')[0]))if c in BLOCK]
    stream=WORK/(s+'-'+g+'.txt')
    cmd=[str(WORK/'basket310'),*banned]
    with stream.open() as src:
        if restrict is None:
            raw=subprocess.check_output(cmd,stdin=src,text=True)
        else:
            head=next(src);rows=[]
            for row in src:
                if row.startswith('-1'):break
                i,c,p,w,f=row.split()
                if i in restrict:rows.append(f'{i} {c} {p} {w} 0\n')
                elif f=='1':rows.append(row)
            raw=subprocess.check_output(cmd,input=head+''.join(rows)+'-1\n'+src.read(),text=True) if len(rows)>=10 else ''
    data={};need=set()
    for line in raw.splitlines():
        k,u,b,c,*ids=line.split()
        data[k]=(int(u),int(b),ids);need.update(ids)
    t={};fresh=changed(s,g);q=public(get(s)['top'])
    with gzip.open(LAB/(s+'_'+g+'.tsv.gz'),'rt',encoding='utf8')as src:
        for row in src:
            i,n,p,w=row.rstrip().split('\t')
            if i in need:t[i]=item('manual',i,i,n,w,int(p))
    out={}
    for k,(u,b,ids)in data.items():
        cost,rate,fixed=model(k)
        v=out[k]=dict(upper=None if u<-3*10**18 else u/1e9-fixed)
        if not ids:continue
        ten=[t[i]for i in ids]
        p=report(ten,q)
        assert len(set(ids))==10 and max(Counter(x.col for x in ten).values())<=6 and all(safe(x,'away')for x in ten)
        if k=='other':assert all(x.col not in BLOCK for x in ten)
        gain=p['gross']*rate-p['ask']*cost
        assert b<=u and -1e-8<=b/1e9-gain<6e-8,(k,b/1e9,gain)
        assert min(x['q'][0]for x in p['out'])*9506*98>=12000*10000*100
        moved=[x for x in ten if int(x.asset)in fresh and (restrict is None or x.asset not in restrict)]
        if k[-1].isdigit():assert len(moved)==int(k[-1])
        if restrict is not None:assert set(ids)-set(x.asset for x in moved)<=restrict
        spend=sum(x.price for x in moved)/1000
        ev=gain-fixed
        v.update(ids=ids,ev=ev,ask=p['ask'],gross=p['gross'],label=p['label'],peak=p['peak'],changed=len(moved),
            changedAsk=spend,cap1=math.floor((spend+(ev-1)/cost)*1000)/1000,
            loss=sum(o['p']for o in p['out'] if o['q'][0]/1000*rate-p['ask']*cost-fixed<0))
    dump('result310_'+s+'_'+g+suffix,out)
    return out

def run(pair):
    s,g=pair
    if not (WORK/(s+'-'+g+'.txt')).is_file():prep(pair)
    a=calc310(s,g)
    if s in PRE:
        prev=get('result310_'+PRE[s]+'_'+g)['card']
        mp=get(MAP[s])[g]['to']
        keep={str(mp[int(i)])for i in prev.get('ids',())if mp[int(i)]}
        if len(prev.get('ids',[]))==10:calc310(s,g,keep,'_fixed')
    print(s,g,{k:round(v['ev'],4)for k,v in a.items()if k in ('card','lean','other','friction') and 'ev'in v},flush=True)

def freeze(s):
    text0=''.join(sha256((LAB/('result310_'+s+'_'+g+'.gz')).read_bytes()).hexdigest()+'  result310_'+s+'_'+g+'.gz\n'for g in GROUPS)
    p=LAB.parent/('frozen_'+s+'.sha256')
    if not p.exists():p.write_text(text0)

if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=3)as pool:
        for s in sys.argv[1:]:
            list(pool.map(run,[(s,g) for g in GROUPS]))
            freeze(s)
