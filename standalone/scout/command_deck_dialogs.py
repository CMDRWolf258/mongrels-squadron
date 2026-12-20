"""Presentation-only placement of protected native dialogs on the Deck display.

No credentials, process commands, service ownership or renderer authority.
Windows positioning is best-effort; the native recovery dashboard is never
shown just to parent a routine dialog.
"""
import os

TITLE="Mongrel Scout | Command Deck"


def centered_rect(work,size):
    """Use signed monitor coordinates, including displays left of the primary."""
    left,top,right,bottom=work
    width=min(max(1,size[0]),right-left)
    height=min(max(1,size[1]),bottom-top)
    return (left+(right-left-width)//2,top+(bottom-top-height)//2,width,height)


def _windows():
    import ctypes
    from ctypes import wintypes as w
    user=ctypes.WinDLL("user32",use_last_error=True)
    user.FindWindowW.argtypes=[w.LPCWSTR,w.LPCWSTR]
    user.FindWindowW.restype=w.HWND
    user.GetForegroundWindow.restype=w.HWND
    user.SetForegroundWindow.argtypes=[w.HWND]
    user.SetForegroundWindow.restype=w.BOOL
    user.IsIconic.argtypes=[w.HWND]
    user.IsIconic.restype=w.BOOL
    user.ShowWindow.argtypes=[w.HWND,ctypes.c_int]
    user.ShowWindow.restype=w.BOOL
    user.MonitorFromWindow.argtypes=[w.HWND,w.DWORD]
    user.MonitorFromWindow.restype=w.HMONITOR
    user.GetAncestor.argtypes=[w.HWND,w.UINT]
    user.GetAncestor.restype=w.HWND
    user.GetWindowRect.argtypes=[w.HWND,ctypes.POINTER(w.RECT)]
    user.GetWindowRect.restype=w.BOOL
    user.SetWindowPos.argtypes=[w.HWND,w.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,w.UINT]
    user.SetWindowPos.restype=w.BOOL
    class MonitorInfo(ctypes.Structure):
        _fields_=[("cbSize",w.DWORD),("rcMonitor",w.RECT),("rcWork",w.RECT),("dwFlags",w.DWORD)]
    user.GetMonitorInfoW.argtypes=[w.HMONITOR,ctypes.POINTER(MonitorInfo)]
    user.GetMonitorInfoW.restype=w.BOOL
    return ctypes,user,w,MonitorInfo


def focus_deck():
    """Restore/focus the existing Deck rather than mapping its native owner."""
    if os.name!="nt":
        return
    try:
        _,user,_,_=_windows()
        hwnd=user.FindWindowW(None,TITLE)
        if hwnd:
            if user.IsIconic(hwnd):
                user.ShowWindow(hwnd,9)
            user.SetForegroundWindow(hwnd)
    except (AttributeError,OSError,ValueError):
        pass


def grant_engine_foreground():
    # The foreground WebView2 process grants only its real engine process
    # permission to activate the requested native dialog.
    if os.name!="nt":
        return
    try:
        import ctypes
        pid=int(os.environ.get("MONGREL_DECK_ENGINE_PID","0"))
        if 0<pid<2**32-1:
            user=ctypes.WinDLL("user32",use_last_error=True)
            user.AllowSetForegroundWindow.argtypes=[ctypes.c_ulong]
            user.AllowSetForegroundWindow(pid)
    except (AttributeError,OSError,ValueError):
        pass


def deck_work_area():
    if os.name!="nt":
        return None
    try:
        ctypes,user,w,Info=_windows()
        hwnd=user.FindWindowW(None,TITLE) or user.GetForegroundWindow()
        if not hwnd:
            return None
        monitor=user.MonitorFromWindow(hwnd,2)
        info=Info()
        info.cbSize=ctypes.sizeof(info)
        if not monitor or not user.GetMonitorInfoW(monitor,ctypes.byref(info)):
            return None
        r=info.rcWork
        return (r.left,r.top,r.right,r.bottom) if r.right>r.left and r.bottom>r.top else None
    except (AttributeError,OSError,ValueError):
        return None


def _place(window,work,*,owner_only=False):
    if not work or os.name!="nt":
        return
    try:
        ctypes,user,w,_=_windows()
        hwnd=user.GetAncestor(window.winfo_id(),2) or window.winfo_id()
        rect=w.RECT()
        if not user.GetWindowRect(hwnd,ctypes.byref(rect)):
            return
        x,y,width,height=centered_rect(work,(rect.right-rect.left,rect.bottom-rect.top))
        # NOZORDER | NOACTIVATE; do not reveal a withdrawn native owner.
        user.SetWindowPos(hwnd,None,x,y,width,height,0x0004|0x0010|(0x0001 if owner_only else 0))
    except (AttributeError,OSError,ValueError):
        return


def position_hidden_owner(window,work):
    """Position the invisible file-picker owner without deiconifying it."""
    if window.state()=="withdrawn":
        window.update_idletasks()
        _place(window,work,owner_only=True)


def present(window,work=None):
    # Do not set transient to the withdrawn legacy root: Tk would hide it too.
    window.update_idletasks()
    _place(window,work)
    window.deiconify()
    window.update_idletasks()
    _place(window,work)
    window.lift()
    window.focus_force()
    if os.name=="nt":
        try:
            _,user,_,_=_windows()
            hwnd=user.GetAncestor(window.winfo_id(),2) or window.winfo_id()
            # Keep the active dialog above overlay windows while it has
            # foreground focus, but don't pin it over gameplay after Alt-Tab.
            flags=0x0001|0x0002|0x0040
            user.SetWindowPos(hwnd,-1,0,0,0,0,flags)
            user.SetForegroundWindow(hwnd)
            def sync_z_order():
                if window.winfo_exists():
                    active=user.GetForegroundWindow()==hwnd
                    user.SetWindowPos(hwnd,-1 if active else -2,0,0,0,0,0x0001|0x0002|0x0010)
            if not getattr(window,"_scout_foreground_bound",False):
                window._scout_foreground_bound=True
                window.bind("<FocusOut>",lambda _:window.after_idle(sync_z_order),add="+")
                window.bind("<FocusIn>",lambda _:window.after_idle(sync_z_order),add="+")
            window.after_idle(sync_z_order)
        except (AttributeError,OSError,ValueError):
            pass
    return window


def prompt(root,work,title,message,*,confirm=True):
    """Native, themed prompt with explicit local consent; no webview secrets."""
    import tkinter as tk
    from tkinter import ttk
    from command_theme import BG,PANEL,ACCENT,TEXT,MUTED,configure_theme
    window=tk.Toplevel(root)
    window.withdraw()
    configure_theme(window)
    window.title("Mongrel Scout | "+title)
    window.geometry("610x360")
    window.resizable(True,True)
    result=False

    def close(accepted=False):
        nonlocal result
        result=accepted
        window.destroy()

    window.protocol("WM_DELETE_WINDOW",close)
    window.bind("<Escape>",lambda _:close())
    tk.Label(window,text="MONGREL SCOUT  //  COMMAND DECK",bg=BG,fg=ACCENT,font=("Segoe UI",9,"bold")).pack(anchor="w",padx=20,pady=(18,4))
    tk.Label(window,text=title,bg=BG,fg=TEXT,font=("Segoe UI",20,"bold")).pack(anchor="w",padx=20,pady=(0,10))
    content=tk.Frame(window,bg=PANEL,padx=16,pady=12)
    content.pack(fill="both",expand=True,padx=20)
    scroll=ttk.Scrollbar(content,orient="vertical")
    body=tk.Text(content,bg=PANEL,fg=TEXT,wrap="word",font=("Segoe UI",10),relief="flat",
                 height=7,yscrollcommand=scroll.set)
    body.insert("1.0",message)
    body.configure(state="disabled")
    scroll.configure(command=body.yview)
    scroll.pack(side="right",fill="y")
    body.pack(side="left",fill="both",expand=True)
    controls=tk.Frame(window,bg=BG)
    controls.pack(fill="x",padx=20,pady=14)
    if confirm:
        ttk.Button(controls,style="Scout.TButton",text="Cancel",command=close).pack(side="right",padx=(8,0))
    ttk.Button(controls,style="Scout.Primary.TButton",text="Confirm" if confirm else "OK",command=lambda:close(True)).pack(side="right")
    present(window,work)
    window.grab_set()
    root.wait_window(window)
    return result
