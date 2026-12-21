"""A person's own choice of the server's local or cloud AI, per feature (design note 32; docs/ai.md "Choosing the server's local
or cloud AI yourself").

A choice counts when the person may choose and has chosen. Both are read from the database on every request, never from the page:

1. an admin may always choose: they already set every feature's route for everyone (owner, 2026-12-18: one Auto | Local | Cloud
   switch, as in Kitchen Wall). Anyone else may choose while the server switch ``ai.person_route_choice``
   (``AI_PERSON_ROUTE_CHOICE_ENABLED``) is on, which it is by default (owner, 2026-12-18: "any user should be able to pick what AI
   they use"). The old per-person tick ``users.can_choose_ai`` (schema step 33) is no longer read;
2. the person's setting ``ai.route_choice``: ``default``, ``local`` or ``cloud`` for each of :data:`FEATURES`.

When the switch goes, the stored choices are kept and ignored (decision 5 of the note): from the next request the
person is back on the admin's routes. :func:`app.ai.routing.resolve_feature` reads :func:`choice_for`; everything else it does
(``off`` for everyone, lab report photos local-only, a person's own provider first, consent, the privacy filter) is unchanged.
"""
from __future__ import annotations

import sqlite3
from typing import Any, Mapping

from ..audit import audit
from ..settings_store import SettingsStore

SWITCH = "ai.person_route_choice"
SETTING = "ai.route_choice"
# The features a person may choose for: every routed feature except the local-only lab report photos (routing.LOCAL_ONLY), which are
# never offered, never stored (the setting has no field for them) and never read here.
FEATURES: tuple[str, ...] = ("photos", "meal_ideas", "describe", "chat", "recipes")
CHOICES: tuple[str, ...] = ("default", "local", "cloud", "local_then_cloud")
# Both of the server's AIs, the local one first (owner, 2026-12-21): the cloud AI only when the local one cannot answer.
BOTH = "local_then_cloud"
ROLES: tuple[str, ...] = ("local", "cloud")

NOT_ALLOWED = "Your admin has turned off choosing which of the server's AIs you use."
ALLOW = "ai.route_allow"


def allowed_roles(conn: sqlite3.Connection, store: SettingsStore, feature: str) -> tuple[str, ...]:
    """The server's AIs ``feature`` may use at all (``ai.route_allow``, owner 2026-12-20): ``("local", "cloud")``, ``("local",)``
    or ``("cloud",)``. Lab report photos have no field here: they are local-only by their own rule (routing.LOCAL_ONLY)."""
    if feature not in FEATURES:
        return ("local",)
    value = store.get(conn, ALLOW)
    data = value.model_dump() if hasattr(value, "model_dump") else dict(value or {})
    allow = str(data.get(feature) or "both")
    return ROLES if allow == "both" else (allow,) if allow in ROLES else ROLES


def has_privilege(conn: sqlite3.Connection, user_id: int) -> bool:
    """The old per-person tick (``users.can_choose_ai``), kept for the admin API. :func:`allowed` no longer reads it."""
    try:
        row = conn.execute("SELECT can_choose_ai FROM users WHERE id = ?", (int(user_id),)).fetchone()
    except sqlite3.OperationalError:  # below schema step 33
        return False
    return bool(row is not None and row["can_choose_ai"])


def is_admin(conn: sqlite3.Connection, user_id: int) -> bool:
    """The person is an active admin now (read from the database, so a demotion counts from the next request)."""
    row = conn.execute("SELECT role, status FROM users WHERE id = ?", (int(user_id),)).fetchone()
    return bool(row is not None and row["role"] == "admin" and row["status"] == "active")


def allowed(conn: sqlite3.Connection, store: SettingsStore, user_id: int) -> bool:
    """An admin, or anyone while the server switch is on (the default)."""
    return is_admin(conn, user_id) or bool(store.get(conn, SWITCH))


def stored(conn: sqlite3.Connection, store: SettingsStore, user_id: int) -> dict[str, str]:
    """What the person chose, as stored (``default`` for every feature they never chose)."""
    value = store.get(conn, SETTING, user_id)
    data = value.model_dump() if hasattr(value, "model_dump") else dict(value or {})
    return {f: str(data.get(f) or "default") for f in FEATURES}


def choice_for(conn: sqlite3.Connection, store: SettingsStore, user_id: int, feature: str) -> str | None:
    """``local``, ``cloud`` or ``local_then_cloud`` when the person's choice counts for ``feature`` now, else None (the admin's
    route applies)."""
    if feature not in FEATURES or not allowed(conn, store, user_id):
        return None
    choice = stored(conn, store, user_id)[feature]
    roles = allowed_roles(conn, store, feature)
    if choice == BOTH:  # both picked, but the admin now allows only one: that one
        return BOTH if set(roles) == set(ROLES) else roles[0]
    # A choice the admin no longer allows is kept and ignored: the person is back on Auto for that feature.
    return choice if choice in roles else None


def write(conn: sqlite3.Connection, store: SettingsStore, user_id: int, changes: Mapping[str, str], *, ip: str | None) -> list[tuple[str, str, str]]:
    """Save the changed features (no commit) and record each change in the person's activity list. Returns ``(feature, old, new)``.
    The caller has checked :func:`allowed` and what each choice may be."""
    before = stored(conn, store, user_id)
    after = {**before, **{f: str(v) for f, v in changes.items()}}
    store.set_user(conn, user_id, SETTING, after)
    changed = [(f, before[f], after[f]) for f in FEATURES if before[f] != after[f]]
    for feature, old, new in changed:
        audit(conn, user_id, "ai.route_choice_changed", None, None, ip=ip, feature=feature, old=old, new=new)
    return changed


def view(conn: sqlite3.Connection, store: SettingsStore, user_id: int, *, roles: Mapping[str, Any], admin_routes: Mapping[str, str],
         own: bool) -> dict[str, Any] | None:
    """``GET /api/me/ai`` → ``route_choice``: None unless the person may choose now. ``roles`` maps ``local``/``cloud`` to
    ``{label, host}`` or None (only the AI that exists is offered); ``admin_routes`` is the admin's route per feature (a feature
    that is ``off`` is off for everyone and has no choice); ``own``: the person uses their own provider, which wins."""
    if not allowed(conn, store, user_id):
        return None
    from .routing import LABEL  # routing imports this module

    choices = stored(conn, store, user_id)
    return {
        "choices": choices,
        "features": [{"feature": f, "label": LABEL[f], "choice": choices[f], "admin_off": admin_routes.get(f) == "off",
                      "allowed": list(allowed_roles(conn, store, f)), "auto": auto_role(admin_routes.get(f), allowed_roles(conn, store, f))}
                     for f in FEATURES],
        "local": roles.get("local"),
        "cloud": roles.get("cloud"),
        "own_wins": own,
    }


def auto_role(route: str | None, allowed: tuple[str, ...]) -> str | None:
    """What Auto means for a feature, in a word the screens can show: ``local``, ``cloud``, ``local_then_cloud``, ``any`` (as
    before routing) or None (off). An admin route that uses an AI the feature no longer allows falls back to the allowed one."""
    route = str(route or "off")
    if route == "off":
        return None
    if route == "any":
        return "any"
    if route == "local_then_cloud":
        return route if set(allowed) == set(ROLES) else allowed[0]
    return route if route in allowed else allowed[0]
