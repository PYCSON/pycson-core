"""Windows desktop entry point. Errors never include URLs or response bodies."""
import json
import os
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog
from tkinter.scrolledtext import ScrolledText
import gate315 as gate

REPORTS = Path(__file__).resolve().parent/'Reports'


def process(key,extra,events,stop):
    try:
        data = gate.capture(key,extra,lambda m:events.put(('log',m)),stop)
        gate.validate(data)
        saved = gate.io.save(REPORTS,data)
        events.put(('file',saved.name))
        events.put(('text',gate.display(data)))
    except gate.wx.Limited as err:
        events.put(('error',f'已限流。停止请求，至少等待 {err.seconds} 秒。'))
    except gate.wx.Problem as err:
        reason = str(err)
        events.put(('error','已停止。' if reason=='STOPPED' else '接口拒绝、返回不完整或超时，未采纳不完整报价。'))
    except (OSError,TimeoutError):
        events.put(('error','请检查网络和 Reports 写入权限。'))
    except Exception:
        events.put(('error','核验未完成。若有已保存的报告，可离线读取。'))
    finally:
        events.put(('done',''))


def main():
    root = tk.Tk()
    root.title('PYCSON 3.15.3   ·   同轮买单与动态补料')
    root.geometry('890x665')
    root.minsize(720,490)
    wrap = ttk.Frame(root,padding=18)
    wrap.pack(fill='both',expand=True)
    ttk.Label(wrap,text='5 条配方共用一次核验   /   3.15.3',font=('Microsoft YaHei',16,'bold')).pack(anchor='w')
    ttk.Label(wrap,text='只读。联网仅访问 api.waxpeer.com。密钥仅在本机本次使用，开始后清空。').pack(anchor='w',pady=8)
    line = ttk.Frame(wrap)
    line.pack(fill='x')
    ttk.Label(line,text='Waxpeer API Key   ').pack(side='left')
    secret = ttk.Entry(line,show='*',width=36,exportselection=False)
    secret.pack(side='left',expand=True,fill='x')
    ttk.Label(line,text='   每炉额外成本（美元）   ').pack(side='left')
    fee = ttk.Entry(line,width=9)
    fee.insert(0,'0')
    fee.pack(side='left')
    events = queue.Queue()
    stop = threading.Event()
    status = tk.StringVar(value='未联网。只需一次，程序自动做两次观察。')
    saved = tk.StringVar()
    def render(content):
        body.config(state='normal')
        body.delete('1.0','end')
        body.insert('1.0',content)
        body.config(state='disabled')
    def busy(state):
        for item in (online,offline,fee,secret):
            item.config(state='disabled' if state else 'normal')
        cancel.config(state='normal' if state else 'disabled')
    def extra():
        return gate.e.amount(float(fee.get() or 0.))
    def begin():
        key = secret.get().strip()
        secret.delete(0,'end')
        if not key or len(key)>512:
            status.set('请在本机输入 Waxpeer 密钥。')
            return
        try:
            amount = extra()
        except ValueError:
            status.set('额外成本需为非负数字。')
            return
        saved.set('')
        render('正在采集，本轮结束前请保持窗口打开。')
        busy(True)
        stop.clear()
        threading.Thread(target=process,args=(key,amount,events,stop),daemon=True).start()
    def openfile():
        path = filedialog.askopenfilename(title='选择 check315_gate、pulse 或 fowl 文件',filetypes=[('JSON','*.json')])
        if not path:
            return
        try:
            fp = Path(path)
            if fp.stat().st_size>2000000:
                raise ValueError()
            d = json.loads(fp.read_text(encoding='utf-8-sig'))
            render(gate.replay_text(d,extra()))
            saved.set('')
            status.set('离线重算，沿用上方额外成本。未联网。')
        except Exception:
            render('请选 gate、pulse 或 fowl 的 JSON 文件，旧版报告请保留原样。')
            status.set('文件格式、完整性或额外成本有误。')
    def folder():
        try:
            REPORTS.mkdir(exist_ok=True)
            os.startfile(str(REPORTS))
        except (AttributeError,OSError):
            status.set('请在解压目录内打开 Reports 文件夹。')
    def poll():
        while not events.empty():
            typ,val = events.get()
            if typ=='text':
                render(val)
                status.set('完成。只分享下方 JSON，不分享账号页面、密钥或日志。')
            elif typ=='file':
                saved.set(val)
            elif typ=='done':
                busy(False)
            else:
                status.set(val)
                if typ=='error':
                    render(val)
        root.after(120,poll)
    bar = ttk.Frame(wrap)
    bar.pack(fill='x',pady=12)
    def button(text,cmd):
        widget = ttk.Button(bar,text=text,command=cmd)
        widget.pack(side='left',padx=(0,8))
        return widget
    online = button('开始一次只读核验',begin)
    offline = button('离线打开已有报告',openfile)
    button('打开 Reports',folder)
    cancel = button('停止后续请求',stop.set)
    busy(False)
    ttk.Label(wrap,textvariable=status,foreground='#125b55').pack(anchor='w')
    ttk.Label(wrap,textvariable=saved).pack(anchor='w')
    body = ScrolledText(wrap,font=('Microsoft YaHei',10),wrap='word',padx=12,pady=12)
    body.pack(fill='both',expand=True,pady=(6,0))
    render('已有 3.15.2 的 pulse 或 fowl 报告可直接离线打开。先按第三笔判断，第四笔单独做压力测试。只筛选普通无条件的 StatTrak™ 求购。\n\n'
           '631   CS20 六件、初代 Prisma 三件、手套一件\n'
           '721   CS20 七件、手套两件、幻彩二号一件\n'
           '811   幻彩二号八件、初代 Prisma 和梦魇各一件\n'
           '8D     幻彩二号八件、梦魇两件\n'
           '8P     幻彩二号八件、初代 Prisma 两件\n\n'
           '无需选路线。不会自动下单。第三张买单不保证来自第三位买家。\n'
           '额外成本不含已计入的手续费和资金占用，详见 README3153.txt。')
    root.protocol('WM_DELETE_WINDOW',lambda:(stop.set(),root.destroy()))
    root.after(120,poll)
    root.mainloop()


if __name__=='__main__':
    main()
