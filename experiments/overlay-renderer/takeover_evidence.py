"""Internal navigation-only takeover evidence; does not hide legacy windows.

Hash only sanitized display data. The hash is a correspondence token over
the inherited local health channel, not authentication or a pixel proof.
"""
import hashlib
import hmac
import json
from frame_transport import sanitize

NAV_KEYS=("schema","connected","currentSystem","navigation","savedNavigation")

def nav_projection(frame):
    return {k:v for k,v in frame.items() if k in NAV_KEYS}

def signature(frame):
    return json.dumps(nav_projection(frame),sort_keys=True)

def proof_for(frame):
    clean=nav_projection(sanitize(frame))
    nav=clean.get("navigation",{})
    # Limit first takeover candidate to a verified, active route. Keep
    # legacy standby, arrival, saved manifests and refuelling cues intact.
    if (clean.get("connected") is not True or nav.get("active") is not True
            or nav.get("refuelPending") is True or clean.get("savedNavigation")
            or not clean.get("currentSystem") or not nav.get("nextSystem")
            or not nav.get("destination") or type(nav.get("remainingTargets")) is not int):
        return None
    return hashlib.sha256(signature(clean).encode("utf-8")).hexdigest()

def eligible_navigation(*,opt_in,locked,legacy_visible,profile_matches,
                        capturing,healthy,row,frame):
    """Return only a candidate legacy ID, never a visibility mutation."""
    if (opt_in is not True or locked is not True or legacy_visible is not True
            or profile_matches is not True or capturing is not False
            or healthy is not True or not isinstance(row,dict)
            or row.get("loaded") is not True or row.get("pending") is not False
            or row.get("visible") is not True or row.get("verified") is not True):
        return frozenset()
    try: expected=proof_for(frame)
    except (TypeError,ValueError,OverflowError,RecursionError): return frozenset()
    observed=row.get("proof")
    if expected and isinstance(observed,str) and observed.isascii() and hmac.compare_digest(expected,observed):
        return frozenset(("navcourse",))
    return frozenset()
