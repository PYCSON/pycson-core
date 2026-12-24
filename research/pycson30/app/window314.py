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


SPEED_MODES = ['联网 · 8 种材料合查 · 1 轮试通（先选这项）',
               '联网 · 原版逐种查询 · 1 轮计时对照',
               '离线 · 导入 3.14 / 3.14.1 JSON，可追加国内双读 CSV',
               '联网 · 8 种材料合查 · 7 轮短测（约 10 分钟一次）']
SPEED_CODES = (4, 6, 3, 5)
DEPTH_MODES = ['离线 · 导入原始 check314 JSON，扩展复算（已有报告选此项）',
               '联网 · 8 种合查和旧编号复核 · 1 轮',
               '联网 · 8 种合查和旧编号复核 · 7 轮（约 10 分钟一次）',
               '联网 · 原版逐种查询 · 1 轮计时对照']
DEPTH_CODES = (8,7,9,6)


def run(mode, key, c5key, ids, fx, extra, stop, emit, src=None, manual=None, folder=REPORTS,query=None,tracking=False):
    stamp = time.strftime('%Y%m%d_%H%M%S')+'_'+str(time.time_ns()%1000000).zfill(6)
    saved = ''
    def tell(t):
        emit('status', t)
    try:
        folder.mkdir(exist_ok=True)
        if mode in (3,8):
            tell('只在本机读取并重算，请稍候。')
            runs = replay(src, manual, fx, extra,tracking=tracking)
            if mode==8:
                from depthcheck314 import attach
                for index,item in enumerate(runs,1):
                    if stop.is_set():
                        raise wx.Problem('STOPPED')
                    tell(f'离线扩展复算 {index}/{len(runs)}')
                    attach(item,fx,extra)
            if mode==8 and query:
                from price314 import attach as price_check
                if stop.is_set():
                    raise wx.Problem('STOPPED')
                tell('正在按最后一轮的有效买单和材料，反算指定第十件的价格。')
                price_check(runs[-1],fx,extra,query)
            saved = write(folder,stamp,runs,fx,extra,True).name
            emit('saved',saved)
        else:
            target = {0:1,1:7,2:74,4:1,5:7,6:1,7:1,9:7}[mode]
            runs, cache = [], {}
            if mode in (7,9):
                from prepare314 import load
                cache = load(ROOT)
            for j in range(target):
                if stop.is_set():
                    raise wx.Problem('STOPPED')
                begin = time.monotonic()
                def show(s):
                    tell(f'{j+1}/{target}　{s}')
                previous = runs[-1]['analysis'].get('best') if runs else None
                if mode>=4:
                    from speed314 import run_one
                    result = run_one(key,show,stop,cache,c5key,ids,fx,extra,previous,batch=mode!=6,tracking=tracking)
                else:
                    raw = observe(key,show,stop,cache,c5key,ids)
                    show('正在比较补料、排除吞天巨蛇与原配方')
                    result = review(raw,fx,extra,previous)
                if mode in (7,9):
                    from depthcheck314 import attach
                    show('按当前盘口验证更多配比与材料依赖')
                    attach(result,fx,extra)
                    result['timing']['ms']['to_result'] = round((time.monotonic()-begin)*1000,3)
                if tracking:
                    from trace314 import attach as trace
                    trace(result,runs,fx,extra)
                    result['timing']['ms']['to_result'] = round((time.monotonic()-begin)*1000,3)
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
        if mode==8:
            tell(f"已复算 {len(runs)} 轮。扩展检查与原版统计并列，见 Reports 内的 replay314 HTML。")
            return
        if mode>=4:
            t = runs[-1]['timing']
            sec = t['ms']['to_result']/1000
            calls = sum(t['requests'].values())
            last = runs[-1]
            depth = sum(len(v)>=3 for v in last['bids'].values())
            n = sum(v[2]=='W' for v in last['offers'])
            hint = ('本轮计算超出预算。' if last['analysis'].get('limit') else
                    '未取得双读材料，请看 HTML。' if not n else f"原版模型通过 {s['screened']} 轮。")
            if mode in (7,9):
                extra_found = last['depthcheck']['trial']['passing']
                result_note = '扩展检查找到过线配比。' if extra_found else '扩展检查未找到过线配比。'
                tell(f"最近一轮 {sec:.1f} 秒，Waxpeer {calls} 次请求，双读 {n} 条，第三笔覆盖 {depth}/12。{hint}{result_note}")
            else:
                tell(f"最近一轮 {sec:.1f} 秒，Waxpeer {calls} 次请求，双读 {n} 条，第三笔覆盖 {depth}/12。已存 {len(runs)} 轮。{hint}")
            return
        tell(f"已保存 {len(runs)} 轮，有第三笔估值 {s['covered']} 轮，第三笔为正 {s['positive']} 轮。请查看同名 HTML。")
    except wx.Limited as e:
        tell(f'HTTP 429，已停止。请至少等待 {max(e.seconds,260)} 秒。已完成轮次保留。')
    except wx.Problem as e:
        code = str(e)
        if code=='BATCH_SCHEMA':
            tell('批量返回格式与预期不符，未保存本轮。可另选逐种查询对照。')
            return
        if not re.fullmatch(r'(C5_)?HTTP_[0-9]{3}|OFFLINE_FIXTURE|C5_ENCODING|C5_REFUSED|SCHEMA|TOO_SLOW|STOPPED|OWN_INCOMPLETE|REFUSED|BOOK_LIMIT',code):
            code = 'DATA'
        tell(code+'　已停止，未拼接未完成的轮次。')
    except (ValueError, KeyError, TypeError, IndexError, StopIteration):
        tell('数据格式、版本或时间窗不符。请核对原始 check314 和本轮双读时间。')
    except Exception:
        tell('本次未完成，请检查连接、API 权限及 Reports 写入权限。')
    finally:
        emit('done',saved)


def main(speed=False,deep=False,price=False,tracking=False):
    price = price or tracking
    deep=deep or price
    version = "3.14.5" if tracking else "3.14.3" if price else "3.14.2" if deep else "3.14.1" if speed else "3.14"
    codes = DEPTH_CODES if deep else SPEED_CODES if speed else (0,1,2,3)
    root = tk.Tk()
    root.title(f'PYCSON {version} · 只读同步观测')
    root.columnconfigure(0,weight=1)
    box = ttk.Frame(root,padding=21)
    box.grid(sticky='ew')
    box.columnconfigure(1,weight=1)
    def line(text,row,**kw):
        w = ttk.Label(box,text=text,wraplength=660,justify='left',**kw)
        w.grid(row=row,column=0,columnspan=3,sticky='ew',pady=4)
        return w
    line(f'六系列补料与第三笔买单　/　{version}',0,font=('Microsoft YaHei UI',15,'bold'))
    line('只读。默认仅访问 api.waxpeer.com，启用 C5 后另访问 openapi.c5game.com。\n不会交易。密钥仅在本次运行使用，启动后清空输入框。',1)
    mode = ttk.Combobox(box,state='readonly',values=DEPTH_MODES if deep else SPEED_MODES if speed else MODES,width=60)
    if price:
        mode.configure(values=['离线 · 最新轮反算第十件，导入 check314 JSON']+DEPTH_MODES[1:])
    if tracking:
        mode.configure(values=['离线 · 跨轮复盘，可选填第十件']+DEPTH_MODES[1:])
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
    if price:
        merchants=[v for row in range(6,10) for v in box.grid_slaves(row=row)]
        target=entry('反算目标　品种,磨损,平台',7,default='' if tracking else 'F,0.60,X')
        line('留空只做跨轮复盘。填入例如 F,0.60,X 可另外反算末轮的第十件。' if tracking else '例　F,0.60,X 或 Z,0.23,UU。用完整磨损减少重复。只复算最后一轮。',8)
        line('品种 F M P Z A S K H　平台 W BUFF UU C5 X。只计算假设价格，不自动读取国内平台。',9)
        price_fields=[v for row in range(7,10) for v in box.grid_slaves(row=row) if v not in merchants]
    bar = ttk.Frame(box)
    bar.grid(row=10,column=0,columnspan=3,sticky='ew',pady=8)
    status = line('已有报告选第一项。联网测试选第二项。' if deep else '先试一轮。离线模式无需密钥。',11,foreground='#086258')
    saved = line('每轮更新同一份累计报告。',12)
    line('国内手动复核时，请在同步 1/2 和 2/2 各刷新同一页并记录北京时间。\n只分享 check314 JSON，不要发送密钥、网址、账户或日志。',13)
    messages = queue.Queue()
    stop = threading.Event()
    busy = False
    def controls(*_):
        off = codes[mode.current()] in (3,8)
        if price:
            for widget in merchants:
                widget.grid_remove() if off else widget.grid()
            for widget in price_fields:
                widget.grid() if off else widget.grid_remove()
            target.configure(state='disabled' if busy else 'normal')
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
        choice = codes[mode.current()]
        try:
            rate, fee = float(fx.get()),float(extra.get())
            if not real(rate,1,20) or not real(fee,0,10000):
                raise ValueError
        except ValueError:
            status.configure(text='请检查汇率和额外成本。')
            return
        query=None
        if price and choice==8 and (not tracking or target.get().strip()):
            from price314 import parse
            query=target.get()
            try:
                parse(query)
            except (ValueError,OverflowError):
                status.configure(text='请检查品种代码、磨损区间与平台，例如 F,0.60,X。')
                return
        src = manual = None
        k = key.get().strip() if choice not in (3,8) else ''
        c = ''
        ids = {}
        if choice in (3,8):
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
        threading.Thread(target=run,args=(choice,k,c,ids,rate,fee,stop,emit,src,manual),kwargs=dict(query=query,tracking=tracking),daemon=True).start()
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
    import sys
    main('--timed' in sys.argv[1:],'--depth' in sys.argv[1:],'--price' in sys.argv[1:],'--track' in sys.argv[1:])
