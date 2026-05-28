"""Module-level singleton to break circular import between main.py and routers."""
from __future__ import annotations
from typing import Optional
from workers.generation_worker import GenerationWorker

_worker: Optional[GenerationWorker] = None


def get_worker() -> Optional[GenerationWorker]:
    return _worker


def set_worker(w: GenerationWorker):
    global _worker
    _worker = w
