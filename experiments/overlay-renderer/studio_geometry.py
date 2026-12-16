"""Pure coordinate helpers shared by Studio map and tests."""
from studio_layout import rectangle

def screen_at(x,y,screens):
    for key,(sx,sy,w,h) in screens.items():
        if sx<=x<sx+w and sy<=y<sy+h:
            return key
    return None

def move_panel(panel,screens,primary,x,y,destination):
    """Move the top-left corner, preserving normalized size on the new screen."""
    if destination not in screens: return None
    sx,sy,sw,sh=screens[destination]
    candidate={**panel,"screen":destination,"x":0,"y":0}
    _,_,w,h=rectangle(candidate,screens,primary)["rect"]
    return {"screen":destination,"x":min(max(0,x-sx),sw-w)/sw,
            "y":min(max(0,y-sy),sh-h)/sh}

def resize_panel(panel,screens,primary,x,y):
    """Resize bottom-right, keeping the resolved top-left and monitor."""
    result=rectangle(panel,screens,primary)
    if result["fallback"]: return None
    key=result["screen"]
    sx,sy,sw,sh=screens[key]
    left,top,_,_=result["rect"]
    w=min(sx+sw-left,max(min(sw, max(300,sw*.10)),x-left))
    h=min(sy+sh-top,max(min(sh, max(240,sh*.10)),y-top))
    return {"x":(left-sx)/sw,"y":(top-sy)/sh,
            "width":min(1,max(.10,w/sw)),"height":min(1,max(.10,h/sh))}
