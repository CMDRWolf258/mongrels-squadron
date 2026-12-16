"""Windows candidate entry point. No HUD or Scout connection on its own."""
import sys

def main():
    if len(sys.argv)<2: return 2
    mode=sys.argv.pop(1)
    if mode=="--renderer":
        from qt_live_navigation import main as renderer
        return renderer()
    if mode=="--studio":
        from overlay_studio import main as studio
        return studio()
    return 2

if __name__=="__main__": raise SystemExit(main())
