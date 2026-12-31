"""A read-only, on-demand station market. File paths stay in the native UI."""
from datetime import timezone
import tkinter as tk
from tkinter import filedialog, ttk

from command_theme import ACCENT, BG, FONT, MUTED, PANEL, TEXT
from inventory import stamp
from market_export import export_csv, read_market, save_csv


def current_visit(app, kind="Market"):
    scope = app.deck_journal_scope()
    reader = app.reader
    if (not scope or not reader or app.closed or reader.directory != app.directory
            or reader.observation.commander != scope[1] or reader.observation.shutdown_observed
            or reader.activity and reader.activity.gap or reader._clock_wait is not None):
        return None
    context = reader.eddn_collector
    ref = context.local_panels.get(kind)
    if (not context.live or not ref or context.dock != ref[3:] or not context.system
            or context.system[:2] != ref[1:3]):
        return None
    return (scope, context.local_visit, context.local_panel_revisions.get(kind)), ref


def suggested_tons(app):
    inventory = (app.last_snapshot or {}).get("inventory") or {}
    ship = inventory.get("ship") or {}
    capacity = ship.get("CargoCapacity")
    if type(capacity) is int and 0 < capacity <= 100000 and not inventory.get("inSrv"):
        return str(capacity)
    return ""


def show(app):
    previous = getattr(app, "station_market_window", None)
    if previous is not None and previous.winfo_exists():
        previous.deiconify()
        previous.lift()
        return previous
    window = app.station_market_window = tk.Toplevel(app.root)
    window.title("Mongrel Scout — Station market")
    window.configure(bg=BG, padx=16, pady=12)
    window.geometry("960x575")
    window.minsize(660, 410)
    window.columnconfigure(0, weight=1)
    window.rowconfigure(4, weight=1)

    def label(index, color=MUTED, size=10):
        widget = tk.Label(window, anchor="w", justify="left", fg=color, bg=BG,
                          font=(FONT, size), wraplength=620)
        widget.grid(row=index, column=0, sticky="ew", pady=3)
        return widget

    title = label(0, ACCENT, 15)
    observed = label(1, TEXT)
    controls = tk.Frame(window, bg=BG)
    controls.grid(row=2, column=0, sticky="ew", pady=6)
    controls.columnconfigure(1, weight=1)
    search, tons = tk.StringVar(window), tk.StringVar(window)
    for column, caption, value in ((0, "Find commodity", search), (2, "Planned sale (t)", tons)):
        tk.Label(controls, text=caption, bg=BG, fg=TEXT).grid(row=0, column=column, sticky="w")
        ttk.Entry(controls, textvariable=value, width=12).grid(row=0, column=column+1, sticky="ew", padx=(7,14))
    note = label(3)
    table = tk.Frame(window, bg=PANEL)
    table.grid(row=4, column=0, sticky="nsew")
    table.columnconfigure(0, weight=1)
    table.rowconfigure(0, weight=1)
    columns = ("label", "buy", "supply", "sell", "demand", "average", "guide")
    prices = ttk.Treeview(table, columns=columns, show="headings", selectmode="browse")
    prices.grid(row=0, column=0, sticky="nsew")
    y = ttk.Scrollbar(table, command=prices.yview)
    x = ttk.Scrollbar(table, orient="horizontal", command=prices.xview)
    y.grid(row=0, column=1, sticky="ns")
    x.grid(row=1, column=0, sticky="ew")
    prices.configure(yscrollcommand=y.set, xscrollcommand=x.set)
    footer = tk.Frame(window, bg=BG)
    footer.grid(row=5, column=0, sticky="ew", pady=(9,2))
    count = tk.Label(footer, bg=BG, fg=TEXT)
    count.pack(side="left")
    classic = tk.BooleanVar(window)
    ttk.Checkbutton(footer, text="Classic CSV", variable=classic).pack(side="left", padx=12)
    message = label(6, ACCENT)
    visit, rows, retries = None, (), 0
    sort_key, descending = "label", False

    def redraw(*args):
        query = search.get().strip().casefold()
        value = tons.get().strip()
        amount = int(value) if value.isascii() and value.isdigit() and len(value) <= 6 else 0
        if value and not 0 < amount <= 100000:
            amount = 0
            note.configure(text="Enter a whole sale amount between 1 and 100,000 tonnes.")
        elif amount:
            note.configure(text=f"4× demand guide · {amount*4:,} units for {amount:,} t. All prices are observed Cr/t before any payout adjustment.")
        else:
            note.configure(text="Enter tonnes to compare against demand. Buy and sell prices are from your perspective, in Cr/t.")
        children = prices.get_children()
        if children:
            prices.delete(*children)
        shown = [q for q in rows if query in q.label.casefold() or query in q.symbol.casefold()]
        def order(q):
            if sort_key == "guide":
                return q.demand_note(amount)
            return q.label.casefold() if sort_key == "label" else getattr(q, sort_key)
        for q in sorted(shown, key=order, reverse=descending):
            values = [q.label, *(f"{v:,}" for v in (q.buy,q.supply,q.sell,q.demand,q.average)), q.demand_note(amount)]
            prices.insert("", "end", values=values)
        count.configure(text=f"{len(shown)} of {len(rows)} commodities")

    def sort(key):
        nonlocal sort_key, descending
        descending = not descending if key == sort_key else key not in ("label","guide")
        sort_key = key
        redraw()

    for key, name in zip(columns, ("Commodity", "You buy", "Supply", "You sell", "Demand", "Average", "Demand guide")):
        prices.heading(key, text=name, command=lambda key=key: sort(key))
        prices.column(key, width=205 if key=="label" else 147 if key=="guide" else 102,
                      minwidth=88, anchor="w" if key in ("label","guide") else "e")

    def refresh(retry=False):
        nonlocal visit, rows, retries
        current = current_visit(app)
        if not retry or current != visit:
            retries = 3
        if current != visit:
            tons.set(suggested_tons(app) if current else "")
            search.set("")
        visit, rows = current, ()
        save.configure(state="disabled")
        message.configure(text="")
        if visit is None:
            title.configure(text="Station market")
            observed.configure(text="Dock and open the Commodity Market in Live Elite, then select Refresh.")
        else:
            _, ref = visit
            title.configure(text=f"{ref[3]}  ·  {ref[1]}")
            when = stamp(ref[0]).astimezone(timezone.utc)
            observed.configure(text=f"Local observation · {when:%Y-%m-%d %H:%M:%S} UTC · Market {ref[4]}")
            try:
                result = read_market(app.directory, ref)
                if current_visit(app) != visit:
                    raise ValueError("Changed visit")
                rows = result
                save.configure(state="normal")
                message.configure(text="Save exports every commodity. The search box only filters the table.")
            except (OSError, ValueError, RecursionError, OverflowError):
                message.configure(text="Waiting for a complete matching Market.json. Reopen the market, then select Refresh.")
        redraw()

    def save_all():
        expected, shown = visit, rows
        if not shown or not expected or current_visit(app) != expected:
            refresh()
            return
        ref = expected[1]
        suffix = stamp(ref[0]).astimezone(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
        path = filedialog.asksaveasfilename(parent=window, title="Save all station commodities",
            initialfile=f"Scout-Market-{ref[4]}-{suffix}.csv", defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path or not window.winfo_exists():
            return
        try:
            if (current_visit(app) != expected or read_market(app.directory, ref) != shown
                    or current_visit(app) != expected):
                raise ValueError("Market changed")
            save_csv(path, export_csv(ref, shown, classic.get()))
            message.configure(text=f"Saved {len(shown)} commodities with the original observation time.")
        except (OSError, ValueError, RecursionError, OverflowError):
            refresh()
            message.configure(text="Could not save. Verify the current market and choose a writable .csv file.")

    def watch():
        nonlocal retries
        if app.closed:
            window.destroy()
            return
        if current_visit(app) != visit:
            refresh()
        elif visit and not rows and retries > 0:
            # Elite can finish writing the file after the journal event.
            retries -= 1
            refresh(retry=True)
        window.after(1000, watch)

    ttk.Button(controls, text="Refresh", command=refresh).grid(row=0, column=4)
    ttk.Button(footer, text="Close", command=window.destroy).pack(side="right")
    save = ttk.Button(footer, text="Save all as CSV…", command=save_all)
    save.pack(side="right", padx=8)
    search.trace_add("write", redraw)
    tons.trace_add("write", redraw)
    refresh()
    window.after(1000, watch)
    return window
