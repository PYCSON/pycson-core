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
    'Gallery':'画廊','CS20':'CS20','Recoil':'反冲','Danger Zone':'头号特训',
    'Chroma 2':'幻彩 2','Fracture':'裂空','Prisma':'棱彩','Revolution':'变革','Spectrum':'光谱'}
TITLES={'best':'综合优先','best3':'第三笔优先','classic':'原四系列','r1612':'固定 1612','g55':'画廊与 CS20 各五件'}
FOLLOW={'no_predecessor':'没有可衔接的上轮','no_pick':'上轮无组合','unseen':'原十件未全部复现',
        'exit_unavailable':'产物买单不满足条件','gap':'期间有数据缺口','shortfall':'原十件仍可见，未过线',
        'pass':'原十件仍可见，本轮过线'}


def label(mix):
    return '、'.join(f'{z}{mix[k]}' for k,z in ZH.items() if k in mix)


def stamp(t):
    return datetime.fromtimestamp(t/1000).strftime('%m-%d %H:%M:%S')


def incoming_caps(row):
    def money(x):
        return '无' if x is None else f'${x:.3f}'
    return '固定其余底料，新料合计上限（第三笔 / 三项 / 再涨 1%）  '+' / '.join(
        money(row['caps'][k]) for k in ('third_cap','joint_cap','stress_cap'))


def display(report,backlog=False,wide=False):
    if not report or not report['latest']:
        return ('等待买单快照','研究需要两轮相邻的挂牌和买单快照。\n\n'
                '仅公开模式可积累市场动态，无法判断卖价。\n'
                '建议在本机填写 Waxpeer 密钥，间隔选 60 秒。\n'
                '已有 3.16 正在采集时，这个窗口会直接读取同一数据库。')
    r=report['latest']
    c=Counter(report['counters'])
    tip='正在回放历史' if backlog else '最近处理'
    lines=[tip+'  '+stamp(r['end_ms'])+'   ·   按订单估算，未确认独立买家或成交','']
    title='等待相邻快照'
    if r['status']=='unpaired':
        lines.append('没有合格的相邻快照。首轮、跨会话、超时、缺轮或采集失败都会跳过。')
    else:
        if r['gap']:
            lines.append('推送存在缺口。本次只作快照对照，不计入通过。')
            title='记录有缺口'
        if wide:
            lines.append(f"复现 {r['rows']} 件材料    深度合格 {r['depth']} 个产物档    可配 {r['groups']} 个系列")
            lines.append(f"磨损分区 {r['regions']}    精算 {r['evaluated']} 种配方    跳过无改善可能的分支 {r['pruned']} 个")
            if report.get('coverage'):
                lines.append('重点产物双次匹配，最多显示 5 笔。括号内按可区分买家计。')
                for name,(depth,buyers) in report['coverage'].items():
                    lines.append(f'{name}    {depth}（{buyers}）')
        else:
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
            if k=='best' and not r['gap']:title=f'订单第三笔 {third:+.2f}'
            lines.extend(['',TITLES[k]+'    '+label(plan['mix']),
                          f'第二笔 {second:+.3f}    第三笔 {third:+.3f}    第四笔 {fourth:+.3f}    美元 / 炉'])
            if k=='best':
                lines.append(f"采购含费 {plan['cost']:.3f}    三项余量 {plan['margin']:+.3f}    第四笔亏损概率 {plan['loss_weight4']:.0%}")
                if wide:
                    lines.append('归一化平均磨损 %.6f' % plan['mean'])
                    lines.extend('    '+title.removeprefix('StatTrak™ ') for pair in plan['outputs'].values() for title in pair)
                    lines.append('维持这十件和买单不变，三项过线还需少付 %.3f 美元（含费）' % max(0.,-plan['margin']))
                if not plan['distinct_net']:lines.append('不同买家深度不足或受限，不能确认独立买家支撑。')
                else:lines.append('按可区分买家重算    '+' / '.join(f'{x:+.3f}' for x in plan['distinct_net']))
        lines.extend(['','固定上轮选中的十件    '+FOLLOW[r['follow']]])
        if r['followup']:
            lines.append('沿用上轮材料重估    '+' / '.join(f'{x:+.3f}' for x in r['followup']['net']))
        if r.get('watch'):
            lines.extend(['','专项试算    十件按本轮可配最低价，固定其余材料。金额为美元。'])
            for slug,v in r['watch'].items():
                topic='相柳久经一件' if slug=='xiang' else 'P90 破损加战痕两件合计'
                if v['status']!='fit':
                    lines.append(topic+'    '+{'depth':'产物买单不足或受限','supply':'材料缺件',
                                 'wear':'磨损不符','limit':'计算超限'}[v['status']])
                    continue
                limits=' / '.join('不可行' if v[t] is None else f'{v[t]:.3f}'
                                   for t in ('third_cap','joint_cap','stress_cap'))
                lines.append(f"{topic}  {v['price']:.3f}    其余 {v['fixed']:.3f}")
                lines.append('第三笔、三项、成本再涨 1% 的面价上限    '+limits)
        if r.get('budget46'):
            lines.extend(['','画廊 4 ＋ 梦魇 6    按本轮材料反推破损 UMP 的总预算'])
            def usd(v):
                return '无' if v is None else f'{v:.3f}'
            for n,w in enumerate(r['budget46'],1):
                if w['status']!='bounded':
                    lines.append(f"还缺 {n} 件时    "+{'depth':'产物深度不足或受限','supply':'基础料不够',
                                 'wear':'无法配平磨损','limit':'计算超限'}[w['status']])
                    continue
                low,high=w['wear_sum']
                lines.append(f"固定 {10-n} 件 ${w['fixed']:.3f}    另 {n} 件磨损之和约 [{low:.6f}, {high:.6f})")
                lines.append(f"现有补料合计 {usd(w['observed'])}    第三笔上限 {usd(w['third_cap'])}    三项上限 {usd(w['joint_cap'])}    再涨 1% 上限 {usd(w['stress_cap'])}")
        alt=r.get('repair')
        if alt:
            lines.append('单独试补 '+str(alt['replace'])+' 件，保留其余材料及产物档。换料不计同炉确认。')
            if alt['status']=='depth':
                lines.append('本轮产物买单不足或受限。')
            else:
                def cap(k):
                    return '无可行价格' if alt[k] is None else f"${alt[k]:.3f}"
                lines.append('补料总面价上限    第三笔转正 '+cap('third_cap')+'    三项通过 '+cap('joint_cap'))
                if alt['status']=='fit':
                    lines.append(f"可见补料合计 ${alt['price']:.3f}    换料后净期望 "+' / '.join(f'{x:+.3f}' for x in alt['net']))
                else:
                    lines.append('当前无符合系列和磨损的替代材料。')
    lines.extend(['','最近处理的买单快照，最多 1,440 轮',
                  f"成功配对 {c['pairs']}    有缺口 {c['gaps']}    计算超限 {c['limits']}",
                  f"无已知缺口且能配料 {c['with_fit']}    三项通过 {c['screen_pass']}    连续通过时段 {c['onset']}",
                  f"最优第三笔不低于 −1 美元 {c['within_dollar']}    第三笔为正 {c['positive_third']}",
                  f"同炉下一轮仍过线 {c['confirmed']}    其中可区分买家也通过 {c['buyer_confirmed']}"])
    if wide:
        lines.append(f"缺一两件 {c['repair_attempt']}    能补齐 {c['repair_fit']}    换料当轮过线 {c['repair_pass']}")
    if report.get('format') in ('review318','review319'):
        matches='有候选' if report['format']=='review319' else '能配成'
        lines.extend(['','快照之间的一两件换料回放，单独统计。下架不等于成交。',
            f"可回放 {c['ticks_ok']} 个区间    无基准 {c['ticks_no_base']}    超限 {c['ticks_limit']}",
            f"完整更新 {c['events_complete']}    {matches} {c['events_fit_events']}    改善 {c['events_better_events']}",
            f"有三项过线的区间 {c['ticks_pass']}    取首次过线，后续下架 {c['ticks_first_withdrawn']}    原十件重现且仍过线 {c['ticks_first_reseen']}"])
        if report['format']=='review319':
            lines.append(f"首次过线后，同十件重现且两轮都能承受采购成本上涨 1%  {c['ticks_first_stress_reseen']}")
            lines.append(f"此前未配齐的补全事件 {c['events_new_fit_events']}    改配用到原十件外的底料 {c['events_expanded_events']}")
        top=report['best'].get('tick_peak')
        if top:
            lines.append(f"区间最佳    {label(top['mix'])}    换 {top['changed']} 件    第二、三、四笔 "+' / '.join(f'{v:+.3f}' for v in top['net']))
            if 'caps' in top:
                lines.append(incoming_caps(top))
            lines.extend(f"{n} × {v}" for n,v in top['targets'].items())
    if report['best'].get('best'):
        b=report['best']['best']
        lines.append(f"综合余量最高    {stamp(b['end_ms'])}    {label(b['mix'])}    {b['margin']:+.3f} 美元")
    lines.extend(['','每种产物先撤最高买单。第二笔至少 +1 美元，第三笔为正，第四笔不亏。',
                  '沿用 3.15.4 成本假设，额外费用按零。报价再次出现不能证明能成交。',
                  '脱敏汇总已保存到 Reports 文件夹的 '+report['format']+'.json。'])
    return ('历史回放中' if backlog else title),'\n'.join(lines)


def worker(folder,stop,out,model=None):
    # Retry exclusive replay access without deleting or bypassing the lock.
    while not stop.is_set():
        try:
            with j.sole_writer(folder/'analysis'):
                _replay_locked(folder,stop,out,model)
                return
        except j.UserError:
            out.put(('等待研究窗口','请关闭其他研究窗口。每 15 秒重试一次，采集独立运行。'))
        except OSError:
            out.put(('研究目录不可用','请检查数据目录写入权限和剩余空间。每 15 秒重试一次。'))
        if stop.wait(15):return


def _replay_locked(folder,stop,out,model=None):
    replay=study.Replay(folder,model)
    wax_track=None
    last=None
    while not stop.is_set():
        try:
            if getattr(model,'WAX_FOCUS',False):
                try:
                    import waxscan
                    wax_track=waxscan.advance(replay.path,wax_track,j.ms(study.time.time()))
                except Exception:
                    # The observation writer and original replay stay available.
                    out.put(('备用退出复核暂停','请检查本机文件权限。原采集独立运行。'))
            report,more=replay.step(stop)
            message=display(report,more,model is not None)
            if not more and hasattr(model,'preview'):
                signal=model.preview(replay.path,replay.latest_state,j.ms(study.time.time()))
                if signal:
                    head='订单三项过线' if signal['passed'] else '补成十件' if signal['gain'] is None else '短时改善'
                    rows=[head+'    '+stamp(signal['timestamp'])+'    沿用上轮买单，待复核',
                          label(signal['mix'])+'    第二、三、四笔 '+ ' / '.join(f'{v:+.3f}' for v in signal['net']),
                          '新料面价合计 $%.3f'%signal['face']+('    原先未配齐' if signal['gain'] is None else '    综合余量改善 $%.3f'%signal['gain'])]
                    if 'caps' in signal:
                        rows.append(incoming_caps(signal))
                    rows.extend(f"{n} × {v}" for n,v in signal['targets'].items())
                    message=head,'\n'.join(rows)+'\n\n'+message[1]
        except j.UserError as exc:
            message=('研究已暂停',str(exc))
            more=False
        except Exception:
            message=('研究暂不可用','本次无法核算。请检查数据库版本、目录权限和剩余空间。独立采集不受影响。')
            more=False
        if message!=last:
            out.put(message)
            last=message
        stop.wait(.1 if more else 3 if hasattr(model,'preview') else 10)


class Research(ui.Viewer):
    version='3.16.1'
    model=None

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
        self.research=threading.Thread(target=worker,args=(ui.m.home(),self.finish,self.feed,self.model),daemon=True)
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
        win.title(f'PYCSON {self.version}   /   本地配方回放')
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


def main(window=Research):
    root=tk.Tk()
    viewer=window(root)
    if sys.argv[1:]==['--public']:root.after_idle(viewer.start)
    root.mainloop()
    viewer.finish.set()
    viewer.research.join(2)


if __name__=='__main__':main()
