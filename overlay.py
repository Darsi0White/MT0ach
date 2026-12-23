"""MT0ach Player v2: explicit game capture and click-through drawing overlay."""
import asyncio
import ctypes
from ctypes import wintypes
import io
import json
import queue
import re
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox
import webbrowser

from streaming import FastCapture, Encoder, jpeg, smoke_test
import websockets

if "--self-test" in sys.argv:
    import ssl, hashlib
    assert ssl.create_default_context() is not None
    assert len(hashlib.sha256(b"MT0ach").digest()) == 32
    smoke_test()
    raise SystemExit(0)

if sys.platform != "win32":
    raise SystemExit("MT0ach Player requires Windows")

URL = "wss://mt0ach.onrender.com"
SITE = "https://mt0ach.onrender.com"
u = ctypes.windll.user32
try:
    u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    u.SetProcessDPIAware()

# Declare pointer-sized arguments to preserve 64-bit window handles.
for name, args, rest in [
    ("GetForegroundWindow", [], wintypes.HWND),
    ("GetParent", [wintypes.HWND], wintypes.HWND),
    ("GetAncestor", [wintypes.HWND, wintypes.UINT], wintypes.HWND),
    ("IsWindow", [wintypes.HWND], wintypes.BOOL),
    ("IsWindowVisible", [wintypes.HWND], wintypes.BOOL),
    ("IsIconic", [wintypes.HWND], wintypes.BOOL),
    ("GetClientRect", [wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL),
    ("ClientToScreen", [wintypes.HWND, ctypes.POINTER(wintypes.POINT)], wintypes.BOOL),
    ("GetWindowTextLengthW", [wintypes.HWND], ctypes.c_int),
    ("GetWindowTextW", [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
    ("GetWindowLongW", [wintypes.HWND, ctypes.c_int], ctypes.c_long),
    ("SetWindowLongW", [wintypes.HWND, ctypes.c_int, ctypes.c_long], ctypes.c_long),
    ("SetWindowPos", [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT], wintypes.BOOL),
    ("ShowWindow", [wintypes.HWND, ctypes.c_int], wintypes.BOOL),
    ("SetWindowDisplayAffinity", [wintypes.HWND, wintypes.DWORD], wintypes.BOOL),
]:
    f = getattr(u, name)
    f.argtypes, f.restype = args, rest

ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
u.EnumWindows.argtypes = [ENUMPROC, wintypes.LPARAM]
u.EnumWindows.restype = wintypes.BOOL

def title(hwnd):
    n = u.GetWindowTextLengthW(hwnd)
    if not n:
        return ""
    b = ctypes.create_unicode_buffer(n+1)
    u.GetWindowTextW(hwnd,b,n+1)
    return b.value.strip()

def bounds(hwnd, active=False):
    if not hwnd or not u.IsWindow(hwnd) or u.IsIconic(hwnd) or not u.IsWindowVisible(hwnd):
        return None
    if active and u.GetForegroundWindow() != hwnd:
        return None
    r = wintypes.RECT()
    a, b = wintypes.POINT(), wintypes.POINT()
    if not u.GetClientRect(hwnd,ctypes.byref(r)):
        return None
    a.x,a.y=r.left,r.top
    b.x,b.y=r.right,r.bottom
    if not u.ClientToScreen(hwnd,ctypes.byref(a)) or not u.ClientToScreen(hwnd,ctypes.byref(b)):
        return None
    if b.x-a.x<100 or b.y-a.y<100:
        return None
    return (a.x,a.y,b.x,b.y)

def windows():
    result=[]
    @ENUMPROC
    def callback(hwnd,_):
        t=title(hwnd)
        if t and "MT0ach" not in t and bounds(hwnd):
            result.append((hwnd,t))
        return True
    u.EnumWindows(callback,0)
    result.sort(key=lambda i:(not bool(re.search(r"мир танков|world of tanks|worldoftanks|tanki",i[1],re.I)),i[1].lower()))
    return result

root=tk.Tk()
root.title("MT0ach Player 2.2")
root.geometry("620x500")
root.minsize(540,485)
root.configure(bg="#111b25")
style=ttk.Style(root)
style.theme_use("clam")
style.configure("TFrame",background="#111b25")
style.configure("TLabel",background="#111b25",foreground="#e9f1f5",font=("Segoe UI",10))
style.configure("Title.TLabel",font=("Segoe UI",19,"bold"),foreground="#dafa62")
style.configure("TButton",font=("Segoe UI",10),padding=7)
frame=ttk.Frame(root,padding=18)
frame.pack(fill="both",expand=True)
ttk.Label(frame,text="MT0ACH PLAYER",style="Title.TLabel").pack(anchor="w")
ttk.Label(frame,text="Выберите окно игры. Трансляция включится только после запуска.").pack(anchor="w",pady=(10,6))
window_choice=ttk.Combobox(frame,state="readonly",width=58)
window_choice.pack(fill="x")
items=[]
def refresh():
    global items
    items=windows()
    window_choice["values"]=[t for _,t in items]
    if items: window_choice.current(0)
    else: window_choice.set("")
ttk.Button(frame,text="Обновить список окон",command=refresh).pack(anchor="w",pady=6)
profiles=[
    ("Плавно · до 60 FPS / 540p",960,540,60),
    ("Чётко · до 30 FPS / 720p",1280,720,30),
    ("Рекомендуется · до 60 FPS / 720p",1280,720,60),
]
ttk.Label(frame,text="Качество трансляции").pack(anchor="w",pady=(2,0))
profile_choice=ttk.Combobox(frame,state="readonly",values=[p[0] for p in profiles])
profile_choice.current(2);profile_choice.pack(fill="x",pady=4)
bitrate_values=[4,6,8,10,12,16]
ttk.Label(frame,text="Максимальный битрейт (Мбит/с)").pack(anchor="w",pady=(2,0))
bitrate_choice=ttk.Combobox(frame,state="readonly",values=[str(v) for v in bitrate_values])
bitrate_choice.current(3);bitrate_choice.pack(fill="x",pady=4)
status_var=tk.StringVar(value="Ожидание запуска")
code_var=tk.StringVar(value="—")
ttk.Label(frame,text="Код для тренера").pack(anchor="w",pady=(8,0))
code_entry=ttk.Entry(frame,textvariable=code_var,state="readonly",font=("Consolas",20,"bold"))
code_entry.pack(fill="x",pady=4)
def copy_code():
    code=code_var.get()
    if re.fullmatch(r"[A-F0-9]{12}",code):
        root.clipboard_clear();root.clipboard_append(code);status_var.set("Код скопирован")
buttons=ttk.Frame(frame);buttons.pack(fill="x",pady=4)
ttk.Button(buttons,text="Копировать код",command=copy_code).pack(side="left")
ttk.Button(buttons,text="Сайт тренера",command=lambda:webbrowser.open(SITE)).pack(side="left",padx=5)
ttk.Label(frame,textvariable=status_var,wraplength=525).pack(anchor="w",pady=5)
actions=ttk.Frame(frame);actions.pack(fill="x")
ttk.Label(frame,text="Ctrl + Alt + F12 — завершить трансляцию. Игра: окно без рамок.",wraplength=500).pack(anchor="w",pady=(10,0))

overlay=tk.Toplevel(root)
overlay.withdraw()
overlay.overrideredirect(True)
overlay.attributes("-topmost",True)
overlay.attributes("-transparentcolor","#010203")
overlay.configure(bg="#010203")
board=tk.Canvas(overlay,bg="#010203",highlightthickness=0,bd=0)
board.pack(fill="both",expand=True)
overlay.geometry("1x1+0+0")
overlay.deiconify()
overlay.update_idletasks()
ohwnd=u.GetAncestor(overlay.winfo_id(),2) or u.GetParent(overlay.winfo_id()) or overlay.winfo_id()
def overlay_styles():
    u.SetWindowLongW(ohwnd,-20,u.GetWindowLongW(ohwnd,-20)|0x20|0x80000|0x08000000|0x80)
    # Supported by newer Windows; capture also omits layered windows.
    u.SetWindowDisplayAffinity(ohwnd,0x11)
overlay_styles()
u.ShowWindow(ohwnd,0)

target=None
active_event=None
messages=queue.Queue()
strokes=[];current=None
last_bounds=None
shown=False
coach=False
dirty=False

def reset_drawing():
    global current,dirty
    strokes.clear();current=None;dirty=True

def render():
    global dirty
    dirty=False
    board.delete("all")
    w,h=board.winfo_width(),board.winfo_height()
    if w<2 or h<2:return
    for s in strokes+([current] if current else []):
        pts=[(p["x"]*w,p["y"]*h) for p in s["points"]]
        if not pts:continue
        a,b=pts[0],pts[-1]
        width=max(1,s["width"]*w/900);color=s["color"]
        if len(pts)==1:
            board.create_oval(a[0]-width/2,a[1]-width/2,a[0]+width/2,a[1]+width/2,fill=color,outline=color)
        elif s["tool"] in ("circle","rect"):
            f=board.create_oval if s["tool"]=="circle" else board.create_rectangle
            f(min(a[0],b[0]),min(a[1],b[1]),max(a[0],b[0]),max(a[1],b[1]),outline=color,width=width)
        else:
            board.create_line(*[v for point in pts for v in point],fill=color,width=width,
                              capstyle="round",joinstyle="round",arrow="last" if s["tool"]=="arrow" else "none",
                              arrowshape=(width*3,width*5,width*2))

def apply(d):
    global current,dirty
    a=d.get("action")
    if a=="start":
        if len(strokes)>=150:strokes.clear()
        current=d["stroke"]
    elif a=="move" and current:
        if current["tool"]=="pen":
            if len(current["points"])<2500:current["points"].append(d["point"])
        else:current["points"]=[current["points"][0],d["point"]]
    elif a=="end" and current:strokes.append(current);current=None
    elif a=="clear":reset_drawing()
    elif a=="undo" and strokes:strokes.pop()
    dirty=True

async def relay(hwnd,stop,inbox,profile):
    _,max_w,max_h,target_fps,bitrate=profile
    connected_to_coach=False
    h264=False
    need_key=True
    paused=True
    capturer=FastCapture()
    encoder=Encoder(target_fps,bitrate)
    try:
        async with websockets.connect(URL,open_timeout=100,ping_interval=20,ping_timeout=20,
                                      max_size=65536,compression=None,write_limit=65536) as ws:
            await ws.send(json.dumps({"type":"player-create","version":3}))
            reply=json.loads(await asyncio.wait_for(ws.recv(),30))
            if reply.get("type")!="created":raise RuntimeError(reply.get("message","Сервер не поддерживает новую программу"))
            inbox.put((stop,reply))
            async def receiver():
                nonlocal connected_to_coach,h264,need_key
                async for raw in ws:
                    m=json.loads(raw)
                    typ=m.get("type")
                    if typ=="coach-connected":
                        connected_to_coach=True;h264=bool(m.get("h264"));need_key=True
                    elif typ=="coach-disconnected":
                        connected_to_coach=False;need_key=True
                    elif typ=="video-fallback":
                        h264=False;need_key=True
                    elif typ=="request-keyframe":
                        need_key=True
                    else:pass
                    inbox.put((stop,m))
            async def sender():
                nonlocal paused,h264,need_key
                count=0;sent_bytes=0;stats_time=time.monotonic();quality=82
                while not stop.is_set():
                    started=time.monotonic()
                    if not u.IsWindow(hwnd):raise RuntimeError("Выбранное окно закрыто.")
                    rect=bounds(hwnd,active=True) if connected_to_coach else None
                    is_paused=not bool(rect)
                    if is_paused!=paused:
                        paused=is_paused;need_key=True
                        await ws.send(json.dumps({"type":"capture-state","paused":paused}))
                        inbox.put((stop,{"type":"local-state","paused":paused}))
                    fps=target_fps if h264 else min(target_fps,30)
                    # Skip capture when the socket has a queue. Never accumulate old frames.
                    if rect and ws.transport.get_write_buffer_size()<96*1024:
                        try:
                            image=capturer.grab(rect,max_w,max_h)
                        except Exception:
                            await asyncio.sleep(.2);continue
                        if h264:
                            try:
                                if need_key:encoder.reset();need_key=False
                                data=encoder.encode(image)
                            except Exception:
                                h264=False;need_key=True;data=jpeg(image,quality)
                        else:
                            data=jpeg(image,quality)
                        if data and not stop.is_set() and connected_to_coach and bounds(hwnd,active=True)==rect:
                            if len(data)<=1200*1024:
                                before=time.monotonic()
                                await ws.send(data);count+=1;sent_bytes+=len(data)
                                if not h264:
                                    elapsed=time.monotonic()-before
                                    budget=bitrate/(8*fps)
                                    if elapsed>.06 or len(data)>budget*1.12:quality=max(45,quality-2)
                                    elif elapsed<.01 and len(data)<budget*.82:quality=min(90,quality+1)
                            else:need_key=True
                        elif data and h264:
                            need_key=True
                    now=time.monotonic()
                    if now-stats_time>=1:
                        if connected_to_coach:
                            await ws.send(json.dumps({"type":"capture-stats","fps":round(count/(now-stats_time)),"codec":"H.264" if h264 else "JPEG","target":fps,"mbps":round(sent_bytes*8/(now-stats_time)/1000000,2),"limit":bitrate/1000000}))
                        count=0;sent_bytes=0;stats_time=now
                    await asyncio.sleep(max(.001,(1/fps if rect else .12)-(time.monotonic()-started)))
            tasks=[asyncio.create_task(receiver()),asyncio.create_task(sender())]
            done,pending=await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
            for task in pending:task.cancel()
            await asyncio.gather(*pending,return_exceptions=True)
            for task in done:task.result()
            if not stop.is_set():raise RuntimeError("Связь с сервером потеряна.")
    except Exception as e:
        if not stop.is_set():inbox.put((stop,{"type":"error","message":str(e)}))
    finally:capturer.close()

def hide_overlay():
    global shown,last_bounds
    if shown:u.ShowWindow(ohwnd,0)
    shown=False;last_bounds=None

def stop_capture():
    global active_event,target,coach
    if active_event:active_event.set()
    active_event=None;target=None;coach=False
    reset_drawing();hide_overlay()
    code_var.set("—")
    status_var.set("Трансляция остановлена")
    start_button.configure(state="normal");stop_button.configure(state="disabled");profile_choice.configure(state="readonly");bitrate_choice.configure(state="readonly")

def start_capture():
    global active_event,target,coach
    n=window_choice.current()
    if n<0 or n>=len(items):
        messagebox.showwarning("MT0ach","Сначала откройте танки и выберите окно игры.");return
    target=items[n][0]
    if not bounds(target):
        messagebox.showwarning("MT0ach","Окно больше недоступно. Обновите список.");return
    active_event=threading.Event()
    coach=False;reset_drawing()
    status_var.set("Соединение с сервером…")
    start_button.configure(state="disabled");stop_button.configure(state="normal");profile_choice.configure(state="disabled");bitrate_choice.configure(state="disabled")
    profile=(*profiles[max(0,profile_choice.current())],bitrate_values[max(0,bitrate_choice.current())]*1000000)
    threading.Thread(target=lambda h=target,s=active_event,p=profile:asyncio.run(relay(h,s,messages,p)),daemon=True).start()

start_button=ttk.Button(actions,text="Запустить трансляцию",command=start_capture)
start_button.pack(side="left")
stop_button=ttk.Button(actions,text="Остановить",command=stop_capture,state="disabled")
stop_button.pack(side="left",padx=6)
def exit_app():
    stop_capture();root.destroy()
root.protocol("WM_DELETE_WINDOW",exit_app)

def tick():
    global coach,shown,last_bounds,dirty
    while not messages.empty():
        token,m=messages.get_nowait()
        if token is not active_event:continue
        typ=m.get("type")
        if typ=="created":
            code_var.set(m["code"]);status_var.set("Передайте код тренеру. Ожидание подключения.")
        elif typ=="coach-connected":
            coach=True;status_var.set("Тренер подключён. Переключитесь в игру.")
            reset_drawing()
        elif typ=="coach-disconnected":
            coach=False;reset_drawing();status_var.set("Тренер отключился. Можно подключиться снова.")
        elif typ=="local-state":
            if m["paused"]:status_var.set("Пауза: переключитесь в игру.");reset_drawing()
            else:status_var.set("Трансляция и оверлей активны")
        elif typ=="draw":apply(m["data"])
        elif typ=="error":
            msg=m.get("message","Ошибка соединения")
            stop_capture();status_var.set(msg)
    r=bounds(target,active=True) if active_event and coach else None
    if r:
        if not shown or r!=last_bounds:
            a,b,c,d=r
            if not shown:
                overlay_styles()
                u.ShowWindow(ohwnd,4)
            u.SetWindowPos(ohwnd,wintypes.HWND(-1),a,b,c-a,d-b,0x0010|0x0040)
            shown=True;last_bounds=r;dirty=True
    else:
        if shown:reset_drawing()
        hide_overlay()
    if dirty and shown:render()
    if active_event and all(u.GetAsyncKeyState(k)&0x8000 for k in (0x11,0x12,0x7B)):
        stop_capture()
    root.after(16,tick)
board.bind("<Configure>",lambda _:render())
refresh();tick();root.mainloop()
