"""Low-latency, non-injected desktop-region capture and H.264 encoding."""
import ctypes
from ctypes import wintypes
from fractions import Fraction
import io
import struct
from PIL import Image, ImageGrab
try:
    import av
except ImportError:
    av=None

class BitmapInfoHeader(ctypes.Structure):
    _fields_=[("biSize",wintypes.DWORD),("biWidth",wintypes.LONG),("biHeight",wintypes.LONG),
              ("biPlanes",wintypes.WORD),("biBitCount",wintypes.WORD),("biCompression",wintypes.DWORD),
              ("biSizeImage",wintypes.DWORD),("biXPelsPerMeter",wintypes.LONG),("biYPelsPerMeter",wintypes.LONG),
              ("biClrUsed",wintypes.DWORD),("biClrImportant",wintypes.DWORD)]

def dimensions(rect,max_w,max_h):
    w,h=rect[2]-rect[0],rect[3]-rect[1]
    scale=min(1.,max_w/w,max_h/h)
    return max(2,int(w*scale)//2*2),max(2,int(h*scale)//2*2)

class FastCapture:
    def __init__(self):
        self.dc=self.mem=self.bitmap=self.previous=None
        self.bits=ctypes.c_void_p()
        self.size=None
        self.u=ctypes.windll.user32;self.g=ctypes.windll.gdi32
        H=wintypes.HANDLE;I=ctypes.c_int
        for dll,name,args,res in [
            (self.u,"GetDC",[wintypes.HWND],H),
            (self.u,"ReleaseDC",[wintypes.HWND,H],I),
            (self.g,"CreateCompatibleDC",[H],H),
            (self.g,"CreateDIBSection",[H,ctypes.POINTER(BitmapInfoHeader),wintypes.UINT,ctypes.POINTER(ctypes.c_void_p),H,wintypes.DWORD],H),
            (self.g,"SelectObject",[H,H],H),(self.g,"DeleteObject",[H],wintypes.BOOL),
            (self.g,"DeleteDC",[H],wintypes.BOOL),(self.g,"SetStretchBltMode",[H,I],I),
            (self.g,"StretchBlt",[H,I,I,I,I,H,I,I,I,I,wintypes.DWORD],wintypes.BOOL),
            (self.g,"GdiFlush",[],wintypes.BOOL)]:
            f=getattr(dll,name);f.argtypes=args;f.restype=res
    def close(self):
        if self.mem and self.previous:self.g.SelectObject(self.mem,self.previous)
        if self.bitmap:self.g.DeleteObject(self.bitmap)
        if self.mem:self.g.DeleteDC(self.mem)
        if self.dc:self.u.ReleaseDC(None,self.dc)
        self.dc=self.mem=self.bitmap=self.previous=None;self.size=None
    def _init(self,w,h):
        self.close()
        self.dc=self.u.GetDC(None)
        if not self.dc:raise RuntimeError("GetDC failed")
        self.mem=self.g.CreateCompatibleDC(self.dc)
        if not self.mem:raise RuntimeError("CreateCompatibleDC failed")
        info=BitmapInfoHeader();info.biSize=ctypes.sizeof(info);info.biWidth=w;info.biHeight=-h
        info.biPlanes=1;info.biBitCount=32;info.biCompression=0
        self.bitmap=self.g.CreateDIBSection(self.mem,ctypes.byref(info),0,ctypes.byref(self.bits),None,0)
        if not self.bitmap or not self.bits.value:raise RuntimeError("CreateDIBSection failed")
        self.previous=self.g.SelectObject(self.mem,self.bitmap)
        self.g.SetStretchBltMode(self.mem,3)
        self.size=(w,h)
    def grab(self,rect,max_w,max_h):
        w,h=dimensions(rect,max_w,max_h);x,y,r,b=rect
        try:
            if self.size!=(w,h):self._init(w,h)
            # SRCCOPY without CAPTUREBLT, so layered overlay isn't included.
            if not self.g.StretchBlt(self.mem,0,0,w,h,self.dc,x,y,r-x,b-y,0x00CC0020):raise RuntimeError("StretchBlt failed")
            self.g.GdiFlush()
            return Image.frombytes("RGB",(w,h),ctypes.string_at(self.bits,w*h*4),"raw","BGRX")
        except Exception:
            self.close()
            # Preserve the capture method used by the earlier working build.
            image=ImageGrab.grab(bbox=rect,include_layered_windows=False,all_screens=True).convert("RGB")
            return image.resize((w,h),Image.Resampling.BILINEAR) if image.size!=(w,h) else image

class Encoder:
    def __init__(self,fps,bitrate):
        self.fps=fps;self.bitrate=bitrate;self.codec=None;self.size=None;self.pts=0;self.sequence=0
    def reset(self):
        self.codec=None;self.size=None;self.pts=0
    def encode(self,image):
        if av is None:raise RuntimeError("H.264 unavailable")
        if self.codec is None or self.size!=image.size:
            self.size=image.size
            c=av.CodecContext.create("libx264","w")
            c.width,c.height=image.size;c.pix_fmt="yuv420p"
            c.time_base=Fraction(1,self.fps);c.framerate=Fraction(self.fps,1)
            c.gop_size=self.fps;c.max_b_frames=0;c.thread_count=4
            c.options={"preset":"ultrafast","tune":"zerolatency","profile":"baseline","level":"3.2","crf":"18",
                       "x264-params":f"repeat-headers=1:annexb=1:keyint={self.fps}:min-keyint={self.fps}:scenecut=0:vbv-maxrate={self.bitrate//1000}:vbv-bufsize={max(100,self.bitrate//2000)}:vbv-init=0.5"}
            c.open();self.codec=c;self.pts=0
        frame=av.VideoFrame.from_image(image);frame.pts=self.pts;frame.time_base=self.codec.time_base;self.pts+=1
        packets=self.codec.encode(frame)
        if not packets:return None
        payload=b"".join(bytes(packet) for packet in packets)
        key=any(packet.is_keyframe for packet in packets)
        seq=self.sequence;self.sequence=(seq+1)&0xffffffff
        return b"H"+bytes([int(key)])+struct.pack(">I",seq)+payload

def jpeg(image,quality=82):
    f=io.BytesIO();image.save(f,format="JPEG",quality=quality,optimize=False,subsampling=2);return f.getvalue()

def smoke_test():
    assert av is not None
    e=Encoder(60,10000000);d=av.CodecContext.create("h264","r")
    count=0;size=0;keys=0
    from PIL import ImageDraw
    for i in range(120):
        im=Image.new("RGB",(960,540),(66,105,73));ImageDraw.Draw(im).rectangle((i*5,120,i*5+100,200),fill="orange")
        packet=e.encode(im)
        if packet:
            size+=len(packet);keys+=packet[1]
            count+=len(d.decode(av.Packet(packet[6:])))
    count+=len(d.decode(None))
    assert count==120 and keys>=2,(count,keys)
    print("H264 encode/decode OK:",count,"frames,",size,"bytes,",keys,"keyframes")

if __name__=="__main__":smoke_test()
