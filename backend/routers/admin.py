from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from pydantic import BaseModel
from typing import Optional

from database import get_db
from models import (
    User,
    Generation,
    GenerationStatus,
    Style,
    Setting,
    Order,
    OrderStatus,
    UserRole,
)
from routers.auth import require_admin

router = APIRouter(prefix="/api/admin", tags=["admin"])


# ── Dashboard ──


@router.get("/dashboard")
def dashboard(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    total_users = db.query(func.count(User.id)).scalar()
    total_generations = db.query(func.count(Generation.id)).scalar()
    total_spent = db.query(func.coalesce(func.sum(Generation.credits_cost), 0)).scalar()
    total_credits = db.query(func.coalesce(func.sum(User.credits), 0)).scalar()
    today = datetime.now(timezone.utc).date()
    active_today = (
        db.query(func.count(Generation.id))
        .filter(Generation.created_at >= today)
        .scalar()
    )
    pending = (
        db.query(func.count(Generation.id))
        .filter(
            Generation.status.in_(
                [GenerationStatus.pending, GenerationStatus.processing]
            )
        )
        .scalar()
    )

    daily_stats = []
    for i in range(6, -1, -1):
        d = (datetime.now(timezone.utc) - timedelta(days=i)).date()
        count = (
            db.query(func.count(Generation.id))
            .filter(func.date(Generation.created_at) == d)
            .scalar()
        )
        daily_stats.append({"date": d, "count": count})

    return {
        "total_users": total_users,
        "total_generations": total_generations,
        "total_credits_spent": total_spent,
        "total_credits_in_system": total_credits,
        "active_today": active_today,
        "daily_stats": daily_stats,
        "queue_count": pending,
    }


# ── Users ──


@router.get("/users")
def list_users(
    admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    users = db.query(User).all()
    return {
        "users": [
            {
                "id": u.id,
                "email": u.email,
                "credits": u.credits,
                "role": u.role.value,
                "disabled": u.disabled,
                "total_generated": u.total_generated,
                "created_at": u.created_at.isoformat() if u.created_at else "",
            }
            for u in users
        ]
    }


class UserUpdateReq(BaseModel):
    credits: Optional[int] = None
    role: Optional[str] = None
    disabled: Optional[bool] = None


@router.put("/users/{target_id}")
def update_user(
    target_id: str,
    req: UserUpdateReq,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == target_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    if target_id == admin.id and req.role == "user":
        raise HTTPException(status_code=400, detail="不能取消自己的管理员权限")
    if target_id == admin.id and req.disabled is True:
        raise HTTPException(status_code=400, detail="不能禁用自己")
    if req.credits is not None:
        user.credits = req.credits
    if req.role is not None:
        user.role = UserRole(req.role)
    if req.disabled is not None:
        user.disabled = req.disabled
    db.commit()
    return {"status": "success"}


# ── Generations ──


@router.get("/generations")
def list_generations(
    limit: Optional[int] = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Generation).order_by(Generation.created_at.desc())
    if limit:
        q = q.limit(limit)
    gens = q.all()
    return {
        "generations": [
            {
                "id": g.id,
                "prompt": g.prompt,
                "style_name": g.style_name,
                "status": g.status.value,
                "credits_cost": g.credits_cost,
                "created_at": g.created_at.isoformat() if g.created_at else "",
            }
            for g in gens
        ]
    }


@router.delete("/generations/{gid}")
def delete_generation(
    gid: str,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    gen = db.query(Generation).filter(Generation.id == gid).first()
    if not gen:
        raise HTTPException(status_code=404, detail="生成记录不存在")
    db.delete(gen)
    db.commit()
    return {"status": "success"}


# ── Styles CRUD ──


@router.get("/styles")
def list_styles(
    admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    styles = db.query(Style).all()
    return {
        "styles": [
            {
                "id": s.id,
                "name": s.name,
                "description": s.description,
                "preview_color": s.preview_color,
                "icon": s.icon,
                "prompt_template": s.prompt_template,
            }
            for s in styles
        ]
    }


class StyleCreateReq(BaseModel):
    id: str
    name: str
    description: str = ""
    preview_color: str = "#6366f1"
    prompt_template: str = "{prompt}"
    icon: str = "🎬"


class StyleUpdateReq(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    preview_color: Optional[str] = None
    prompt_template: Optional[str] = None
    icon: Optional[str] = None


@router.post("/styles")
def create_style(
    req: StyleCreateReq,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if db.query(Style).filter(Style.id == req.id).first():
        raise HTTPException(status_code=400, detail="风格ID已存在")
    db.add(Style(**req.model_dump()))
    db.commit()
    return {"status": "success"}


@router.put("/styles/{sid}")
def update_style(
    sid: str,
    req: StyleUpdateReq,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    style = db.query(Style).filter(Style.id == sid).first()
    if not style:
        raise HTTPException(status_code=404, detail="风格不存在")
    for k, v in req.model_dump(exclude_none=True).items():
        setattr(style, k, v)
    db.commit()
    return {"status": "success"}


@router.delete("/styles/{sid}")
def delete_style(
    sid: str,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    style = db.query(Style).filter(Style.id == sid).first()
    if not style:
        raise HTTPException(status_code=404, detail="风格不存在")
    db.delete(style)
    db.commit()
    return {"status": "success"}


# ── Settings ──


@router.get("/settings")
def get_settings(
    admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    rows = db.query(Setting).all()
    return {r.key: r.value for r in rows}


class SettingsUpdateReq(BaseModel):
    generation_cost: Optional[int] = None
    register_bonus_credits: Optional[int] = None
    active_provider: Optional[str] = None


@router.put("/settings")
def update_settings(
    req: SettingsUpdateReq,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if req.generation_cost is not None:
        s = (
            db.query(Setting)
            .filter(Setting.key == "generation_cost")
            .first()
        )
        if not s:
            s = Setting(key="generation_cost")
            db.add(s)
        s.value = str(req.generation_cost)
    if req.active_provider is not None:
        s = db.query(Setting).filter(Setting.key == "active_provider").first()
        if not s:
            s = Setting(key="active_provider")
            db.add(s)
        s.value = req.active_provider
    if req.register_bonus_credits is not None:
        s = (
            db.query(Setting)
            .filter(Setting.key == "register_bonus_credits")
            .first()
        )
        if not s:
            s = Setting(key="register_bonus_credits")
            db.add(s)
        s.value = str(req.register_bonus_credits)
    db.commit()
    rows = db.query(Setting).all()
    return {r.key: r.value for r in rows}
