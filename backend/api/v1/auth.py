"""Authentication endpoints — /api/v1/auth/*"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session as DbSession

from api.deps import AuthContext, client_ip, get_current_auth, user_agent
from app.config import get_settings
from app.db import get_db
from models.user import User
from schemas.auth import (
    EmailChangeRequest, EmailRequest, LoginRequest,
    OwnProfile, PasswordChangeRequest, PasswordResetConfirmRequest,
    ProfileUpdateRequest, RefreshRequest, RegisterRequest, SessionInfo,
    TokenPair, TokenRequest, UserProfile, UsernameCheckResponse,
)
from schemas.common import OkResponse
from security.rate_limit import limiter
from services import auth_service, email_tokens

router = APIRouter(prefix="/auth", tags=["auth"])

_STATUS_BY_CODE = {
    "registration_disabled": status.HTTP_403_FORBIDDEN,
    "email_taken": status.HTTP_409_CONFLICT,
    "weak_password": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "invalid_display_name": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "invalid_username": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "invalid_age": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "username_taken": status.HTTP_409_CONFLICT,
    "same_email": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "stale_token": status.HTTP_400_BAD_REQUEST,
    "invalid_token": status.HTTP_400_BAD_REQUEST,
    "invalid_credentials": status.HTTP_401_UNAUTHORIZED,
    "account_suspended": status.HTTP_403_FORBIDDEN,
    "invalid_grant": status.HTTP_401_UNAUTHORIZED,
    "token_reuse": status.HTTP_401_UNAUTHORIZED,
    "not_found": status.HTTP_404_NOT_FOUND,
}


def _fail(result: auth_service.AuthResult) -> None:
    raise HTTPException(
        _STATUS_BY_CODE.get(result.code, status.HTTP_400_BAD_REQUEST),
        detail={"code": result.code, "message": result.message},
    )


def _tokens(result: auth_service.AuthResult) -> TokenPair:
    return TokenPair(
        access_token=result.access_token,
        refresh_token=result.refresh_token,
        expires_in=result.expires_in,
    )


def _profile(user: User) -> UserProfile:
    return UserProfile(
        id=user.id, email=user.email, username=user.username,
        display_name=user.display_name, status=user.status,
        email_verified=user.email_verified,
        profile_completed=bool(user.profile_completed),
        created_at=user.created_at, last_login_at=user.last_login_at,
    )


def _own_profile(user: User) -> OwnProfile:
    """Private self-view — includes age. NEVER use for other users."""
    return OwnProfile(
        id=user.id, email=user.email, username=user.username,
        display_name=user.display_name, age=user.age,
        age_confirmed_at=user.age_confirmed_at, status=user.status,
        email_verified=user.email_verified,
        pending_email=user.pending_email,
        organization=profile_service.organization_of(user) or None,
        discoverable=profile_service.is_discoverable(user),
        profile_completed=bool(user.profile_completed),
        created_at=user.created_at, last_login_at=user.last_login_at,
    )


def _rate_limit(request: Request, bucket: str, limit: int, window: int) -> None:
    ip = client_ip(request) or "unknown"
    allowed, retry = limiter.check(f"{bucket}:{ip}", limit, window)
    if not allowed:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "rate_limited",
                    "message": "Too many attempts. Try again later."},
            headers={"Retry-After": str(retry)},
        )


@router.post("/register", response_model=TokenPair,
             status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, request: Request,
             db: DbSession = Depends(get_db)) -> TokenPair:
    settings = get_settings()
    _rate_limit(request, "register", settings.rate_limit_register_per_hour, 3600)
    result = auth_service.register(
        db, body.email, body.password, body.username, body.display_name,
        body.age, client_ip(request), user_agent(request),
        invitation_token=body.invitation_token,
    )
    if not result.ok:
        _fail(result)
    return _tokens(result)


@router.post("/login", response_model=TokenPair)
def login(body: LoginRequest, request: Request,
          db: DbSession = Depends(get_db)) -> TokenPair:
    settings = get_settings()
    _rate_limit(request, "login", settings.rate_limit_login_per_minute, 60)
    result = auth_service.login(
        db, body.email, body.password,
        client_ip(request), user_agent(request),
    )
    if not result.ok:
        _fail(result)
    return _tokens(result)


@router.post("/refresh", response_model=TokenPair)
def refresh(body: RefreshRequest, request: Request,
            db: DbSession = Depends(get_db)) -> TokenPair:
    settings = get_settings()
    _rate_limit(request, "refresh", settings.rate_limit_refresh_per_minute, 60)
    result = auth_service.refresh(
        db, body.refresh_token, client_ip(request), user_agent(request),
    )
    if not result.ok:
        _fail(result)
    return _tokens(result)


@router.post("/logout", response_model=OkResponse)
def logout(request: Request, auth: AuthContext = Depends(get_current_auth),
           db: DbSession = Depends(get_db)) -> OkResponse:
    auth_service.logout(db, auth.session_id, client_ip(request),
                        user_agent(request))
    return OkResponse(detail="Logged out.")


@router.post("/logout-all", response_model=OkResponse)
def logout_all(request: Request, auth: AuthContext = Depends(get_current_auth),
               db: DbSession = Depends(get_db)) -> OkResponse:
    auth_service.logout_all(db, auth.user.id, client_ip(request),
                            user_agent(request))
    return OkResponse(detail="All sessions revoked.")


@router.get("/me", response_model=UserProfile)
def me(auth: AuthContext = Depends(get_current_auth)) -> UserProfile:
    return _profile(auth.user)


@router.post("/password", response_model=OkResponse)
def change_password(body: PasswordChangeRequest, request: Request,
                    auth: AuthContext = Depends(get_current_auth),
                    db: DbSession = Depends(get_db)) -> OkResponse:
    result = auth_service.change_password(
        db, auth.user.id, body.current_password, body.new_password,
        client_ip(request), user_agent(request),
    )
    if not result.ok:
        _fail(result)
    return OkResponse(detail=result.message)


@router.get("/sessions", response_model=list[SessionInfo])
def sessions(auth: AuthContext = Depends(get_current_auth),
             db: DbSession = Depends(get_db)) -> list[SessionInfo]:
    rows = auth_service.list_sessions(db, auth.user.id, auth.session_id)
    return [SessionInfo(**r) for r in rows]


@router.delete("/sessions/{session_id}", response_model=OkResponse)
def revoke_session(session_id: str, request: Request,
                   auth: AuthContext = Depends(get_current_auth),
                   db: DbSession = Depends(get_db)) -> OkResponse:
    result = auth_service.revoke_session(
        db, auth.user.id, session_id, client_ip(request), user_agent(request),
    )
    if not result.ok:
        _fail(result)
    return OkResponse(detail=result.message)


# --- account profile (Phase C.1) ----------------------------------------

from services import profile_service  # noqa: E402


@router.get("/profile", response_model=OwnProfile)
def get_own_profile(auth: AuthContext = Depends(get_current_auth)
                    ) -> OwnProfile:
    return _own_profile(auth.user)


@router.post("/profile", response_model=OwnProfile)
def update_own_profile(body: ProfileUpdateRequest, request: Request,
                       auth: AuthContext = Depends(get_current_auth),
                       db: DbSession = Depends(get_db)) -> OwnProfile:
    """Partial self-update: username / display_name / age. Each provided
    field is validated server-side; identity comes from the token only."""
    _rate_limit(request, "profile_update", 30, 60)
    user = auth.user
    ip, ua = client_ip(request), user_agent(request)
    if body.username is not None:
        ok, code, msg = profile_service.change_username(
            db, user, body.username, ip, ua)
        if not ok:
            _fail(auth_service.AuthResult(False, code, msg))
    if body.display_name is not None:
        ok, code, msg = profile_service.update_display_name(
            db, user, body.display_name, ip, ua)
        if not ok:
            _fail(auth_service.AuthResult(False, code, msg))
    if body.age is not None:
        ok, code, msg = profile_service.update_age(db, user, body.age, ip, ua)
        if not ok:
            _fail(auth_service.AuthResult(False, code, msg))
    if body.organization is not None or body.discoverable is not None:
        profile_service.update_organization(
            db, user, body.organization, body.discoverable)
    profile_service.refresh_profile_completed(user)
    db.commit()
    db.refresh(user)
    return _own_profile(user)


@router.get("/username-availability",
            response_model=UsernameCheckResponse)
def username_availability(request: Request, username: str,
                          db: DbSession = Depends(get_db)
                          ) -> UsernameCheckResponse:
    """Public availability probe — rate limited, returns only
    available/reason (never which account holds it)."""
    _rate_limit(request, "username_check", 30, 60)
    available, reason = profile_service.username_available(db, username)
    return UsernameCheckResponse(available=available, reason=reason)


@router.post("/email/change-request", response_model=OkResponse)
def email_change_request(body: EmailChangeRequest, request: Request,
                         auth: AuthContext = Depends(get_current_auth),
                         db: DbSession = Depends(get_db)) -> OkResponse:
    _rate_limit(request, "email_change", 10, 3600)
    ok, code, msg = profile_service.request_email_change(
        db, auth.user, body.new_email, client_ip(request),
        user_agent(request))
    if not ok:
        _fail(auth_service.AuthResult(False, code, msg))
    return OkResponse(detail=msg)


@router.post("/email/change-confirm", response_model=OkResponse)
def email_change_confirm(body: TokenRequest,
                         db: DbSession = Depends(get_db)) -> OkResponse:
    ok, code = profile_service.confirm_email_change(db, body.token)
    if not ok:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail={"code": code,
                    "message": "Email-change token invalid, expired or "
                               "no longer current."})
    return OkResponse(detail="Email address updated and verified.")


# --- email token flows (dev-provider backed; see SECURITY_REVIEW) ---------

from sqlalchemy import select  # noqa: E402
from security.passwords import normalize_email  # noqa: E402


@router.post("/verify-email/request", response_model=OkResponse)
def verify_email_request(body: EmailRequest, request: Request,
                         db: DbSession = Depends(get_db)) -> OkResponse:
    user = db.scalar(select(User).where(User.email == normalize_email(body.email)))
    if user is not None and not user.email_verified:
        email_tokens.request_email_verification(
            db, user, client_ip(request), user_agent(request))
    # Always the same response — no account enumeration.
    return OkResponse(detail="If the account exists, a verification message was queued.")


@router.post("/verify-email/confirm", response_model=OkResponse)
def verify_email_confirm(body: TokenRequest,
                         db: DbSession = Depends(get_db)) -> OkResponse:
    if not email_tokens.confirm_email_verification(db, body.token):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail={"code": "invalid_token",
                    "message": "Verification token invalid or expired."})
    return OkResponse(detail="Email verified.")


@router.post("/password-reset/request", response_model=OkResponse)
def password_reset_request(body: EmailRequest, request: Request,
                           db: DbSession = Depends(get_db)) -> OkResponse:
    email_tokens.request_password_reset(
        db, body.email, client_ip(request), user_agent(request))
    # Always the same response — no account enumeration.
    return OkResponse(detail="If the account exists, a reset message was queued.")


@router.post("/password-reset/confirm", response_model=OkResponse)
def password_reset_confirm(body: PasswordResetConfirmRequest,
                           db: DbSession = Depends(get_db)) -> OkResponse:
    if not email_tokens.reset_password(db, body.token, body.new_password):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail={"code": "invalid_token",
                    "message": "Reset token invalid, expired or password rejected."})
    return OkResponse(detail="Password reset; all sessions revoked.")
