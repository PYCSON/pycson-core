from run38 import *
import queue,threading,tempfile,webbrowser
MODES=[('离线 · 导入 3.7 或 3.8 累计 JSON，剔除关键材料','file',0),
 ('离线 · 打开 3.8 研究与反向价格计算器','report',0)]
for mode,word in [('AltCla','普通保密'),('AltMil','普通军规'),('AltRes','普通受限')]:
    for n,label in [(1,'1 轮试通'),(7,'7 轮短测'),(74,'74 轮日观察')]:
        MODES.append(('联网 · '+word+' · 排除 Arabesque · '+label,mode,n))
def worker(key,choice,folder,stop,send,source=None):
    phase='检查目录';last=None;series=None
    def tell(v):send('msg',v)
    try:
        folder.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=folder):pass
        _,mode,n=MODES[choice]
        labels={};tags={};cache={}
        if mode=='file':
            phase='离线复算'
            if source.stat().st_size>220000000:raise ValueError('size')
            from field38 import recent
            hist=analyse(read(source),tell)
            tell("拆解最后一轮的材料依赖和费用…")
            review=folder/('offline38_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.html')
            atomic(review,page(hist).replace("<h2>每轮搜索",recent(hist[-1])+"<h2>每轮搜索"));send('open',review);tell('离线复核完成。');return
        data=dict(format='PYCSON38_WATCH',mode=mode,samples=[])
        series=folder/('check38_'+mode+'_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json')
        hist=[]
        for i in range(n):
            if stop.is_set():raise collector.Problem('STOPPED')
            started=time.monotonic();phase='第 '+str(i+1)+' 轮采集'
            def progress(v):tell(f'{i+1}/{n}　'+v)
            sample=collect37(key,mode,cache,labels,tags,progress,stop,i,hist[-1] if hist else None)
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
        tell('核验完成。只需分享本次 check38 JSON。')
        send('open',series.with_suffix('.html'))
    except Exception as exc:
        tell(phase+' · '+note(exc)+('。之前轮次已保存。' if last else '。未写入新一轮。'))
    finally:
        key='';send('done',None)
def main():
    import tkinter as tk
    from tkinter import ttk,filedialog
    win=tk.Tk();win.title('PYCSON 3.8　/　反向捡漏')
    box=ttk.Frame(win,padding=18);box.pack(fill='both',expand=True)
    def text(v):
        ttk.Label(box,text=v,wraplength=620).pack(anchor='w',pady=5)
    text('PYCSON 3.8　　九件锁定 · 反算第十件 · 跨轮复核')
    text('仅从 api.waxpeer.com 查询材料与买单。只读，不交易。密钥在本机输入，启动后清空，不写入报告。')
    select=ttk.Combobox(box,state='readonly',width=62,values=[u[0]for u in MODES]);select.current(0);select.pack(fill='x',pady=5)
    text('Waxpeer API Key　（离线模式均不需要）')
    field=ttk.Entry(box,show='*');field.pack(fill='x')
    folder=ROOT/'Reports'
    msg=tk.StringVar(value='现有 3.7 报告选第一项。新路线先用第 3 项试通。7 轮每轮后等 10 分钟，日观察约 20 分钟一次。请勿同时运行其他采集程序。')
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
        if mode=='report':openpath(ROOT/'PYCSON_38.html');return
        if mode=='file':
            key=''
            fn=filedialog.askopenfilename(title='选择 check37 或 check38 JSON',initialdir=str(folder if folder.exists()else ROOT),filetypes=[('JSON','*.json')])
            if not fn:return
            src=Path(fn)
        elif (ROOT/"OFFLINE_ONLY").is_file():
            msg.set("当前为离线样例。联网采集请使用原版程序包。"); return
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
        offline=not MODES[select.current()][2]
        field.config(state='normal');field.delete(0,'end');field.config(state='disabled' if offline else 'normal')
        start.config(text='选择文件' if MODES[select.current()][1] in ('file',) else '查看报告' if offline else '开始只读核验')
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
                select.config(state='readonly');start.config(state='normal');field.config(state='disabled' if not MODES[select.current()][2] else 'normal')
            if k=='msg':msg.set(v)
            if k=='saved':saved.set(v)
            if k=='open':openpath(v)
        win.after(120,poll)
    win.after(100,poll);win.mainloop()
if __name__=='__main__':main()
