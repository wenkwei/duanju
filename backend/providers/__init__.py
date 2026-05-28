from typing import Optional
from sqlalchemy.orm import Session
from models import Setting
from providers.base import VideoProvider
from providers.kling import KlingProvider
from providers.tongyi import TongyiProvider

_providers: dict[str, VideoProvider] = {}


def init_providers():
    p: list[VideoProvider] = [KlingProvider(), TongyiProvider()]
    _providers.clear()
    for prov in p:
        _providers[prov.name()] = prov


def get_provider_by_name(name: str) -> Optional[VideoProvider]:
    return _providers.get(name)


def get_active_provider(db: Session) -> VideoProvider:
    row = db.query(Setting).filter(Setting.key == "active_provider").first()
    name = row.value if row else ""
    if name and name in _providers:
        return _providers[name]
    return _providers.get("kling", next(iter(_providers.values()), None))
