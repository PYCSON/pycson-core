"""3.14.10 · Sequential short observation of three disjoint input pools."""
from datetime import datetime
import json
from math import ceil
import os
from pathlib import Path
import tempfile
import time
import collector as wx
from connect314 import recollect
import flex314 as flex
import watch314 as watch


TITLES={'rotate':'十系列轮查 · 受限 ST → 保密 ST → 普通保密改组 · 每组各一次',
        'violet':'只查受限 ST · Spectrum / Wildfire / Broken Fang',
        'pink':'只查保密 ST · Gallery / Danger Zone / Recoil / Kilowatt',
        'normal_alt':'只查普通保密改组 · 含 P250 Visions 和 P2000 Wicked Sick',
        'normal':'只查普通保密原组 · 3.14.9 对照'}
GROUPS=('violet','pink','normal_alt')
NAMES={'violet':'受限 ST','pink':'保密 ST','normal_alt':'普通保密改组','normal':'普通保密原组'}


def save(path,ledger):
    raw=json.dumps(ledger,ensure_ascii=False,allow_nan=False,indent=2)
    with tempfile.NamedTemporaryFile(dir=path.parent,mode='w',encoding='utf8',delete=False) as f:
        tmp=Path(f.name)
        try:
            f.write(raw+'\n')
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)


def brief(data):
    r=data['result']
    candidate=r['best_third']
    name=NAMES[data['profile']]
    n=r['coverage'][2]
    status='缺深度或材料' if not candidate else f"第三笔 {candidate['net'][2]:+.3f} 美元"
    if not r['complete']:
        status+='（搜索未完）'
    elif r['passed']:
        status+='（模型通过，待复查）'
    elif candidate:
        status+='（未过门槛）'
    diag=data['diagnostic']
    if 'two_half' in diag['excluded']:
        status+=' · 两件半价仍不足'
    for slots,case in diag.get('rebalanced',{}).get('examples',{}).items():
        cap=case['boundary']['combined_at_boundary']
        status+=f' · 假设 {slots} 件合计临界价约 {cap:.3f} 美元'
        break
    return f"{name}　{n}/{len(data['orders'])} 有第三笔　{status}"


def run_batch(key,other,selection,extra,folder,notify,stop):
    if selection not in TITLES:
        raise wx.Problem('SCHEMA')
    groups=GROUPS if selection=='rotate' else (selection,)
    ledger=dict(format='depth31410',planned=list(groups),samples=[])
    folder=Path(folder)
    folder.mkdir(exist_ok=True)
    # Check write access before contacting a venue.
    with tempfile.TemporaryFile(dir=folder):
        pass
    path=folder/('depth31410_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json')
    if path.exists():
        raise FileExistsError()
    start=None
    for i,label in enumerate(groups,1):
        if start is not None:
            left=ceil(600-(time.monotonic()-start))
            while left>0:
                notify(f'已保存 {i-1}/{len(groups)} 组 · {left} 秒后查{NAMES[label]} · 可停止')
                if stop.wait(min(5,left)):
                    raise wx.Problem('STOPPED')
                left=ceil(600-(time.monotonic()-start))
        if stop.is_set():
            raise wx.Problem('STOPPED')
        start=time.monotonic()
        prefix=f'{i}/{len(groups)} · {NAMES[label]} · '
        def collect():
            return watch.run(key,other,label,extra,lambda msg:notify(prefix+msg),stop,
                             dynamic=True,diagnostic=True)
        data,restarts=recollect(collect,notify,stop)
        data['availability_restarts']=restarts
        ledger['samples'].append(data)
        save(path,ledger)
        notify(brief(data)+'\n已保存 '+path.name)
    return '\n'.join([brief(r) for r in ledger['samples']]+['已保存 '+path.name])


if __name__=='__main__':
    watch.main(dynamic=True,rotation=(TITLES,run_batch))
