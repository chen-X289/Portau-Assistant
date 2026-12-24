"""Capture only the selected client area. No desktop capture fallback."""
import ctypes as ct
from ctypes import wintypes as wt
import os
import numpy as np
from vision import recognize

u=ct.WinDLL("user32",use_last_error=True)
g=ct.WinDLL("gdi32",use_last_error=True)


def api(dll,name,ret,*args):
    fn=getattr(dll,name)
    fn.argtypes=args
    fn.restype=ret
    return fn


H=wt.HANDLE
I=ct.c_int
P=ct.c_void_p
callback=ct.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
enum=api(u,"EnumWindows",wt.BOOL,callback,wt.LPARAM)
caption=api(u,"GetWindowTextW",I,H,wt.LPWSTR,I)
visible=api(u,"IsWindowVisible",I,H)
minimized=api(u,"IsIconic",I,H)
foreground=api(u,"GetForegroundWindow",H)
pidof=api(u,"GetWindowThreadProcessId",wt.DWORD,H,ct.POINTER(wt.DWORD))
rect=api(u,"GetClientRect",I,H,ct.POINTER(wt.RECT))
acquire=api(u,"GetDC",H,H)
release=api(u,"ReleaseDC",I,H,H)
compatible=api(g,"CreateCompatibleDC",H,H)
bitmap=api(g,"CreateCompatibleBitmap",H,H,I,I)
select=api(g,"SelectObject",H,H,H)
destroy=api(g,"DeleteObject",I,H)
free=api(g,"DeleteDC",I,H)
render=api(u,"PrintWindow",I,H,H,wt.UINT)
getbits=api(g,"GetDIBits",I,H,H,wt.UINT,wt.UINT,P,P,wt.UINT)


def owner(hwnd):
    pid=wt.DWORD()
    pidof(hwnd,ct.byref(pid))
    return pid.value


def windows():
    items={}
    @callback
    def visit(hwnd,unused):
        if visible(hwnd) and owner(hwnd)!=os.getpid():
            buf=ct.create_unicode_buffer(512)
            if caption(hwnd,buf,len(buf)):
                items[f"{buf.value}   [{hwnd}]"]=(hwnd,owner(hwnd))
        return True
    enum(visit,0)
    return items


def active(target):
    h,p=target
    return foreground()==h and not minimized(h) and visible(h) and owner(h)==p


def grab(target):
    h,p=target
    rc=wt.RECT()
    if not active(target) or not rect(h,ct.byref(rc)):
        raise ValueError("等待所选窗口回到前台")
    w,height=rc.right,rc.bottom
    if w<820 or height<480 or w*height>34000000:
        raise ValueError("窗口大小不支持")
    src=acquire(h)
    if not src:
        raise ValueError("无法获取窗口画面")
    dc=bmp=old=None
    try:
        dc=compatible(src)
        bmp=bitmap(src,w,height)
        if not dc or not bmp:
            raise ValueError("无法创建采集缓冲区")
        old=select(dc,bmp)
        if not old or not render(h,dc,3):
            raise ValueError("窗口不支持采集，请导入 PNG")
        select(dc,old)
        old=None
        header=(ct.c_int32*10)(40,w,-height,1|(32<<16),0,0,0,0,0,0)
        buf=np.empty((height,w,4),np.uint8)
        if getbits(dc,bmp,0,height,buf.ctypes.data,ct.byref(header),0)!=height:
            raise ValueError("无法读取窗口画面")
        return buf[:,:,:3].copy()
    finally:
        if old:
            select(dc,old)
        if bmp:
            destroy(bmp)
        if dc:
            free(dc)
        release(h,src)


def sample(target):
    return recognize(grab(target))


class Stability:
    def __init__(self):
        self.clear()

    def clear(self):
        self.previous=None
        self.confirmed=None

    def feed(self,state):
        if state.turn!=0 or not state.ready:
            self.clear()
            return False
        if self.previous!=state:
            self.previous=state
            self.confirmed=None
            return False
        self.confirmed=state
        return True

