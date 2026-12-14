"""FastAPI application factory for the MarwanaOS Connected backend."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.v1 import admin_accounts as admin_accounts_router
from api.v1 import admin_auth as admin_auth_router
from api.v1 import admin_chat as admin_chat_router
from api.v1 import admin_invitations as admin_inv_router
from api.v1 import admin_notifications as admin_notif_router
from api.v1 import admin_share as admin_share_router
from api.v1 import auth as auth_router
from api.v1 import chat as chat_router
from api.v1 import invitations as inv_router
from api.v1 import public_invitations as pub_inv_router
from api.v1 import dev as dev_router
from api.v1 import directory as directory_router
from api.v1 import health as health_router
from api.v1 import notifications as notif_router
from api.v1 import public_share as public_share_router
from api.v1 import share as share_router
from api.v1 import workspaces as workspaces_router
from api.v1 import admin_collab as admin_collab_router
from api.v1 import admin_workspaces as admin_workspaces_router
from api.v1 import collaboration as collab_router
from api.v1.router import router as v1_router
from app import netprobe
from app.config import get_settings


def _error_response(code: str, message: str, status_code: int,
                    details: dict | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, "details": details}},
    )


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="MarwanaOS Connected API",
        version="0.1.0",
        description=(
            "Account & authentication foundation for MarwanaOS Connected. "
            "Local development backend — not for production deployment."
        ),
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        # WP-Connected-7L: one-shot async network probe (DNS/TCP/TLS) —
        # daemon thread, never blocks startup, logs NETPROBE lines only.
        on_startup=[netprobe.start],
    )

    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
        )

    # Consistent error envelope for all API errors.
    @app.exception_handler(HTTPException)
    async def http_exc_handler(request: Request, exc: HTTPException):
        detail = exc.detail
        if isinstance(detail, dict) and "code" in detail:
            return _error_response(
                detail["code"], detail.get("message", ""), exc.status_code,
                detail.get("details"),
            )
        code = {
            400: "bad_request", 401: "unauthorized", 403: "forbidden",
            404: "not_found", 405: "method_not_allowed",
            409: "conflict", 422: "validation_error",
            429: "rate_limited", 500: "internal_error",
        }.get(exc.status_code, "error")
        return _error_response(code, str(detail), exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_exc_handler(request: Request, exc: RequestValidationError):
        return _error_response(
            "validation_error", "Request validation failed.", 422,
            {"errors": exc.errors()},
        )

    # Transient DB outages (Supabase pause, pooler restart, network
    # blip, pool exhaustion) must surface as a clean, classifiable 503
    # — never an unhandled 500. Data/constraint errors (IntegrityError,
    # DataError, ProgrammingError) deliberately keep their default
    # handling: they are not availability problems.
    from sqlalchemy.exc import (
        InterfaceError, OperationalError, TimeoutError as SATimeoutError,
    )
    import logging as _db_log

    async def _db_unavailable(request: Request, exc: Exception):
        # Log only the exception class + route — never the message,
        # which can embed connection details.
        _db_log.getLogger("marwanaos").warning(
            "DB unavailable on %s %s: %s",
            request.method, request.url.path, type(exc).__name__)
        return _error_response(
            "database_unavailable",
            "The database is temporarily unavailable. "
            "Please try again.",
            503)

    app.add_exception_handler(OperationalError, _db_unavailable)
    app.add_exception_handler(InterfaceError, _db_unavailable)
    app.add_exception_handler(SATimeoutError, _db_unavailable)

    # WP-Connected-6: surface missing production config loudly at
    # startup (never silently fall back to localhost/sqlite).
    try:
        from app import config as _cfg
        import logging
        for w in _cfg.get_settings().production_warnings():
            logging.getLogger("marwanaos").error(
                "CONFIG: %s", w)
    except Exception:
        pass

    v1_router.include_router(health_router.router)
    v1_router.include_router(auth_router.router)
    v1_router.include_router(admin_auth_router.router)
    v1_router.include_router(admin_accounts_router.router)
    v1_router.include_router(notif_router.router)
    v1_router.include_router(admin_notif_router.router)
    v1_router.include_router(admin_share_router.router)
    v1_router.include_router(share_router.router)
    v1_router.include_router(public_share_router.router)
    v1_router.include_router(inv_router.router)
    v1_router.include_router(pub_inv_router.router)
    v1_router.include_router(admin_inv_router.router)
    v1_router.include_router(directory_router.router)
    v1_router.include_router(chat_router.router)
    v1_router.include_router(admin_chat_router.router)
    v1_router.include_router(workspaces_router.router)
    v1_router.include_router(admin_workspaces_router.router)
    v1_router.include_router(collab_router.router)
    v1_router.include_router(admin_collab_router.router)
    if settings.dev_mode:
        v1_router.include_router(dev_router.router)
    app.include_router(v1_router, prefix="/api/v1")

    # Phase E — browser share page. The token in the path only feeds
    # client-side JS calls to the token-authenticated public API; the
    # page itself is static and contains no per-document data.
    from fastapi.responses import FileResponse
    from pathlib import Path as _Path

    # WP-SHARE-02B — full lesson viewer. Static ES-module app under
    # /shareapp/ (renderer engines meewel; read-only, geen data in de
    # pagina zelf). /s/{token} keeps working as a redirect.
    from fastapi.staticfiles import StaticFiles
    from fastapi.responses import RedirectResponse
    _shareapp = (_Path(__file__).resolve().parent
                 / "static" / "shareapp")
    if _shareapp.is_dir():
        app.mount("/shareapp",
                  StaticFiles(directory=str(_shareapp)),
                  name="shareapp")

    @app.get("/s/{token}", include_in_schema=False)
    def share_page(token: str):
        return RedirectResponse(
            f"/shareapp/viewer.html?token={token}",
            status_code=307)

    # WP-SHARE-02 — canonieke publieke route is /les/<token> (website).
    # Backend blijft /les/ ook bedienen voor dev/self-hosted installs waar
    # share_public_base_url op de API zelf wijst.
    @app.get("/les/{token}", include_in_schema=False)
    def share_page_les(token: str):
        return RedirectResponse(
            f"/shareapp/viewer.html?token={token}",
            status_code=307)

    # Phase F — invitation landing page. Same pattern: the token only
    # feeds client-side calls to the token-authenticated public API.
    _invite_page = (_Path(__file__).resolve().parent
                    / "static" / "invite.html")

    @app.get("/i/{token}", include_in_schema=False)
    def invite_page(token: str):
        return FileResponse(_invite_page, media_type="text/html")

    # Central browser sign-in page (Authentication UX). Static page;
    # `?next=` is validated client-side as an internal path only.
    _login_page = (_Path(__file__).resolve().parent
                   / "static" / "login.html")

    @app.get("/login", include_in_schema=False)
    def login_page():
        return FileResponse(_login_page, media_type="text/html")

    # Phase H — browser workspace experience. Sign-in happens
    # client-side against the normal auth API; the page itself is
    # static and contains no workspace data.
    _ws_page = (_Path(__file__).resolve().parent
                / "static" / "workspaces.html")

    @app.get("/w", include_in_schema=False)
    def workspaces_page():
        return FileResponse(_ws_page, media_type="text/html")

    # Phase I — browser collaboration page. Sign-in happens
    # client-side; the page itself is static and contains no document
    # data. The doc id in the path only scopes client-side API calls.
    _collab_page = (_Path(__file__).resolve().parent
                    / "static" / "collab.html")

    @app.get("/c/{doc_id}", include_in_schema=False)
    def collab_page(doc_id: str):
        return FileResponse(_collab_page, media_type="text/html")

    return app


app = create_app()
