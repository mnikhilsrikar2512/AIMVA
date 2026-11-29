"""Turn a supplier's refusal into one plain sentence for the owner (owner, 2026-11-29: no raw error text on screen).

The full reply stays in the server log for whoever has to debug it."""
import logging

from fastapi import HTTPException

log = logging.getLogger("aimva.providers")


def _message(r) -> str:
    try:
        d = r.json()
    except ValueError:
        return ""
    if isinstance(d, dict):
        e = d.get("error")
        if isinstance(e, dict):
            return str(e.get("message") or e.get("error_user_msg") or "")
        if isinstance(e, str):
            return d.get("error_description") or e
        if isinstance(d.get("errors"), list) and d["errors"] and isinstance(d["errors"][0], dict):
            return str(d["errors"][0].get("message") or "")
        return str(d.get("message") or d.get("detail") or "")
    return ""


def refused(service: str, r, what: str = "that") -> HTTPException:
    """502 with a readable reason: '<service> didn't accept <what>: <their one-line reason>'."""
    log.warning("%s refused (%s): %s", service, getattr(r, "status_code", "?"), (getattr(r, "text", "") or "")[:500])
    reason = " ".join(_message(r).split())[:160].rstrip(".")
    if getattr(r, "status_code", 0) in (401, 403):
        return HTTPException(502, f"{service} didn't accept AIMVA's sign-in. Reconnect {service} in Settings and try again.")
    return HTTPException(502, f"{service} didn't accept {what}" + (f": {reason}." if reason else ". Please try again in a minute."))
