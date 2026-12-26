"""3.15 local first desktop. Network is available only from explicit live modes."""
from pathlib import Path
from queue import Queue,Empty
from threading import Thread,Event
import json
import os
import time
import engine315 as e
import collect315 as c
import health314 as health

ROOT=Path(__file__).resolve().parent
REPORTS=ROOT/'Reports'
ROUTES={'djinn':'A　Djinn · Chroma 2 / CS20 / Prisma',
        'xiang':'A 变体　Xiangliu · Spectrum / CS20 / Prisma',
        'fowl':'B　Fowl Play · Breakout / Glove 等',
        'spy':'旧线　Fatal Glitch · Spy Tech 等'}
MODES=['离线 · 内置历史样本 D','离线 · 打开 check315 JSON','联网 · 先筛再复核一次','联网 · 完整复核一次','联网 · 合查三套产物买单','联网 · B 定向扩搜并完整复核一次','联网 · 低价捕获与动态补料一次']
LABEL={'review':'价格条件达到，另查独立买家','watch':'未通过第二笔或风险条件','negative_top':'第一笔也未盈利',
       'negative_depth':'第三笔未盈利','missing':'买单不足，暂不能确认','unfilled':'当前材料无法配齐',
       'refine_sites':'两站成本最优性待核，暂不通过'}
SOURCE={'archive':'历史样本 D · 只有第一笔','prefilter':'单次初筛 · 未核本人买单，不能确认',
        'double':'同轮两次交集 · 仅反映采集时点'}
def money(x):
    return '缺数据' if x is None else f'{x:+.3f}'


def show(d,r,elapsed):
    out=[ROUTES[d['code']]+'   /   '+SOURCE[d['kind']],
         f"去重后 {r['baseline']['unique']} 件　计算 {elapsed*1000:.1f} 毫秒　美元 / 炉"]
    if d['kind']!='archive':out.append('本轮起始时间 '+d.get('started','未记录'))
    if d['kind']=='prefilter':
        out.append('提前结束，仅适用于本次可见库存。缺失的深度不会用第一笔代替。')
    def block(tag,a):
        z=a['best']
        out.append('\n'+tag+'　·　'+LABEL[a['action']])
        if not z:return
        out.append('　'.join(f'{g} × {n}' for g,n in z['mix'].items()))
        out.append(f"成本 {z['cost']:.3f}　归一化均磨 {z['mean']:.6f}")
        out.append('　'.join('第'+s+'笔 '+money(v) for s,v in zip('一二三',z['net'])))
        if z['net'][0] is not None:
            out.append('第一笔扣除 1 美元目标后剩余 '+money(z['net'][0]-1.))
        if z['net'][2] is not None:
            out.append(f"第三笔最大单项占比 {z['peak']:.1%}　按不同已知买家重算 {money(z['known_third'])}")
    block('原始报价',r['baseline'])
    if r['review']:out.append('满足本机模型的复核条件，尚未验证成交和解锁后回款。')
    if r['event']:
        block('假设新报价 · 仅试算',r['event'])
        for key,v in r['inverse'].items():
            caption='第一笔赚 1 美元' if key=='q1' else '兼顾第二笔赚 1 美元与第三笔保本'
            if v.get('split'):caption+='（保持两站支出比例）'
            out.append(caption+f"　指定材料合价边界 {v['cap']:.5f}"+('' if v['optimal'] else '（可选配法，未证最高）'))
        if not r['inverse'] and r['event']['best']:out.append('当前组合缺少可用的合价上限。')
    z=(r['event'] or r['baseline'])['best']
    if z:
        out.append('\n配料明细　标星为手动或折扣试算')
        for i,(n,s,w,v) in enumerate(z['inputs']):
            star='*' if i>=10-len(r['quotes']) else ' '
            out.append(f'{star} {s:<6} {v:>8.3f}   {w:.9f}   {n}')
    p=e.profile(d['code'])
    out.append('\n各产物可见买价　第一 / 第二 / 第三笔')
    for n in p['outputs']:
        out.append(n+'　'+(' / '.join(f'{v:.3f}' for v in d['book'].get(n,[])[:3]) or '缺数据'))
    return '\n'.join(out)


def depth_view(d):
    out=['三套产物合查　·　仅查买单，无采购与利润结论',
         '按原始件数计算。上限涵盖全部成本，第三笔保本边界须严格留余量。']
    for code,z in c.exit_metrics(d).items():
        out.append('\n'+ROUTES[code])
        out.append(f"第三笔覆盖 {z['size']-len(z['missing'])}/{z['size']}　有三名已知买家 {z['named']}/{z['size']}")
        out.append('第一至第三笔预计净回款　'+'  /  '.join(money(x) for x in z['returns']))
        if z['missing']:
            out.extend('不足三笔　'+n for n in z['missing'])
        elif z['passed']:
            out.append(f"完整成本上限 {z['cap']:.4f} 美元　最大单项占比 {z['peak']:.1%}")
        else:out.append('单项贡献、最低回款或成本空间未通过筛选。')
    out.append('\n逐项第三笔   /   第三位已知买家（美元）')
    for n in dict.fromkeys(n for code in c.NEW for n in e.profile(code)['outputs']):
        out.append('   /   '.join(f'{d[k][n][2]:.3f}' if len(d[k][n])>=3 else '缺数据'
                                for k in ('book','known'))+'   '+n)
    return '\n'.join(out)


def load(path):
    if path.stat().st_size>4_000_000:raise ValueError('size')
    return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    import tkinter as tk
    from tkinter import ttk,filedialog
    from tkinter.scrolledtext import ScrolledText
    win=tk.Tk()
    win.title('PYCSON 3.15.2　·　独立路线与逆向配料')
    win.geometry(f"860x{min(790,max(500,win.winfo_screenheight()-100))}")
    frame=ttk.Frame(win,padding=14)
    frame.pack(fill='both',expand=True)
    def line():
        f=ttk.Frame(frame)
        f.pack(fill='x',pady=3)
        return f
    def label(f,s):
        ttk.Label(f,text=s).pack(side='left',padx=(0,6))
    def box(f,v,width):
        b=ttk.Combobox(f,values=v,state='readonly',width=width)
        b.pack(side='left',padx=(0,6))
        b.current(0)
        return b
    def field(f,w,secret=False,value=''):
        b=ttk.Entry(f,width=w,show='*' if secret else '')
        b.pack(side='left',padx=(0,7))
        b.insert(0,value)
        return b
    ttk.Label(line(),text='独立路线与逆向配料    /    3.15.2',font=('Microsoft YaHei UI',16,'bold')).pack(side='left')
    label(line(),'只读。联网仅使用 api.waxpeer.com，填写 Market 后另用 market.csgo.com。密钥只在本机输入。')
    f=line()
    mode=box(f,MODES,28)
    route=box(f,list(ROUTES.values()),43)
    f=line()
    label(f,'Waxpeer')
    key=field(f,25,True)
    label(f,'Market（选填）')
    other=field(f,23,True)
    f=line()
    label(f,'另加美元（空则沿用）')
    extra=field(f,7)
    label(f,'试算材料')
    focus=box(f,list(e.profile('djinn')['inputs']),47)
    def reset(*_):
        focus.configure(values=list(e.profile(list(ROUTES)[route.current()])['inputs']))
        focus.current(0)
        for _,a,b in lines:a.delete(0,'end');b.delete(0,'end')
    route.bind('<<ComboboxSelected>>',reset)
    def modechange(*_):
        route.configure(state='disabled' if mode.current()==6 else 'readonly')
        if mode.current() in (5,6) and route.current()!=2:
            route.current(2)
            reset()
        for v in (key,other):
            v.configure(state='normal')
            v.delete(0,'end')
            if mode.current()<2:v.configure(state='disabled')
    mode.bind('<<ComboboxSelected>>',modechange)
    modechange()
    f=line()
    plan=box(f,['只看原价','两件按比例降价','手输一件或两件'],19)
    label(f,'降幅 %')
    discount=field(f,5,value='20')
    label(f,'下方单价以美元计，最多三位小数。试算只在离线模式使用。')
    lines=[]
    for i in (1,2):
        f=line()
        label(f,f'第 {i} 件')
        s=box(f,['W','Market'],8)
        label(f,'原始磨损')
        a=field(f,21)
        label(f,'试算单价')
        b=field(f,10)
        lines.append((s,a,b))
    f=line()
    text=ScrolledText(frame,height=14,wrap='word',font=('Microsoft YaHei UI',10),padx=10,pady=8)
    text.pack(fill='both',expand=True,pady=6)
    status=tk.StringVar(value='默认离线。选「联网 · 低价捕获与动态补料一次」可检查四系列和第三、第四笔。')
    ttk.Label(frame,textvariable=status,foreground='#006758',wraplength=760).pack(anchor='w')
    q=Queue()
    stop=Event()
    cache=[None,None]
    def msg(value):q.put(('status',value))
    def render(s):
        text.configure(state='normal')
        text.delete('1.0','end')
        text.insert('1.0',s)
        text.configure(state='disabled')
    def submit(reuse=False):
        k=key.get().strip()
        m=other.get().strip()
        modechange()
        choice=mode.current()
        code=list(ROUTES)[route.current()]
        path=None
        try:
            amount=e.amount(float(extra.get())) if extra.get().strip() else None
            quotes=[]
            cut=None
            if reuse:
                if not cache[0] or cache[0]['code'] not in (code,'pulse'):raise ValueError()
            elif choice==1:
                selected=filedialog.askopenfilename(filetypes=[('check315','*.json')])
                if not selected:return
                path=Path(selected)
            live=not reuse and choice>=2
            if live and choice==5 and code!='fowl':
                status.set('定向扩搜只用于 B 路线。')
                return
            if live and choice==4 and m:
                status.set('合查只需 Waxpeer，Market 栏请留空。')
                return
            if live and (not k or k==m or plan.current()!=0):
                status.set('联网请选择只看原价并填写 Waxpeer 密钥。试算可在读取后进行。')
                return
            if plan.current()==1:
                cut=int(discount.get())
                if not 0<=cut<=99:raise ValueError()
            if plan.current()==2:
                for s,a,b in lines:
                    if a.get() or b.get():
                        quotes.append([focus.get(),s.get(),float(a.get()),float(b.get())])
                if not quotes:raise ValueError()
            chosen=focus.get()
            if not live:k=m=''
        except (ValueError,OverflowError):
            status.set('请核对路线、金额和试算字段。使用当前快照前须先读取该路线。')
            return
        stop.clear()
        for button in (begin,again):button.configure(state='disabled')
        cancel.configure(state='normal')
        render('')
        status.set('读取中…')
        def worker():
            phase='读取'
            try:
                if reuse:d=cache[0]
                elif live:
                    health.preflight(REPORTS)
                    phase='联网核验'
                    d=c.exits(k,msg,stop) if choice==4 else c.capture('pulse' if choice==6 else code,k,m,amount or 0.,msg,stop,full=choice in (3,5),widen=choice==5)
                else:d=load(path or ROOT/'demo315'/(code+'.json'))
                if d['kind']=='exits':
                    result=depth_view(d)
                    if stop.is_set():raise c.wx.Problem('STOPPED')
                    note='已离线读取产物买单。'
                    if live:
                        dest=c.save(REPORTS,d)
                        note=f"已保存 {dest.name}　{d['elapsed']:.1f} 秒　{d['wx_calls']} 次请求"
                    cache[:]=[None,None]
                    q.put(('ok',(result,note)))
                    return
                if d['code']=='pulse' or (d['code']=='fowl' and d['kind']=='double' and
                                         not live and not quotes and cut is None):
                    if d['code']=='fowl' and code!='fowl':
                        q.put(('error','请先选择 B 路线。'))
                        return
                    if cut is not None or quotes:
                        q.put(('error','动态补料仅使用原价，不接受试算折扣。'))
                        return
                    import pulse315
                    phase='动态配平'
                    msg('对照不用低价、用一件和用两件，分别计算第三、第四笔')
                    t=time.perf_counter()
                    z=pulse315.verify(d,amount)
                    result=pulse315.delta(cache[0],d)+pulse315.display(d,z)
                    note=f"计算 {time.perf_counter()-t:.2f} 秒"
                    if stop.is_set():raise c.wx.Problem('STOPPED')
                    if live:
                        phase='保存'
                        dest=c.save(REPORTS,d)
                        note+=f"　采集 {d['elapsed']:.1f} 秒　已保存 {dest.name}"
                    else:note+='　离线复算，没有发出请求。'
                    cache[:]=[d,None]
                    q.put(('ok',(result,note)))
                    return
                if d['code']!=code:
                    q.put(('error','请先选择与文件相同的路线。'))
                    return
                phase='配平'
                msg('核对十件材料、磨损和各档买单')
                t=time.perf_counter()
                try:
                    engine,r=c.evaluate(d,chosen,quotes,amount,cache[1],cut)
                except e.Budget:
                    if not (code=='fowl' and d['kind']=='double' and cut is None and not quotes):
                        raise
                    engine,r=None,None
                result=(show(d,r,time.perf_counter()-t) if r else '原配方计算超限，未输出其结论。')+'\n每炉另加 '+str(d['extra'] if amount is None else amount)+' 美元'
                if code=='fowl' and d['kind']=='double':
                    from width315 import view
                    try:
                        result=view(d,d['extra'] if amount is None else amount)+'\n'+result
                    except e.Budget:
                        result='B 专项超出计算限额，没有输出专项结论。\n'+result
                if cut is not None and not r['quotes']:result+='\n未找到能放入两件指定材料且有第一笔报价的组合。'
                if stop.is_set():raise c.wx.Problem('STOPPED')
                if live:
                    phase='保存'
                    dest=c.save(REPORTS,d)
                    note=f"已保存 {dest.name}　采集 {d['elapsed']:.1f} 秒　请求 {d['wx_calls']} + {d['market_calls']}"
                else:note='离线复算完成。没有访问市场或改写原文件。'
                cache[:]=[d,engine]
                q.put(('ok',(result,note)))
            except e.Budget:q.put(('error','计算量超过本机搜索上限，已舍弃本次结果。'))
            except c.wx.Limited as err:q.put(('error',f'已限流，请至少等待 {max(260,err.seconds)} 秒。'))
            except c.wx.Problem:
                q.put(('error','已停止。' if stop.is_set() else '本次接口或时间窗核验失败，未保存。'))
            except Exception as err:q.put(('error',health.explain(err,phase)))
        Thread(target=worker,daemon=True).start()
    def reports():
        try:
            REPORTS.mkdir(exist_ok=True)
            os.startfile(REPORTS)
        except (OSError,AttributeError):status.set('请在解压目录内查看 Reports 文件夹。')
    begin=ttk.Button(f,text='读取并核验',command=submit)
    again=ttk.Button(f,text='当前快照离线重算',command=lambda:submit(True))
    cancel=ttk.Button(f,text='停止后续请求',command=stop.set,state='disabled')
    for b in (begin,again,ttk.Button(f,text='打开 Reports',command=reports),cancel):
        b.pack(side='left',padx=(0,7))
    def drain():
        try:
            while True:
                tag,v=q.get_nowait()
                if tag=='status':status.set(v);continue
                for button in (begin,again):button.configure(state='normal')
                cancel.configure(state='disabled')
                if tag=='ok':render(v[0]);status.set(v[1])
                else:status.set(v)
        except Empty:pass
        win.after(90,drain)
    drain()
    render('3.15.2　可直接离线打开旧的 check315_fowl 完整双次文件，无需重跑。\n'
           '新采集选择下拉菜单最后一项。只读一次，自动选取低价材料，无需填写试算。\n\n'
           '内置 4 条历史配方，可离线查看。先选择路线，再点击「读取并核验」。\n\n'
           '选择「两件按比例降价」将使用选中品名的一组可行挂单。\n'
           '如需指定实际磨损，请选「手输一件或两件」。所有模拟报价独立标识。')
    win.mainloop()


if __name__=='__main__':main()
