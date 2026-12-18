"""Native, DPI-aware command theme. No runtime dependencies or service actions."""
import os
import tkinter as tk
from tkinter import ttk

BG="#090f18"
RAIL="#0d1522"
PANEL="#121e2d"
SURFACE="#1a2b40"
BORDER="#30465d"
ACCENT="#6cc5ff"
HOVER="#27425c"
PRESSED="#172f48"
TEXT="#eef5fc"
MUTED="#a0b3c7"
SILVER="#c8d8e8"
FONT="Segoe UI"

def enable_dpi_awareness():
    """Call before any Tk window exists; respect a preconfigured process."""
    if os.name!="nt":
        return
    try:
        import ctypes
        if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
        # A process manifest or an earlier caller may already have set it.
        if ctypes.windll.kernel32.GetLastError()==5:
            return
    except (AttributeError,OSError):
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError,OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError,OSError):
            pass

def scale(window,value):
    try:
        ratio=max(1.0,min(3.0,float(window.tk.call("tk","scaling"))*72/96))
    except (tk.TclError,ValueError,TypeError):
        ratio=1.0
    return max(1,round(value*ratio))

def configure_theme(window):
    window.configure(bg=BG)
    style=ttk.Style(window)
    style.theme_use("clam")
    px=lambda value:scale(window,value)
    style.configure("Scout.Dialog.TLabel",background=BG,foreground=TEXT,font=(FONT,11))
    style.configure("Scout.Dialog.TFrame",background=BG)
    style.configure("Scout.Card.TFrame",background=PANEL)
    style.configure("Scout.Card.TLabel",background=PANEL,foreground=TEXT,font=(FONT,11))
    for key in ("Scout.TButton","Scout.Primary.TButton"):
        primary=key=="Scout.Primary.TButton"
        base="#21466a" if primary else SURFACE
        style.configure(key,background=base,foreground=TEXT,bordercolor=ACCENT if primary else BORDER,
                        lightcolor=base,darkcolor=base,padding=(px(15),px(9)),font=(FONT,11),relief="flat",borderwidth=1)
        style.map(key,background=[("disabled",PANEL),("pressed",PRESSED),("active",HOVER)],
                  foreground=[("disabled","#64778a")],
                  bordercolor=[("disabled",BORDER),("pressed",ACCENT),("focus",ACCENT),("active",ACCENT)],
                  lightcolor=[("active",HOVER)],darkcolor=[("active",HOVER)])
    for kind in ("TEntry","TCombobox"):
        key="Scout.Dialog."+kind
        style.configure(key,fieldbackground=SURFACE,background=SURFACE,foreground=TEXT,
                        bordercolor=BORDER,insertcolor=TEXT,arrowcolor=ACCENT,
                        arrowsize=px(18),padding=(px(10),px(8)),font=(FONT,11))
        style.map(key,fieldbackground=[("disabled",PANEL),("readonly",SURFACE)],
                  background=[("active",HOVER),("pressed",PRESSED)],
                  bordercolor=[("focus",ACCENT),("active",ACCENT)],
                  foreground=[("disabled",MUTED),("readonly",TEXT)],
                  selectbackground=[("!disabled",HOVER)],selectforeground=[("!disabled",TEXT)])
    # Tk's popup uses a separate listbox; style it without changing system dialogs.
    window.option_add("*TCombobox*Listbox.background",PANEL)
    window.option_add("*TCombobox*Listbox.foreground",TEXT)
    window.option_add("*TCombobox*Listbox.selectBackground",HOVER)
    window.option_add("*TCombobox*Listbox.selectForeground",TEXT)
    window.option_add("*TCombobox*Listbox.font",(FONT,11))
    style.configure("Scout.Dialog.TCheckbutton",background=BG,foreground=TEXT,font=(FONT,11),
                    padding=(px(5),px(7)),indicatorsize=px(17),indicatorcolor=SURFACE)
    style.map("Scout.Dialog.TCheckbutton",background=[("active",PANEL)],
              indicatorcolor=[("selected",ACCENT),("disabled",BORDER)],
              foreground=[("disabled",MUTED)])
    style.configure("Scout.Card.TCheckbutton",background=PANEL,foreground=TEXT,font=(FONT,11),padding=(px(5),px(5)),indicatorsize=px(17),indicatorcolor=SURFACE)
    style.map("Scout.Card.TCheckbutton",background=[("active",SURFACE)],indicatorcolor=[("selected",ACCENT),("disabled",BORDER)],foreground=[("disabled",MUTED)])
    style.configure("Scout.Vertical.TScrollbar",background=SURFACE,troughcolor=BG,
                    bordercolor=BG,arrowcolor=SILVER,arrowsize=px(15),width=px(14))
    style.map("Scout.Vertical.TScrollbar",background=[("active",HOVER)])
    return style

def toggle(parent,text,variable,command,state="normal"):
    """Keyboard-accessible checkbutton with high-DPI drawn switch images."""
    px=lambda v:scale(parent,v)
    def image(on,disabled=False):
        w,h=px(38),px(22)
        photo=tk.PhotoImage(master=parent,width=w,height=h)
        track=BORDER if disabled else "#2675ad" if on else "#3b4e61"
        knob=MUTED if disabled else TEXT
        # Rounded capsule drawn at physical pixel resolution, not stretched.
        radius=h/2
        for y in range(h):
            inset=int(max(0,radius-(max(0,radius*radius-(y+.5-radius)**2))**.5))
            photo.put(track,to=(inset,y,w-inset,y+1))
        r=px(7);cx=w-h//2 if on else h//2;cy=h//2
        for y in range(max(0,cy-r),min(h,cy+r+1)):
            dx=int(max(0,r*r-(y-cy)**2)**.5)
            photo.put(knob,to=(cx-dx,y,cx+dx+1,y+1))
        return photo
    off,on,disabled_off,disabled_on=image(False),image(True),image(False,True),image(True,True)
    style=ttk.Style(parent)
    # Unique style per switch, images kept alive by the control.
    key="Scout.Switch"+str(id(off))
    style.element_create(key+".indicator","image",off,
                         ("disabled","selected",disabled_on),("disabled",disabled_off),("selected",on),
                         sticky="w")
    style.layout(key+".TCheckbutton",[("Checkbutton.padding",{"sticky":"nswe","children":[
        (key+".indicator",{"side":"left","sticky":"w"}),
        ("Checkbutton.focus",{"side":"left","sticky":"w","children":[("Checkbutton.label",{"sticky":"nswe"})]})]})])
    style.configure(key+".TCheckbutton",background=BG,foreground=TEXT,font=(FONT,11),
                    padding=(px(6),px(7)),focuscolor=ACCENT)
    style.map(key+".TCheckbutton",background=[("active",PANEL)],foreground=[("disabled",MUTED)])
    control=ttk.Checkbutton(parent,text="  "+text,variable=variable,command=command,style=key+".TCheckbutton",state=state)
    control._scout_images=(off,on,disabled_off,disabled_on)
    return control
