"""Absolute, persistent verification of an explicitly bound ship wishlist.

No inferred roll counts, no imported/historical build credit, no game writes.
The original entry and target experimental remain intact so a newer qualified
observation can restore previously deducted work when fitted equipment changes.
"""
from engineer_progress import instant
from ship_engineering import symbol, ITEM_GROUP
from engineering_catalogue import DATA


def validate_bindings(bindings,entries):
    byid={e["id"]:e for e in entries}
    if not isinstance(bindings,dict) or len(bindings)>len(entries):raise ValueError("ship tracking")
    for key,b in bindings.items():
        e=byid.get(key)
        if (not e or e["kind"]!="ship" or e["quantity"]!=1 or not isinstance(b,dict)
                or set(b)!={"shipId","hull","slot","item","effect","at","credit","effectDone","matched"}):raise ValueError("ship tracking identity")
        if type(b["shipId"]) is not int or not 0<b["shipId"]<2**53 or any(not symbol(b[k]) or symbol(b[k])!=b[k] for k in ("hull","slot","item")):
            raise ValueError("ship tracking slot")
        if ITEM_GROUP.get(b["item"])!=e["equipment"] or instant(b["at"]) is None:raise ValueError("ship tracking module")
        effect=b["effect"]
        if effect is not None and (not isinstance(effect,str) or effect not in DATA["groups"][e["equipment"]]["experimentals"]):raise ValueError("ship tracking effect")
        if e["mods"] and e["mods"]!=[effect]:raise ValueError("ship tracking target")
        if (type(b["credit"]) is not int or not 0<=b["credit"]<=e["to"] or type(b["effectDone"]) is not bool or type(b["matched"]) is not bool
                or not b["matched"] and (b["credit"] or b["effectDone"]) or b["effectDone"] and effect is None):raise ValueError("ship tracking progress")
    # One fitted target per entry per plan, never duplicate a slot in the
    # same plan. Different saved plans may independently target that slot.
    seen=set()
    for b in bindings.values():
        key=(b["shipId"],b["slot"])
        if key in seen:raise ValueError("duplicate tracked slot")
        seen.add(key)
    return bindings


def observe_binding(binding,entry,current):
    """Return a replacement from absolute verified state, or the prior state.

    Last verified progress is retained while a different ship is active or
    continuity is unavailable. A newer exact ship observation can reopen work.
    """
    if (not isinstance(current,dict) or current.get("status")!="ready" or current.get("shipId")!=binding["shipId"]
            or current.get("hull")!=binding["hull"] or not isinstance(current.get("rows"),list)):return binding
    when=instant(current.get("timestamp"));prior=instant(binding["at"])
    if when is None or prior is None or when<prior:return binding
    row=next((r for r in current["rows"] if isinstance(r,dict) and r.get("slot")==binding["slot"]),None)
    matched=bool(row and row.get("item")==binding["item"] and row.get("group")==entry["equipment"] and not row.get("issue"))
    same=matched and row.get("blueprint")==entry["blueprint"] and type(row.get("grade")) is int and 1<=row["grade"]<=5
    credit=min(entry["to"],row["grade"] if type(row.get("quality")) in (int,float) and row["quality"]==1 else max(0,row["grade"]-1)) if same else 0
    effect_done=bool(same and binding["effect"] is not None and row.get("experimental")==binding["effect"])
    return {**binding,"at":current["timestamp"],"credit":credit,"effectDone":effect_done,"matched":matched}


def bind(entry,row,current):
    binding={"shipId":current["shipId"],"hull":current["hull"],"slot":row["slot"],"item":row["item"],
             "effect":row["experimental"],"at":current["timestamp"],"credit":0,"effectDone":False,"matched":False}
    binding=observe_binding(binding,entry,current)
    validate_bindings({entry["id"]:binding},[entry])
    # Ensure import's original credit and this independent binder agree.
    if binding["credit"]!=entry["from"] or ([binding["effect"]] if binding["effect"] and not binding["effectDone"] else [])!=entry["mods"]:
        raise ValueError("ship comparison changed")
    return binding


def effective_entry(entry,binding):
    if binding is None:return entry
    start=binding["credit"];mods=[binding["effect"]] if binding["effect"] and not binding["effectDone"] else []
    if start==entry["to"] and not mods:return None
    # Imported tracked entries use the standard roll budget. If a newer
    # observation loses prior credit, reconstruct all required earlier grades.
    return {**entry,"from":start,"rolls":[(entry["rolls"][g-1] or g) if start<g<=entry["to"] else 0 for g in range(1,6)],"mods":mods}


def effective_plan(plan):
    if plan is None:return None
    bindings=plan.get("tracking",{})
    entries=[e for entry in plan["entries"] if (e:=effective_entry(entry,bindings.get(entry["id"]))) is not None]
    return {**plan,"entries":entries,"tracking":{e["id"]:bindings[e["id"]] for e in entries if e["id"] in bindings}}


def reconcile(bindings,entries,current):
    """(replacement, material/progress changed) without additive deductions."""
    if not bindings:return bindings,False
    byid={e["id"]:e for e in entries};result={};changed=False
    for key,b in bindings.items():
        updated=observe_binding(b,byid[key],current);result[key]=updated
        changed|=any(updated[k]!=b[k] for k in ("credit","effectDone","matched"))
    return result,changed


def status(binding,current):
    live=(isinstance(current,dict) and current.get("status")=="ready" and current.get("shipId")==binding["shipId"]
          and current.get("hull")==binding["hull"] and current.get("timestamp")==binding["at"])
    return "live" if live else "last_verified"


def display_tracking(plan,current):
    """Compact local-only metadata; exact IDs/slots stay in private storage."""
    out={};bindings=plan.get("tracking",{}) if plan else {}
    for e in plan["entries"] if plan else []:
        b=bindings.get(e["id"])
        if b:
            out[e["id"]]={"grade":b["credit"],"effectDone":b["effectDone"],"effect":b["effect"],"matched":b["matched"],
                          "status":status(b,current),"at":b["at"],"complete":effective_entry(e,b) is None}
    return out


def review_needed(entry,binding):
    # A frozen route cannot safely add work that was already credited at the
    # moment of activation. Re-preview the editable wishlist if it reopens.
    return binding["credit"]<entry["from"] or bool(binding["effect"] and not binding["effectDone"] and not entry["mods"])
