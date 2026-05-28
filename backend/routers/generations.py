from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel

from database import get_db
from models import User, Generation, GenerationStatus, Setting, Style
from providers import get_active_provider, get_provider_by_name
from providers.base import VideoTask
from routers.auth import require_user

router = APIRouter(prefix="/api/generations", tags=["generation"])


class GenerateReq(BaseModel):
    prompt: str
    style_id: str
    provider: str | None = None


@router.post("")
def start_generation(
    req: GenerateReq,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    cost_row = (
        db.query(Setting).filter(Setting.key == "generation_cost").first()
    )
    cost = int(cost_row.value) if cost_row else 10

    # Row lock to prevent concurrent credit deduction
    user_row = db.query(User).filter(User.id == user.id).with_for_update().first()
    if user_row.credits < cost:
        raise HTTPException(status_code=400, detail=f"点数不足，需 {cost} 点")

    style = db.query(Style).filter(Style.id == req.style_id).first()
    gen = Generation(
        user_id=user.id,
        prompt=req.prompt,
        style_id=req.style_id,
        style_name=style.name if style else req.style_id,
        credits_cost=cost,
    )
    user_row.credits -= cost
    db.add(gen)
    db.commit()
    db.refresh(gen)

    # Submit to video provider
    provider = get_active_provider(db)
    if provider:
        task = VideoTask(
            prompt=req.prompt,
            style=req.style_id,
            duration_sec=5,
        )
        try:
            task_id = provider.submit_task(task)
            gen.provider = provider.name()
            gen.external_task_id = task_id
            db.commit()
            from workers.worker import get_worker
            w = get_worker()
            if w:
                w.enqueue(gen.id, provider.name())
        except Exception as e:
            gen.status = GenerationStatus.failed
            gen.error_message = str(e)[:500]
            user_row.credits += cost  # refund
            db.commit()

    return {
        "generation_id": gen.id,
        "status": gen.status.value,
        "credits_remaining": user_row.credits,
    }


@router.get("/{gid}/status")
def get_status(
    gid: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    gen = (
        db.query(Generation)
        .filter(Generation.id == gid, Generation.user_id == user.id)
        .first()
    )
    if not gen:
        raise HTTPException(status_code=404, detail="生成记录不存在")
    # Refresh expiring video URL (>20h old)
    from datetime import datetime, timezone, timedelta
    if gen.status == GenerationStatus.completed and gen.video_url and gen.video_url_fetched_at:
        age = datetime.now(timezone.utc) - gen.video_url_fetched_at
        if age > timedelta(hours=20):
            provider = get_provider_by_name(gen.provider) if gen.provider else None
            if provider:
                try:
                    result = provider.query_task(gen.external_task_id)
                    if result and result.video_url:
                        gen.video_url = result.video_url
                        gen.video_url_fetched_at = datetime.now(timezone.utc)
                        db.commit()
                except Exception:
                    pass  # Keep stale URL if refresh fails

    return {
        "id": gen.id,
        "status": gen.status.value,
        "progress": gen.progress,
        "video_url": gen.video_url,
        "duration": gen.duration,
        "prompt": gen.prompt,
        "style_name": gen.style_name,
        "credits_cost": gen.credits_cost,
        "provider": gen.provider,
        "error_message": gen.error_message,
        "created_at": gen.created_at.isoformat() if gen.created_at else "",
    }


@router.delete("/{gid}")
def delete_generation(
    gid: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    gen = (
        db.query(Generation)
        .filter(Generation.id == gid, Generation.user_id == user.id)
        .first()
    )
    if not gen:
        raise HTTPException(status_code=404, detail="生成记录不存在")
    db.delete(gen)
    db.commit()
    return {"status": "success"}


@router.get("")
def list_generations(
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    gens = (
        db.query(Generation)
        .filter(Generation.user_id == user.id)
        .order_by(Generation.created_at.desc())
        .all()
    )
    return {
        "generations": [
            {
                "id": g.id,
                "prompt": g.prompt,
                "status": g.status.value,
                "video_url": g.video_url,
                "duration": g.duration,
                "style_name": g.style_name,
                "credits_cost": g.credits_cost,
                "created_at": g.created_at.isoformat() if g.created_at else "",
            }
            for g in gens
        ]
    }
