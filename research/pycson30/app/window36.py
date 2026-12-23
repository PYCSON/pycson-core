from ledger36 import *
import queue,threading,tempfile,webbrowser
MODES=[('离线 · 导入 3.2.1、3.3、3.4、3.5、3.6 的实验 JSON','file',0),('离线 · 先选早期报告，再选至少 168 小时后的报告','later',0),('离线 · 打开 3.6 研究报告','report',0),('联网 · 消费级 14 系列观察 1 轮','radar',1),('联网 · 消费级 14 系列观察 7 轮，每轮后等 10 分钟','radar',7),
 ('联网 · 军规级 17 系列 1 轮','route',1),('联网 · 军规级 17 系列 7 轮，每轮后等 10 分钟','route',7),
 ('联网 · Danger Zone 对照 1 轮','zone',1),('联网 · Danger Zone 对照 7 轮，每轮后等 10 分钟','zone',7),
 ('联网 · 消费级日观察，74 轮，间隔约 20 分钟','radar',74),
 ('联网 · 军规级日观察，74 轮，间隔约 20 分钟','route',74)]
def worker(key,choice,folder,stop,send,source=None):
    phase='检查目录';last=None;series=None
    def tell(v):send('msg',v)
    try:
        folder.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=folder):pass
        _,mode,n=MODES[choice]
        labels={};tags={};cache={}
        if mode=='later':
            phase='跨日复核'
            if any(q.stat().st_size>220000000 for q in source):raise ValueError('large')
            out=delayed_page(*[read(q) for q in source])
            review=folder/('later_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.html')
            atomic(review,out);send('open',review);tell('跨日估值已完成。');return
        if mode=='file':
            phase='读取本地 JSON'
            if source.stat().st_size>220000000:raise ValueError('large')
            hist=analyse(read(source),tell)
            review=folder/('offline_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.html')
            atomic(review,page(hist));send('open',review);tell('离线复核完成。');return
        data=dict(format='PYCSON36_WATCH',mode=mode,samples=[])
        series=folder/('check36_'+mode+'_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json')
        hist=[]
        for i in range(n):
            if stop.is_set():raise collector.Problem('STOPPED')
            started=time.monotonic();phase='第 '+str(i+1)+' 轮采集'
            def progress(v):tell(f'{i+1}/{n}　'+v)
            sample=collect(key,mode,cache,labels,tags,progress,stop,fixed_only=False)
            phase='校验与写入';parse(sample)
            data['samples'].append(sample)
            atomic(series,json.dumps(data,ensure_ascii=False,separators=(',',':')))
            last=series;send('saved',f'已保存 {i+1}/{n} 轮　'+series.name)
            phase='离线计算'
            hist=analyse(data,tell,hist)
            atomic(series.with_suffix('.html'),page(hist))
            if i+1==n:break
            until=max(started+1200,time.monotonic()+600) if n>7 else time.monotonic()+600
            while time.monotonic()<until:
                seconds=max(0,math.ceil(until-time.monotonic()))
                tell(f'本轮已保存。下轮约 {seconds//60:02d}:{seconds%60:02d} 后开始。请保持电脑唤醒。')
                if stop.wait(min(1,seconds)):raise collector.Problem('STOPPED')
        tell('核验完成。只需分享本次 check36 JSON。')
        send('open',series.with_suffix('.html'))
    except Exception as exc:
        tell(phase+' · '+note(exc)+('。之前轮次已保存。' if last else '。未写入新一轮。'))
    finally:
        key='';send('done',None)
def main():
    import tkinter as tk
    from tkinter import ttk,filedialog
    win=tk.Tk();win.title('PYCSON 3.6　/　跨系列补料')
    box=ttk.Frame(win,padding=18);box.pack(fill='both',expand=True)
    def text(v):
        ttk.Label(box,text=v,wraplength=620).pack(anchor='w',pady=5)
    text('PYCSON 3.6　　反向捡漏 · 整炉重配 · 机会计数')
    text('仅从 api.waxpeer.com 查询材料与买单。只读，不交易。密钥在本机输入，启动后清空，不写入报告。')
    select=ttk.Combobox(box,state='readonly',width=62,values=[u[0]for u in MODES]);select.current(0);select.pack(fill='x',pady=5)
    text('Waxpeer API Key　（离线模式均不需要）')
    field=ttk.Entry(box,show='*');field.pack(fill='x')
    folder=ROOT/'Reports'
    msg=tk.StringVar(value='旧的七轮结果请选第一项。第 4 项只读采集 1 轮。请勿同时运行其他采集程序。')
    saved=tk.StringVar();events=queue.Queue();stop=threading.Event()
    tools=ttk.Frame(box);tools.pack(fill='x',pady=10)
    def openpath(p):
        try:
            if not p.exists():raise FileNotFoundError
            if os.name=='nt':os.startfile(p)
            else:webbrowser.open(p.as_uri())
        except OSError:msg.set('请在程序目录手动打开 '+p.name)
    def begin():
        key=field.get().strip();field.delete(0,'end')
        c=select.current();mode=MODES[c][1];src=None
        if mode=='report':openpath(ROOT/'PYCSON_36.html');return
        if mode=='later':
            key='';src=[]
            for title in ['先选较早的实验 JSON','再选同模式至少七天后的报告']:
                fn=filedialog.askopenfilename(title=title,initialdir=str(folder if folder.exists()else ROOT),filetypes=[('JSON','*.json')])
                if not fn:return
                src.append(Path(fn))
        elif mode=='file':
            key='';filename=filedialog.askopenfilename(initialdir=str(folder if folder.exists()else ROOT),filetypes=[('JSON','*.json')])
            if not filename:return
            src=Path(filename)
        elif not key or not key.isascii() or any(ord(u)<33 or ord(u)>126 for u in key):
            msg.set('请在上方输入 Waxpeer API Key。');return
        start.config(state='disabled');select.config(state='disabled');field.config(state='disabled')
        stop.clear();msg.set('正在启动…');saved.set('')
        threading.Thread(target=worker,args=(key,c,folder,stop,lambda x,y:events.put((x,y)),src),daemon=True).start()
    def show():
        try:folder.mkdir(exist_ok=True);openpath(folder)
        except OSError:msg.set('当前目录不可写。')
    start=ttk.Button(tools,text='开始只读核验',command=begin);start.pack(side='left')
    def change(*args):
        offline=select.current() in (0,1,2)
        field.config(state='normal');field.delete(0,'end');field.config(state='disabled' if offline else 'normal')
        start.config(text='选择文件' if select.current() in (0,1) else '查看报告' if offline else '开始只读核验')
    change()
    select.bind('<<ComboboxSelected>>',change)
    ttk.Button(tools,text='打开 Reports',command=show).pack(side='left',padx=10)
    ttk.Button(tools,text='停止后续请求',command=stop.set).pack(side='right')
    for v in [saved,msg]:ttk.Label(box,textvariable=v,wraplength=620).pack(anchor='w',pady=5)
    text('每轮自动保存。离线导入不会联网。请勿分享密钥、网址、终端日志或账号页面。')
    def poll():
        while not events.empty():
            k,v=events.get_nowait()
            if k=='done':
                select.config(state='readonly');start.config(state='normal');field.config(state='disabled' if select.current()<3 else 'normal')
            if k=='msg':msg.set(v)
            if k=='saved':saved.set(v)
            if k=='open':openpath(v)
        win.after(120,poll)
    win.after(100,poll);win.mainloop()
if __name__=='__main__':main()
