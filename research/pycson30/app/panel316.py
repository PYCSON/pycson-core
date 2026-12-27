"""Observe and replay concurrently. This process can also read a running 3.16."""
from collections import Counter
from datetime import datetime
from queue import Empty, Queue
import sys
import threading
import tkinter as tk
from tkinter.scrolledtext import ScrolledText

import window316 as ui
import journal316 as j
import study316 as study

ZH={'Dreams & Nightmares':'梦魇','Glove':'手套','Snakebite':'蛇噬','Breakout':'突围',
    'Gallery':'画廊','CS20':'CS20'}
TITLES={'best':'综合优先','best3':'第三笔优先','classic':'原四系列','r1612':'固定 1612','g55':'画廊与 CS20 各五件'}
FOLLOW={'no_predecessor':'没有可衔接的上轮','no_pick':'上轮无组合','unseen':'原十件未全部复现',
        'exit_unavailable':'产物买单不满足条件','gap':'期间有数据缺口','shortfall':'原十件仍可见，未过线',
        'pass':'原十件仍可见，本轮过线'}


def label(mix):
    return '、'.join(f'{z}{mix[k]}' for k,z in ZH.items() if k in mix)


def stamp(t):
    return datetime.fromtimestamp(t/1000).strftime('%m-%d %H:%M:%S')


def display(report,backlog=False):
    if not report or not report['latest']:
        return ('等待买单快照','研究需要两轮相邻的挂牌和买单快照。\n\n'
                '仅公开模式可积累市场动态，无法判断卖价。\n'
                '建议在本机填写 Waxpeer 密钥，间隔选 60 秒。\n'
                '已有 3.16 正在采集时，这个窗口会直接读取同一数据库。')
    r=report['latest']
    c=Counter(report['counters'])
    tip='正在回放历史' if backlog else '最近处理'
    lines=[tip+'  '+stamp(r['end_ms'])+'   ·   本机时间，非实时报价','']
    title='等待相邻快照'
    if r['status']=='unpaired':
        lines.append('没有合格的相邻快照。首轮、跨会话、超时、缺轮或采集失败都会跳过。')
    else:
        if r['gap']:
            lines.append('推送存在缺口。本次只作快照对照，不计入通过。')
            title='记录有缺口'
        lines.append(f"两次匹配 {r['rows']} 件材料   ·   {r['eligible']} 种配比满足买单条件")
        if r['status']=='limit':
            title='计算已达上限'
            lines.append('本次超出计算预算，没有采用不完整的解。')
        elif not r['plans']:
            lines.append('当前买单深度、材料或磨损不足以组成合格候选。')
            if not r['gap']:title='暂无可评估组合'
        for k in study.OPTIONS:
            if k not in r['plans']:continue
            plan=r['plans'][k]
            second,third,fourth=plan['net']
            if k=='best' and not r['gap']:title=f'回放第三笔 {third:+.2f}'
            lines.extend(['',TITLES[k]+'    '+label(plan['mix']),
                          f'第二笔 {second:+.3f}    第三笔 {third:+.3f}    第四笔 {fourth:+.3f}    美元 / 炉'])
            if k=='best':
                lines.append(f"采购含费 {plan['cost']:.3f}    三项余量 {plan['margin']:+.3f}    第四笔亏损概率 {plan['loss_weight4']:.0%}")
                if not plan['distinct_net']:lines.append('不同买家深度不足或受限，不能确认独立买家支撑。')
                else:lines.append('按可区分买家重算    '+' / '.join(f'{x:+.3f}' for x in plan['distinct_net']))
        lines.extend(['','固定上轮选中的十件    '+FOLLOW[r['follow']]])
        if r['followup']:
            lines.append('沿用上轮材料重估    '+' / '.join(f'{x:+.3f}' for x in r['followup']['net']))
    lines.extend(['','最近处理的买单快照，最多 1,440 轮',
                  f"成功配对 {c['pairs']}    有缺口 {c['gaps']}    计算超限 {c['limits']}",
                  f"无已知缺口且能配料 {c['with_fit']}    三项通过 {c['screen_pass']}    连续通过时段 {c['onset']}",
                  f"最优第三笔不低于 −1 美元 {c['within_dollar']}    第三笔为正 {c['positive_third']}",
                  f"同炉下一轮仍过线 {c['confirmed']}    其中可区分买家也通过 {c['buyer_confirmed']}"])
    if report['best'].get('best'):
        b=report['best']['best']
        lines.append(f"综合余量最高    {stamp(b['end_ms'])}    {label(b['mix'])}    {b['margin']:+.3f} 美元")
    lines.extend(['','每种产物先撤最高买单。第二笔至少 +1 美元，第三笔为正，第四笔不亏。',
                  '沿用 3.15.4 成本假设，额外费用按零。报价再次出现不能证明能成交。',
                  '脱敏汇总已保存到 Reports 文件夹的 review3161.json。'])
    return ('历史回放中' if backlog else title),'\n'.join(lines)


def worker(folder,stop,out):
    replay=study.Replay(folder)
    last=None
    try:
        with j.sole_writer(folder/'analysis'):
            while not stop.is_set():
                try:
                    report,more=replay.step(stop)
                    message=display(report,more)
                except j.UserError as exc:
                    message=('研究已暂停',str(exc))
                    more=False
                except Exception:
                    message=('研究暂不可用','本次无法核算。请检查数据库版本、目录权限和剩余空间。独立采集不受影响。')
                    more=False
                if message!=last:
                    out.put(message)
                    last=message
                stop.wait(.1 if more else 10)
    except (j.UserError,OSError):
        out.put(('研究窗口已占用','请检查是否已有一个 3.16.1 研究窗口，或目录不可写。'))


class Research(ui.Viewer):
    version='3.16.1'

    def __init__(self,root):
        super().__init__(root)
        self.feed=Queue()
        self.finish=threading.Event()
        self.data=display(None)
        self.details=None
        bar=self.state.master
        self.replay_button=self.button(bar,'配方回放',self.show,True)
        self.replay_button.pack(side='left')
        self.progress=self.text(bar,'读取本地库',13,'#bce1ed')
        self.progress.pack(side='left',padx=8)
        self.interval.configure(values=ui.INTERVALS[:2])
        self.research=threading.Thread(target=worker,args=(ui.m.home(),self.finish,self.feed),daemon=True)
        self.research.start()
        root.after(250,self.update_study)

    def refresh_study(self):
        if self.details and self.details.winfo_exists():
            self.body.configure(state='normal')
            self.body.delete('1.0','end')
            self.body.insert('1.0',self.data[1])
            self.body.configure(state='disabled')

    def show(self):
        if self.details and self.details.winfo_exists():
            self.details.lift()
            return
        win=self.details=tk.Toplevel(self.root)
        win.title('PYCSON 3.16.1   /   本地配方回放')
        win.geometry(f'{min(780,win.winfo_screenwidth()-20)}x{min(720,win.winfo_screenheight()-90)}')
        self.body=ScrolledText(win,wrap='word',font=(ui.FACE,-15),fg=ui.INK,bg=ui.PAPER,
                               relief='flat',padx=18,pady=12,spacing3=3)
        self.body.pack(fill='both',expand=True)
        self.refresh_study()

    def update_study(self):
        if self.closing:return
        changed=False
        while True:
            try:self.data=self.feed.get_nowait()
            except Empty:break
            changed=True
        if changed:
            self.progress.configure(text=self.data[0])
            self.refresh_study()
        self.root.after(600,self.update_study)

    def close(self,event=None):
        self.finish.set()
        super().close(event)


def main():
    root=tk.Tk()
    viewer=Research(root)
    if sys.argv[1:]==['--public']:root.after_idle(viewer.start)
    root.mainloop()
    viewer.finish.set()
    viewer.research.join(2)


if __name__=='__main__':main()
