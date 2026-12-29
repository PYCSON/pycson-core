"""Local, read-only Waxpeer dashboard. Only the Tk thread touches widgets."""
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

import monitor316 as m


INK, MUTED, GREEN, AMBER = '#18324a', '#50657a', '#06745e', '#a44712'
BG, PAPER, EDGE, NAVY = '#f1f5f8', '#ffffff', '#d8e2e9', '#142f48'
FACE = 'Microsoft YaHei UI' if os.name == 'nt' else 'Noto Sans CJK SC'
INTERVALS = ('60 秒', '120 秒', '300 秒')


def job(action, events, *args, feed_module=None):
    """The only cross-thread data are status snapshots, public errors and paths."""
    message, result = '', None
    try:
        folder = m.home()
        if action == 'run':
            opts = {} if feed_module is None else {'feed_module': feed_module}
            m.run(folder, *args, lambda info: events.put(('status', dict(info))), **opts)
        elif action == 'export':
            result = m.export(folder)
        else:
            folder.mkdir(parents=True, exist_ok=True)
            result = folder
    except m.UserError as err:
        message = str(err)
    except Exception:
        message = {'run': '观察意外中止。请检查数据目录权限及剩余磁盘空间。',
                   'export': '导出失败，请检查数据目录和剩余磁盘空间。',
                   'folder': '无法访问本地数据目录。'}[action]
    finally:
        events.put((action, (message, result)))


def reveal(path, select=False):
    if os.name != 'nt':
        return False
    try:
        if select:
            explorer = Path(os.environ['SystemRoot']) / 'explorer.exe'
            subprocess.Popen(f'"{explorer}" /select,"{path}"', executable=str(explorer))
        else:
            os.startfile(str(path))
        return True
    except (AttributeError, KeyError, OSError, ValueError):
        return False


def tone(text):
    if any(w in text for w in ('失败','断开','断线','等待','未连接','异常','离线','重连',
                               '限流','拒绝','暂缓','错误','中断','缺口','超时','漏记')):
        return AMBER
    if any(w in text for w in ('未启用','未启动','未开始','已停止','关闭','未填写')):
        return MUTED
    return GREEN


class Viewer:
    version = '3.16'

    def __init__(self, root):
        self.root, self.events = root, queue.Queue()
        self.stop, self.jobs = threading.Event(), {}
        self.closing = False
        self.started = self.received = None
        self.numbers = {}
        root.title(f'PYCSON {self.version}  ·  Waxpeer 市场观察')
        root.configure(bg=BG)
        root.minsize(756, 515)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.bind('<Control-w>', self.close)
        root.option_add('*TCombobox*Listbox.font', (FACE, -14))

        banner = tk.Frame(root, bg=NAVY, padx=22, pady=13)
        banner.pack(fill='x')
        self.text(banner, f'PYCSON   /   {self.version}', 16, '#8ae2c6', True).pack(side='left')
        self.text(banner, '市场观察', 20, PAPER, True).pack(side='left', padx=18)
        self.state = self.text(banner, '未开始', 15, PAPER, True)
        self.state.pack(side='right')

        wrap = tk.Frame(root, bg=BG, padx=18, pady=12)
        wrap.pack(fill='both', expand=True)
        settings = self.card(wrap)
        settings.pack(fill='x')
        tools = tk.Frame(settings, bg=PAPER)
        tools.pack(fill='x')
        self.text(tools, 'Waxpeer API Key（选填）', 14, INK, True).pack(side='left')
        self.key = tk.Entry(tools, show='*', exportselection=False, width=12, font=(FACE, -14),
                            relief='flat', highlightthickness=1, highlightcolor=GREEN,
                            highlightbackground=EDGE, disabledbackground=BG)
        self.key.pack(side='left', fill='x', expand=True, ipady=4, padx=(2, 16))
        self.text(tools, '快照间隔', 14).pack(side='left')
        self.interval = ttk.Combobox(tools, values=INTERVALS, width=7, font=(FACE, -14),
                                     state='readonly')
        self.interval.current(0)
        self.interval.pack(side='left', padx=(6, 14), ipady=2)
        self.start_btn = self.button(tools, '开始持续观察', self.start, True)
        self.start_btn.pack(side='left')
        self.stop_btn = self.button(tools, '停止', self.cancel)
        self.stop_btn.pack(side='left', padx=(8, 0))
        self.stop_btn.config(state='disabled')
        self.text(settings, '公开动态免密钥。填入密钥后另采挂牌与买单快照，间隔仅用于快照。启动即清空输入框。', 13,
                  MUTED).pack(anchor='w', pady=(7, 0))

        heading = tk.Frame(wrap, bg=BG)
        heading.pack(fill='x', pady=(11, 6))
        self.text(heading, '观察记录', 16, INK, True).pack(side='left')
        self.text(heading, '启动后载入历史累计。移除可能是下架或售出。', 13, MUTED).pack(side='right')
        top = tk.Frame(wrap, bg=BG)
        top.pack(fill='x')
        lower = tk.Frame(wrap, bg=BG)
        lower.pack(fill='x', pady=(7, 0))
        for group, entries, big in (
                (top, [('seen','全市场动态'),('saved','关注动态入库'),('session','本次关注入库'),
                       ('lost','队列漏记')], True),
                (lower, [('new','新挂'),('update','更新 / 改价'),('removed','移除'),
                         ('asks','挂牌快照'),('bids','买单快照')], False)):
            for i,(k,title) in enumerate(entries):
                group.columnconfigure(i, weight=1, uniform='cards')
                box = self.card(group, pad=11 if big else 8)
                box.grid(row=0, column=i, padx=(7 if i else 0, 0), sticky='nsew')
                self.text(box, title, 13, MUTED).pack(anchor='w')
                value = self.text(box, '—', 24 if big else 18, GREEN if k in ('saved','session') else INK, True)
                value.pack(fill='x', anchor='w')
                self.numbers[k] = value

        details = self.card(wrap)
        details.pack(fill='both', expand=True, pady=(10, 0))
        details.columnconfigure(1, weight=1)
        self.lines = {}
        for i,(k,label,value) in enumerate([
                ('stream','公开动态','等待启动，连接 waxpeer.com'),
                ('http','定时快照','未启用，可选连接 api.waxpeer.com'),
                ('last','最近入库','—'),
                ('note','运行提示','只读观察，不执行交易。保持窗口开启，电脑休眠时无法采集。')]):
            self.text(details, label, 14, MUTED).grid(row=i, column=0, sticky='nw', padx=(0,14), pady=3)
            line = self.text(details, value, 14, INK)
            line.grid(row=i, column=1, sticky='ew', pady=3)
            self.lines[k] = line
        details.bind('<Configure>', self.wrap)
        footer = tk.Frame(wrap, bg=BG)
        footer.pack(fill='x', pady=(10,0))
        self.folder_btn = self.button(footer, '打开数据目录', lambda:self.files('folder'))
        self.folder_btn.pack(side='left')
        self.export_btn = self.button(footer, '导出脱敏统计', lambda:self.files('export'))
        self.export_btn.pack(side='left', padx=8)
        self.file_note = self.text(footer, '日常只分享 check316 统计文件。数据库和研究包留在本机。', 13, MUTED)
        self.file_note.pack(side='left', fill='x', expand=True)
        footer.bind('<Configure>', lambda ev:self.file_note.config(wraplength=max(260,ev.width-270)))
        root.geometry(f'{min(934,root.winfo_screenwidth()-18)}x{min(604,root.winfo_screenheight()-90)}')
        root.after(150, self.poll)

    @staticmethod
    def text(parent, value, size, color=INK, bold=False):
        return tk.Label(parent, text=value, bg=parent.cget('bg'), fg=color,
                        font=(FACE, -size, 'bold' if bold else 'normal'), anchor='w',
                        justify='left', padx=0, pady=0, width=0)

    @staticmethod
    def card(parent, pad=10):
        return tk.Frame(parent, bg=PAPER, padx=13, pady=pad, highlightthickness=1,
                        highlightbackground=EDGE)

    @staticmethod
    def button(parent, text, cmd, green=False):
        return tk.Button(parent, text=text, command=cmd, font=(FACE,-14,'bold'),
                         relief='flat', bg=GREEN if green else '#e2eaf0', fg=PAPER if green else INK,
                         disabledforeground='#9bb3bf', activebackground='#caede1', activeforeground=INK,
                         padx=12, pady=5, bd=0, cursor='hand2')

    def wrap(self, event):
        for line in self.lines.values():
            line.config(wraplength=max(260, event.width-114))

    def launch(self, action, *args):
        thread = threading.Thread(target=job, args=(action, self.events, *args),
                                  kwargs={'feed_module':getattr(self, 'feed_module', None)}, daemon=False)
        self.jobs[action] = thread
        thread.start()

    def start(self):
        if self.closing or 'run' in self.jobs:
            return
        key = self.key.get().strip()
        self.key.delete(0,'end')
        if key and (not key.isascii() or not key.isprintable() or ' ' in key or len(key)>512):
            self.lines['note'].config(text='请检查密钥格式，或留空只采集公开动态。', fg=AMBER)
            return
        seconds = int(self.interval.get().split()[0])
        self.stop = threading.Event()
        self.started = time.monotonic()
        self.received = None
        self.key.config(state='disabled')
        self.interval.config(state='disabled')
        self.start_btn.config(state='disabled')
        self.stop_btn.config(state='normal')
        self.state.config(text='正在启动')
        self.numbers['session'].config(text='0')
        self.lines['stream'].config(text='准备连接公开动态', fg=MUTED)
        self.lines['http'].config(text='等待首次快照' if key else '未启用', fg=MUTED)
        self.lines['note'].config(text='正在打开本地数据库。', fg=MUTED)
        self.launch('run', key, seconds, self.stop)

    def cancel(self):
        self.stop.set()
        self.stop_btn.config(state='disabled')
        self.state.config(text='正在停止，请等待当前请求结束')

    def files(self, action):
        if self.closing or action in self.jobs:
            return
        btn = self.export_btn if action=='export' else self.folder_btn
        btn.config(state='disabled')
        if action=='export':
            self.file_note.config(text='正在导出统计，采集可以继续。', fg=MUTED)
        self.launch(action)

    def close(self, event=None):
        if self.closing:
            return
        self.closing = True
        self.key.delete(0,'end')
        for btn in (self.start_btn,self.stop_btn,self.export_btn,self.folder_btn):
            btn.config(state='disabled')
        self.stop.set()
        self.state.config(text='正在关闭，等待后台任务结束')

    def refresh(self, info):
        self.received = time.monotonic()
        for k,label in self.numbers.items():
            if k in info:
                v = int(info[k])
                shown = f'{v:,}'
                size = 24 if k in ('seen','saved','session','lost') else 18
                if len(shown)>10:
                    size = max(12,size*10//len(shown))
                label.config(text=shown, font=(FACE,-size,'bold'))
                if k=='lost':
                    label.config(fg=AMBER if v else INK)
        for k in ('stream','http','note'):
            if info.get(k):
                label = info[k]
                self.lines[k].config(text=label, fg=tone(label) if k!='note' else INK)
        if 'last' in info:
            size = float(info.get('size',0.))
            self.lines['last'].config(text=f"{info['last'] or '—'}      ·      本地占用 {size:,.1f} MB")

    def done(self, action, message, result):
        thread = self.jobs.pop(action)
        thread.join()
        if self.closing:
            return
        if action=='run':
            self.start_btn.config(state='normal')
            self.stop_btn.config(state='disabled')
            self.interval.config(state='readonly')
            self.key.config(state='normal')
            self.state.config(text='采集中止' if message else '已停止')
            self.lines['note'].config(text=message or '观察结束，已入库的记录保存在本机。再次启动时可继续积累。',
                                      fg=AMBER if message else INK)
            for k in ('stream','http'):
                self.lines[k].config(text='已停止', fg=MUTED)
        else:
            btn = self.export_btn if action=='export' else self.folder_btn
            btn.config(state='normal')
            if message:
                self.file_note.config(text=message, fg=AMBER)
            elif result:
                path = Path(result)
                if action=='export':
                    shown = reveal(path, select=True)
                    self.file_note.config(text=f'已导出 {path.name if shown else path}。只需分享统计 JSON，保留原库。',
                                          fg=GREEN)
                elif not reveal(path):
                    self.file_note.config(text=f'本地目录  {path}', fg=INK)

    def poll(self):
        for _ in range(30):
            try:
                action, payload = self.events.get_nowait()
            except queue.Empty:
                break
            if action=='status':
                self.refresh(payload)
            else:
                self.done(action,*payload)
        if self.closing and not self.jobs:
            self.root.destroy()
            return
        if 'run' in self.jobs and not self.stop.is_set() and not self.closing:
            now = time.monotonic()
            hours, rem = divmod(int(now-self.started),3600)
            elapsed = f'{hours:02d}:{rem//60:02d}:{rem%60:02d}'
            if now-(self.received or self.started)>15:
                status = '统计暂未更新'
            elif not self.received:
                status = '正在启动'
            else:
                status = '本次运行'
            self.state.configure(text=f'{status}   {elapsed}')
        self.root.after(150, self.poll)


def main():
    root = tk.Tk()
    viewer = Viewer(root)
    if sys.argv[1:] == ['--public']:
        root.after_idle(viewer.start)
    root.mainloop()


if __name__=='__main__':
    main()
