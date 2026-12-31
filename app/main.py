"""FastAPI application factory.

``uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers`` serves the API and the
static frontend (``X-Forwarded-*`` are handled by :mod:`app.security` from ``TRUSTED_PROXIES``,
so uvicorn must not apply them too). Tests call :func:`create_app` with their own
:class:`Settings`.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import sqlite3
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import Depends, FastAPI
from fastapi.exceptions import RequestValidationError

from . import brand, carb_marks
from . import auth, crypto, foods, log as log_router, mail, meals, profile, pwa, security
from . import earlier_targets  # lost daily targets, from the server's own database copies
from . import making  # schema step 40: /api/meals/{id}/photo and /make-order (design note 40, Make it)
from . import pantry  # schema step 41: /api/pantry (design note 41)
from . import pantry_photos  # schema step 69: photos of pantry items (design note 63)
from . import pantry_links  # /api/pantry/links: Grocy and Tandoor (design note 41 §5)
from . import batches  # schema step 42: /api/batches (design note 43, Cook a batch)
from . import cooks  # schema step 61: /api/cooks (design note 57, Cook together)
from . import preps  # schema step 60: /api/preps (design note 56, Meal prep)
from . import household  # schema step 43: /api/household, a shared pantry and batches (design note 44 §2.1)
from . import food_checks  # /api/foods/checks, Open Food Facts foods the person checked against the label
from . import off_send  # /api/foods/off, a label sent to Open Food Facts by hand (design note 62)
from . import meal_offers  # schema step 68: /api/household/meal-offers, someone else is eating this too (design note 61)
from . import household_plan  # schema step 44: /api/household/plan, the household's meal plan (design note 44)
from . import household_asks  # schema step 74: invites into a household by user name (design note 68)
from . import homes  # schema step 48: /api/household/homes, a pantry in each location (design note 47)
from . import menu  # schema step 62: whose recipes are on the household's menu (design note 44 §7)
from . import kitchen  # schema step 45: the household's Kitchen Wall, its tokens and /push/v1/kitchen/ (design note 44 §3)
from . import recipe_apps  # /api/recipe-apps: recipes from Mealie, Tandoor, KitchenOwl, Grocy (design note 42)
from . import labs  # M2 targets: /api/labs
from . import symptoms  # schema step 15: /api/symptoms
from . import glucose  # schema step 54: /api/glucose (design note 54)
from . import peptides  # schema step 71: /api/peptides (design note 65)
from . import history  # /api/history: one number a day for the Health history page (design note 64)
from . import shopping_lists  # schema step 55: /api/shopping-lists (design note 53 step 2)
from . import recipes  # schema step 56: /api/recipes (design note 53 step 8)
from . import prices  # schema step 59: /api/prices (design note 53 step 3)
from . import body  # schema step 18: /api/body (weight and blood pressure)
from . import push  # schema step 19: POST /push/v1/body (device tokens) and DELETE /api/me/tokens/{id}/body-rows
from . import app_sync  # schema step 37: POST /push/v1/sync, the iPhone app sends the rows it made (design note 38 §5.5)
from . import app_gateway  # design note 39 §5: the iPhone app's gateway /push/v1/api/ and GET /push/v1/about (token with app:sync)
from . import sync_feed  # schema step 38: the change feed, GET and POST /push/v1/changes and POST /push/v1/match (design note 39 §8)
from .guidance import api as guidance_api  # M2 guidance: /api/guidance
from . import handbook  # M3: the handbook at /learn and /api/handbook
from . import barcode  # M2 barcode: POST /api/foods/barcode
from . import vision  # M2 ai: POST /api/vision/label, /api/vision/plate
from .ai import voice as ai_voice  # assistant step 2, part B: POST /api/ai/transcribe
from .ai import routes as ai_routes  # M2 ai: /api/ai, /api/me/ai, /api/admin/ai-providers
from . import mcp as assistant_mcp  # assistant step 1: POST /mcp, the MCP server for a chat assistant
from . import data_import  # POST /api/me/import: the person's own export.json (own body limit, MAX_IMPORT_BYTES)
from . import meta  # design note 14 change 4: GET /api/meta (versions, capabilities, the nutrient registry)
from . import care_suggestions  # schema step 31: suggestions from the Care team (/api/shared/{id}/suggestions, /api/me/suggestions)
from . import care_notes  # schema step 36: notes from the Care team (/api/shared/{id}/notes, /api/me/notes)
from . import note_alerts  # schema step 64: "you have a new note" by email or notification (/api/me/notes/alerts)
from .scale import api as scale_api  # the kitchen scale: /api/scale (KITCHEN_SCALE_URL)
from . import sharing  # schema step 24: read-only sharing with a caregiver or dietitian (/api/me/shares, /api/shared)
from . import feedback, test_accounts  # schema step 28: test accounts, Send feedback (/api/feedback, /api/admin/feedback)
from . import activity as activity_api  # schema step 30: Whoop days, workouts, the active-day calorie extra (/api/activity)
from .devices import api as devices_api, sync as devices_sync  # schema step 29: connected devices (/api/devices)
from .list_sync import api as list_sync_api  # schema step 32: your own list app (/api/list-sync, design note 30)
from .list_sync.apps import HostAllowlist, Net as ListSyncNet
from .recipe_import import api as recipe_import_api  # design note 30: a recipe from a web page or pasted ingredients
from .recipe_import.fetch import RecipeFetcher
from .recipe_import.search import RecipeSearch
from . import github_issues  # design note 51: an accepted report as a GitHub issue
from . import instacart as instacart_api  # design note 33: open the shopping list at Instacart (/api/instacart)
from . import reminders, webpush  # schema step 35: reminders by phone notification (/api/reminders, design note 35)
from . import openapi_doc  # design note 14 change 2: stable operation ids, honest errors and security schemes in the OpenAPI document
from .auth import bootstrap as auth_bootstrap
from .auth import api_tokens  # ASSISTANT_TOKENS_DIR: assistant tokens set by the server, synced at start
from .config import DEFAULT_STATIC_DIR, ConfigError, Settings, load_settings
from .db import connect, get_db, init_db, table_exists
from .settings_store import SettingsStore, default_store

logger = logging.getLogger(brand.LOGGER_NAME)

APP_VERSION = "0.73.0"
STATIC_DIR = DEFAULT_STATIC_DIR


def _initial_settings(conn: sqlite3.Connection, store: SettingsStore) -> None:
    """Write the first values of SETTINGS_INITIAL_ONLY once (note 20), each with an audit row."""
    from .audit import audit_if_available

    for key, old, new in store.apply_initial(conn):
        env = store.definition(key).env
        audit_if_available(conn, None, "settings.changed", target_type="setting", target_id=key, key=key, old=old, new=new, env=env)
        logger.info("setting %s: first value from %s", key, env)
    conn.commit()


def _startup_maintenance(conn: sqlite3.Connection, store: SettingsStore) -> None:
    """Housekeeping that needs schema v3 tables; skipped on older databases."""
    if table_exists(conn, "audit_log"):
        from .audit import purge_expired

        removed = purge_expired(conn, int(store.get(conn, "audit.retention_days")))
        conn.commit()
        if removed:
            logger.info("audit log: removed %d entries past the retention period", removed)
    if table_exists(conn, "barcode_cache"):
        from .barcode import recheck_brands, recheck_off, recheck_printed, separate_sources

        try:
            changed = separate_sources(conn)
        except Exception:  # the foods stay as they were; a scan still asks USDA about them
            conn.rollback()
            logger.exception("foods: Open Food Facts numbers could not be taken out of USDA foods")
        else:
            if changed:
                logger.info("foods: %d now hold USDA's numbers only", changed)
        try:
            changed = recheck_off(conn)
            printed = recheck_printed(conn)
            recheck_brands(conn)
        except Exception:  # the foods stay as they were; the next scan checks them
            conn.rollback()
            logger.exception("foods: the Open Food Facts foods could not be checked")
        else:
            if changed:
                logger.info("foods: numbers that look typed wrong were left out of %d Open Food Facts foods", changed)
            if printed:
                logger.info("foods: %d packaged foods now show the numbers their labels print", printed)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    warnings = tuple(dict.fromkeys((*settings.warnings, *settings.validate())))
    if not logging.getLogger().handlers:
        logging.basicConfig(level=settings.log_level, format="%(levelname)s %(name)s: %(message)s")
    security.install_log_redaction(settings.secret_values())
    store = default_store()  # env locks from os.environ; shared with app.settings_store's module functions
    store.validate_env_locks()  # a bad INSTANCE_NAME / REGISTRATION_MODE / ... fails at start-up

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        for warning in warnings:
            logger.warning("configuration: %s", warning)
        settings.ensure_data_dir()
        app.state.keyring = crypto.load_keyring(settings)
        if settings.reminders.enabled and app.state.webpush.vapid is None:  # design note 35: read or make the push key
            key = webpush.load_or_create_key(settings.vapid_key_path, settings.data_dir)
            app.state.webpush.vapid = webpush.Vapid(key, settings.reminders.subject or "")
        applied = init_db(settings.db_path)
        if applied:
            logger.info("database schema migrated to version %d (steps %s)", applied[-1], applied)
        auth_ctx.keyring = app.state.keyring
        conn = connect(settings.db_path)
        try:
            result = foods.import_builtin_foods(conn, settings.foods_json)
            app.state.foods_import = result
            _initial_settings(conn, store)
            _startup_maintenance(conn, store)
            ai_routes.startup(app, conn)  # M2 ai: env provider row, AI activity retention
            try:
                auth_bootstrap.startup(conn, auth_ctx)
            except auth_bootstrap.StartupError as exc:
                logger.error("start-up stopped: %s", exc)
                raise
            try:  # design note 26: make, enable or disable the test accounts; a problem is logged, never stops the start
                test_accounts.sync(conn, settings, store)
            except Exception:
                conn.rollback()
                logger.exception("test accounts: could not be brought in line with TEST_ACCOUNT_ENABLED")
            try:  # design note 44 §3: the Kitchen Wall token from KITCHEN_WALL_TOKEN_FILE; a problem is logged, never stops the start
                kitchen.drop_left_behind(conn)
                problem = kitchen.sync_server_token(conn, settings)
                if problem:
                    logger.warning("Kitchen Wall: %s", problem)
                if settings.kitchen_wall.token and not store.get(conn, kitchen.SWITCH):
                    logger.warning("Kitchen Wall: KITCHEN_WALL_TOKEN_FILE is set but Kitchen Wall is off. Set KITCHEN_ENABLED=true.")
            except Exception:
                conn.rollback()
                logger.exception("Kitchen Wall: the server's token could not be set up")
            try:  # assistant tokens from ASSISTANT_TOKENS_DIR (owner, 2026-12-18); a problem is logged, never stops the start
                for problem in api_tokens.sync_server_tokens(conn, settings):
                    logger.warning("Assistant: %s", problem)
                if settings.assistant_tokens.tokens and not store.get(conn, api_tokens.SWITCH):
                    logger.warning("Assistant: ASSISTANT_TOKENS_DIR is set but outside AI apps are off. Set ASSISTANT_ENABLED=true.")
            except Exception:
                conn.rollback()
                logger.exception("Assistant: the server's tokens could not be set up")
        finally:
            conn.close()
        logger.info("database %s ready; builtin foods: %s", settings.db_path, result.get("status"))
        # Design note 27: fetch from connected devices every few hours, in a worker thread (it does nothing while off).
        devices_task = asyncio.create_task(devices_sync.loop(app))
        # Design note 35: send reminders once a minute, only while REMINDERS_ENABLED is on.
        reminders_task = asyncio.create_task(reminders.loop(app)) if settings.reminders.enabled else None
        # Design note 37 phases 2b and 2c: tell people about new notes, only while there is email or notifications to do it with.
        alerts_task = asyncio.create_task(note_alerts.loop(app)) if settings.reminders.enabled or settings.email.enabled else None
        try:
            yield
        finally:
            for hub in [getattr(app.state, "kitchen_scale", None), *getattr(app.state, "kitchen_scale_more", {}).values()]:
                if hub is not None:
                    hub.stop()
            for task in (devices_task, reminders_task, alerts_task):
                if task is None:
                    continue
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task

    docs = settings.docs_enabled
    app = FastAPI(
        title=f"{brand.NAME} Food Log",
        version=APP_VERSION,
        description="Self-hosted food log with renal-diet and type 1 diabetes nutrient warnings, meal planning and period summaries.",
        lifespan=lifespan,
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
        generate_unique_id_function=openapi_doc.operation_id,
        # Design note 39 §5.2: a request that came through the iPhone app's gateway runs only the route on its list (a no-op otherwise).
        dependencies=[Depends(app_gateway.guard)],
    )
    openapi_doc.install(app)  # app.openapi(): the rewritten document (docs/api/openapi.json is made from it)
    app.state.settings = settings
    app.state.settings_store = store
    app.state.devices = devices_sync.Devices(settings)  # design note 27: the providers (tests swap in a fake Withings)
    # Design note 30: how list sync and recipe pages reach out (tests swap in fakes behind the real checked transport).
    app.state.list_sync_net = ListSyncNet(HostAllowlist.parse(settings.list_sync_allowed_hosts))
    app.state.recipe_fetcher = RecipeFetcher()
    app.state.recipe_search = RecipeSearch(settings.recipe_search_url, settings.recipe_reader_url)
    app.state.instacart = instacart_api.InstacartClient(settings.instacart.base_url)
    app.state.github_issues = github_issues.GithubIssues(settings.github_issues.token, settings.github_issues.repo)
    app.state.webpush = webpush.Sender(None, timeout_s=settings.reminders.timeout_s)  # design note 35 (tests swap in a fake push service)
    app.state.mailer = mail.Mailer(settings.email, ehlo_name=settings.public_host)  # design note 34 (tests point it at a fake server)
    app.add_exception_handler(RequestValidationError, security.validation_error_handler)
    auth_ctx = auth.install(app, settings, store)  # /api/auth, /api/me, /api/admin + error handler

    # Middleware: added innermost first (security.install adds the outer stack last).
    app.add_middleware(carb_marks.Middleware)  # whether carbohydrate gets a red or yellow mark for this request's person
    app.add_middleware(app_gateway.GatewayMiddleware)  # design note 39 §5.2: /push/v1/api/<path> runs /api/<path> for an app:sync token
    pwa.setup(app, settings)  # GET /sw.js (before the static mount) + gzip for static files
    learn = handbook.setup(app, settings)  # the built handbook, or None (/learn is then 404)
    security.install(app, settings, path_policies=handbook.csp_policies(learn))  # /learn's own CSP

    app.include_router(profile.router)
    app.include_router(off_send.router)  # before foods: /api/foods/off/...
    app.include_router(food_checks.router)  # before foods: /api/foods/checks (schema step 79)
    app.include_router(foods.router)
    app.include_router(log_router.router)
    app.include_router(earlier_targets.router)
    app.include_router(meals.router)
    app.include_router(making.router)
    app.include_router(pantry.router)
    app.include_router(pantry_photos.router)
    app.include_router(pantry_links.router)
    app.include_router(batches.router)
    app.include_router(preps.router)
    app.include_router(cooks.router)
    app.include_router(household_plan.router)
    app.include_router(meal_offers.router)
    app.include_router(menu.router)
    app.include_router(kitchen.tokens_router)
    app.include_router(kitchen.router)
    app.include_router(household.router)
    app.include_router(household_asks.router)
    app.include_router(homes.router)
    app.include_router(recipe_apps.router)
    app.include_router(meals.plan_router)
    app.include_router(labs.router)
    app.include_router(symptoms.router)
    app.include_router(glucose.router)
    app.include_router(history.router)
    app.include_router(peptides.router)
    app.include_router(shopping_lists.router)
    app.include_router(recipes.router)
    app.include_router(prices.router)
    app.include_router(body.router)
    app.include_router(guidance_api.router)
    app.include_router(handbook.router)
    app.include_router(barcode.router)
    ai_routes.install(app, settings, store, app_version=APP_VERSION)  # M2 ai: checks the AI env, adds its routers
    app.include_router(vision.router)
    app.include_router(vision.lab_router)
    app.include_router(ai_voice.router)
    app.include_router(ai_voice.admin_router)
    app.include_router(assistant_mcp.router)
    app.include_router(push.router)  # bearer-only like /mcp, outside /api
    app.include_router(push.api_router)
    app.include_router(app_sync.router)  # schema step 37: POST /push/v1/sync (app tokens, design note 38 §5.5)
    app.include_router(app_gateway.router)  # design note 39 §5.3: GET /push/v1/about (tokens with app:sync)
    app.include_router(sync_feed.router)  # schema step 38: the change feed (tokens with app:sync, design note 39 §8)
    app.include_router(data_import.router)
    app.include_router(meta.router)
    app.include_router(sharing.me_router)
    app.include_router(sharing.shared_router)
    app.include_router(care_suggestions.shared_router)  # schema step 31: suggestions from the Care team (note 29 §5)
    app.include_router(care_suggestions.me_router)
    app.include_router(care_notes.shared_router)  # schema step 36: notes from the Care team (note 37)
    app.include_router(care_notes.me_router)
    app.include_router(note_alerts.router)
    app.include_router(feedback.router)
    app.include_router(feedback.admin_router)
    app.include_router(devices_api.router)
    app.include_router(activity_api.router)
    app.include_router(list_sync_api.router)
    app.include_router(recipe_import_api.router)
    app.include_router(instacart_api.router)
    app.include_router(reminders.router)
    app.include_router(scale_api.router)  # the kitchen scale (KITCHEN_SCALE_URL)

    @app.get("/healthz")
    def healthz(conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
        # Public: counts only the shared builtin foods (nothing about anybody's own data).
        count = conn.execute("SELECT COUNT(*) FROM foods WHERE hidden = 0 AND source = 'builtin'").fetchone()[0]
        return {"status": "ok", "foods": int(count)}

    handbook.mount(app, learn)  # before the "/" mount
    pwa.mount_static(app, settings)
    return app


try:
    app = create_app()
except ConfigError as _exc:  # a clean message instead of a traceback from `uvicorn app.main:app`
    raise SystemExit(f"{brand.SLUG}: configuration error: {_exc}") from None
