from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from models import Style

router = APIRouter(prefix="/api/styles", tags=["styles"])


@router.get("")
def list_styles(db: Session = Depends(get_db)):
    styles = db.query(Style).all()
    return {
        "styles": [
            {
                "id": s.id,
                "name": s.name,
                "description": s.description,
                "preview_color": s.preview_color,
                "icon": s.icon,
            }
            for s in styles
        ]
    }
