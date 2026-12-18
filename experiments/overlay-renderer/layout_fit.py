"""Fit verified content to the user's rectangle without changing saved scale."""
def fit_or_reduce(observed, view, hide, report, title):
    """Return True only once the DOM has proved it fits.

    A fit failure is not an evidence mismatch. Retry at smaller zoom while
    hidden; at the minimum leave only this panel hidden. No clipped or
    unverified frame is displayed, and the other instruments keep running.
    """
    if observed.get("fits") is True:
        return True
    hide()
    zoom=view.zoomFactor()
    if zoom > .5:
        view.setZoomFactor(max(.5,zoom*.8))
        report(event="studio_auto_fit",title=title,scale=view.zoomFactor())
    else:
        report(event="studio_panel_too_small",title=title,scale=zoom)
    return False
