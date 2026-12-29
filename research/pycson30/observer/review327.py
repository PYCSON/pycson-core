"""Local-only, on-demand review. No credential, no market calls, no database writes."""
from pathlib import Path
import json, tempfile, os, time
import buyer327, confirm322
import journal316 as j


def run(home):
    path=Path(home)/j.DB
    if not path.is_file(): raise j.UserError('还没有本机采集库。请先运行采集。')
    end=int(time.time()*1000)-12000
    diagnosis=buyer327.read(path,end)
    result=dict(format='review327',depth_24h=diagnosis,depth_until_ms=end,
                verification_recent=confirm322.review(path),
                note='Separate scopes. Last 24 hours for buyer audit. Up to 1442 recent bid scans for confirmation. No trades.')
    dest=path.parent/'Reports'
    dest.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf8',dir=dest,delete=False,suffix='.writing') as fd:
        tmp=Path(fd.name)
        try:json.dump(result,fd,ensure_ascii=False,indent=2,allow_nan=False)
        except Exception:
            fd.close();tmp.unlink(missing_ok=True)
            raise
    try:os.replace(tmp,dest/'review327.json')
    finally:tmp.unlink(missing_ok=True)
    return result


if __name__=='__main__':
    try:
        report=run(j.home())
        d=report['depth_24h']['counts']
        print('近 24 小时，连续窗口 %d，至少两系列买家深度与磨损相容窗口 %d。' % (d['clean'],d['buyer_compatible']))
        print('最近 1442 次以内买单快照，四轮压力通过 %d 个区间。' % report['verification_recent']['counts'].get('stress_pass',0))
        print('仅作研究。报告已保存到 Reports 下的 review327.json。')
    except j.UserError as exc:
        print(str(exc))
        raise SystemExit(1)
    except Exception:
        print('本次复核未完成，请检查本地观察库、文件权限与磁盘空间。不要把旧报告当成本次结果。')
        raise SystemExit(1)
