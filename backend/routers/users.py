from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import User, CreditsLog, Generation
from routers.auth import require_user

router = APIRouter(prefix="/api/user", tags=["user"])
credits_router = APIRouter(prefix="/api/credits", tags=["credits"])


@router.get("/profile")
def get_profile(user: User = Depends(require_user)):
    return {
        "id": user.id,
        "email": user.email,
        "credits": user.credits,
        "total_generated": user.total_generated,
        "role": user.role.value,
    }


@credits_router.get("/history")
def get_credits_history(
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    gens = (
        db.query(Generation)
        .filter(Generation.user_id == user.id)
        .order_by(Generation.created_at.desc())
        .all()
    )
    records = [
        {
            "type": "spend",
            "amount": -g.credits_cost,
            "reason": f"生成短剧「{g.prompt[:20]}」",
            "date": g.created_at.isoformat() if g.created_at else "",
        }
        for g in gens
    ]
    logs = (
        db.query(CreditsLog)
        .filter(CreditsLog.user_id == user.id)
        .order_by(CreditsLog.created_at.desc())
        .all()
    )
    for log in logs:
        records.append(
            {
                "type": "log",
                "amount": log.amount,
                "reason": log.reason,
                "date": log.created_at.isoformat() if log.created_at else "",
            }
        )
    records.sort(key=lambda r: r["date"], reverse=True)
    return {"records": records}
