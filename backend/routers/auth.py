from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel
import bcrypt
import jwt
import time
from typing import Optional

from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from database import get_db
from models import User, UserRole, Setting
from config import settings
from utils import rate_limiter

router = APIRouter(prefix="/api/auth", tags=["auth"])
security = HTTPBearer(auto_error=False)


class RegisterReq(BaseModel):
    email: str
    password: str


class ChangePasswordReq(BaseModel):
    old_password: str
    new_password: str


class LoginReq(BaseModel):
    email: str
    password: str


def _hash(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def _verify(pw: str, hash_: str) -> bool:
    return bcrypt.checkpw(pw.encode(), hash_.encode())


def _create_token(uid: str) -> str:
    return jwt.encode(
        {"uid": uid, "exp": int(time.time()) + settings.jwt_ttl},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def require_user(
    auth: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
):
    if not auth:
        raise HTTPException(status_code=401, detail="需要登录")
    try:
        payload = jwt.decode(
            auth.credentials, settings.jwt_secret, algorithms=[settings.jwt_algorithm]
        )
        uid = payload["uid"]
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="登录已过期")
    except Exception:
        raise HTTPException(status_code=401, detail="无效的token")
    user = db.query(User).filter(User.id == uid).first()
    if not user:
        raise HTTPException(status_code=401, detail="用户不存在")
    return user


def require_admin(user: User = Depends(require_user)):
    if user.role != UserRole.admin:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user


@router.post("/register")
def register(req: RegisterReq, request: Request, db: Session = Depends(get_db)):
    rate_limiter.check(f"register:{request.client.host}", max_requests=5, window_sec=60)
    if db.query(User).filter(User.email == req.email).first():
        raise HTTPException(status_code=400, detail="邮箱已注册")
    if len(req.password) < 6:
        raise HTTPException(status_code=400, detail="密码至少6位")

    bonus_row = (
        db.query(Setting).filter(Setting.key == "register_bonus_credits").first()
    )
    bonus = int(bonus_row.value) if bonus_row else 50

    user = User(
        email=req.email,
        password_hash=_hash(req.password),
        credits=bonus,
        role=UserRole.user,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = _create_token(user.id)
    return {
        "token": token,
        "user": {
            "id": user.id,
            "email": user.email,
            "credits": user.credits,
            "role": user.role.value,
        },
    }


@router.post("/login")
def login(req: LoginReq, request: Request, db: Session = Depends(get_db)):
    rate_limiter.check(f"login:{request.client.host}", max_requests=10, window_sec=60)
    user = db.query(User).filter(User.email == req.email).first()
    if not user or not _verify(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="邮箱或密码错误")
    if user.disabled:
        raise HTTPException(status_code=403, detail="账号已被禁用")
    token = _create_token(user.id)
    return {
        "token": token,
        "user": {
            "id": user.id,
            "email": user.email,
            "credits": user.credits,
            "role": user.role.value,
        },
    }


@router.post("/password")
def change_password(
    req: ChangePasswordReq,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    if not _verify(req.old_password, user.password_hash):
        raise HTTPException(status_code=400, detail="旧密码错误")
    if len(req.new_password) < 6:
        raise HTTPException(status_code=400, detail="新密码至少6位")
    user.password_hash = _hash(req.new_password)
    db.commit()
    return {"status": "success"}
