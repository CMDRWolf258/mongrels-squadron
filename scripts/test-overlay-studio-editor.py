"""Development Studio UI qualification with synthetic data only."""
from pathlib import Path
import re
import sys
import tempfile
import time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"experiments/overlay-renderer"))
from PySide6.QtWidgets import QApplication
from overlay_studio import Studio
from studio_layout import default_panel,load,PANELS,UNIFIED_LIMIT,TITLES
from studio_preview import preview_html,TEMPLATES

for key in PANELS:
    html=preview_html(ROOT,key,{**default_panel(),"appearance":"glass","motion":"off"})
    assert 'data-appearance="glass" data-motion="off"' in html
    assert "<!-- MONGREL_SHARED_ICON_SPRITE -->" not in html
    sections=re.findall(r'<section\b[^>]*\baria-label="([^"]+)"[^>]*>',html)
    assert sections.count(TEMPLATES[key][1])==1
    visible=[m[1] for m in re.finditer(r'<section\b[^>]*\baria-label="([^"]+)"[^>]*>',html)
             if not m[0].endswith(" hidden>")]
    assert visible==[TEMPLATES[key][1]]

# Exercise the desktop controls without opening another real window. Idle
# refreshes must not send unchanged labels and buttons through Tk.
from hud_candidate_controls import CandidateControls
from threading import Lock,Event
from types import SimpleNamespace
class CountingWidget:
    def __init__(self):self.calls=[]
    def config(self,**kwargs):self.calls.append(kwargs)
controls=CandidateControls.__new__(CandidateControls)
controls.supervisor=SimpleNamespace(enabled=Event(),status="running",legacy_hidden=lambda:False,
    legacy_hide_available=True,app=SimpleNamespace(store=SimpleNamespace(lock=Lock(),data={"profile":"combat"})))
controls.lock=Lock()
controls.studio=controls.editor_worker=None
controls.editor_status=controls.runtime_note=controls.legacy_error=""
controls._widget_values={}
widgets=[CountingWidget() for _ in range(6)]
(controls.toggle,controls.retry,controls.status,controls.legacy_toggle,controls.editor,controls.note)=widgets
controls.refresh_now()
assert [len(w.calls) for w in widgets]==[1]*6
for _ in range(20):controls.refresh_now()
assert [len(w.calls) for w in widgets]==[1]*6
controls.supervisor.enabled.set()
controls.refresh_now()
assert [len(w.calls) for w in widgets]==[2,2,2,1,1,1]

app=QApplication([])
app.setQuitOnLastWindowClosed(False)
def until(test,timeout=12):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        app.processEvents()
        if test(): return
        time.sleep(.02)
    raise AssertionError("Studio UI timeout")

with tempfile.TemporaryDirectory() as directory:
    path=Path(directory)/"studio.json"
    screens={"wide":(0,0,5120,1400),"vertical":(-1080,-400,1080,1880)}
    studio=Studio(path,screens=lambda:(dict(screens),"wide"))
    choices=[(studio.instrument.itemText(i),studio.instrument.itemData(i)) for i in range(studio.instrument.count())]
    assert choices==[(TITLES[k],k) for k in sorted(PANELS,key=lambda k:TITLES[k].casefold())]
    assert studio.instrument.currentData()=="navigation"

    assert studio.view is None, "Heavy browser initialized before Studio shell could show"
    studio.show()
    studio.screen_timer.stop()
    studio.preview_timer.stop()
    studio.ensure_preview_view()
    def verify_preview(expected):
        studio.preview_timer.stop()
        loaded=[]
        def finished(ok): loaded.append(ok)
        studio.view.loadFinished.connect(finished)
        try:
            studio.render_preview()
            until(lambda:bool(loaded))
            assert loaded[-1]
        finally: studio.view.loadFinished.disconnect(finished)
        result=[]
        studio.page.runJavaScript("""JSON.stringify({
            appearance:document.documentElement.dataset.appearance,
            motion:document.documentElement.dataset.motion,
            sections:[...document.querySelectorAll('section[aria-label]')].filter(e=>!e.hidden).map(e=>e.getAttribute('aria-label')),
            synthetic:document.body.textContent.includes('SYNTHETIC')
        })""",0,result.append)
        until(lambda:bool(result))
        import json
        assert json.loads(result[0])==expected
    verify_preview({"appearance":"standard","motion":"system","sections":["Navigation overlay preview"],"synthetic":True})
    # Movement, resize, monitor, opacity and scale must preserve the loaded document.
    started=[]
    def preview_started():started.append(True)
    studio.view.loadStarted.connect(preview_started)
    studio.numbers["x"].setValue(20)
    studio.numbers["width"].setValue(55)
    studio.numbers["scale"].setValue(110)
    studio.monitor.setCurrentIndex(studio.monitor.findData("vertical"))
    studio.preview_timer.stop()
    studio.render_preview()
    app.processEvents()
    assert not started and abs(studio.view.zoomFactor()-1.1)<.01
    studio.opacity.setValue(42)
    studio.preview_timer.stop()
    studio.render_preview()
    result=[]
    studio.page.runJavaScript("getComputedStyle(document.querySelector('main,.shell')).opacity",0,result.append)
    until(lambda:bool(result))
    assert not started and abs(float(result[0])-.42)<.01
    studio.view.loadStarted.disconnect(preview_started)
    studio.revert()
    studio.preview_timer.stop()
    studio.visibility.setCurrentIndex(studio.visibility.findData("always"))
    studio.monitor.setCurrentIndex(studio.monitor.findData("vertical"))
    studio.numbers["x"].setValue(90)
    studio.numbers["width"].setValue(40)
    studio.numbers["scale"].setValue(125)
    studio.opacity.setValue(63)
    studio.appearance.setCurrentIndex(studio.appearance.findData("glass"))
    studio.motion.setCurrentIndex(studio.motion.findData("off"))
    assert not path.exists() and studio.save_button.isEnabled()
    assert studio.panel()["screen"]=="vertical" and studio.panel()["scale"]==1.25
    assert studio.draft_opacity["navigation"]["navigation"]==.63
    assert studio.panel()["visible"] and "432 ×" in studio.geometry_note.text()
    verify_preview({"appearance":"glass","motion":"off","sections":["Navigation overlay preview"],"synthetic":True})
    assert abs(studio.view.zoomFactor()-1.25)<.01
    studio.profile.setCurrentIndex(studio.profile.findData("combat"))
    assert studio.visibility.currentData()=="disabled" and studio.numbers["scale"].value()==100
    studio.instrument.setCurrentIndex(studio.instrument.findData("own"))
    studio.visibility.setCurrentIndex(studio.visibility.findData("intelligent"))
    assert studio.panel()["visible"]
    verify_preview({"appearance":"standard","motion":"system","sections":["Own ship preview"],"synthetic":True})
    assert studio.motion.findData("on")>=0
    studio.motion.setCurrentIndex(studio.motion.findData("on"))
    verify_preview({"appearance":"standard","motion":"on","sections":["Own ship preview"],"synthetic":True})
    assert studio.animation_test.isEnabled()
    studio.animation_test.click()
    until(lambda:studio.animation_result.text()=="Animation played in the preview.")
    studio.motion.setCurrentIndex(studio.motion.findData("off"))
    verify_preview({"appearance":"standard","motion":"off","sections":["Own ship preview"],"synthetic":True})
    studio.animation_test.click()
    until(lambda:"Motion is disabled" in studio.animation_result.text())
    studio.motion.setCurrentIndex(studio.motion.findData("system"))
    studio.instrument.setCurrentIndex(studio.instrument.findData("explorationSummary"))
    studio.motion.setCurrentIndex(studio.motion.findData("on"))
    verify_preview({"appearance":"standard","motion":"on","sections":["Exploration summary preview"],"synthetic":True})
    studio.animation_test.click()
    until(lambda:studio.animation_result.text()=="Animation played in the preview.")
    # An explicit repeated preview is deliberately allowed, not a new live cue.
    studio.animation_test.click()
    until(lambda:studio.animation_result.text()=="Animation played in the preview.")
    studio.motion.setCurrentIndex(studio.motion.findData("system"))
    studio.instrument.setCurrentIndex(studio.instrument.findData("own"))
    studio.preview_timer.stop()
    assert studio.commit() and path.exists()
    saved=load(path)
    assert saved["profiles"]["combat"]["own"]["visible"]
    from studio_activity import load as load_activity
    assert load_activity(path)["combat"]["own"]=="intelligent"
    assert load_activity(path)["navigation"]["own"]=="always"
    from studio_opacity import load as load_opacity
    assert load_opacity(path)["navigation"]["navigation"]==.63
    assert saved["profiles"]["navigation"]["navigation"]["scale"]==1.25
    import studio_library as library
    assert len(library.history(path))==1
    assert not library.read(library.history(path)[0])["layout"]["profiles"]["combat"]["own"]["visible"]
    assert len(studio.library_menu.actions())==7
    before=studio.draft_bundle()
    studio.load_bundle_as_draft(library.copy_profile(before,"combat","surface"))
    assert studio.draft["profiles"]["surface"]==saved["profiles"]["combat"]
    assert load(path)==saved and studio.save_button.isEnabled()
    studio.revert()
    studio.load_bundle_as_draft(library.starter_profile(before,"exploration","compact"))
    assert studio.draft["profiles"]["exploration"]["discoveryAlerts"]["visible"]
    assert load(path)==saved
    studio.revert()
    studio.reset_selected()
    assert not studio.panel()["visible"] and studio.save_button.isEnabled()
    studio.revert()
    assert studio.panel()["visible"] and not studio.save_button.isEnabled()
    assert studio.visibility.currentData()=="intelligent"
    studio.profile.setCurrentIndex(studio.profile.findData("navigation"))
    studio.instrument.setCurrentIndex(studio.instrument.findData("navigation"))
    assert studio.opacity.value()==63
    from PySide6.QtCore import Qt,QPointF
    from PySide6.QtTest import QTest
    from studio_geometry import screen_at,move_panel,resize_panel
    from studio_layout import rectangle
    assert screen_at(-500,0,screens)=="vertical"
    assert screen_at(-500,-500,screens) is None
    p=studio.panel()
    move=move_panel(p,screens,"wide",5000,1300,"wide")
    assert rectangle({**p,**move},screens,"wide")["rect"]==(3072,420,2048,980)
    assert move_panel(p,screens,"wide",0,0,"missing") is None
    # Real mouse gesture moves the selected instrument onto the other display.
    app.processEvents()
    viewport=studio.map.viewport()
    source=studio.map.mapFromScene(studio.map.selected_rect.center())
    dest=studio.map.mapFromScene(QPointF(2300,500))
    QTest.mousePress(viewport,Qt.MouseButton.LeftButton,pos=source)
    QTest.mouseMove(viewport,dest)
    QTest.mouseRelease(viewport,Qt.MouseButton.LeftButton,pos=dest)
    assert studio.panel()["screen"]=="wide" and studio.save_button.isEnabled()
    assert studio.panel()["scale"]==1.25 and load(path)==saved
    # Resize at the bottom-right handle; existing numeric controls follow.
    rect=studio.map.selected_rect
    source=studio.map.mapFromScene(rect.bottomRight()-QPointF(15,15))
    dest=studio.map.mapFromScene(rect.bottomRight()-QPointF(700,350))
    old_width=studio.panel()["width"]
    QTest.mousePress(viewport,Qt.MouseButton.LeftButton,pos=source)
    QTest.mouseMove(viewport,dest)
    QTest.mouseRelease(viewport,Qt.MouseButton.LeftButton,pos=dest)
    assert studio.panel()["width"]<old_width
    assert studio.numbers["width"].value()==round(studio.panel()["width"]*100)
    studio.revert()
    assert studio.draft==saved and studio.panel()["screen"]=="vertical"
    screens.pop("vertical")
    studio.refresh_screens()
    assert "primary fallback" in studio.geometry_note.text()
    assert studio.panel()["screen"]=="vertical" and studio.draft==saved
    # Actual Qt geometry at the audit's smaller work area: save stays
    # inside the window and the left-hand controls can scroll independently.
    studio.resize(1024,720)
    app.processEvents()
    assert studio.height()<=720
    footer=studio.save_button.geometry()
    assert studio.save_button.isVisible()
    assert studio.save_button.mapTo(studio,footer.topLeft()-footer.topLeft()).y()+studio.save_button.height()<=studio.height()
    assert studio.controls_scroll.verticalScrollBar().maximum()>0
    # All profiles share the same budget, even if the eleventh instrument
    # is edited in a different tab. The existing layout stays on disk.
    studio.profile.setCurrentIndex(studio.profile.findData("combat"))
    for key in tuple(PANELS)[:UNIFIED_LIMIT]:
        studio.instrument.setCurrentIndex(studio.instrument.findData(key))
        studio.visibility.setCurrentIndex(studio.visibility.findData("always"))
    assert studio.save_button.isEnabled() and "10/10 enabled" in studio.status.text()
    studio.instrument.setCurrentIndex(studio.instrument.findData(tuple(PANELS)[UNIFIED_LIMIT]))
    studio.visibility.setCurrentIndex(studio.visibility.findData("always"))
    assert not studio.save_button.isEnabled()
    assert f"maximum is {UNIFIED_LIMIT}" in studio.status.text()
    assert load(path)==saved
    studio.profile.setCurrentIndex(studio.profile.findData("navigation"))
    assert not studio.save_button.isEnabled()
    studio.revert()
    assert studio.draft==saved
    studio.preview_timer.stop()
    studio.close()
    app.processEvents()
print("Studio editor: all 22 fixture templates, live UI controls, appearance, scale, profile isolation, save/revert and monitor fallback passed")
