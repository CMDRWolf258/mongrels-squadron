"""Opt-in, local-only comparison against the HUD's existing EDMC snapshot.

This module has no production writes, settings, controller routes, polling or
provider calls. The owning Tk application must close the panel before its root.
"""
from __future__ import annotations

import http.client
import math
import time
from functools import partial

from comparison_ui import ComparisonDialog
from surveyor_ui import SurveyorDialog
from expedition_command_ui import ExpeditionCommandDialog
from inventory_comparison import amount, boolean, production_totals
from navigation_observation import address
from hud_comparison import (compare, count, fetch_development, label, mapping,
                            unavailable_comparison, validate_connection)

MAX_HUD_CACHE_AGE = 5


def capture_hud_snapshot(app, now=None):
    """Copy only comparison fields atomically; never return the HUD's live dict."""
    with app.lock:
        snapshot = app.snapshot
        last = getattr(app, "last_scout_success", None)
        now = time.time() if now is None else now
        if (snapshot.connected is not True or type(last) not in (int, float)
                or not math.isfinite(last) or not -2 <= now-last <= MAX_HUD_CACHE_AGE):
            return {}
        data = mapping(snapshot.data)
        system, ship, cargo, status = (mapping(data.get(key)) for key in ("system", "ship", "cargo", "status"))
        arrival = mapping(data.get("journalSystem"))
        return {
            "sessionId": label(data.get("sessionId")),
            "commander": label(data.get("commander")),
            "updatedAt": label(data.get("updatedAt")),
            "system": {"name": label(system.get("name")), "address": address(system.get("address"))},
            "journalSystem": {"system":label(arrival.get("system")), "address":address(arrival.get("address")),
                              "timestamp":label(arrival.get("timestamp"))},
            "ship": {"name": label(ship.get("name")), "type": label(ship.get("type")),
                     "shipId": count(ship.get("shipId")), "cargoCapacity": count(ship.get("cargoCapacity")),
                     "ident": label(ship.get("ident")),
                     **{key: amount(ship.get(key)) for key in ("maxJumpRange", "unladenMass", "fuelCapacity", "fuelReserveCapacity")},
                     "fuelScoopInstalled": boolean(ship.get("fuelScoopInstalled")),
                     "timestamp": label(ship.get("timestamp")),
                     **{key: amount(ship.get(key)) for key in ("currentMass","jumpFuelUsed","currentJumpRange")}},
            "status": {"timestamp": label(status.get("timestamp")), "flags": status.get("flags") if type(status.get("flags")) is int else None,
                       "flags2": status.get("flags2") if type(status.get("flags2")) is int else None,
                       "cargo": count(status.get("cargo")), "fuelMain": amount(status.get("fuelMain")), "fuelReserve": amount(status.get("fuelReserve"))},
            "cargo": {"used": count(cargo.get("used")), "vessel": label(cargo.get("vessel")),
                      "updatedAt": label(cargo.get("updatedAt")),
                      "capacity": count(cargo.get("capacity")), "free": count(cargo.get("free")),
                      "comparisonTotals": production_totals(cargo)},
        }


def fetch_hud_comparison(app, endpoint, token):
    try:
        development = fetch_development(endpoint, token)
        production = capture_hud_snapshot(app)
        result = compare(development, production)
    except (OSError, ValueError, http.client.HTTPException, RecursionError):
        result = unavailable_comparison()
    result["productionSource"] = "hud_cached_edmc_snapshot"
    return result


class HudDevelopmentComparison:
    """One optional desktop-only dialog; credentials supplied per opening."""
    def __init__(self, app, *, dialog_factory=ComparisonDialog, surveyor_factory=SurveyorDialog, command_factory=ExpeditionCommandDialog):
        self.app = app
        self.dialog_factory = dialog_factory
        self.surveyor_factory = surveyor_factory
        self.command_factory = command_factory
        self.command_dialog = None
        self.dialog = None
        self.surveyor = None
        self.opening = False
        self.closed = False

    def open(self):
        from tkinter import simpledialog, messagebox
        if self.closed or self.opening:
            return
        if self.dialog is not None and not self.dialog.closed:
            self.dialog.window.lift()
            return
        self.opening = True
        try:
            root = self.app.root
            endpoint = simpledialog.askstring("Development Scout", "Loopback URL from standalone Scout:", parent=root)
            if endpoint is None:
                return
            token = simpledialog.askstring("Development Scout", "Session token:", show="*", parent=root)
            if token is None:
                return
            try:
                validate_connection(endpoint, token)
            except ValueError:
                messagebox.showerror("Development Scout", "Invalid local endpoint or session token.", parent=root)
                return
            if self.closed:
                return
            self.dialog = self.dialog_factory(root, endpoint, token,
                                              fetcher=partial(fetch_hud_comparison, self.app))
            self.dialog.window.title("Mongrel HUD — development Scout comparison")
        finally:
            self.opening = False

    def open_surveyor(self):
        from tkinter import simpledialog, messagebox
        if self.closed or self.opening:
            return
        if self.surveyor is not None and not self.surveyor.closed:
            self.surveyor.window.lift()
            return
        self.opening = True
        try:
            root = self.app.root
            endpoint = simpledialog.askstring("Development Surveyor", "Loopback URL from standalone Scout:", parent=root)
            if endpoint is None:
                return
            token = simpledialog.askstring("Development Surveyor", "Session token:", show="*", parent=root)
            if token is None:
                return
            try:
                validate_connection(endpoint, token)
            except ValueError:
                messagebox.showerror("Development Surveyor", "Invalid local endpoint or session token.", parent=root)
                return
            if not self.closed:
                self.surveyor = self.surveyor_factory(root, endpoint, token)
        finally:
            self.opening = False

    def connect_overlay(self):
        from tkinter import simpledialog,messagebox
        service=getattr(self.app,"development_overlay",None)
        if self.closed or self.opening or service is None:
            return
        self.opening=True
        try:
            root=self.app.root
            if not messagebox.askyesno("Standalone exploration overlays",
                "Switch exploration overlays to historical standalone data? EDMC Surveyor commands will be blocked until you explicitly restore EDMC. No live discovery alerts or remote expedition writes.",parent=root):
                return
            endpoint=simpledialog.askstring("Standalone overlays","Local Scout URL:",parent=root)
            if endpoint is None:
                return
            token=simpledialog.askstring("Standalone overlays","Session token:",show="*",parent=root)
            if token is None or self.closed:
                return
            try:
                service.select(endpoint,token)
            except ValueError as exc:
                messagebox.showerror("Standalone overlays",str(exc),parent=root)
        finally:
            self.opening=False

    def disconnect_overlay(self):
        from tkinter import messagebox
        service=getattr(self.app,"development_overlay",None)
        if service is not None:
            try:
                service.disable()
            except ValueError as exc:
                messagebox.showwarning("Standalone overlays",str(exc),parent=self.app.root)

    def open_commands(self):
        from tkinter import simpledialog,messagebox
        service=getattr(self.app,"development_overlay",None)
        if self.closed or self.opening or service is None:
            return
        if self.command_dialog is not None and not self.command_dialog.closed:
            self.command_dialog.window.lift()
            return
        self.opening=True
        lease=None
        try:
            try:
                lease,endpoint=service.begin_command()
            except ValueError as exc:
                messagebox.showwarning("Standalone commands",str(exc),parent=self.app.root)
                return
            token=simpledialog.askstring("Standalone commands","Separate PC-only command token from Scout:",show="*",parent=self.app.root)
            if token is None or self.closed:
                return
            try:
                validate_connection(endpoint,token)
            except ValueError:
                messagebox.showwarning("Standalone commands","Invalid command token.",parent=self.app.root)
                return
            self.command_dialog=self.command_factory(self.app.root,endpoint,token,service,lease)
            lease=None
        finally:
            if lease is not None:
                service.end_command(lease)
            self.opening=False

    def can_close(self):
        if self.opening:
            return False
        return self.command_dialog is None or self.command_dialog.close()

    def connect_controller(self):
        from tkinter import simpledialog, messagebox
        service=getattr(self.app,"development_controller",None)
        if self.closed or self.opening or service is None:
            return
        self.opening=True
        try:
            root=self.app.root
            if not messagebox.askyesno("Development iPad Surveyor",
                "Enable historical exploration reads for every currently paired HUD device on this trusted LAN? The existing controller uses HTTP. No remote writes.",parent=root):
                return
            endpoint=simpledialog.askstring("Development iPad Surveyor","Local Scout URL:",parent=root)
            if endpoint is None:
                return
            token=simpledialog.askstring("Development iPad Surveyor","Session token:",show="*",parent=root)
            if token is None or self.closed:
                return
            try:
                service.connect(endpoint,token)
            except ValueError:
                messagebox.showerror("Development iPad Surveyor","Invalid local connection.",parent=root)
                return
            messagebox.showinfo("Development iPad Surveyor","Enabled for this HUD process. Open Development Surveyor at the bottom of the paired controller.",parent=root)
        finally:
            self.opening=False

    def disconnect_controller(self):
        service=getattr(self.app,"development_controller",None)
        if service is not None:
            service.disconnect()

    def close(self):
        if not self.can_close():
            return False
        self.closed = True
        self.disconnect_controller()
        if self.surveyor is not None:
            self.surveyor.close()
            self.surveyor = None
        if self.dialog is not None:
            self.dialog.close()
            self.dialog = None
