"""Self-contained desktop screen for one observation or an offline pulse."""
import csv
import json
import os
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog
from tkinter.scrolledtext import ScrolledText

import collect315 as io
import desk315 as desk

ROOT=Path(__file__).resolve().parent
REPORTS=ROOT/'Reports'


def read_stock(filename):
    if not filename:
        return []
    if Path(filename).stat().st_size>16384:
        raise ValueError('size')
    with open(filename,newline='',encoding='utf-8-sig') as f:
        reader=csv.reader(f)
        if next(reader,[])!=['market_hash_name','float','paid_usd','date']:
            raise ValueError('header')
        rows=[[n,float(w),float(v),d] for n,w,v,d in reader]
    if not 1<=len(rows)<=10:
        raise ValueError('count')
    return rows


def process(filename,key,other,extra,locked,events,stop):
    def say(message):
        events.put(('status',message))
    try:
        if filename:
            path=Path(filename)
            if path.stat().st_size>2000000:
                raise ValueError('size')
            data=json.loads(path.read_text(encoding='utf-8-sig'))
        else:
            data=io.capture('pulse',key,other,extra or 0.,say,stop,confirm_all=True)
            desk.checked(data)
            if stop.is_set():
                raise InterruptedError()
            saved=io.save(REPORTS,data)
            events.put(('report',saved.name))
        say('正在检查磨损、买单深度和跨站补料')
        result=desk.analyse(data,locked,extra,stop)
        if stop.is_set():
            raise InterruptedError()
        events.put(('text',desk.show(data,result)))
        say('离线重算完成，未联网。' if filename else '两次观察完成。只分享下方 JSON，无需分享库存表或密钥。')
    except io.wx.Limited as err:
        say(f'遇到限流，已停止。请至少等待 {err.seconds} 秒。')
    except io.wx.Problem as err:
        say('已停止。' if str(err)=='STOPPED' else '未取得完整快照。请检查所选平台的网络与只读权限。没有采纳残缺报价。')
    except InterruptedError:
        say('已停止。')
    except desk.e.Budget:
        say('本次配料超过计算上限，未采纳部分结果。原始快照可保留。')
    except (ValueError,KeyError,TypeError,IndexError,AssertionError):
        say('请核对双次 pulse 格式及库存日期、品名、磨损、实付价。旧快照与库存须在同一七天窗口。')
    except OSError:
        say('请检查本地文件权限或网络。')
    except Exception:
        say('核验未完成。未采用未验证的组合。')
    finally:
        events.put(('done',''))


def main():
    root=tk.Tk()
    root.title('PYCSON 3.15.4  ·  跨站补料与七天库存')
    root.geometry('962x724')
    root.minsize(772,565)
    wrap=ttk.Frame(root,padding=18)
    wrap.pack(fill='both',expand=True)
    ttk.Label(wrap,text='四系列动态配料    /    3.15.4',font=('Microsoft YaHei',16,'bold')).pack(anchor='w')
    ttk.Label(wrap,text='只读。访问 api.waxpeer.com。填写可选密钥后同时查询 market.csgo.com。不会下单。').pack(anchor='w',pady=6)
    row=ttk.Frame(wrap)
    row.pack(fill='x',pady=5)
    def entry(label,secret=True):
        ttk.Label(row,text=label).pack(side='left')
        x=ttk.Entry(row,width=21 if secret else 8,show='*' if secret else '',exportselection=False)
        x.pack(side='left',fill='x',expand=secret,padx=(5,12))
        return x
    wax=entry('Waxpeer')
    market=entry('Market（选填）')
    fee=entry('每炉另加美元',False)
    events=queue.Queue()
    stop=threading.Event()
    status=tk.StringVar(value='就绪。离线打开不需要密钥。')
    report=tk.StringVar()
    note=tk.StringVar(value='未导入库存。费用留空时沿用原报告，联网默认额外 0 美元。')
    held=[]
    def render(content):
        output.configure(state='normal')
        output.delete('1.0','end')
        output.insert('1.0',content)
        output.configure(state='disabled')
    def busy(flag):
        for widget in (online,offline,stock,wax,market,fee):
            widget.configure(state='disabled' if flag else 'normal')
        cancel.configure(state='normal' if flag else 'disabled')
    def load():
        if held:
            held.clear()
        else:
            path=filedialog.askopenfilename(title='选择已拥有的库存',filetypes=[('CSV','*.csv')])
            if not path:
                return
            try:
                held.extend(read_stock(path))
            except (OSError,ValueError,csv.Error):
                status.set('库存格式有误。请按随附表头填写 1 至 10 件，使用 UTF-8 CSV。')
                return
        stock.configure(text='清空库存' if held else '导入库存 CSV')
        note.set(f'已导入 {len(held)} 件，全部必用。库存不会写入采集报告。' if held else '未导入库存。')
        render('库存已变化。请离线打开报告重算。')
    def start(local):
        path=''
        if local:
            path=filedialog.askopenfilename(title='完整 check315_pulse 快照',filetypes=[('JSON','*.json')])
            if not path:
                return
        try:
            amount=desk.e.amount(float(fee.get())) if fee.get().strip() else None
        except ValueError:
            status.set('请输入非负美元金额或留空。')
            return
        key,other=('','') if local else (wax.get().strip(),market.get().strip())
        wax.delete(0,'end')
        market.delete(0,'end')
        if not local and (not key or max(len(key),len(other))>512 or key==other):
            status.set('请在本机填写 Waxpeer 密钥，两平台不能共用密钥。')
            return
        stop.clear()
        busy(True)
        report.set('')
        status.set('正在读取快照' if local else '正在采集')
        render('')
        threading.Thread(target=process,args=(path,key,other,amount,held.copy(),events,stop),daemon=True).start()
    def folder():
        try:
            REPORTS.mkdir(exist_ok=True)
            os.startfile(str(REPORTS))
        except (AttributeError,OSError):
            status.set('请打开解压目录中的 Reports 文件夹。')
    def poll():
        while not events.empty():
            typ,val=events.get()
            if typ=='done':
                busy(False)
            elif typ=='text':
                render(val)
            elif typ=='report':
                report.set(val)
            else:
                status.set(val)
        root.after(100,poll)
    ttk.Label(wrap,textvariable=note).pack(anchor='w')
    bar=ttk.Frame(wrap)
    bar.pack(fill='x',pady=12)
    def button(txt,fn):
        x=ttk.Button(bar,text=txt,command=fn)
        x.pack(side='left',padx=(0,8))
        return x
    offline=button('离线打开 pulse',lambda:start(True))
    stock=button('导入库存 CSV',load)
    online=button('只读采集一次',lambda:start(False))
    button('打开 Reports',folder)
    cancel=button('停止后续请求',stop.set)
    busy(False)
    ttk.Label(wrap,textvariable=status,foreground='#116759',wraplength=730).pack(anchor='w')
    ttk.Label(wrap,textvariable=report).pack(anchor='w',pady=3)
    output=ScrolledText(wrap,font=('Microsoft YaHei',10),wrap='word',padx=14,pady=12)
    output.pack(fill='both',expand=True)
    render('已经有 3.15.2 的完整 check315_pulse 文件时，直接离线打开即可。\n\n'
           '需要补料时可先导入 1 至 10 件已拥有的材料，然后重算。未持有材料请跳过。\n'
           '曾经看到的报价、历史成交和消失的挂单不会自动变成库存。\n\n'
           '本版比较梦魇、手套、蛇噬与突围系列，额外检查手套 7＋突围 3 以及 1612。\n'
           '填写 Market 密钥后比较该站独有的 1 至 2 件材料。其余材料从同轮 Waxpeer 挂单中选择。\n'
           '若可识别的不同买家不足，程序会单独提示。模型结果不能保证成交和盈利。\n\n'
           '请勿分享密钥、交易链接或库存表。具体费用和输入格式见 README3154.txt。')
    root.protocol('WM_DELETE_WINDOW',lambda:(stop.set(),root.destroy()))
    root.after(100,poll)
    root.mainloop()


if __name__=='__main__':
    main()
