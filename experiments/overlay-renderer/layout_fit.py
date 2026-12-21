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


def exobiology_geometry_zoom(preferred,width,height):
    """Fit the dense four-row exobio design against the physical window once.

    This is independent of live sample state and roster size. Never use an
    observed smaller data set to increase the scale again.
    """
    return max(.5,min(preferred,width/320,height/440))


def exobiology_overflow_zoom(zoom,viewport_width,viewport_height,content_width,content_height):
    """One-way, measured reduction for exceptional wrapped content."""
    if min(viewport_width,viewport_height,content_width,content_height)<=0:
        return max(.5,zoom*.8)
    ratio=min(viewport_width/content_width,viewport_height/content_height,1)
    return max(.5,min(zoom*.96,zoom*ratio*.98))
