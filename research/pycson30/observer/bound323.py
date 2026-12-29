"""PYCSON 3.23 · 旧池降价区间，离线只读，无网络依赖。

python bound323.py                 使用下列公开汇总摘录并运行自检
python bound323.py aggregate.json  可改用仓库中的完整 3.18 汇总

来源 PYCSON/pycson-core/research/pycson30/
milestones/2026-12-27-capture318/aggregate.json
lab/support318.py, evidence318.py, frontier315.py, conditional315.py

固定旧实物、磨损区间、冲突、买单和费用。两种可行集分别为纯挂牌和允许至多
两件 12 月 21–27 日历史价的假设池。后者包含前者。历史价不代表可买。
A 为一炉中普通挂牌的原始含费成本，H 为历史替代含费成本（包括额外持有）。
d 为普通挂牌合计面价的降幅，各件可以不同。历史替代不再打折。
每炉三项最小余量 m(d)=m(0)+Ad。求最大值得凸函数，任意两端点连线
是中间所有配方的上界。压力余量 = m(1.01d-0.01)-0.01H。
用较大集合的 6% 端点也能上界纯挂牌。上界为负可排除整个集合。
可行方向只沿 6% 时的一件历史价配方或原价纯挂牌配方外推，不假定仍最优。
不适用于新增磨损、改变交割和冲突关系、买单改善、变更收费或历史价再折扣。
按已发表数值最优解推导，并未重新验证原始市场。美元余量预留 0.000010
用于舍入和求解容差，不代表市场误差界限。
"""
import sys,json
from decimal import Decimal as D
from pathlib import Path

SNAPSHOT=r'''{
  "listed": {
    "ask_joint": {
      "mix": {
        "CS20": 5,
        "Gallery": 5
      },
      "net": [
        -1.6462604,
        -2.2616745,
        -2.7009279
      ],
      "cost": 46.1515404,
      "loss4": 0.5,
      "ordinary": 45.16,
      "fraction": 1,
      "sub_cost": 0,
      "sub_count": 0,
      "cap": 0,
      "substitutes": {},
      "sources": {
        "LIS": 10
      },
      "limit_sub_total": -2.6429,
      "inputs": {
        "StatTrak™ AUG | Death by Puppy (Field-Tested)": 5,
        "StatTrak™ UMP-45 | Neo-Noir (Battle-Scarred)": 5
      },
      "margin": -2.7009279,
      "criterion": "joint",
      "band": [
        0.5069231,
        0.51951
      ]
    }
  },
  "sensitivity": {
    "two_100": {
      "net": [
        -1.0399612,
        -1.6553753,
        -2.0946288
      ],
      "stress": [
        -1.4954136,
        -2.1108278,
        -2.5500812
      ],
      "ordinary": 35.65,
      "prints": 2,
      "mix": {
        "CS20": 5,
        "Gallery": 5
      },
      "loss4": 0.5,
      "joint_cut_from_this_point": 0.057493
    },
    "two_96": {
      "net": [
        0.4173483,
        -0.1980658,
        -0.6373193
      ],
      "stress": [
        -0.023531,
        -0.6389452,
        -1.0781986
      ],
      "ordinary": 35.65,
      "prints": 2,
      "mix": {
        "CS20": 5,
        "Gallery": 5
      },
      "loss4": 0.5,
      "joint_cut_from_this_point": 0.017493
    },
    "two_94": {
      "net": [
        1.2236867,
        0.6082725,
        0.1690191
      ],
      "stress": [
        0.7908707,
        0.1754566,
        -0.2637969
      ],
      "ordinary": 40.52,
      "prints": 1,
      "mix": {
        "CS20": 5,
        "Gallery": 5
      },
      "loss4": 0.5,
      "joint_cut_from_this_point": -0.0040816
    }
  }
}'''
R=D('1.02')*(1+D('.05')*14/365)
T=D('1.01')
PAD=D('.000010')
SIX=D('.06')

def margin(nums):
    # For these observations the fourth gate is strictly binding.
    x,y,z=nums
    assert z < min(x-1,y-D('.00001'))
    return z

def upper(left,lval,rval,d,stress=True):
    x=T*d-D('.01') if stress else d
    if x>SIX:
        raise ValueError('outside certified interval')
    # For x < left use monotonicity, never extrapolate an upper chord.
    return lval+(rval-lval)*max(D(0),x-left)/(SIX-left)+PAD

def interval(left,lval,rval,at,net,stressnet,ordinary,stress=True):
    assert lval+PAD<0<rval-PAD
    root=left+(-lval-PAD)*(SIX-left)/(rval-lval)
    lower=(root+D('.01'))/T if stress else root
    slope=ordinary*R*(T if stress else 1)
    m=stressnet if stress else net
    sufficient=at+(PAD-m)/slope
    assert lower<=sufficient
    assert abs(upper(left,lval,rval,lower,stress))<D('1e-20')
    assert m+(sufficient-at)*slope>=PAD-D('1e-20')
    return lower,sufficient

def compute(data):
    a=data['listed']['ask_joint']
    s=data['sensitivity']
    h=s['two_94']
    l=s['two_96']
    assert a['criterion']=='joint' and a['cap']==0 and h['prints']==1 and l['prints']==2
    assert abs(a['ordinary']*R-a['cost'])<PAD
    assert abs(margin(s['two_100']['net'])+D('.04')*l['ordinary']*R-margin(l['net']))<PAD
    m0=margin(a['net'])
    m6=margin(h['net'])
    inputs={'允许至多两件历史价':(D('.04'),margin(l['net']),m6,SIX,m6,margin(h['stress']),h['ordinary']),
            '纯挂牌':(D(0),m0,m6,D(0),m0,m0-D('.01')*a['cost'],a['ordinary'])}
    results=[]
    for name,args in inputs.items():
        lo,hi=interval(*args)
        bare=interval(*args,stress=False)
        caps=[upper(*args[:3],d) for d in (SIX,D('.065'))]
        results.append((name,bare,lo,hi,caps))
    return results

def checks(results):
    # Independent finite menu of synthetic affine baskets, including a
    # switch of optimizer. Verify the bound against every menu entry.
    menu=[(D('-2.1'),D(35),D(8)),(D('-2.5'),D(44),D(0))]
    best=lambda d:max(m+a*d for m,a,h in menu)
    left=D('.04')
    assert best(left)==menu[0][0]+left*menu[0][1]
    assert best(SIX)==menu[1][0]+SIX*menu[1][1]
    for i in range(694):
        d=D(i)/10000
        bound=upper(left,best(left),best(SIX),d)
        for m,a,h in menu:
            actual=m+a*d-D('.01')*(a*(1-d)+h)
            assert actual<=bound
    try:
        upper(left,best(left),best(SIX),D('.07'))
    except ValueError:
        pass
    else:
        raise AssertionError('extrapolation')
    assert D('.06515')<results[0][2]<results[0][3]<D('.06631')
    assert D('.06580')<results[1][2]<results[1][3]<D('.06785')
    assert all(max(row[4])<0 for row in results)
    assert D('.25')*D('.26')==D('.065')

if __name__=='__main__':
    raw=Path(sys.argv[1]).read_text(encoding='utf-8-sig') if len(sys.argv)>1 else SNAPSHOT
    results=compute(json.loads(raw,parse_float=D))
    checks(results)
    for name,(l,h),lo,hi,caps in results:
        print(name)
        print('未加压门槛区间 %.7f%% 至 %.7f%%'%(100*l,100*h))
        print('加压门槛区间 %.7f%% 至 %.7f%%'%(100*lo,100*hi))
        print('降 6%%、6.5%% 后压力余量上界 $%.7f、$%.7f'%tuple(caps))
    print('PASS · 694 个降幅 × 2 个合成候选及汇总边界自检')
