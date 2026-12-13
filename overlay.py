import sys, json, asyncio, threading, queue, tkinter as tk
from tkinter import simpledialog, messagebox
import ctypes
import websockets

if sys.platform != 'win32':
    raise SystemExit('Windows required')
ctypes.windll.user32.SetProcessDPIAware()
root=tk.Tk()
root.withdraw()
code=simpledialog.askstring('MT0ach','Код комнаты или ссылка:',parent=root)
if not code: raise SystemExit()
code=code.strip().split('room=')[-1]
root.deiconify()
root.overrideredirect(True)
root.attributes('-topmost',True)
root.attributes('-transparentcolor','#010203')
root.configure(bg='#010203')
root.geometry(f'{root.winfo_screenwidth()}x{root.winfo_screenheight()}+0+0')
canvas=tk.Canvas(root,bg='#010203',highlightthickness=0)
canvas.pack(fill='both',expand=True)
root.update()
u=ctypes.windll.user32
hwnd=u.GetParent(root.winfo_id()) or root.winfo_id()
u.SetWindowLongW(hwnd,-20,u.GetWindowLongW(hwnd,-20)|0x20|0x80000|0x08000000)
messages=queue.Queue()
strokes=[]
current=None
async def connect():
    try:
        async with websockets.connect('wss://mt0ach.onrender.com') as ws:
            await ws.send(json.dumps({'type':'overlay','code':code}))
            async for raw in ws: messages.put(json.loads(raw))
    except Exception as e: messages.put({'type':'error','message':str(e)})
def worker(): asyncio.run(connect())
threading.Thread(target=worker,daemon=True).start()
def render():
    canvas.delete('all')
    w,h=canvas.winfo_width(),canvas.winfo_height()
    for s in strokes+([current] if current else []):
        pts=[(p['x']*w,p['y']*h) for p in s['points']]
        if len(pts)<2: continue
        a,b=pts[0],pts[-1]
        opts={'fill':s['color'],'width':max(1,s['width']*w/900)}
        if s['tool'] in ('circle','rect'):
            fn=canvas.create_oval if s['tool']=='circle' else canvas.create_rectangle
            fn(min(a[0],b[0]),min(a[1],b[1]),max(a[0],b[0]),max(a[1],b[1]),outline=opts['fill'],width=opts['width'])
        else:
            canvas.create_line(*[v for p in pts for v in p],arrow='last' if s['tool']=='arrow' else 'none',**opts)
def tick():
    global current
    changed=False
    while not messages.empty():
        m=messages.get()
        if m['type'] in ('error','closed'):
            messagebox.showerror('MT0ach',m.get('message','Комната закрыта'));root.destroy();return
        if m['type']=='joined':
            messagebox.showinfo('MT0ach','Оверлей подключён. Нажмите OK и вернитесь в игру.')
            continue
        if m['type']!='draw': continue
        d=m['data'];a=d['action'];changed=True
        if a=='start': current=d['stroke']
        elif a=='move' and current:
            if current['tool']=='pen': current['points'].append(d['point'])
            else: current['points']=[current['points'][0],d['point']]
        elif a=='end' and current: strokes.append(current);current=None
        elif a=='clear': strokes.clear();current=None
        elif a=='undo' and strokes: strokes.pop()
    if changed: render()
    if u.GetAsyncKeyState(0x11)&0x8000 and u.GetAsyncKeyState(0x12)&0x8000 and u.GetAsyncKeyState(0x7B)&0x8000: root.destroy();return
    root.after(16,tick)
tick()
root.mainloop()
