"""Read-only, launch-time Studio layout adapter for qualified preview modes."""
from studio_layout import load,rectangle,PROFILES,PANELS,UNIFIED_LIMIT,visible_keys

def selected_keys(layout,profile):
    if profile not in PROFILES or not layout['enabled']: return ()
    return visible_keys(layout,profile)


def screen_snapshot(app):
    screens={}
    primary_key=None
    primary=app.primaryScreen()
    for screen in app.screens():
        name=screen.name() or "Display"
        key=name
        i=2
        while key in screens or key=="primary":
            key=f"{name} ({i})"
            i+=1
        g=screen.availableGeometry()
        screens[key]=(g.x(),g.y(),g.width(),g.height())
        if screen==primary: primary_key=key
    if primary_key is None: raise ValueError("no primary screen")
    return screens,primary_key

def placements(path,profile,keys,screens,primary):
    layout=load(path)
    from studio_opacity import load as load_opacity
    opacity=load_opacity(path)
    if profile not in PROFILES or not layout["enabled"]:
        raise ValueError("Studio layout must be explicitly enabled")
    visible_keys(layout,profile)
    result={}
    for key in keys:
        p=layout["profiles"][profile][key]
        if not p["visible"]: continue
        placement=rectangle(p,screens,primary)
        result[key]={**placement,"appearance":p["appearance"],"motion":p["motion"],"scale":p["scale"],"opacity":opacity[profile][key]}
    if not result: raise ValueError("no visible instruments for selected preview mode")
    return result

def studio_args(args):
    """Extract the two optional Studio arguments; retain existing mode flags."""
    args=list(args)
    path=profile=None
    for flag in ("--studio-layout","--studio-profile"):
        if flag not in args: continue
        if args.count(flag)!=1: raise ValueError("duplicate Studio option")
        i=args.index(flag)
        if i+1>=len(args) or args[i+1].startswith("--"): raise ValueError("missing Studio value")
        value=args[i+1]
        del args[i:i+2]
        if flag=="--studio-layout": path=value
        else: profile=value
    if (path is None)!=(profile is None) or path=="" or profile is not None and profile not in PROFILES:
        raise ValueError("Studio path and valid profile required")
    return args,path,profile
