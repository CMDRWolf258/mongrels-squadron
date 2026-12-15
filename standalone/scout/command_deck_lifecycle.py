"""Presentation-only primary window policy; no process or settings authority."""
def transition(*,available,ready,hidden,deadline,now,dialog_open):
    if not available:
        return "recover" if hidden else "cancel"
    if deadline is None:
        return "keep"
    if now>deadline:
        return "timeout"
    if ready:
        return "cancel" if dialog_open else "hide"
    return "keep"
