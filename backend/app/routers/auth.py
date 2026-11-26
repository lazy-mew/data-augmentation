import hmac

from fastapi import APIRouter, Depends, HTTPException

from ..core import config
from ..core.security import current_user, make_token
from ..schemas import LoginIn, ok

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginIn):
    if not (hmac.compare_digest(body.username, config.DEMO_USER) and hmac.compare_digest(body.password, config.DEMO_PASS)):
        raise HTTPException(401, "Sai tên đăng nhập hoặc mật khẩu")
    return ok({"token": make_token(body.username), "user": body.username})


@router.get("/me")
def me(user: str = Depends(current_user)):
    return ok({"user": user})
