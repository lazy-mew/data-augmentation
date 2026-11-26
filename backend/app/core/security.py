import base64
import hashlib
import hmac
import time
from typing import Optional

from fastapi import HTTPException, Query, Request

from . import config


def _sign(payload: str) -> str:
    return hmac.new(config.SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()


def make_token(user: str) -> str:
    payload = f"{user}:{int(time.time()) + config.TOKEN_TTL}"
    return base64.urlsafe_b64encode(f"{payload}:{_sign(payload)}".encode()).decode()


def verify_token(token: str) -> Optional[str]:
    try:
        user, exp, sig = base64.urlsafe_b64decode(token.encode()).decode().rsplit(":", 2)
        if not hmac.compare_digest(sig, _sign(f"{user}:{exp}")) or int(exp) < time.time():
            return None
        return user
    except Exception:
        return None


def current_user(request: Request, token: Optional[str] = Query(None)) -> str:
    """Token lấy từ header Authorization: Bearer ... hoặc ?token= (để <img>/link tải về dùng được)."""
    auth = request.headers.get("authorization", "")
    t = auth[7:] if auth.lower().startswith("bearer ") else token
    user = verify_token(t) if t else None
    if not user:
        raise HTTPException(401, "Chưa đăng nhập hoặc phiên đã hết hạn")
    return user
