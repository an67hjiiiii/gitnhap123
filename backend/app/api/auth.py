from __future__ import annotations

import os
import threading
import time

from app.core.rate_limit import SlidingLimiter
from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field

from app.auth.store import (
    AuthStore,
    DuplicateUserError,
    InvalidCredentialsError,
    InvalidSessionError,
    check_email_typo,
)

LOGIN_FAILURE_LIMIT = int(os.getenv("LOGIN_FAILURE_LIMIT", "10"))
LOGIN_FAILURE_WINDOW_S = int(os.getenv("LOGIN_FAILURE_WINDOW_S", str(15 * 60)))
# 29/11 (WEB-AUTH-15): bộ đếm có trần bộ nhớ; giới hạn theo IP mặc định tắt: sau Docker Desktop/NAT mọi người
# chung một IP nên bật lên sẽ khóa cả đơn vị; chỉ đặt biến môi trường khi backend thấy IP thật của từng máy
_MSG_LOGIN = "Bạn đã nhập sai mật khẩu quá nhiều lần. Vui lòng thử lại sau 15 phút."
_login_by_account = SlidingLimiter(LOGIN_FAILURE_LIMIT, LOGIN_FAILURE_WINDOW_S, message=_MSG_LOGIN)
_login_by_ip = SlidingLimiter(int(os.getenv("LOGIN_FAILURE_IP_LIMIT", "0")), LOGIN_FAILURE_WINDOW_S, message=_MSG_LOGIN)
_register_by_ip = SlidingLimiter(int(os.getenv("REGISTER_IP_LIMIT", "0")), 3600,
                                 message="Đã tạo quá nhiều tài khoản từ máy này. Vui lòng thử lại sau một giờ.")
_forgot_by_ip = SlidingLimiter(10, 15 * 60, message="Bạn đã gửi quá nhiều yêu cầu khôi phục. Vui lòng thử lại sau 15 phút.")
_reset_failures = SlidingLimiter(10, 15 * 60, message="Nhập sai mã khôi phục quá nhiều lần. Vui lòng thử lại sau 15 phút.")


def reset_login_rate_limit() -> None:
    """Dùng cho kiểm thử tự động để xóa bộ đếm đăng nhập sai và đăng ký giữa các ca."""
    for limiter in (_login_by_account, _login_by_ip, _register_by_ip, _forgot_by_ip, _reset_failures):
        limiter.clear()


def _client_ip(request: Request) -> str:
    return (request.client.host if request.client and request.client.host else "unknown").strip()


def _check_login_rate_limit(key: tuple[str, str]) -> None:
    _login_by_account.check(key)
    _login_by_ip.check(key[0])


def _record_login_failure(key: tuple[str, str]) -> None:
    _login_by_account.hit(key)
    _login_by_ip.hit(key[0])


def _clear_login_failures(key: tuple[str, str]) -> None:
    _login_by_account.clear(key)


def _refuse_email_typo(identifier: str) -> None:
    # tài khoản cũ lỡ đăng ký bằng email gõ nhầm vẫn vào được bằng tên đăng nhập
    try:
        check_email_typo(identifier)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str | None = None
    username: str | None = None
    display_name: str | None = Field(default=None, max_length=128)
    password: str = Field(min_length=8, max_length=1024)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifier: str | None = None
    email: str | None = None
    username: str | None = None
    password: str = Field(min_length=1, max_length=1024)


class AvatarRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    avatar: str | None = Field(default=None, max_length=200_000)


class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=8, max_length=1024)


class ForgotPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifier: str = Field(min_length=1, max_length=255)


class ResetPasswordConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifier: str = Field(min_length=1, max_length=255)
    reset_code: str = Field(min_length=4, max_length=64)
    new_password: str = Field(min_length=8, max_length=1024)


router = APIRouter(prefix="/api/auth", tags=["auth"])


def get_auth_store(request: Request) -> AuthStore:
    return request.app.state.auth_store


def get_session_token(request: Request) -> str | None:
    authorization = request.headers.get("authorization", "").strip()
    if authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        if token:
            return token
    header_token = request.headers.get("x-session-token", "").strip()
    if header_token:
        return header_token
    for cookie_name in ("session_token", "local_session"):
        token = request.cookies.get(cookie_name, "").strip()
        if token:
            return token
    return None


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, request: Request) -> dict[str, object]:
    _register_by_ip.take(_client_ip(request))
    store = get_auth_store(request)
    try:
        user = store.register(
            email=body.email,
            username=body.username,
            display_name=body.display_name,
            password=body.password,
        )
    except DuplicateUserError as exc:
        raise HTTPException(status_code=409, detail="Account already exists") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    request.state.audit_actor_id = str(user["user_id"])
    return {"user": user}


@router.post("/login")
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
) -> dict[str, object]:
    identifier = next(
        (
            value.strip()
            for value in (body.identifier, body.email, body.username)
            if isinstance(value, str) and value.strip()
        ),
        None,
    )
    if identifier is None:
        raise HTTPException(status_code=400, detail="Login identifier is required")
    _refuse_email_typo(identifier)

    rate_key = (_client_ip(request), identifier.casefold())
    _check_login_rate_limit(rate_key)
    store = get_auth_store(request)
    try:
        user, token, session = store.authenticate(
            identifier=identifier,
            password=body.password,
        )
    except InvalidCredentialsError as exc:
        _record_login_failure(rate_key)
        lookup = getattr(store, "lookup_user_id", None)
        if callable(lookup):
            try:
                uid = lookup(identifier)
                if uid:
                    request.state.audit_actor_id = uid
                    request.state.audit_target = "login_failed"
            except Exception:
                pass
        raise HTTPException(
            status_code=401,
            detail="Invalid email, username, or password",
        ) from exc
    request.state.audit_actor_id = str(user["user_id"])
    _clear_login_failures(rate_key)
    response.set_cookie(
        "session_token",
        token,
        httponly=True,
        # bật COOKIE_SECURE=true khi chạy sau HTTPS (máy chủ công ty); để false khi chạy http://127.0.0.1 trên máy cá nhân
        secure=os.getenv("COOKIE_SECURE", "false").strip().lower() in {"1", "true", "yes"},
        samesite="lax",
        path="/",
    )
    payload: dict[str, object] = {
        "authenticated": True,
        "user": user,
        "session": session,
    }
    # Ở môi trường sản xuất chỉ phát phiên qua cookie HttpOnly để tránh rò token qua phản hồi JSON;
    # giữ nguyên ở development/test để không làm gãy công cụ và kịch bản kiểm thử hiện có.
    if os.getenv("APP_ENV", "development").strip().lower() != "production":
        payload.update({
            "token_type": "bearer",
            "access_token": token,
            "token": token,
        })
    return payload


@router.post("/logout")
def logout(request: Request, response: Response) -> dict[str, bool]:
    get_auth_store(request).revoke(get_session_token(request))
    response.delete_cookie("session_token", path="/")
    response.delete_cookie("local_session", path="/")
    return {"ok": True, "authenticated": False}


@router.get("/session")
def current_session(request: Request) -> dict[str, object]:
    try:
        user = get_auth_store(request).resolve(get_session_token(request))
    except InvalidSessionError as exc:
        raise HTTPException(
            status_code=401,
            detail="Authentication is required",
        ) from exc
    return {"authenticated": True, "user": user}


@router.put("/avatar")
def update_avatar(body: AvatarRequest, request: Request) -> dict[str, object]:
    """Tự đổi ảnh đại diện của chính mình (không có tham số user_id nên không sửa được ảnh người khác)."""
    store = get_auth_store(request)
    try:
        user = store.resolve(get_session_token(request))
    except InvalidSessionError as exc:
        raise HTTPException(status_code=401, detail="Authentication is required") from exc
    if not hasattr(store, "set_avatar"):
        raise HTTPException(status_code=501, detail="Kho tài khoản này không hỗ trợ ảnh đại diện")
    try:
        return {"user": store.set_avatar(str(user["user_id"]), body.avatar)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/profile")
def update_profile(body: ProfileUpdateRequest, request: Request) -> dict[str, object]:
    """Tự cập nhật tên hiển thị của chính mình."""
    store = get_auth_store(request)
    try:
        user = store.resolve(get_session_token(request))
    except InvalidSessionError as exc:
        raise HTTPException(status_code=401, detail="Authentication is required") from exc
    if not hasattr(store, "update_profile"):
        raise HTTPException(status_code=501, detail="Kho tài khoản này chưa hỗ trợ cập nhật hồ sơ")
    try:
        return {"user": store.update_profile(str(user["user_id"]), display_name=body.display_name)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/change-password")
def change_password(body: ChangePasswordRequest, request: Request) -> dict[str, object]:
    """Tự đổi mật khẩu (yêu cầu xác nhận mật khẩu hiện tại) và thu hồi các phiên đăng nhập khác."""
    store = get_auth_store(request)
    token = get_session_token(request)
    try:
        user = store.resolve(token)
    except InvalidSessionError as exc:
        raise HTTPException(status_code=401, detail="Authentication is required") from exc
    if not hasattr(store, "change_password"):
        raise HTTPException(status_code=501, detail="Kho tài khoản này chưa hỗ trợ đổi mật khẩu")
    try:
        revoked = store.change_password(
            str(user["user_id"]),
            current_password=body.current_password,
            new_password=body.new_password,
            keep_session_token=token,
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "revoked_sessions": revoked}


@router.get("/sessions")
def list_sessions(request: Request) -> dict[str, object]:
    """Xem các phiên đăng nhập đang hoạt động của chính tài khoản này."""
    store = get_auth_store(request)
    token = get_session_token(request)
    try:
        user = store.resolve(token)
    except InvalidSessionError as exc:
        raise HTTPException(status_code=401, detail="Authentication is required") from exc
    if not hasattr(store, "list_sessions"):
        return {"sessions": []}
    return {"sessions": store.list_sessions(str(user["user_id"]), current_session_token=token)}


@router.post("/sessions/revoke-others")
def revoke_other_sessions(request: Request) -> dict[str, object]:
    """Đăng xuất tất cả thiết bị/phiên khác, giữ nguyên phiên đang dùng."""
    store = get_auth_store(request)
    token = get_session_token(request)
    try:
        user = store.resolve(token)
    except InvalidSessionError as exc:
        raise HTTPException(status_code=401, detail="Authentication is required") from exc
    if not hasattr(store, "revoke_other_sessions"):
        return {"ok": True, "revoked_sessions": 0}
    revoked = store.revoke_other_sessions(str(user["user_id"]), keep_session_token=token)
    return {"ok": True, "revoked_sessions": revoked}


@router.post("/forgot-password")
def forgot_password(body: ForgotPasswordRequest, request: Request) -> dict[str, object]:
    """Ghi nhận yêu cầu đặt lại mật khẩu (US03). Luôn trả 200 đồng nhất để tránh rò rỉ danh sách tài khoản."""
    _refuse_email_typo(body.identifier)
    _forgot_by_ip.take((_client_ip(request), body.identifier.strip().casefold()))
    store = get_auth_store(request)
    req_fn = getattr(store, "request_password_reset", None)
    if not callable(req_fn):
        raise HTTPException(status_code=501, detail="Kho tài khoản này cần chế độ lưu trữ PostgreSQL để khôi phục mật khẩu.")
    created = req_fn(body.identifier)
    if created:
        request.state.audit_actor_id = str(created["user_id"])
        request.state.audit_target = str(created["request_id"])
    return {
        "ok": True,
        "message": "Nếu tài khoản tồn tại và đang hoạt động, yêu cầu khôi phục đã được ghi nhận. Hãy liên hệ quản trị viên để nhận mã khôi phục một lần.",
    }


@router.post("/reset-password")
def reset_password_confirm(body: ResetPasswordConfirmRequest, request: Request) -> dict[str, object]:
    """Đặt lại mật khẩu bằng mã khôi phục một lần và thu hồi mọi phiên đăng nhập cũ (US03)."""
    rate_key = (_client_ip(request), body.identifier.strip().casefold())
    _reset_failures.check(rate_key)
    store = get_auth_store(request)
    complete_fn = getattr(store, "complete_password_reset", None)
    if not callable(complete_fn):
        raise HTTPException(status_code=501, detail="Kho tài khoản này cần chế độ lưu trữ PostgreSQL để đặt lại mật khẩu.")
    try:
        user = complete_fn(
            identifier=body.identifier,
            reset_code=body.reset_code,
            new_password=body.new_password,
        )
    except InvalidCredentialsError as exc:
        _reset_failures.hit(rate_key)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _reset_failures.clear(rate_key)
    request.state.audit_actor_id = str(user["user_id"])
    return {"ok": True, "message": "Đặt lại mật khẩu thành công. Bạn có thể đăng nhập ngay bằng mật khẩu mới."}
