"""Explicit development-only desktop editor. No live overlay or Scout connection."""
import argparse
import os
from pathlib import Path
from asset_root import asset_root
import sys
from PySide6.QtCore import Qt,QTimer,QRectF,QPointF,Signal
from PySide6.QtGui import QColor,QBrush,QPen,QPainter,QFont
from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,
    QComboBox,QCheckBox,QSpinBox,QLabel,QPushButton,QMessageBox,QGraphicsScene,QGraphicsView,
    QSplitter,QScrollArea,QMenu,QInputDialog,QFileDialog)
from PySide6.QtWebEngineCore import QWebEngineProfile,QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView
from studio_layout import (PANELS,PROFILES,PROFILE_TITLES,APPEARANCES,MOTION,defaults,default_panel,panel_defaults,
    load,save,replace_panel,rectangle,validate_runtime_profiles,UNIFIED_LIMIT,TITLES,MOTION_OVERRIDE_KEYS)
from studio_preview import preview_html
from studio_opacity import load as load_opacity,save as save_opacity
from studio_activity import load as load_activity,save as save_activity
from studio_geometry import screen_at,move_panel,resize_panel
from studio_startup import announce_ready,ready_path
import studio_library as library
from copy import deepcopy

ROOT=asset_root()

def screen_snapshot():
    app=QApplication.instance()
    primary=app.primaryScreen()
    screens={}
    primary_key=None
    for screen in app.screens():
        # OS name is preferred. Duplicate names get a deterministic suffix.
        name=screen.name() or "Display"
        key=name
        i=2
        while key in screens or key=="primary":
            key=f"{name} ({i})"
            i+=1
        g=screen.availableGeometry()
        screens[key]=(g.x(),g.y(),g.width(),g.height())
        if screen==primary: primary_key=key
    if not screens or primary_key is None: raise ValueError("no primary screen")
    return screens,primary_key

class LayoutMap(QGraphicsView):
    edited=Signal(str,dict)
    def __init__(self):
        super().__init__()
        self.canvas=QGraphicsScene(self)
        self.setScene(self.canvas)
        self.setMinimumHeight(190)
        self.setBackgroundBrush(QColor("#0b1420"))
        self.drag=None
        self.selected_rect=None
        self.setToolTip("Drag the selected instrument to move it. Drag its lower-right handle to resize.")
    def draw(self,screens,primary,panels,selected):
        self.drag=None
        self.selected_rect=None
        self.screens,self.primary,self.panels,self.selected=screens,primary,panels,selected
        self.canvas.clear()
        for key,(x,y,w,h) in screens.items():
            self.canvas.addRect(x,y,w,h,QPen(QColor("#7895a8"),8),QBrush(QColor("#162c40")))
            label=self.canvas.addSimpleText(key+(" • primary" if key==primary else ""))
            label.setBrush(QBrush(QColor("#e9f1f8")))
            label.setScale(max(2,min(w,h)/250))
            label.setPos(x+15,y+15)
        for key,panel in panels.items():
            if not panel["visible"] and key!=selected: continue
            resolved=rectangle(panel,screens,primary)
            x,y,w,h=resolved["rect"]
            color=QColor("#7bdcff" if key==selected else "#48657a")
            pen=QPen(color,8)
            if not panel["visible"]: pen.setStyle(Qt.PenStyle.DashLine)
            item=self.canvas.addRect(x,y,w,h,pen,QBrush(QColor(9,18,29,155)))
            if key==selected:
                self.selected_rect=QRectF(x,y,w,h)
                item.setZValue(2)
                handle=min(w,h)*.10
                self.canvas.addRect(x+w-handle,y+h-handle,handle,handle,QPen(color,4),QBrush(color)).setZValue(4)
            label=self.canvas.addSimpleText(TITLES[key])
            label.setBrush(QBrush(color))
            label.setScale(max(1,min(w,h)/175))
            label.setPos(x+10,y+10)
            if key==selected: label.setZValue(3)
        self.canvas.setSceneRect(self.canvas.itemsBoundingRect().adjusted(-35,-35,35,35))
        self.fitInView(self.canvas.sceneRect(),Qt.AspectRatioMode.KeepAspectRatio)
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self.selected_rect is not None:
            point=self.mapToScene(event.position().toPoint())
            if self.selected_rect.contains(point):
                rect=self.selected_rect
                corner=self.mapFromScene(rect.bottomRight())
                delta=event.position().toPoint()-corner
                resize=abs(delta.x())<=14 and abs(delta.y())<=14
                self.drag={"key":self.selected,"resize":resize,"offset":point-rect.topLeft(),
                           "changes":None,"start":event.position().toPoint()}
                self.ghost=self.canvas.addRect(rect,QPen(QColor("#7bdcff"),5,Qt.PenStyle.DashLine),QBrush(QColor(123,220,255,55)))
                self.ghost.setZValue(5)
                event.accept();return
        super().mousePressEvent(event)

    def mouseMoveEvent(self,event):
        if self.drag is None:
            super().mouseMoveEvent(event);return
        self.update_drag(event.position().toPoint())
        event.accept()

    def update_drag(self,position):
        if self.drag is None: return
        p=self.mapToScene(position)
        d=self.drag
        panel=self.panels[d["key"]]
        if d["resize"]:
            changes=resize_panel(panel,self.screens,self.primary,p.x(),p.y())
        else:
            target=screen_at(p.x(),p.y(),self.screens)
            top=p-d["offset"]
            changes=move_panel(panel,self.screens,self.primary,top.x(),top.y(),target)
        d["changes"]=changes
        if changes is None:
            self.ghost.setVisible(False)
        else:
            self.ghost.setVisible(True)
            self.ghost.setRect(QRectF(*rectangle({**panel,**changes},self.screens,self.primary)["rect"]))

    def mouseReleaseEvent(self,event):
        if self.drag is not None and event.button()==Qt.MouseButton.LeftButton:
            d=self.drag
            position=event.position().toPoint()
            if (position-d["start"]).manhattanLength()>3:
                self.update_drag(position)
            else: d["changes"]=None
            self.canvas.removeItem(self.ghost)
            self.drag=None
            if d["changes"] is not None: self.edited.emit(d["key"],d["changes"])
            event.accept();return
        super().mouseReleaseEvent(event)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if not self.canvas.sceneRect().isEmpty():
            self.fitInView(self.canvas.sceneRect(),Qt.AspectRatioMode.KeepAspectRatio)

class DesktopGuide(QWidget):
    """Temporary draft placement window in the exact renderer desktop geometry.

    Unlike the live panels, this explicit Studio-only guide receives mouse
    input. No telemetry, no saved layout writes, no live renderer changes.
    """
    edited=Signal(str,dict)
    dismissed=Signal()
    HANDLE=28

    def __init__(self,owner=None):
        super().__init__(owner,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|
                         Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.key=None
        self.drag=None
        self.setWindowTitle("Mongrel Overlay Studio — placement guide")
        self.setToolTip("Drag anywhere to move; drag the lower-right handle to resize. Esc closes the guide.")

    def configure(self,key,panel,screens,primary):
        self.key,self.panel,self.screens,self.primary=key,dict(panel),dict(screens),primary
        self.drag=None
        self.setGeometry(*rectangle(panel,screens,primary)["rect"])
        self.update()

    def in_handle(self,point):
        return point.x()>=self.width()-self.HANDLE and point.y()>=self.height()-self.HANDLE

    def paintEvent(self,event):
        painter=QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        outline=QColor("#7bdcff")
        painter.setPen(QPen(outline,3))
        painter.setBrush(QColor(9,25,38,65))
        painter.drawRect(QRectF(self.rect()).adjusted(2,2,-2,-2))
        painter.setBrush(QColor(9,25,38,220))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRect(QRectF(3,3,max(0,self.width()-6),78))
        painter.setPen(outline)
        painter.setFont(QFont("Segoe UI",13,QFont.Weight.Bold.value))
        painter.drawText(QRectF(12,7,max(0,self.width()-24),29),Qt.AlignmentFlag.AlignLeft.value|Qt.AlignmentFlag.AlignVCenter.value,
                         TITLES.get(self.key,"Instrument"))
        painter.setFont(QFont("Segoe UI",10))
        painter.setPen(QColor("#e9f1f8"))
        painter.drawText(QRectF(12,36,max(0,self.width()-24),40),
                         Qt.AlignmentFlag.AlignLeft.value|Qt.TextFlag.TextWordWrap.value,
                         "Drag to move · resize at lower right · Esc to close")
        painter.setBrush(outline)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRect(QRectF(self.width()-self.HANDLE,self.height()-self.HANDLE,self.HANDLE-2,self.HANDLE-2))
        painter.setPen(QPen(QColor("#10202e"),2))
        for i in (6,12,18):
            painter.drawLine(self.width()-i,self.height()-3,self.width()-3,self.height()-i)
        painter.end()

    def mousePressEvent(self,event):
        if event.button()!=Qt.MouseButton.LeftButton or self.key is None:
            super().mousePressEvent(event);return
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        pos=event.globalPosition()
        self.drag={"start":pos,"offset":pos-QPointF(self.geometry().topLeft()),
                   "resize":self.in_handle(event.position()),"cornerOffset":QPointF(self.geometry().bottomRight())+QPointF(1,1)-pos,"changes":None}
        self.setCursor(Qt.CursorShape.SizeFDiagCursor if self.drag["resize"] else Qt.CursorShape.SizeAllCursor)
        event.accept()

    def update_pointer(self,point):
        """Convert global logical cursor coordinates to draft geometry."""
        if self.drag is None: return
        d=self.drag
        if d["resize"]:
            corner=point+d["cornerOffset"]
            changes=resize_panel(self.panel,self.screens,self.primary,corner.x(),corner.y())
        else:
            top=point-d["offset"]
            destination=screen_at(point.x(),point.y(),self.screens)
            changes=move_panel(self.panel,self.screens,self.primary,top.x(),top.y(),destination)
        d["changes"]=changes
        if changes is not None:
            self.setGeometry(*rectangle({**self.panel,**changes},self.screens,self.primary)["rect"])
            self.update()

    def mouseMoveEvent(self,event):
        if self.drag is None:
            self.setCursor(Qt.CursorShape.SizeFDiagCursor if self.in_handle(event.position()) else Qt.CursorShape.SizeAllCursor)
            super().mouseMoveEvent(event);return
        self.update_pointer(event.globalPosition())
        event.accept()

    def mouseReleaseEvent(self,event):
        if self.drag is None or event.button()!=Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(event);return
        if (event.globalPosition()-self.drag["start"]).manhattanLength()>3:
            self.update_pointer(event.globalPosition())
        else:
            self.drag["changes"]=None
        changes=self.drag["changes"]
        self.drag=None
        if changes is not None: self.edited.emit(self.key,changes)
        else: self.setGeometry(*rectangle(self.panel,self.screens,self.primary)["rect"])
        event.accept()

    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Escape:
            self.close()
            event.accept();return
        super().keyPressEvent(event)

    def closeEvent(self,event):
        self.drag=None
        self.dismissed.emit()
        event.accept()

class Studio(QWidget):
    def __init__(self,path,*,screens=screen_snapshot,root=ROOT,profile=None):
        super().__init__()
        self.path=Path(path)
        if profile is not None and profile not in PROFILES: raise ValueError("invalid HUD profile")
        self.hud_profile=profile
        self.root=root
        self.screen_provider=screens
        saved=library.current(path)
        self.baseline=saved["layout"]
        self.draft=deepcopy(self.baseline)
        self.baseline_opacity=saved["opacity"]
        self.draft_opacity=deepcopy(self.baseline_opacity)
        self.baseline_activity=saved["activity"]
        self.draft_activity=deepcopy(self.baseline_activity)
        self.loading=False
        self.guide=None
        self.setWindowTitle("Mongrel Overlay Studio" if profile else "Mongrel Overlay Studio | Development preview")
        screen=QApplication.primaryScreen()
        available=screen.availableGeometry() if screen else None
        self.resize(min(1050,max(360,available.width()-24)) if available else 1050,
                    min(760,max(280,available.height()-48)) if available else 760)
        self.setStyleSheet("QWidget{background:#101e2b;color:#e9f1f8;font:13px 'Segoe UI';}"
            "QComboBox,QSpinBox,QPushButton{background:#20374a;border:1px solid #48657a;padding:5px;}"
            "QPushButton:hover{border-color:#7bdcff;}QLabel#heading{font-size:23px;color:#7bdcff;}")
        outer=QVBoxLayout(self)
        title=QLabel("MONGREL  //  OVERLAY STUDIO")
        title.setObjectName("heading")
        outer.addWidget(title)
        self.application_note=QLabel();self.application_note.setWordWrap(True);outer.addWidget(self.application_note)
        split=QSplitter(Qt.Orientation.Horizontal)
        outer.addWidget(split,1)
        left=QWidget(); controls=QVBoxLayout(left)
        form=QFormLayout(); controls.addLayout(form)
        self.profile=QComboBox()
        for p in PROFILES: self.profile.addItem(PROFILE_TITLES[p],p)
        self.profile.setCurrentIndex(self.profile.findData(profile or "navigation"))
        self.instrument=QComboBox()
        for key in sorted(PANELS,key=lambda key:TITLES[key].casefold()):
            self.instrument.addItem(TITLES[key],key)
        self.instrument.setCurrentIndex(self.instrument.findData("navigation"))
        if profile:
            visible_keys=[key for key,panel in self.draft["profiles"][profile].items() if panel["visible"]]
            if visible_keys: self.instrument.setCurrentIndex(self.instrument.findData(visible_keys[0]))
        form.addRow("Profile",self.profile);form.addRow("Instrument",self.instrument)
        self.enabled=QCheckBox("Enable advanced layout" if profile else "Enable in development renderer")
        self.visibility=QComboBox()
        for label,mode in (("Always visible","always"),("Intelligent","intelligent"),("Disabled","disabled")):
            self.visibility.addItem(label,mode)
        self.visibility.setToolTip("Intelligent dims passive information when other activity is confirmed. Existing master, compass and feature-specific visibility rules still apply.")
        form.addRow(self.enabled);form.addRow("Visibility",self.visibility)
        self.monitor=QComboBox();form.addRow("Monitor",self.monitor)
        self.numbers={}
        for key,label,lo,hi in (("x","Horizontal position",0,100),("y","Vertical position",0,100),
            ("width","Window width",10,100),("height","Window height",10,100),("scale","Content scale",75,150)):
            box=QSpinBox();box.setRange(lo,hi);box.setSuffix(" %")
            self.numbers[key]=box;form.addRow(label,box)
            box.valueChanged.connect(self.changed)
        self.opacity=QSpinBox()
        self.opacity.setRange(20,100);self.opacity.setSuffix(" %")
        self.opacity.setToolTip("Overall overlay opacity (including text). 100% uses the original appearance.")
        form.addRow("Overlay opacity",self.opacity)
        self.opacity.valueChanged.connect(self.changed)
        self.appearance=QComboBox()
        for p in APPEARANCES: self.appearance.addItem(p.title(),p)
        self.motion=QComboBox()
        self.motion.addItem("Follow system","system");self.motion.addItem("Reduced motion","off")
        form.addRow("Appearance",self.appearance);form.addRow("Motion",self.motion)
        self.geometry_note=QLabel();self.geometry_note.setWordWrap(True);controls.addWidget(self.geometry_note)
        self.map=LayoutMap();self.map.setMinimumHeight(240);controls.addWidget(self.map,1)
        controls.addWidget(QLabel("Drag selected outline • resize using lower-right handle"))
        self.map.edited.connect(self.map_edited)
        reset=QPushButton("Reset selected instrument")
        reset.clicked.connect(self.reset_selected);controls.addWidget(reset)
        self.library_button=QPushButton("Layout library")
        self.library_button.setToolTip("Save separate display setups, copy profiles, import/export and restore backups.")
        self.library_menu=QMenu(self.library_button)
        for title,handler in (("Save named layout…",self.save_named_layout),("Load named layout…",self.load_named_layout),
                              ("Copy selected profile…",self.copy_selected_profile),("Recommended starting layout…",self.recommended_layout),
                              ("Export layout set…",self.export_layout_set),("Import layout set…",self.import_layout_set),
                              ("Restore previous layout…",self.restore_layout_history)):
            self.library_menu.addAction(title,handler)
        self.library_button.setMenu(self.library_menu);controls.addWidget(self.library_button)
        # Scroll only the editor controls. The preview and save/revert footer
        # stay outside the scroll area, including on 768px work areas.
        self.controls_scroll=QScrollArea()
        self.controls_scroll.setWidgetResizable(True)
        self.controls_scroll.setMinimumWidth(360)
        self.controls_scroll.setWidget(left)
        split.addWidget(self.controls_scroll)
        right=QWidget();preview=QVBoxLayout(right)
        preview.addWidget(QLabel("INSTRUMENT PREVIEW • Synthetic observations"))
        # Show the editor controls first. Creating the QWebEngine view/profile
        # is expensive on some Windows systems, so initialize it on the first
        # deferred synthetic-preview render, not in the window constructor.
        self.preview_layout=preview
        self.preview_loading=QLabel("Loading instrument preview…")
        self.preview_loading.setWordWrap(True)
        preview.addWidget(self.preview_loading)
        preview.addStretch(1)
        self.view=None
        self.page=None
        self._preview_signature=None
        self._preview_ready=False
        self._preview_opacity=None
        self.preview_retry=QPushButton("Retry preview")
        self.preview_retry.clicked.connect(self.retry_preview)
        self.preview_retry.hide()
        preview.addWidget(self.preview_retry)
        self.animation_test=QPushButton("Test animation")
        self.animation_test.setToolTip("Simulate this milestone in the synthetic preview only.")
        self.animation_test.clicked.connect(self.test_animation)
        self.animation_test.hide()
        preview.addWidget(self.animation_test)
        self.animation_result=QLabel()
        self.animation_result.setWordWrap(True)
        self.animation_result.hide()
        preview.addWidget(self.animation_result)
        split.addWidget(right)
        split.setSizes([430,620])
        buttons=QHBoxLayout();outer.addLayout(buttons)
        self.status=QLabel();self.status.setWordWrap(True);buttons.addWidget(self.status,1)
        self.arrange_button=QPushButton("Arrange on desktop")
        self.arrange_button.setToolTip("Show a temporary guide at the selected instrument’s actual desktop position.")
        self.arrange_button.clicked.connect(self.toggle_guide)
        buttons.addWidget(self.arrange_button)
        self.revert_button=QPushButton("Revert unsaved")
        self.save_button=QPushButton("Save and apply layout" if profile else "Save development layout")
        buttons.addWidget(self.revert_button);buttons.addWidget(self.save_button)
        self.revert_button.clicked.connect(self.revert)
        self.save_button.clicked.connect(self.commit)
        self.preview_timer=QTimer(self);self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(120);self.preview_timer.timeout.connect(self.render_preview)
        self.profile.currentIndexChanged.connect(self.populate)
        self.instrument.currentIndexChanged.connect(self.populate)
        self.enabled.toggled.connect(self.changed);self.visibility.currentIndexChanged.connect(self.changed)
        for widget in (self.monitor,self.appearance,self.motion):
            widget.currentIndexChanged.connect(self.changed)
        self.screen_timer=QTimer(self);self.screen_timer.setInterval(1000)
        self.screen_timer.timeout.connect(self.refresh_screens)
        self.last_screens=None
        self.populate();self.screen_timer.start()

    def selection(self): return self.profile.currentData(),self.instrument.currentData()
    def panel(self):
        profile,key=self.selection()
        return self.draft["profiles"][profile][key]

    def populate(self,*_):
        self.loading=True
        try:
            p=self.panel()
            self.enabled.setChecked(self.draft["enabled"])
            profile,key=self.selection()
            self.visibility.setCurrentIndex(self.visibility.findData(self.draft_activity[profile][key] if p["visible"] else "disabled"))
            screens,primary=self.screen_provider()
            self.last_screens=(screens,primary)
            self.monitor.clear();self.monitor.addItem("Primary display","primary")
            for key in screens: self.monitor.addItem(key,key)
            if self.monitor.findData(p["screen"])<0:
                self.monitor.addItem(p["screen"]+" (disconnected)",p["screen"])
            self.monitor.setCurrentIndex(self.monitor.findData(p["screen"]))
            for key,box in self.numbers.items(): box.setValue(round(p[key]*100))
            profile,key=self.selection()
            self.opacity.setValue(round(self.draft_opacity[profile][key]*100))
            self.appearance.setCurrentIndex(self.appearance.findData(p["appearance"]))
            self.motion.clear()
            self.motion.addItem("Follow system","system")
            self.motion.addItem("Reduced motion","off")
            if key in MOTION_OVERRIDE_KEYS:
                self.motion.addItem("Animate alerts (override Windows)" if key=="target" else "Animate (override Windows)","on")
                self.motion.setToolTip("Follow system respects Windows Animation effects. Override is explicit and affects only this instrument in this profile.")
            else:
                self.motion.setToolTip("Follow system respects the Windows Animation effects setting.")
            self.motion.setCurrentIndex(self.motion.findData(p["motion"]))
        finally: self.loading=False
        self.refresh()

    def refresh_screens(self):
        if self.screen_provider()!=self.last_screens: self.populate()

    def changed(self,*_):
        if self.loading: return
        profile,key=self.selection()
        # Preserve untouched fractional geometry loaded from a file; spinbox changes
        # deliberately quantize only the fields the operator edits.
        sender=self.sender()
        p=self.panel()
        if sender is self.opacity:
            self.draft_opacity[profile][key]=self.opacity.value()/100
            self.refresh();return
        changes={}
        for name,box in self.numbers.items():
            if sender is box: changes[name]=box.value()/100
        if sender is self.visibility:
            mode=self.visibility.currentData()
            changes["visible"]=mode!="disabled"
            if mode!="disabled": self.draft_activity[profile][key]=mode
        for name,widget,value in (("screen",self.monitor,self.monitor.currentData()),
                ("appearance",self.appearance,self.appearance.currentData()),
                ("motion",self.motion,self.motion.currentData())):
            if sender is widget: changes[name]=value
        self.draft=replace_panel(self.draft,profile,key,changes)
        self.draft["enabled"]=self.enabled.isChecked()
        self.refresh()

    def map_edited(self,key,changes):
        profile,selected=self.selection()
        if selected!=key or self.screen_provider()!=self.last_screens: return
        self.draft=replace_panel(self.draft,profile,key,changes)
        self.populate()

    def toggle_guide(self):
        if self.guide is not None and self.guide.isVisible():
            self.close_guide()
            return
        if self.guide is None:
            self.guide=DesktopGuide(self)
            self.guide.edited.connect(self.map_edited)
            self.guide.dismissed.connect(self.guide_dismissed)
        screens,primary=self.screen_provider()
        self.guide.configure(self.selection()[1],self.panel(),screens,primary)
        self.guide.show()
        self.guide.raise_()
        self.arrange_button.setText("Close placement guide")

    def guide_dismissed(self):
        self.arrange_button.setText("Arrange on desktop")

    def close_guide(self):
        if self.guide is not None and self.guide.isVisible(): self.guide.close()

    def refresh(self):
        profile,key=self.selection()
        if self.hud_profile:
            active=PROFILE_TITLES[self.hud_profile]
            context=("Editing the HUD profile active when Studio opened." if profile==self.hud_profile else
                     "Editing a different profile; the HUD was in "+active+" when Studio opened.")
            self.application_note.setText(context+" Save to apply when that profile and advanced preview are active. Legacy overlays are separate.")
        else:
            self.application_note.setText("Development editor · Synthetic preview · Saved separately from the stable HUD")
        screens,primary=self.screen_provider()
        resolved=rectangle(self.panel(),screens,primary)
        x,y,w,h=resolved["rect"]
        self.geometry_note.setText(("Disconnected monitor → primary fallback • " if resolved["fallback"] else "")+
            f"{resolved['screen']} • {w} × {h} logical px at ({x}, {y}) • Content will shrink to fit if needed.")
        self.map.draw(screens,primary,self.draft["profiles"][profile],key)
        if self.guide is not None and self.guide.isVisible():
            self.guide.configure(key,self.panel(),screens,primary)
        dirty=self.draft!=self.baseline or self.draft_opacity!=self.baseline_opacity or self.draft_activity!=self.baseline_activity
        error=None
        try: validate_runtime_profiles(self.draft)
        except ValueError as exc: error=str(exc)
        self.status.setText(error+" • Hide an instrument to save" if error else
                            "Unsaved layout changes" if dirty else ("Layout saved · changes apply to the matching active HUD profile" if self.hud_profile else "Saved / unchanged development layout"))
        enabled=sum(p["visible"] for p in self.draft["profiles"][profile].values())
        if error is None:
            self.status.setText(f"{enabled}/{UNIFIED_LIMIT} enabled • "+self.status.text())
        self.status.setToolTip(error or "")
        self.revert_button.setEnabled(dirty);self.save_button.setEnabled(dirty and error is None)
        testable=key=="explorationSummary" or key=="own" and profile!="onfoot"
        self.animation_test.setVisible(testable)
        self.animation_test.setEnabled(False)
        self.animation_result.hide()
        self.preview_timer.start()

    def ensure_preview_view(self):
        if self.view is not None:return
        self.view=QWebEngineView()
        from offline_web import offline_profile
        self.web_profile=offline_profile(self)
        self.page=QWebEnginePage(self.web_profile,self.view)
        self.page.setBackgroundColor(QColor("#17283a"))
        self.view.setPage(self.page)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.view.loadFinished.connect(self._preview_loaded)
        # Replace the initial stretch with the independently loaded preview.
        self.preview_layout.takeAt(2)
        self.preview_layout.insertWidget(2,self.view,1)

    def _preview_loaded(self,ok):
        self._preview_ready=bool(ok)
        if ok:
            self.preview_loading.hide()
            self.preview_retry.hide()
            self.update_preview_opacity()
            self.animation_test.setEnabled(self.animation_test.isVisible())
        else:
            self.animation_test.setEnabled(False)
            self._preview_signature=None
            self._preview_opacity=None
            self.preview_loading.setText("Instrument preview could not load. Layout controls remain available.")
            self.preview_loading.show()
            self.preview_retry.show()

    def test_animation(self):
        if not self._preview_ready or not self.animation_test.isVisible():return
        signature=self._preview_signature
        profile,key=self.selection()
        if signature is None or signature[0]!=key or signature[2]!=self.panel()["motion"]:return
        self.animation_result.setText("Testing synthetic milestone…")
        self.animation_result.show()
        def done(result):
            if signature!=self._preview_signature or self.selection()!=(profile,key):return
            messages={"animated":"Animation played in the preview.",
              "reduced-motion":"Motion is disabled by this setting or Windows. Choose Animate (override Windows) to test again.",
              "waiting":"Preview is not fully visible. Try again once it has loaded.",
              "none":"No new milestone was presented. Try again.",
              "not-presented":"Motion is enabled, but the preview did not present the milestone."}
            self.animation_result.setText(messages.get(result,"Animation preview unavailable."))
        self.page.runJavaScript("typeof window.previewMilestone==='function'?window.previewMilestone():'not-presented'",0,done)

    def retry_preview(self):
        self._preview_signature=None
        self.render_preview()

    def update_preview_opacity(self):
        profile,key=self.selection()
        opacity=self.draft_opacity[profile][key]
        if not self._preview_ready or opacity==self._preview_opacity:return
        # Only a validated numeric opacity is interpolated, never user text.
        self.page.runJavaScript(f"document.documentElement.style.setProperty('--studio-opacity','{opacity:.2f}')")
        self._preview_opacity=opacity

    def render_preview(self):
        p=self.panel()
        self.ensure_preview_view()
        if abs(self.view.zoomFactor()-p["scale"])>.001:
            self.view.setZoomFactor(p["scale"])
        profile,key=self.selection()
        opacity=self.draft_opacity[profile][key]
        # Position, dimensions, monitor and visibility affect the desktop
        # geometry, not the synthetic HTML. Keep the live preview DOM when
        # only those (or zoom) change; load a new document for actual content.
        signature=(key,p["appearance"],p["motion"],profile=="onfoot" if key=="own" else False)
        if signature==self._preview_signature:
            self.update_preview_opacity()
            self.animation_test.setEnabled(self._preview_ready and self.animation_test.isVisible())
            return
        html=preview_html(self.root,key,p,profile=profile)
        html=html.replace("</style>",f"\n:root {{--studio-opacity:{opacity:.2f}}} main,.shell {{opacity:var(--studio-opacity)}}\n</style>")
        self._preview_signature=signature
        self._preview_ready=False
        self.animation_test.setEnabled(False)
        self._preview_opacity=opacity
        self.preview_loading.setText("Loading instrument preview…")
        self.preview_loading.show()
        self.preview_retry.hide()
        self.view.setHtml(html)

    def reset_selected(self):
        profile,key=self.selection()
        self.draft=replace_panel(self.draft,profile,key,panel_defaults(key))
        self.draft_opacity[profile][key]=1.0
        self.draft_activity[profile][key]="always"
        self.populate()

    def revert(self):
        from copy import deepcopy
        self.draft=deepcopy(self.baseline)
        self.draft_opacity=deepcopy(self.baseline_opacity)
        self.draft_activity=deepcopy(self.baseline_activity)
        self.populate()

    def draft_bundle(self):
        return library.bundle(self.draft,self.draft_opacity,self.draft_activity)

    def baseline_bundle(self):
        return library.bundle(self.baseline,self.baseline_opacity,self.baseline_activity)

    def load_bundle_as_draft(self,value):
        # No disk mutation or renderer change until the regular Save/Apply.
        clean=library.validate(value)
        self.draft=clean["layout"];self.draft_opacity=clean["opacity"];self.draft_activity=clean["activity"]
        self.close_guide();self.populate()

    def confirm_replace_draft(self):
        return self.draft_bundle()==self.baseline_bundle() or QMessageBox.question(
            self,"Replace unsaved draft?","Your saved settings will not change until Save and apply layout. Replace these unsaved edits?",
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)==QMessageBox.StandardButton.Yes

    def document_error(self,exc):
        QMessageBox.warning(self,"Layout library",str(exc))

    def save_named_layout(self):
        name,ok=QInputDialog.getText(self,"Save named layout","Layout name (for example, Serenity or Laptop):")
        if not ok:return
        try:
            target=library.named_path(self.path,name)
            if target.exists() and QMessageBox.question(self,"Replace saved layout?",f"Replace the named layout {target.stem}?",
                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Yes:return
            library.write(target,self.draft_bundle())
            self.status.setText(f"Named layout saved: {target.stem} · active layout unchanged.")
        except (OSError,ValueError,TypeError,RecursionError) as exc:self.document_error(exc)

    def choose_layout(self,paths,title,description):
        if not paths:
            QMessageBox.information(self,title,"No saved layouts are available yet.");return None
        names=[p.stem for p in paths]
        name,ok=QInputDialog.getItem(self,title,description,names,0,False)
        return paths[names.index(name)] if ok and name in names else None

    def load_layout_file(self,target):
        if target is None:return
        try:
            value=library.read(target)
            if self.confirm_replace_draft():
                self.load_bundle_as_draft(value)
                self.status.setText("Layout loaded as a draft · Save and apply when ready.")
        except (OSError,ValueError,TypeError,RecursionError) as exc:self.document_error(exc)

    def load_named_layout(self):
        self.load_layout_file(self.choose_layout(library.named_sets(self.path),"Load named layout","Select a saved display setup:"))

    def restore_layout_history(self):
        self.load_layout_file(self.choose_layout(library.history(self.path),"Restore previous layout","Choose a pre-change snapshot (UTC, newest first):"))

    def export_layout_set(self):
        name,_=QFileDialog.getSaveFileName(self,"Export layout set","Mongrel-layout.json","Layout sets (*.json)")
        if not name:return
        try:
            if Path(name).resolve().parent==self.path.resolve().parent:
                raise ValueError("Export to a separate folder, not the live HUD settings folder.")
            library.write(Path(name),self.draft_bundle())
            self.status.setText("Layout set exported · contains overlay configuration only.")
        except (OSError,ValueError,TypeError,RecursionError) as exc:self.document_error(exc)

    def import_layout_set(self):
        name,_=QFileDialog.getOpenFileName(self,"Import layout set","","Layout sets (*.json)")
        if name:self.load_layout_file(Path(name))

    def copy_selected_profile(self):
        source,_=self.selection()
        choices=[p for p in PROFILES if p!=source]
        labels=PROFILE_TITLES
        name,ok=QInputDialog.getItem(self,"Copy profile",f"Copy {labels[source]} into (replaces the destination draft):",[labels[p] for p in choices],0,False)
        if not ok:return
        destination=next(p for p in choices if labels[p]==name)
        try:
            clean=library.copy_profile(self.draft_bundle(),source,destination)
            self.load_bundle_as_draft(clean)
            self.profile.setCurrentIndex(self.profile.findData(destination))
            self.status.setText(f"{labels[source]} copied into {name} draft · Save and apply when ready.")
        except (ValueError,TypeError) as exc:self.document_error(exc)

    def recommended_layout(self):
        profile,_=self.selection()
        modes=["Wide / ultrawide","Compact / laptop"]
        name,ok=QInputDialog.getItem(self,"Recommended starting layout",
            "Choose a starting layout for the selected profile. This replaces only that profile's draft visibility, positions and sizes.",modes,0,False)
        if not ok:return
        try:
            clean=library.starter_profile(self.draft_bundle(),profile,"wide" if name==modes[0] else "compact")
            self.load_bundle_as_draft(clean)
            self.status.setText("Starting layout loaded as draft · adjust positions before Save and apply.")
        except (ValueError,TypeError) as exc:self.document_error(exc)

    def commit(self):
        try:
            # Publish one complete settings generation. On interruption
            # readers continue the pre-change bundle, never a half-save.
            saved=library.commit(self.path,self.baseline_bundle(),self.draft_bundle())
            self.baseline=saved["layout"]
            self.baseline_opacity=saved["opacity"]
            self.baseline_activity=saved["activity"]
        except (OSError,ValueError) as exc:
            QMessageBox.warning(self,"Settings not fully saved",str(exc)+"\nIf a save was interrupted, close and reopen Studio to recover the previous complete layout.");self.refresh();return False
        self.close_guide()
        self.refresh();return True

    def closeEvent(self,event):
        if (self.draft!=self.baseline or self.draft_opacity!=self.baseline_opacity or self.draft_activity!=self.baseline_activity) and QMessageBox.question(self,"Unsaved layout",
            "Discard unsaved overlay settings?",QMessageBox.StandardButton.Discard|
            QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Discard:
            event.ignore();return
        self.close_guide()
        self.preview_timer.stop();self.screen_timer.stop()
        event.accept()

def handle_save_close(studio,request):
    """Consume a single owner request; never discard an invalid draft."""
    try:
        with request.open("rb") as stream:
            if stream.read(11)!=b"save-close":
                return False
        request.unlink()
    except OSError:
        return False
    if studio.commit():
        studio.close()
        return True
    return False


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout",type=Path,default=Path(os.environ.get("LOCALAPPDATA",Path.home()))/"MongrelOverlayLab"/"studio-layout.json")
    parser.add_argument("--profile",choices=PROFILES,help="HUD profile observed at launch")
    parser.add_argument("--save-close-request",type=Path,help=argparse.SUPPRESS)
    args=parser.parse_args()
    app=QApplication([])
    try:
        if library.requires_recovery(args.layout):
            if QMessageBox.question(None,"Recover saved layout?",
                    "A saved layout is incomplete or unreadable. Restore the last available validated layout, opacity and emphasis snapshot? It may be older than your latest edits. Existing files will be retained for inspection.",
                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Yes:
                return 2
            library.recover(args.layout)
        studio=Studio(args.layout,profile=args.profile)
    except (OSError,ValueError,TypeError,RecursionError) as exc:
        QMessageBox.critical(None,"Overlay Studio cannot load layout",str(exc))
        return 2
    request=args.save_close_request
    if request is not None:
        # Only the exact per-launch request in the selected layout directory.
        import re
        if (request.parent.resolve()!=args.layout.resolve().parent
                or not re.fullmatch(r"\.studio-close-[0-9a-f]{32}",request.name)):
            return 2
        timer=QTimer(studio)
        timer.timeout.connect(lambda:handle_save_close(studio,request))
        timer.start(200)
    studio.show()
    ready=[False]
    if request is not None:
        # A running Qt event loop with the Studio shell shown, not a claim
        # that its deferred WebEngine preview or desktop compositor is ready.
        def ready_when_shown():
            if studio.isVisible(): ready[0]=announce_ready(request)
        QTimer.singleShot(0,ready_when_shown)
    try:
        return app.exec()
    finally:
        if request is not None:
            try: request.unlink(missing_ok=True)
            except OSError: pass
            if ready[0]:
                try: ready_path(request).unlink(missing_ok=True)
                except OSError: pass
if __name__=="__main__": raise SystemExit(main())
