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
from health314 import explain, preflight, stage_for
from core314 import CATALOG, FX, real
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
TRACK_CODES = DEPTH_CODES+(10,11,12)
TRACK_MODES = ['离线 · 五系列重配与跨轮复盘，可锁定 1–3 件']+DEPTH_MODES[1:]+[
    '联网 · 新补料组 G / T / R · 1 轮试通',
    '联网 · 补料组、原组、Fever 组轮换 · 7 轮（约 10 分钟一次）',
    '离线 · 检查 Reports 写入与旧编号文件，无需密钥']


def run(mode, key, c5key, ids, fx, extra, stop, emit, src=None, manual=None, folder=REPORTS,query=None,tracking=False,market_key='',recover=False,repair=False):
    stamp = time.strftime('%Y%m%d_%H%M%S')+'_'+str(time.time_ns()%1000000).zfill(6)
    saved = ''
    def tell(t):
        emit('status', t)
    try:
        stage = 'Reports 写入预检'
        preflight(folder)
        if mode==13:
            from connect314 import probe
            stage='Waxpeer 安全连接'
            tell('检查域名、连接和证书，不发送密钥。')
            ms=probe(stop)
            tell(f'本机写入和安全连接通过（{ms} 毫秒），未检查 API 权限。下一步选第 5 项试一轮。')
            return
        if mode==12:
            stage='读取旧编号'
            from prepare314 import load
            size=len(load(ROOT))
            tell(f'Reports 写入、改名与读取通过。可用旧编号 {size} 条。未联网。')
            return
        if mode in (3,8):
            stage='读取离线报告与双读表'
            tell('只在本机读取并重算，请稍候。')
            runs = replay(src, manual, fx, extra,tracking=tracking)
            if mode==8:
                from depthcheck314 import attach
                stage='扩展复算'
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
                if tracking and query.replace('，',',').count(',')>=3:
                    from bundle314 import experiment
                    tell('排除 Arabesque，锁定报价，按末轮重新配平。')
                    experiment(runs[-1],query,fx,extra)
                else:
                    price_check(runs[-1],fx,extra,query)
            stage='写入离线报告'
            saved = write(folder,stamp,runs,fx,extra,True).name
            emit('saved',saved)
        else:
            if market_key and (mode not in (10,11) or not tracking or market_key in (key,c5key)):
                raise wx.Problem('MARKET_CONFIG')
            target = {0:1,1:7,2:74,4:1,5:7,6:1,7:1,9:7,10:1,11:7}[mode]
            runs, cache = [], {}
            if mode in (7,9,10,11):
                from prepare314 import load
                stage='读取旧编号'
                cache = load(ROOT)
            for j in range(target):
                if stop.is_set():
                    raise wx.Problem('STOPPED')
                begin = time.monotonic()
                stage='开始采集'
                def show(s):
                    nonlocal stage
                    stage=stage_for(s)
                    tell(f'{j+1}/{target}　{s}')
                previous = runs[-1]['analysis'].get('best') if runs else None
                if mode>=4:
                    from speed314 import run_one
                    result = run_one(key,show,stop,cache,c5key,ids,fx,extra,previous,batch=mode!=6,tracking=tracking,
                                     market_key=market_key,recover=recover,repair=repair,rotate=(True,False,'fever')[j%3] if mode==11 else mode==10)
                else:
                    raw = observe(key,show,stop,cache,c5key,ids)
                    show('正在比较补料、排除吞天巨蛇与原配方')
                    result = review(raw,fx,extra,previous)
                if mode in (7,9,10,11):
                    from depthcheck314 import attach
                    show('按当前盘口验证更多配比与材料依赖')
                    attach(result,fx,extra)
                    result['timing']['ms']['to_result'] = round((time.monotonic()-begin)*1000,3)
                if tracking:
                    from trace314 import attach as trace
                    stage='补料与采购对照'
                    trace(result,runs,fx,extra)
                    result['timing']['ms']['to_result'] = round((time.monotonic()-begin)*1000,3)
                stage='写入本轮报告'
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
        stage='汇总'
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
            if mode in (7,9,10,11):
                extra_found = last['depthcheck']['trial']['passing']
                result_note = '扩展检查找到过线配比。' if extra_found else '扩展检查未找到过线配比。'
                prefix='本轮重采一次，以下仅统计成功段。' if t.get('availability_restarts') else ''
                tell(prefix+f"最近一轮 {sec:.1f} 秒，Waxpeer {calls} 次请求，双读 {n} 条，第三笔覆盖 {depth}/12。{hint}{result_note}")
            else:
                prefix='本轮重采一次，以下仅统计成功段。' if t.get('availability_restarts') else ''
                tell(prefix+f"最近一轮 {sec:.1f} 秒，Waxpeer {calls} 次请求，双读 {n} 条，第三笔覆盖 {depth}/12。已存 {len(runs)} 轮。{hint}")
            return
        tell(f"已保存 {len(runs)} 轮，有第三笔估值 {s['covered']} 轮，第三笔为正 {s['positive']} 轮。请查看同名 HTML。")
    except wx.Limited as e:
        tell(f'HTTP 429，已停止。请至少等待 {max(e.seconds,260)} 秒。已完成轮次保留。')
    except wx.Problem as e:
        code = str(e)
        if code=='BATCH_SCHEMA':
            tell('批量返回格式与预期不符，未保存本轮。可另选逐种查询对照。')
            return
        if not re.fullmatch(r'MARKET_(?:REFUSED|CONNECT|CURRENCY|CLOCK|CONFIG|NO_WAX|SCHEMA)|(C5_|MARKET_)?HTTP_[0-9]{3}|OFFLINE_FIXTURE|C5_ENCODING|C5_REFUSED|SCHEMA|TOO_SLOW|STOPPED|OWN_INCOMPLETE|REFUSED|BOOK_LIMIT',code):
            code = 'DATA'
        hint='请在本机检查密钥和只读权限。' if code in ('HTTP_401','HTTP_403','REFUSED') else ''
        tell(stage+' · '+code+'　已停止，未拼接未完成的轮次。'+hint)
    except Exception as err:
        tell(explain(err,stage))
    finally:
        emit('done',saved)


def main(speed=False,deep=False,price=False,tracking=False,recover=False,repair=False):
    recover=recover or repair
    tracking=tracking or recover
    price = price or tracking
    deep=deep or price
    version = "3.14.10" if repair else "3.14.9" if recover else "3.14.7" if tracking else "3.14.3" if price else "3.14.2" if deep else "3.14.1" if speed else "3.14"
    codes = TRACK_CODES if tracking else DEPTH_CODES if deep else SPEED_CODES if speed else (0,1,2,3)
    if recover:
        codes=codes+(13,)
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
    line('只读。默认仅访问 api.waxpeer.com，启用 C5 后另访问 openapi.c5game.com。\n'
         '不会交易。密钥仅在本次运行使用，启动后清空输入框。'
         + ('\n只用 Waxpeer 时，逐件核验断线会等待 65 秒，检查连接后整轮重采一次。' if repair else ''),1)
    mode = ttk.Combobox(box,state='readonly',values=DEPTH_MODES if deep else SPEED_MODES if speed else MODES,width=60)
    if price:
        mode.configure(values=['离线 · 最新轮反算第十件，导入 check314 JSON']+DEPTH_MODES[1:])
    if tracking:
        mode.configure(values=TRACK_MODES+(['联网 · 仅检查 Waxpeer 安全连接和本机写入（无需密钥）'] if recover else []))
    mode.current(7 if recover else 0)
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
        target=entry('反算或锁定材料',7,default='' if tracking else 'F,0.60,X')
        line('例　T,0.21,Market,1.70;D,0.22,UU,12　可锁 1–3 件。留空看复盘。单件省略价格可反算。' if tracking else '例　F,0.60,X 或 Z,0.23,UU。用完整磨损减少重复。只复算最后一轮。',8)
        line('品种 F M P Z A S K H G T R D E B L　平台 W Market BUFF UU C5 X。仅作反算。',9)
        price_fields=[v for row in range(7,10) for v in box.grid_slaves(row=row) if v not in merchants]
    if tracking:
        md = entry('可选 Market Key（美元）',10,True)
        line('仅第 5、6 项填入后另读 market.csgo.com。留空关闭。不要复用其他平台密钥。',11)
    bar = ttk.Frame(box)
    bar.grid(row=12,column=0,columnspan=3,sticky='ew',pady=8)
    status = line('先点开始做连接检查。通过后选第 5 项试一轮，成功后选第 6 项。' if recover else '选 5 试补料组，选 6 跑轮换。选 7 做本机自检。' if tracking else '已有报告选第一项。联网测试选第二项。' if deep else '先试一轮。离线模式无需密钥。',13,foreground='#086258')
    saved = line('每轮更新同一份累计报告。',14)
    line('国内手动复核时，请在同步 1/2 和 2/2 各刷新同一页并记录北京时间。\n只分享 check314 JSON，不要发送密钥、网址、账户或日志。',15)
    messages = queue.Queue()
    stop = threading.Event()
    busy = False
    def controls(*_):
        off = codes[mode.current()] in (3,8,12,13)
        if price:
            for widget in merchants:
                widget.grid_remove() if off else widget.grid()
            for widget in price_fields:
                widget.grid() if off else widget.grid_remove()
            target.configure(state='disabled' if busy or codes[mode.current()]!=8 else 'normal')
        if tracking:
            md.configure(state='normal' if not busy and codes[mode.current()] in (10,11) else 'disabled')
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
                if tracking and query.replace('，',',').count(',')>=3:
                    from bundle314 import parse as parse_bundle
                    parse_bundle(query,rate)
                else:
                    parse(query)
            except (ValueError,OverflowError):
                status.configure(text='请检查品种代码、磨损区间与平台，例如 F,0.60,X。')
                return
        src = manual = None
        k = key.get().strip() if choice not in (3,8,12,13) else ''
        c = ''
        ids = {}
        if choice in (3,8):
            src = filedialog.askopenfilename(title='选原始 check314 JSON',filetypes=[('check314','*.json')])
            if not src:
                return
            src = Path(src)
            manual = filedialog.askopenfilename(title='可选双读 CSV，取消则仅重算',filetypes=[('双读','*.csv')])
            manual = Path(manual) if manual else None
        elif choice in (12,13):
            k=''
        elif not k:
            status.configure(text='请仅在本机输入 Waxpeer Key。')
            return
        elif enabled.get():
            c = ck.get().strip()
            for pair in idbox.get().replace('，',',').split(','):
                s,_,i = pair.strip().partition('=')
                if not c or s not in CATALOG or s in ids or not numeric(i) or i in ids.values():
                    status.configure(text='C5 配置不完整。没有授权请取消勾选。')
                    return
                ids[s] = i
        mk = md.get().strip() if tracking and choice in (10,11) else ''
        if mk and mk in (k,c):
            status.configure(text='不同站点不能共用密钥。')
            return
        for w in ((key,ck,md) if tracking else (key,ck)):
            w.configure(state='normal')
            w.delete(0,'end')
        stop.clear()
        busy = True
        controls()
        saved.configure(text='自检不保存报告。' if choice in (12,13) else '本次尚未写入新一轮。')
        def emit(a,b):
            messages.put((a,b))
        threading.Thread(target=run,args=(choice,k,c,ids,rate,fee,stop,emit,src,manual),kwargs=dict(query=query,tracking=tracking,market_key=mk,recover=recover,repair=repair),daemon=True).start()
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
        try:
            REPORTS.mkdir(exist_ok=True)
            webbrowser.open(REPORTS.as_uri())
        except OSError as err:
            status.configure(text=explain(err,'打开 Reports'))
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
    main('--timed' in sys.argv[1:],'--depth' in sys.argv[1:],'--price' in sys.argv[1:],'--track' in sys.argv[1:],'--recover' in sys.argv[1:],'--repair' in sys.argv[1:])
