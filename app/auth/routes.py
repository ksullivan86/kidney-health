"""``/api/auth/*``: status, first-run setup, sign-in, sign-out, registration, reset links, re-auth.

Public routes (no session needed): ``GET /status``, ``POST /login``, ``/setup``, ``/register`` and
``/reset`` (note 07 §4.10). ``/logout`` and ``/reauth`` need a signed-in person. In proxy mode the
password routes (login, register, reset, reauth) answer 404 (§9 N2); with ``AUTH_MODE=none`` so do
setup and registration. Every unsafe request also needs ``X-Requested-With: kidney-health``
(login CSRF; :class:`app.security.CsrfMiddleware`).
"""
from __future__ import annotations

import logging
import sqlite3
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from .. import brand, settings_registry
from ..audit import audit
from ..db import get_db
from . import api_tokens, clock, oidc_api, passkeys, passwords, sessions, tokens, totp
from .accounts import (
    PasswordRejected,
    check_local_username,
    check_new_password,
    claim_first_admin,
    create_user,
    hash_password,
    insecure_http_allowed,
    lock_account,
    password_problem,
    require_secure_enough,
    set_password,
    touch_login,
    username_taken,
    verify_password,
)
from .context import AuthContext, auth_context, plain_http, request_ip
from .deps import CurrentUser, ensure_setup_done, identify
from .errors import ApiProblem, busy, too_many
from .models import (
    USER_COLUMNS,
    clean_display,
    find_local_user,
    load_user,
    me_dict,
    normalize_username,
    setup_required,
    user_row,
    valid_local_username,
)
from .policy import MAX_LENGTH
from .proxy import trusted_subject
from .schemas import LinkInfoBody, LoginBody, ReauthBody, RegisterBody, ResetBody, SetupBody
from .throttle import HARD_STOP, REAUTH_MAX_FAILURES, ip_key

log = logging.getLogger(f"{brand.LOGGER_NAME}.auth")
router = APIRouter(prefix="/api/auth", tags=["auth"])

LOGIN_FAILED = "Username or password is incorrect"
CODE_NEEDED = "Enter the 6-digit code from your authenticator app."
CODE_WRONG = "That code is not right. Check that the time on your phone is set automatically, or type a recovery code."
LINK_INVALID = "This link is not valid any more. Ask your admin for a new one."
SETUP_CODE_INVALID = (
    "The setup code is wrong or has expired. Restart the server, or run python -m app.admin setup-code, for a new one."
)


def _only_modes(ctx: AuthContext, *modes: str) -> None:
    if ctx.settings.auth_mode not in modes:
        raise HTTPException(status_code=404, detail="Not Found")


def _ip_gate(ctx: AuthContext, ip: str | None) -> None:
    wait = ctx.throttle.ip_wait(ip)
    if wait:
        raise too_many(wait)


def start_session(request: Request, response: Response, conn: sqlite3.Connection, ctx: AuthContext, user_id: int,
                  signed_in_with: str | None = None) -> None:
    """New session (never reusing a pre-login cookie), session + device cookies, last_login_at. ``signed_in_with="oidc"`` marks a
    session the sign-in provider started (design note 24 §9)."""
    s = ctx.settings
    old = sessions.lookup(conn, sessions.read_token(request))  # no commit: stays in the caller's transaction
    if old is not None:
        sessions.revoke(conn, old.id, old.user_id)
    token, info = sessions.create_session(
        conn,
        user_id,
        max_days=s.session_max_days,
        user_agent=request.headers.get("user-agent"),
        ip=request_ip(request),
        signed_in_with=signed_in_with,
    )
    request.state.auth_session = info
    sessions.set_cookie(response, request, token, max_days=s.session_max_days)
    ctx.throttle.set_device_cookie(response, request, user_id)
    touch_login(conn, user_id)


def _reset_notice(conn: sqlite3.Connection, user_id: int) -> str | None:
    """N12: tell the person when a reset link from an admin changed their password since their own
    last sign-in. Redeeming a link signs its holder in without a ``login.succeeded`` event, so the
    newest such event is the person's own last password sign-in; the notice shows once."""
    target = str(int(user_id))
    last = conn.execute(
        "SELECT MAX(id) FROM audit_log WHERE action = 'login.succeeded' AND target_type = 'user' AND target_id = ?", (target,)
    ).fetchone()[0]
    row = conn.execute(
        """SELECT at FROM audit_log WHERE action = 'user.password_changed' AND target_type = 'user' AND target_id = ?
             AND details_json LIKE '%"via":"admin_reset_link"%' AND id > ? ORDER BY id DESC LIMIT 1""",
        (target, int(last or 0)),
    ).fetchone()
    if row is None:
        return None
    return f"Your password was reset with a link from an admin on {row['at'][:10]}."


# --------------------------------------------------------------------------- #
# Status
# --------------------------------------------------------------------------- #


@router.get("/status")
def auth_status(request: Request, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    ctx = auth_context(request)
    s = ctx.settings
    mode = s.auth_mode
    needs = mode != "none" and setup_required(conn)
    user = None
    if not needs:
        try:
            found = identify(request, conn)
        except ApiProblem:
            found = None
        if found is not None and found.is_active:
            user = me_dict(found)
    registration = "disabled" if mode != "local" else str(ctx.store.get(conn, "registration.mode"))
    insecure = plain_http(request)
    return {
        "setup_required": needs,
        "auth_mode": mode,
        "registration": registration,
        "insecure_http": insecure,
        "https_required": bool(insecure and not insecure_http_allowed(conn, s)),
        "password_min_length": s.password_min_length,
        "password_max_length": MAX_LENGTH,
        "instance_name": str(ctx.store.get(conn, "instance.name")),
        "user": user,
        "logout_url": s.proxy_logout_url if mode == "proxy" else None,
        # AUTH_MODE=none: the UI shows a red banner ("No sign-in: anyone who can open this page can see
        # and change this data").
        "no_login": mode == "none",
        # Whether the sign-in page offers "Sign in with a passkey" (note 18 §6): local mode on an address with a name.
        "passkeys": mode == "local" and not _passkeys_need_a_name(request, s),
        # Sign-in with a provider (design note 24 §7): whether the sign-in page shows its button, and the button's words.
        "oidc": _oidc_status(request, conn),
        # Password reset by email (design note 34): whether the sign-in page offers "Forgot your password?".
        "email_reset": _email_reset_on(request),
    }


def _email_reset_on(request: Request) -> bool:
    from .email_api import server_on

    return server_on(request)


def _oidc_status(request: Request, conn: sqlite3.Connection) -> dict[str, Any]:
    from .oidc_api import status_view

    return status_view(request, conn)


def _passkeys_need_a_name(request: Request, settings: Any) -> bool:
    from .context import public_base
    from .passkeys import host_is_ip, rp_id_and_origin

    return host_is_ip(rp_id_and_origin(public_base(request, settings))[0])


# --------------------------------------------------------------------------- #
# Sign-in and sign-out
# --------------------------------------------------------------------------- #


def _login_checks(request: Request, conn: sqlite3.Connection, ctx: AuthContext, username: str, ip: str | None) -> tuple[Any, str | None, bytes]:
    """The cheap checks before a sign-in may spend a slot of the instance-wide budget and a hash.

    Every refusal here counts toward the address's per-IP failures, so one client cannot keep the
    shared budget empty with requests that never reach the password check (note 07 §9 N3 a)."""
    ensure_setup_done(conn, ctx)
    th = ctx.throttle
    _ip_gate(ctx, ip)
    wait = th.ip_attempt(ip)
    if wait:
        th.ip_failure(ip)
        raise too_many(wait)
    try:
        require_secure_enough(conn, ctx.settings, request)
    except ApiProblem:
        th.ip_failure(ip)
        raise
    norm = normalize_username(username)
    row = find_local_user(conn, norm) if valid_local_username(norm) else None
    device = th.device_nonce(th.read_device_cookie(request), int(row["id"])) if row is not None else None
    mac = th.name_mac(norm)
    if device is None:
        wait = th.username_wait(conn, mac)
        if wait:
            th.ip_failure(ip)
            raise too_many(wait)
    return row, device, mac


def _login_failed(conn: sqlite3.Connection, ctx: AuthContext, row: Any, device: str | None, mac: bytes, ip: str | None,
                  **details: Any) -> None:
    th = ctx.throttle
    th.ip_failure(ip)
    if device is not None:
        th.device_failure(device)
    else:
        count = th.record_failure(conn, mac)
        if row is not None and row["status"] == "active" and count >= HARD_STOP:
            lock_account(conn, int(row["id"]), ip=ip)
    if row is not None:
        audit(conn, None, "login.failed", "user", int(row["id"]), ip=ip, **details)
    conn.commit()


def _second_step(conn: sqlite3.Connection, ctx: AuthContext, row: Any, device: str | None, mac: bytes, ip: str | None,
                 code: str) -> str | None:
    """After the right password: the code check of a person with two-step sign-in on (note 17 §5). None for everyone else,
    and for an app code; for a recovery code, the notice saying how many are left. A missing code is a 401 that is not
    counted (the client asks for it and sends the password again); a wrong one is counted like a wrong password."""
    user_id = int(row["id"])
    factor = totp.load(conn, ctx.require_keyring(), user_id)
    if factor is None or not factor.enabled:
        return None
    if not totp.clean_code(code):
        raise ApiProblem(401, CODE_NEEDED, totp_required=True, field="code")
    used = totp.check(conn, factor, code)
    if used is None:
        _login_failed(conn, ctx, row, device, mac, ip, via="code")
        raise ApiProblem(401, CODE_WRONG, totp_required=True, field="code")
    if used == "recovery":
        left = totp.recovery_codes_left(conn, user_id)
        audit(conn, user_id, "totp.recovery_code_used", "user", user_id, ip=ip, left=left)
        if left == 0:
            return "You used your last recovery code. Make new ones in Settings → Account → Two-step sign-in."
        return f"You signed in with a recovery code. {left} {'is' if left == 1 else 'are'} left."
    return None


def _login_succeeded(request: Request, response: Response, conn: sqlite3.Connection, ctx: AuthContext, row: Any,
                     device: str | None, mac: bytes, ip: str | None, password: str, stored: str, code: str = "") -> dict[str, Any]:
    th = ctx.throttle
    user_id = int(row["id"])
    second = _second_step(conn, ctx, row, device, mac, ip, code)
    if device is not None:
        th.device_success(device)
    th.forget(conn, mac)
    if passwords.needs_rehash(stored):
        set_password(conn, user_id, hash_password(password), must_change=bool(row["must_change_password"]))
    notice = " ".join(n for n in (_reset_notice(conn, user_id), second) if n) or None
    start_session(request, response, conn, ctx, user_id)
    audit(conn, user_id, "login.succeeded", "user", user_id, ip=ip)
    conn.commit()
    user = load_user(conn, user_id)
    return {"user": me_dict(user), "notice": notice}


PROVIDER_ONLY_SIGNIN = ("This server signs people in with a sign-in provider only, not with a password. Use the button for your "
                 "provider below.")
PROVIDER_ONLY_SIGNUP = ("This server makes accounts with a sign-in provider only. Use the button for your provider below: no "
                        "password to choose.")


def _oidc_only(request: Request) -> bool:
    return oidc_api.only(request)


def _typed_sign_in_allowed(conn: sqlite3.Connection, username: str) -> bool:
    """With ``OIDC_ONLY`` (design note 24 §13) only a test account may sign in with a password: the test accounts are switched
    on separately, never admins, and have no provider. The answer is the same for an unknown name and a real account."""
    norm = normalize_username(username)
    row = find_local_user(conn, norm) if valid_local_username(norm) else None
    return row is not None and bool(row["is_test_account"])


@router.post("/login")
async def login(body: LoginBody, request: Request, response: Response, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Sign in. Database work runs in worker threads; the two waits (a slot of the instance-wide budget,
    then a hashing slot, up to 5 s each) are awaited on the event loop, so a flood of sign-ins holds no
    worker thread and every other route keeps answering. With ``OIDC_ONLY`` only a test account may use a password (403
    ``oidc_only`` for everyone else, before any work)."""
    ctx = auth_context(request)
    _only_modes(ctx, "local")
    if _oidc_only(request) and not await run_in_threadpool(_typed_sign_in_allowed, conn, body.username):
        raise ApiProblem(403, PROVIDER_ONLY_SIGNIN, oidc_only=True)
    ip = request_ip(request)
    row, device, mac = await run_in_threadpool(_login_checks, request, conn, ctx, body.username, ip)

    # Exactly one hash per attempt, whatever the account's state (§9 N9).
    usable = row is not None and row["status"] == "active" and bool(row["password_hash"])
    stored = row["password_hash"] if usable else await run_in_threadpool(passwords.dummy_hash)
    if not await ctx.throttle.global_acquire_async():
        raise busy()
    password = body.password.get_secret_value()
    try:
        ok = await passwords.verify_password_async(password, stored) and usable
    except passwords.HashBusy:
        raise busy() from None

    if not ok:
        await run_in_threadpool(_login_failed, conn, ctx, row, device, mac, ip)
        raise ApiProblem(401, LOGIN_FAILED)
    code = body.code.get_secret_value() if body.code is not None else ""
    return await run_in_threadpool(_login_succeeded, request, response, conn, ctx, row, device, mac, ip, password, stored, code)


@router.post("/logout")
def logout(request: Request, response: Response, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    ctx = auth_context(request)
    info = getattr(request.state, "auth_session", None)
    if info is not None:
        sessions.revoke(conn, info.id, user.id)
        conn.commit()
    sessions.clear_cookies(response, request)
    # The client warns about unsynced offline entries before calling this (note 02).
    response.headers["Clear-Site-Data"] = '"cache", "storage"'
    out: dict[str, Any] = {"ok": True}
    if ctx.settings.auth_mode == "proxy" and ctx.settings.proxy_logout_url:
        out["redirect"] = ctx.settings.proxy_logout_url
    return out


# --------------------------------------------------------------------------- #
# First-run setup
# --------------------------------------------------------------------------- #


@router.post("/setup")
def setup(body: SetupBody, request: Request, response: Response, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    ctx = auth_context(request)
    _only_modes(ctx, "local", "proxy")
    s = ctx.settings
    if not setup_required(conn):
        raise ApiProblem(409, "Setup is already complete")
    ip = request_ip(request)
    _ip_gate(ctx, ip)
    if s.auth_mode == "local":
        require_secure_enough(conn, s, request)
    token_id = tokens.check_setup_code(conn, body.code.get_secret_value())
    if token_id is None:
        ctx.throttle.ip_failure(ip)
        raise ApiProblem(400, SETUP_CODE_INVALID, field="code")
    if s.auth_mode == "local":
        typed, norm = check_local_username(body.username)
        if body.password is None:
            raise ApiProblem(400, "password: choose a password", field="password")
        display = clean_display(body.display_name)
        password = body.password.get_secret_value()
        try:
            check_new_password(ctx, conn, password, username=typed, display_name=display)
        except PasswordRejected as exc:
            raise password_problem(exc) from None
        password_hash = hash_password(password)
    else:
        subject = trusted_subject(request, ctx)
        if subject is None:
            raise ApiProblem(400, "Open this page through your sign-in proxy so the server knows who you are.")
    # Take the single-use code first (this write holds the database lock), so two people racing
    # with the same code cannot both become the first admin.
    if not tokens.mark_used(conn, token_id) or not setup_required(conn):
        conn.rollback()
        raise ApiProblem(409, "Setup is already complete")

    if s.auth_mode == "proxy":
        norm = normalize_username(subject)
        display = clean_display(body.display_name) or subject
        user_id = claim_first_admin(
            conn, username=subject, username_norm=norm, display_name=display, auth_source="proxy", external_subject=subject
        )
    else:
        user_id = claim_first_admin(conn, username=typed, username_norm=norm, display_name=display, password_hash=password_hash)
    if body.off_enabled is not None and "food.off_enabled" in settings_registry.REGISTRY:
        try:
            ctx.store.set_instance(conn, "food.off_enabled", bool(body.off_enabled), updated_by=user_id)
        except Exception:  # locked by env or not editable: the env value wins
            pass
    audit(conn, user_id, "setup.completed", "user", user_id, ip=ip, auth_source=s.auth_mode)
    if s.auth_mode == "local":
        start_session(request, response, conn, ctx, user_id)
    conn.commit()
    ctx.setup_complete = True
    _sync_test_accounts(conn, ctx)
    return {"user": me_dict(load_user(conn, user_id))}


def _sync_test_accounts(conn: sqlite3.Connection, ctx: AuthContext) -> None:
    """Make the test accounts now that the first admin exists, when TEST_ACCOUNT_ENABLED is on (design note 26)."""
    from .. import test_accounts

    try:
        test_accounts.sync(conn, ctx.settings, ctx.store)
    except Exception:  # never fails the setup; the reason is logged
        conn.rollback()
        log.exception("test accounts: could not be made after the first-run setup")


# --------------------------------------------------------------------------- #
# Registration and reset links
# --------------------------------------------------------------------------- #


@router.post("/register", status_code=201)
def register(body: RegisterBody, request: Request, response: Response, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    ctx = auth_context(request)
    _only_modes(ctx, "local")
    if _oidc_only(request):  # accounts come from the provider (an invite redeemed with it, or its sign-up), note 24 §13
        raise ApiProblem(403, PROVIDER_ONLY_SIGNUP, oidc_only=True)
    ensure_setup_done(conn, ctx)
    s = ctx.settings
    ip = request_ip(request)
    _ip_gate(ctx, ip)
    mode = str(ctx.store.get(conn, "registration.mode"))
    invite = None
    if body.token is not None and body.token.get_secret_value():
        invite = tokens.find_token(conn, body.token.get_secret_value(), tokens.INVITE)
        if invite is None:
            ctx.throttle.ip_failure(ip)
            raise ApiProblem(400, "This invite link is not valid any more. Ask your admin for a new one.", field="token")
    if mode == "closed":
        raise ApiProblem(403, "Registration is closed on this server. Ask your admin to create an account for you.")
    if mode == "invite" and invite is None:
        raise ApiProblem(403, "You need an invite link from your admin to create an account here.")
    if invite is None:  # open registration: HTTPS always, 3 per address per hour
        if plain_http(request):
            raise ApiProblem(400, "HTTPS required to register on this server. See docs/https.md.", https_required=True)
        ctx.limits.take("register", ip_key(ip))  # an IPv6 client counts per /64
    require_secure_enough(conn, s, request, adding_account=True)

    typed, norm = check_local_username(body.username)
    if username_taken(conn, norm):
        raise ApiProblem(409, "That username is taken. Choose another one.", field="username")
    display = clean_display(body.display_name)
    password = body.password.get_secret_value()
    try:
        check_new_password(ctx, conn, password, username=typed, display_name=display)
    except PasswordRejected as exc:
        raise password_problem(exc) from None
    role = invite["role"] if invite is not None and invite["role"] else "user"
    user_id = create_user(conn, username=typed, username_norm=norm, display_name=display, role=role, password_hash=hash_password(password))
    if invite is not None and not tokens.mark_used(conn, invite["id"]):
        conn.rollback()
        raise ApiProblem(400, "This invite link was just used. Ask your admin for a new one.", field="token")
    audit(conn, user_id, "user.registered", "user", user_id, ip=ip, via="invite" if invite is not None else "open",
          invite_id=invite["id"] if invite is not None else None, role=role)
    start_session(request, response, conn, ctx, user_id)
    conn.commit()
    return {"user": me_dict(load_user(conn, user_id))}


def _reset_target(conn: sqlite3.Connection, ctx: AuthContext, raw_token: str, ip: str | None) -> tuple[sqlite3.Row, sqlite3.Row]:
    """The open reset/setup token and its account, or a 400 that counts as a per-IP failure."""
    token = tokens.find_token(conn, raw_token, tokens.RESET)
    row = user_row(conn, int(token["user_id"])) if token is not None and token["user_id"] is not None else None
    if token is None or row is None or row["status"] == "disabled" or row["auth_source"] != "local":
        ctx.throttle.ip_failure(ip)
        raise ApiProblem(400, LINK_INVALID, field="token")
    return token, row


@router.post("/reset/info")
def reset_info(body: LinkInfoBody, request: Request, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Whose account a reset or account-setup link is for, so the page can show the username: when an
    admin created the account, the person holding the link has never seen it. It tells the holder
    nothing the link does not already give them (it can set the password and sign in)."""
    ctx = auth_context(request)
    _only_modes(ctx, "local")
    ensure_setup_done(conn, ctx)
    ip = request_ip(request)
    _ip_gate(ctx, ip)
    token, row = _reset_target(conn, ctx, body.token.get_secret_value(), ip)
    return {
        "username": row["username"],
        "display_name": row["display_name"] or "",
        "new_account": row["status"] == "pending_setup",
        "expires_at": token["expires_at"],
    }


@router.post("/reset")
def reset(body: ResetBody, request: Request, response: Response, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    ctx = auth_context(request)
    _only_modes(ctx, "local")
    ensure_setup_done(conn, ctx)
    s = ctx.settings
    ip = request_ip(request)
    _ip_gate(ctx, ip)
    token, row = _reset_target(conn, ctx, body.token.get_secret_value(), ip)
    require_secure_enough(conn, s, request, adding_account=row["status"] != "active")
    password = body.password.get_secret_value()
    try:
        check_new_password(ctx, conn, password, username=row["username"], display_name=row["display_name"] or "")
    except PasswordRejected as exc:
        raise password_problem(exc) from None
    user_id = int(row["id"])
    password_hash = hash_password(password)
    # Claim the single-use link first (this write takes the database lock), so two requests racing
    # with the same link cannot both set a password and sign in.
    if not tokens.mark_used(conn, token["id"]):
        conn.rollback()
        raise ApiProblem(400, LINK_INVALID, field="token")
    set_password(conn, user_id, password_hash)
    conn.execute("UPDATE users SET status = 'active' WHERE id = ? AND status IN ('locked', 'pending_setup')", (user_id,))
    sessions.revoke_user_sessions(conn, user_id)
    tokens.void_reset_links(conn, user_id)  # any other open link for this account
    api_tokens.revoke_all(conn, user_id, reason="password_reset", actor_id=user_id, ip=ip)
    ctx.throttle.forget(conn, ctx.throttle.name_mac(row["username_norm"]))
    if row["status"] == "pending_setup":
        via = "account_setup"  # a new account created by an admin: the first password, not a reset
    elif token["note"] == "email":
        via = "email_link"  # asked for with "Forgot your password?" and sent to the confirmed address (design note 34)
    elif token["created_by"] is not None and int(token["created_by"]) != user_id:
        via = "admin_reset_link"
    else:
        via = "reset_link"
    audit(conn, user_id, "user.password_changed", "user", user_id, ip=ip, via=via, issued_by=token["created_by"])
    # A reset link is how an account comes back after someone else got in: a passkey or a provider link they added must
    # not outlive it. The new password is then the way in. With OIDC_ONLY a password cannot sign in, so the links stay
    # there (removing them would lock the person out); an admin removes a taken-over link in People (note 24 §13.2).
    removed = passkeys.remove_all(conn, user_id)
    if removed:
        audit(conn, user_id, "passkey.removed", "user", user_id, ip=ip, via=via, count=removed)
    unlinked = 0 if _oidc_only(request) else oidc_api.remove_all(conn, user_id)
    if unlinked:
        audit(conn, user_id, "oidc.unlinked", "user", user_id, ip=ip, via=via, count=unlinked)
    if totp.is_enabled(conn, user_id):
        # A link must not skip the second step (note 17 §5): the person signs in with the new password and a code.
        conn.commit()
        return {"user": None, "totp_required": True}
    start_session(request, response, conn, ctx, user_id)
    conn.commit()
    return {"user": me_dict(load_user(conn, user_id))}


# --------------------------------------------------------------------------- #
# Re-authentication ("sudo" window)
# --------------------------------------------------------------------------- #


@router.post("/reauth")
def reauth(body: ReauthBody, request: Request, response: Response, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    ctx = auth_context(request)
    _only_modes(ctx, "local")
    th = ctx.throttle
    ip = request_ip(request)
    _ip_gate(ctx, ip)
    info = request.state.auth_session
    row = conn.execute(f"SELECT {USER_COLUMNS} FROM users WHERE id = ?", (user.id,)).fetchone()
    mac = th.name_mac(row["username_norm"])
    wait = th.username_wait(conn, mac)
    if wait:
        raise too_many(wait)
    if not verify_password(body.password.get_secret_value(), row["password_hash"]):
        th.ip_failure(ip)
        count = th.record_failure(conn, mac)
        failures = th.reauth_failure(info.id)
        audit(conn, user.id, "login.failed", "user", user.id, ip=ip, via="reauth")
        if count >= HARD_STOP:
            lock_account(conn, user.id, ip=ip)
        if failures >= REAUTH_MAX_FAILURES:
            sessions.revoke(conn, info.id, user.id)
            audit(conn, user.id, "session.revoked_reauth", "user", user.id, ip=ip)
            conn.commit()
            th.reauth_reset(info.id)
            raise ApiProblem(401, "Signed out after too many wrong passwords. Sign in again.")
        conn.commit()
        raise ApiProblem(403, "That password is not right.", field="password")
    th.reauth_reset(info.id)
    th.forget(conn, mac)
    at = sessions.mark_reauth(conn, info.id, user.id)
    conn.commit()
    until = clock.parse(at) + timedelta(minutes=ctx.settings.reauth_minutes)
    return {"ok": True, "reauth_until": clock.iso(until)}

