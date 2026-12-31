"""Read-only shipyard and outfitting window; no credentials or network actions."""
from datetime import timezone
import tkinter as tk
from tkinter import filedialog, ttk

from command_theme import ACCENT, BG, FONT, MUTED, PANEL, TEXT
from inventory import stamp
from market_export import save_csv
from market_export_ui import current_visit
from station_inventory import export_inventory_csv, read_inventory


def show(app):
    previous = getattr(app, "station_inventory_window", None)
    if previous is not None and previous.winfo_exists():
        previous.deiconify()
        previous.lift()
        return previous
    window = app.station_inventory_window = tk.Toplevel(app.root)
    window.title("Mongrel Scout — Station ships & modules")
    window.configure(bg=BG, padx=16, pady=12)
    window.geometry("900x550")
    window.minsize(640, 400)
    window.columnconfigure(0, weight=1)
    window.rowconfigure(4, weight=1)

    def label(index, color=MUTED, size=10):
        widget = tk.Label(window, anchor="w", justify="left", fg=color, bg=BG,
                          font=(FONT, size), wraplength=600)
        widget.grid(row=index, column=0, sticky="ew", pady=3)
        return widget

    title, observed = label(0, ACCENT, 15), label(1, TEXT)
    tabs = tk.Frame(window, bg=BG)
    tabs.grid(row=2, column=0, sticky="ew", pady=(6, 2))
    kind = tk.StringVar(window, "Shipyard")
    for value in ("Shipyard", "Outfitting"):
        ttk.Radiobutton(tabs, text=value, value=value, variable=kind).pack(side="left", padx=(0, 18))
    controls = tk.Frame(window, bg=BG)
    controls.grid(row=3, column=0, sticky="ew", pady=6)
    controls.columnconfigure(1, weight=1)
    query = tk.StringVar(window)
    tk.Label(controls, text="Find ship or module", bg=BG, fg=TEXT).grid(row=0, column=0, sticky="w")
    ttk.Entry(controls, textvariable=query).grid(row=0, column=1, sticky="ew", padx=10)

    table = tk.Frame(window, bg=PANEL)
    table.grid(row=4, column=0, sticky="nsew")
    table.columnconfigure(0, weight=1)
    table.rowconfigure(0, weight=1)
    columns = ("label", "price", "symbol", "item_id")
    listing = ttk.Treeview(table, columns=columns, show="headings", selectmode="browse")
    listing.grid(row=0, column=0, sticky="nsew")
    y, x = ttk.Scrollbar(table, command=listing.yview), ttk.Scrollbar(table, orient="horizontal", command=listing.xview)
    y.grid(row=0, column=1, sticky="ns")
    x.grid(row=1, column=0, sticky="ew")
    listing.configure(yscrollcommand=y.set, xscrollcommand=x.set)

    footer = tk.Frame(window, bg=BG)
    footer.grid(row=5, column=0, sticky="ew", pady=(9, 2))
    count = tk.Label(footer, bg=BG, fg=TEXT)
    count.pack(side="left")
    message = label(6, ACCENT)
    visit, rows, retries = None, None, 0
    watch_id = None
    sort_key, descending = "label", False

    def redraw(*_):
        needle = query.get().strip().casefold()
        children = listing.get_children()
        if children:
            listing.delete(*children)
        shown = [row for row in rows or () if needle in row.label.casefold()
                 or needle in row.symbol or needle in str(row.item_id or "")]
        def order(row):
            value = getattr(row, sort_key)
            return value.casefold() if isinstance(value, str) else value
        known = [row for row in shown if order(row) is not None]
        unknown = [row for row in shown if order(row) is None]
        for row in sorted(known, key=order, reverse=descending) + unknown:
            listing.insert("", "end", values=(row.label, f"{row.price:,}" if row.price is not None else "—",
                                              row.symbol, row.item_id if row.item_id is not None else "—"))
        count.configure(text=f"{len(shown)} of {len(rows or ())} listed" if rows is not None else "Waiting for observation")

    def sort(key):
        nonlocal sort_key, descending
        descending = not descending if key == sort_key else key == "price"
        sort_key = key
        redraw()

    for key, name, width in zip(columns, ("Item", "Buy (Cr)", "Journal symbol", "Frontier ID"), (300, 115, 280, 110)):
        listing.heading(key, text=name, command=lambda key=key: sort(key))
        listing.column(key, width=width, minwidth=90, anchor="e" if key in ("price", "item_id") else "w")

    def refresh(retry=False):
        nonlocal visit, rows, retries
        service = kind.get()
        current = current_visit(app, service)
        if not retry or current != visit:
            retries = 3
        if current != visit:
            query.set("")
        visit, rows = current, None
        save.configure(state="disabled")
        message.configure(text="")
        title.configure(text=service)
        if visit is None:
            observed.configure(text=f"Dock and open {service} in Live Elite, then select Refresh.")
        else:
            ref = visit[1]
            title.configure(text=f"{ref[3]}  ·  {ref[1]}")
            when = stamp(ref[0]).astimezone(timezone.utc)
            observed.configure(text=f"{service} observation · {when:%Y-%m-%d %H:%M:%S} UTC · Market {ref[4]}")
            try:
                result = read_inventory(app.directory, ref, service)
                if current_visit(app, service) != visit:
                    raise ValueError("Changed visit")
                rows = result
                if rows:
                    save.configure(state="normal")
                    message.configure(text="Listed offers and observed prices. Availability can depend on your unlocks. CSV includes the whole list.")
                else:
                    message.configure(text=f"No items listed in this {service} observation.")
            except (OSError, ValueError, RecursionError, OverflowError):
                message.configure(text=f"Waiting for matching {service}.json. Reopen the in-game panel, then Refresh.")
        redraw()

    def changed_service(*_):
        nonlocal visit, sort_key, descending
        visit = None
        sort_key, descending = "label", False
        query.set("")
        refresh()

    def save_all():
        service, expected, shown = kind.get(), visit, rows
        if not shown or not expected or current_visit(app, service) != expected:
            refresh()
            return
        ref = expected[1]
        suffix = stamp(ref[0]).astimezone(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
        path = filedialog.asksaveasfilename(parent=window, title=f"Save {service} listing",
            initialfile=f"Scout-{service}-{ref[4]}-{suffix}.csv", defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path or not window.winfo_exists():
            return
        try:
            if (kind.get() != service or current_visit(app, service) != expected
                    or read_inventory(app.directory, ref, service) != shown
                    or current_visit(app, service) != expected):
                raise ValueError("Station observation changed")
            save_csv(path, export_inventory_csv(ref, service, shown))
            message.configure(text=f"Saved all {len(shown)} listed items with their original observation time.")
        except (OSError, ValueError, RecursionError, OverflowError):
            refresh()
            message.configure(text="Could not save. Verify the current panel and choose a writable .csv file.")

    def close():
        nonlocal watch_id
        if watch_id is not None:
            window.after_cancel(watch_id)
            watch_id = None
        window.destroy()

    def watch():
        nonlocal retries, watch_id
        watch_id = None
        if app.closed:
            close()
            return
        if current_visit(app, kind.get()) != visit:
            refresh()
        elif visit and rows is None and retries > 0:
            retries -= 1
            refresh(retry=True)
        watch_id = window.after(1000, watch)

    window.protocol("WM_DELETE_WINDOW", close)
    ttk.Button(controls, text="Refresh", command=refresh).grid(row=0, column=2)
    ttk.Button(footer, text="Close", command=close).pack(side="right")
    save = ttk.Button(footer, text="Save all as CSV…", command=save_all)
    save.pack(side="right", padx=8)
    query.trace_add("write", redraw)
    kind.trace_add("write", changed_service)
    refresh()
    watch_id = window.after(1000, watch)
    return window
