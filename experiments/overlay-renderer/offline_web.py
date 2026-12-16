"""Renderer-only browser policy. No external data or network navigation."""
from PySide6.QtWebEngineCore import QWebEngineProfile,QWebEngineUrlRequestInterceptor,QWebEngineSettings

def allowed_url(url):
    return url.scheme().lower()=="data" or url.toString()=="about:blank"

class OfflineRequests(QWebEngineUrlRequestInterceptor):
    def interceptRequest(self,info):
        if not allowed_url(info.requestUrl()):
            info.block(True)

def offline_profile(parent):
    profile=QWebEngineProfile(parent)
    # The profile and its interceptor share a lifetime.
    interceptor=OfflineRequests(profile)
    profile.setUrlRequestInterceptor(interceptor)
    profile._offline_interceptor=interceptor
    profile.downloadRequested.connect(lambda item:item.cancel())
    settings=profile.settings()
    attr=QWebEngineSettings.WebAttribute
    for flag in (attr.LocalContentCanAccessRemoteUrls,attr.LocalContentCanAccessFileUrls,
                 attr.JavascriptCanOpenWindows,attr.JavascriptCanAccessClipboard,
                 attr.JavascriptCanPaste,attr.FullScreenSupportEnabled,
                 attr.LocalStorageEnabled,attr.DnsPrefetchEnabled):
        settings.setAttribute(flag,False)
    return profile

def runtime_versions():
    import PySide6
    from PySide6.QtCore import qVersion
    import PySide6.QtWebEngineCore as core
    result={"pyside":PySide6.__version__,"qt":qVersion()}
    for key,method in (("chromium","qWebEngineChromiumVersion"),
                       ("chromiumSecurityPatch","qWebEngineChromiumSecurityPatchVersion")):
        fn=getattr(core,method,None)
        result[key]=str(fn()) if callable(fn) else None
    return result
