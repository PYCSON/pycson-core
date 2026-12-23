"""PYCSON 3.11 user-facing entrypoint. Reads a single local cumulative JSON."""
from pathlib import Path
from datetime import datetime
from queue import Queue,Empty
from threading import Thread
import sys,webbrowser
from independent311 import ROOT,read,atomic,inspect311,local311

def calculate(path,folder,progress=lambda v:None):
    if path.suffix.lower()!='.json' or path.stat().st_size>220_000_000:raise ValueError('size or type')
    page=local311(inspect311(read(path),progress))
    dest=folder/('analysis311_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.html')
    folder.mkdir(exist_ok=True)
    atomic(dest,page)
    return dest

def show():
    import tkinter as tk
    from tkinter import ttk,filedialog
    win=tk.Tk();win.title('PYCSON 3.11　·　离线复核')
    pane=ttk.Frame(win,padding=24);pane.grid(sticky='nsew')
    ttk.Label(pane,text='独立路线与跨系列补料',font=('Microsoft YaHei UI',17,'bold')).grid(row=0,columnspan=2,sticky='w')
    ttk.Label(pane,text='选择 3.7、3.8 或 3.9 的一份累计 JSON。无需密钥，不访问市场。\n只读取你选中的文件。新报告保存在本程序旁的 Reports 文件夹。',wraplength=540).grid(row=1,columnspan=2,pady=17,sticky='w')
    state=tk.StringVar(value='等待读取报告。')
    events=Queue()
    def worker(source):
        try:events.put(('open',calculate(Path(source),ROOT/'Reports',lambda t:events.put(('msg',t)))))
        except OSError:events.put(('err','无法读写。请将整个压缩包解压至可写目录后重试。'))
        except Exception:events.put(('err','未能复核。请确认选择了完整且未编辑的 check37、check38 或 check39 累计 JSON。'))
    def take():
        path=filedialog.askopenfilename(filetypes=[('累计报告','*.json')])
        if path:
            choose.state(['disabled']);state.set('读取文件…')
            Thread(target=worker,args=(path,),daemon=True).start()
    def poll():
        try:
            while True:
                k,v=events.get_nowait()
                if k!='msg':choose.state(['!disabled'])
                if k=='open':
                    state.set('已写入 Reports / '+v.name)
                    webbrowser.open(v.as_uri())
                else:state.set(v)
        except Empty:pass
        win.after(150,poll)
    choose=ttk.Button(pane,text='选择累计 JSON 并复核',command=take)
    choose.grid(row=2,column=0,sticky='w')
    ttk.Button(pane,text='查看 3.11 研究报告',command=lambda:webbrowser.open((ROOT/'PYCSON_311.html').as_uri())).grid(row=2,column=1,sticky='e')
    ttk.Label(pane,textvariable=state,wraplength=520,foreground='#0d6355').grid(row=3,columnspan=2,sticky='w',pady=20)
    poll();win.mainloop()
if __name__=='__main__':
    if len(sys.argv)==1:show()
    else:
        try:print(calculate(Path(sys.argv[1]),ROOT/'Reports').name)
        except Exception:sys.exit('Could not process cumulative JSON. Check file and output folder.')
