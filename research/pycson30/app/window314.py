"""PYCSON 3.14 Windows. All on-screen failures are allowlisted."""
import re
import queue
import threading
import time
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog

import collector as wx
from core314 import FX, real
from observe314 import observe, label, numeric
from report314 import replay, review, write, stats

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / 'Reports'
MODES = ['联网 · 六系列同步核验 · 1 轮试通', '联网 · 同轮补料 · 7 轮短测',
         '联网 · 同轮补料 · 74 轮日观察', '离线 · 导入本版 JSON，可追加国内双读 CSV']


def run(mode, key, c5key, ids, fx, extra, stop, emit, src=None, manual=None, folder=REPORTS):
    stamp = time.strftime('%Y%m%d_%H%M%S')+'_'+str(time.time_ns()%1000000).zfill(6)
    saved = ''
    def tell(t):
        emit('status', t)
    try:
        folder.mkdir(exist_ok=True)
        if mode == 3:
            tell('只在本机读取并重算，请稍候。')
            runs = replay(src, manual, fx, extra)
            saved = write(folder,stamp,runs,fx,extra,True).name
            emit('saved',saved)
        else:
            target = (1,7,74)[mode]
            runs, cache = [], {}
            for j in range(target):
                if stop.is_set():
                    raise wx.Problem('STOPPED')
                begin = time.monotonic()
                def show(s):
                    tell(f'{j+1}/{target}　{s}')
                raw = observe(key,show,stop,cache,c5key,ids)
                show('正在比较补料、排除吞天巨蛇与原配方')
                previous = runs[-1]['analysis'].get('best') if runs else None
                result = review(raw,fx,extra,previous)
                runs.append(result)
                saved = write(folder,stamp,runs,fx,extra).name
                emit('saved',saved)
                a = result['analysis']
                msg = '搜索超出预算' if a.get('limit') else f"去重 {a['unique']} 件，有第三笔估值的配比 {a['covered']} 种"
                if j+1 < target:
                    until = max(time.monotonic()+260,begin+(600 if target==7 else 1200))
                    while time.monotonic()<until:
                        show(f'已保存，{msg}。下轮约 {max(0,int(until-time.monotonic()))} 秒')
                        if stop.wait(1):
                            raise wx.Problem('STOPPED')
        s = stats(runs)
        tell(f"已保存 {len(runs)} 轮，有第三笔估值 {s['covered']} 轮，第三笔为正 {s['positive']} 轮。请查看同名 HTML。")
    except wx.Limited as e:
        tell(f'HTTP 429，已停止。请至少等待 {max(e.seconds,260)} 秒。已完成轮次保留。')
    except wx.Problem as e:
        code = str(e)
        if not re.fullmatch(r'(C5_)?HTTP_[0-9]{3}|OFFLINE_FIXTURE|C5_ENCODING|C5_REFUSED|SCHEMA|TOO_SLOW|STOPPED|OWN_INCOMPLETE|REFUSED|BOOK_LIMIT',code):
            code = 'DATA'
        tell(code+'　已停止，未拼接未完成的轮次。')
    except (ValueError, KeyError, TypeError, IndexError, StopIteration):
        tell('数据格式、版本或时间窗不符。请核对原始 check314 和本轮双读时间。')
    except Exception:
        tell('本次未完成，请检查连接、API 权限及 Reports 写入权限。')
    finally:
        emit('done',saved)


def main():
    root = tk.Tk()
    root.title('PYCSON 3.14 · 只读同步观测')
    root.columnconfigure(0,weight=1)
    box = ttk.Frame(root,padding=21)
    box.grid(sticky='ew')
    box.columnconfigure(1,weight=1)
    def line(text,row,**kw):
        w = ttk.Label(box,text=text,wraplength=660,justify='left',**kw)
        w.grid(row=row,column=0,columnspan=3,sticky='ew',pady=4)
        return w
    line('六系列补料与第三笔买单　/　3.14',0,font=('Microsoft YaHei UI',15,'bold'))
    line('只读。默认仅访问 api.waxpeer.com，启用 C5 后另访问 openapi.c5game.com。\n不会交易。密钥仅在本次运行使用，启动后清空输入框。',1)
    mode = ttk.Combobox(box,state='readonly',values=MODES,width=60)
    mode.current(0)
    mode.grid(row=2,column=0,columnspan=3,sticky='ew',pady=7)
    def entry(text,row,hidden=False,default=''):
        ttk.Label(box,text=text).grid(row=row,column=0,sticky='w',padx=(0,10))
        w = ttk.Entry(box,show='*' if hidden else '', width=44,exportselection=False)
        w.grid(row=row,column=1,columnspan=2,sticky='ew',pady=4)
        w.insert(0,default)
        return w
    key = entry('Waxpeer API Key',3,True)
    fx = entry('人民币 / 美元（假设）',4,default=str(round(FX,8)))
    extra = entry('每炉额外成本（美元）',5,default='0')
    enabled = tk.BooleanVar()
    c5 = ttk.Checkbutton(box,variable=enabled,text='可选 C5 商户内测，需白名单和正确的普通版商品 ID')
    c5.grid(row=6,column=0,columnspan=3,sticky='w',pady=(6,2))
    ck = entry('C5 App Key',7,True)
    idbox = entry('C5 商品 ID',8)
    line('仅授权用户填写，如 F=商品号,M=商品号。F 吞天巨蛇战痕，M 爆裂食物链久经，P 为破损，Z 奥林匹斯久经，其余见说明。',9)
    bar = ttk.Frame(box)
    bar.grid(row=10,column=0,columnspan=3,sticky='ew',pady=8)
    status = line('先试一轮。离线模式无需密钥。',11,foreground='#086258')
    saved = line('每轮更新同一份累计报告。',12)
    line('国内手动复核时，请在同步 1/2 和 2/2 各刷新同一页并记录北京时间。\n只分享 check314 JSON，不要发送密钥、网址、账户或日志。',13)
    messages = queue.Queue()
    stop = threading.Event()
    busy = False
    def controls(*_):
        off = mode.current()==3
        mode.configure(state='disabled' if busy else 'readonly')
        for x in [fx,extra,start]:
            x.configure(state='disabled' if busy else 'normal')
        for x in [key,c5]:
            x.configure(state='disabled' if busy or off else 'normal')
        for x in [ck,idbox]:
            x.configure(state='disabled' if busy or off or not enabled.get() else 'normal')
        cancel.configure(state='normal' if busy else 'disabled')
    def begin():
        nonlocal busy
        choice = mode.current()
        try:
            rate, fee = float(fx.get()),float(extra.get())
            if not real(rate,1,20) or not real(fee,0,10000):
                raise ValueError
        except ValueError:
            status.configure(text='请检查汇率和额外成本。')
            return
        src = manual = None
        k = key.get().strip() if choice!=3 else ''
        c = ''
        ids = {}
        if choice == 3:
            src = filedialog.askopenfilename(title='选原始 check314 JSON',filetypes=[('check314','*.json')])
            if not src:
                return
            src = Path(src)
            manual = filedialog.askopenfilename(title='可选双读 CSV，取消则仅重算',filetypes=[('双读','*.csv')])
            manual = Path(manual) if manual else None
        elif not k:
            status.configure(text='请仅在本机输入 Waxpeer Key。')
            return
        elif enabled.get():
            c = ck.get().strip()
            for pair in idbox.get().replace('，',',').split(','):
                s,_,i = pair.strip().partition('=')
                if not c or s not in ('F','M','P','Z','A','S','H','K') or s in ids or not numeric(i) or i in ids.values():
                    status.configure(text='C5 配置不完整。没有授权请取消勾选。')
                    return
                ids[s] = i
        for w in (key,ck):
            w.configure(state='normal')
            w.delete(0,'end')
        stop.clear()
        busy = True
        controls()
        saved.configure(text='本次尚未写入新一轮。')
        def emit(a,b):
            messages.put((a,b))
        threading.Thread(target=run,args=(choice,k,c,ids,rate,fee,stop,emit,src,manual),daemon=True).start()
    def pump():
        nonlocal busy
        while not messages.empty():
            k,v = messages.get()
            if k=='status':
                status.configure(text=v)
            if k=='saved':
                saved.configure(text='最近保存　'+v)
            if k=='done':
                busy=False
                controls()
        root.after(180,pump)
    def open_report():
        REPORTS.mkdir(exist_ok=True)
        webbrowser.open(REPORTS.as_uri())
    start = ttk.Button(bar,text='开始只读核验',command=begin)
    start.pack(side='left')
    ttk.Button(bar,text='打开 Reports',command=open_report).pack(side='left',padx=10)
    cancel = ttk.Button(bar,text='停止后续请求',command=stop.set)
    cancel.pack(side='right')
    mode.bind('<<ComboboxSelected>>',controls)
    c5.configure(command=controls)
    controls()
    pump()
    root.mainloop()


if __name__=='__main__':
    main()
