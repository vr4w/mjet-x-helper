"""Fit the existing Tk layout to its monitor work area without production actions."""
from __future__ import annotations
import ctypes
import os
import tkinter.font as tkfont
from dataclasses import dataclass


@dataclass(frozen=True)
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self): return self.right-self.left
    @property
    def height(self): return self.bottom-self.top


def fit_rectangle(area, x, y, width, height):
    width=max(1,min(width,area.width));height=max(1,min(height,area.height))
    return Rect(max(area.left,min(x,area.right-width)),max(area.top,min(y,area.bottom-height)),
                max(area.left,min(x,area.right-width))+width,max(area.top,min(y,area.bottom-height))+height)


def _windows(root):
    from ctypes import wintypes as w
    user=ctypes.WinDLL("user32",use_last_error=True)
    user.GetAncestor.argtypes=[w.HWND,w.UINT];user.GetAncestor.restype=w.HWND
    hwnd=user.GetAncestor(root.winfo_id(),2) or root.winfo_id()
    user.GetWindowRect.argtypes=[w.HWND,ctypes.POINTER(w.RECT)]
    user.SetWindowPos.argtypes=[w.HWND,w.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,w.UINT]
    return user,hwnd,w


def outer_rectangle(root):
    if os.name=="nt":
        user,hwnd,w=_windows(root);r=w.RECT()
        if not user.GetWindowRect(hwnd,ctypes.byref(r)):raise ctypes.WinError(ctypes.get_last_error())
        return Rect(r.left,r.top,r.right,r.bottom)
    return Rect(root.winfo_x(),root.winfo_y(),root.winfo_x()+root.winfo_width(),root.winfo_y()+root.winfo_height())


def window_work_area(root):
    if os.name!="nt":
        return Rect(root.winfo_vrootx(),root.winfo_vrooty(),root.winfo_vrootx()+root.winfo_vrootwidth(),root.winfo_vrooty()+root.winfo_vrootheight())
    user,hwnd,w=_windows(root)
    class MonitorInfo(ctypes.Structure):
        _fields_=[("cbSize",w.DWORD),("rcMonitor",w.RECT),("rcWork",w.RECT),("dwFlags",w.DWORD)]
    user.MonitorFromWindow.argtypes=[w.HWND,w.DWORD];user.MonitorFromWindow.restype=w.HANDLE
    user.GetMonitorInfoW.argtypes=[w.HANDLE,ctypes.POINTER(MonitorInfo)]
    # Read physical monitor coordinates, then convert to the existing HWND's DPI
    # coordinate space. Do not change process/window DPI awareness or placement.
    switch=getattr(user,"SetThreadDpiAwarenessContext",None);previous=None
    if switch:
        switch.argtypes=[ctypes.c_void_p];switch.restype=ctypes.c_void_p
        previous=switch(ctypes.c_void_p(-4))
    try:
        info=MonitorInfo();info.cbSize=ctypes.sizeof(info)
        if not user.GetMonitorInfoW(user.MonitorFromWindow(hwnd,2),ctypes.byref(info)):
            raise ctypes.WinError(ctypes.get_last_error())
        a=w.POINT(info.rcWork.left,info.rcWork.top);b=w.POINT(info.rcWork.right,info.rcWork.bottom)
        convert=getattr(user,"PhysicalToLogicalPointForPerMonitorDPI",None)
        if previous and convert:
            convert.argtypes=[w.HWND,ctypes.POINTER(w.POINT)]
            if not convert(hwnd,ctypes.byref(a)) or not convert(hwnd,ctypes.byref(b)):
                raise ctypes.WinError(ctypes.get_last_error())
        return Rect(a.x,a.y,b.x,b.y)
    finally:
        if previous:switch(previous)


def _scaled_padding(root,value,factor):
    if isinstance(value,(int,float)):return round(value*factor)
    values=tuple(round(float(v)*factor) for v in root.tk.splitlist(value))
    return values[0] if len(values)==1 else values


class WindowLayout:
    def __init__(self,root,content):
        self.root,self.content=root,content
        self.styles=[];self.pending=None;self.fitting=False
        def visit(widget):
            font=tkfont.Font(root=root,font=widget.cget("font")).actual() if "font" in widget.keys() else None
            padding={k:widget.cget(k) for k in ("pady",) if k in widget.keys()}
            manager=widget.winfo_manager()
            info=widget.pack_info() if manager=="pack" else widget.grid_info() if manager=="grid" else {}
            spacing={k:info[k] for k in ("pady","ipady") if k in info}
            self.styles.append((widget,font,padding,manager,spacing))
            for child in widget.winfo_children():visit(child)
        visit(content)
        self.font_factor=1.;self.spacing_factor=1.

    def density(self,font_factor,spacing_factor):
        if (font_factor,spacing_factor)==(self.font_factor,self.spacing_factor):return
        for widget,font,padding,manager,spacing in self.styles:
            if font:
                size=font["size"]
                scaled=max(6,round(size*font_factor)) if size>0 else -max(8,round(-size*font_factor))
                options=[font["family"],scaled,font["weight"],font["slant"]]
                if font["underline"]:options.append("underline")
                if font["overstrike"]:options.append("overstrike")
                widget.configure(font=tuple(options))
            for key,value in padding.items():widget.configure(**{key:_scaled_padding(self.root,value,spacing_factor)})
            if widget.winfo_manager()==manager and spacing:
                options={key:_scaled_padding(self.root,value,spacing_factor) for key,value in spacing.items()}
                if manager=="pack":widget.pack_configure(**options)
                elif manager=="grid":widget.grid_configure(**options)
        self.font_factor,self.spacing_factor=font_factor,spacing_factor

    def fit(self,collapse_pdf=None,min_width=240):
        if self.fitting:return
        self.fitting=True
        try:
            root=self.root;root.update_idletasks()
            area=window_work_area(root);outer=outer_rectangle(root)
            frame_w=max(0,outer.width-root.winfo_width());frame_h=max(0,outer.height-root.winfo_height())
            available_w=max(1,area.width-frame_w);available_h=max(1,area.height-frame_h)
            root.minsize(min(min_width,available_w),min(200,available_h));root.maxsize(available_w,available_h)
            self.density(1.,1.);root.update_idletasks()
            if self.content.winfo_reqheight()>available_h and collapse_pdf:collapse_pdf();root.update_idletasks()
            for font,spacing in ((1.,1.),(1.,.5),(.9,.25),(.8,0.),(.7,0.),(.6,0.)):
                self.density(font,spacing);root.update_idletasks()
                if self.content.winfo_reqheight()<=available_h:break
            width=min(available_w,max(root.winfo_width(),self.content.winfo_reqwidth(),min_width))
            height=min(available_h,max(root.winfo_height(),self.content.winfo_reqheight()))
            target=fit_rectangle(area,outer.left,outer.top,width+frame_w,height+frame_h)
            root.geometry(f"{width}x{height}");root.update_idletasks()
            if os.name=="nt":
                user,hwnd,_=_windows(root)
                if not user.SetWindowPos(hwnd,None,target.left,target.top,target.width,target.height,0x0004|0x0010):
                    raise ctypes.WinError(ctypes.get_last_error())
            else:root.geometry(f"{width}x{height}{target.left:+d}{target.top:+d}")
            root.update_idletasks()
        finally:self.fitting=False

    def schedule(self,callback,event=None):
        if self.fitting or (event is not None and event.widget!=self.root):return
        if self.pending:self.root.after_cancel(self.pending)
        def apply():
            self.pending=None;callback()
        self.pending=self.root.after(120,apply)
