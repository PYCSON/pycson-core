"""One local pass over newly settled scans. Default UI needs Tk. No scheduler."""
import argparse, json, os, sqlite3, sys, time, tempfile
from pathlib import Path

import pricecut as pc


def run(path,folder,now):
    end=now-pc.SETTLE_MS
    start=max(pc.ARCHIVE_END,end-pc.DAY)
    mark=folder/'cursor.local'
    if mark.is_file():
        prior=mark.read_text(encoding='ascii')
        if not prior.isdecimal() or int(prior)>end:
            raise ValueError('invalid_cursor')
        start=max(start,int(prior))
    with pc.cue.read(path) as db:
        n=db.execute("SELECT count(*) FROM scan WHERE kind='asks' AND end_ms>? AND end_ms<=?",
                     (start,end-pc.WAIT_MS)).fetchone()[0]
        if not n:
            return None,None
        report=pc.sweep(db,start,end)
        report['new_ask_scans']=n
    folder.mkdir(parents=True,exist_ok=True)
    name=folder/('pc_cut_'+str(report['end_inclusive_ms'])+'.json')
    with name.open('x',encoding='utf8') as sink:
        json.dump(report,sink,indent=2,ensure_ascii=False,allow_nan=False)
        sink.flush()
        os.fsync(sink.fileno())
    # The checkpoint lives beside reports. Never write inside the observed DB.
    with tempfile.NamedTemporaryFile('w',dir=folder,delete=False) as tmp:
        tmp.write(str(report['end_inclusive_ms']))
    os.replace(tmp.name,mark)
    return report,name


def brief(data,name):
    if data is None:
        return '没有新到且已留足复核时间的快照。上次报告保留，不重复计数。'
    c=data['counts']
    box=data.get('first_lock_or_interruption')
    near=data.get('anonymous_cut_only')
    lines=['已查相邻挂牌 %d 组，发现原件降价 %d 次。'%(c.get('B_examined',0),c.get('drop_occurrences',0)),
           '含专项买单记录 %d 组。'%c.get('focus_B',0)]
    if box:
        lines.append('首炉或中断记录 · '+box['status'])
    elif near and 'B' in near:
        lines.append('匿名压力试算，撤首后第三档上界 %.4f 美元。'%near['B']['net234_max_usd'][1])
    else:
        lines.append('没有锁定可复核首炉。')
    lines.extend(['没有成交或到账确认。','结果保存于 '+str(name)])
    return '\n'.join(lines)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',type=Path,default=pc.verify.DB)
    p.add_argument('--out',type=Path,default=Path(__file__).resolve().parent/'Reports')
    p.add_argument('--cli',action='store_true')
    args=p.parse_args()
    if not args.cli:
        import tkinter as tk
        from tkinter import messagebox,filedialog
        root=tk.Tk()
        root.withdraw()
        if not args.db.is_file():
            selection=filedialog.askopenfilename(title='选择原 316 采集库',
                filetypes=[('PYCSON','observations316.sqlite3'),('SQLite','*.sqlite3')])
            if not selection:return
            args.db=Path(selection)
    try:
        report,name=run(args.db,args.out,time.time_ns()//1000000)
        message=brief(report,name)
    except (sqlite3.Error,OSError,ValueError,pc.cue.Stop,ArithmeticError,TypeError,KeyError,IndexError) as e:
        message='本次未完成，请检查所选数据库及结果目录。原库保持只读。错误类别 '+type(e).__name__
        if args.cli:raise SystemExit(message)
        messagebox.showerror('PYCSON',message)
        return
    if args.cli:print(message)
    else:messagebox.showinfo('PYCSON · 同件降价复核',message)


if __name__=='__main__':main()
