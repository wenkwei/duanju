"""AI 极短剧生成平台 — 后端 API (Production)"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from pathlib import Path

from config import settings
from database import engine, Base
from routers import auth, users, styles, generations, payments, admin
from routers.users import credits_router

app = FastAPI(title="AI 极短剧生成平台", version="2.0.0")

# CORS
origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册 API 路由（必须在静态文件挂载之前）
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(styles.router)
app.include_router(generations.router)
app.include_router(payments.router)
app.include_router(admin.router)
app.include_router(credits_router)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@app.get("/")
def index():
    return FileResponse(str(FRONTEND_DIR / "index.html"))


@app.get("/admin")
def admin_page():
    return FileResponse(str(FRONTEND_DIR / "admin.html"))


@app.on_event("startup")
def startup():
    # Validate critical config
    if not settings.jwt_secret or settings.jwt_secret == "change-me-to-a-random-secret":
        raise RuntimeError("DUANJU_JWT_SECRET must be configured")
    if not settings.kling_api_key and not settings.tongyi_api_key:
        print("WARN: No video provider API keys configured — generations will fail")

    Base.metadata.create_all(bind=engine)
    from providers import init_providers
    init_providers()
    from database import SessionLocal
    from models import Generation, GenerationStatus
    from workers.generation_worker import GenerationWorker
    from workers.worker import set_worker

    worker = GenerationWorker()
    set_worker(worker)
    worker.start()

    # Recover pending/processing tasks after restart
    db = SessionLocal()
    try:
        pending = db.query(Generation).filter(
            Generation.status.in_([GenerationStatus.pending, GenerationStatus.processing])
        ).all()
        for gen in pending:
            if gen.provider and gen.external_task_id:
                worker.enqueue(gen.id, gen.provider, delay_seconds=5)
    finally:
        db.close()


@app.on_event("shutdown")
def shutdown():
    from workers.worker import get_worker
    w = get_worker()
    if w:
        w.stop(timeout=30)


@app.get("/health")
def health():
    return {"status": "ok", "service": "ai-duanju", "version": "2.0.0"}


@app.get("/api/video/{vid}")
def serve_video(vid: str):
    video_path = Path(__file__).resolve().parent.parent / "videos" / f"{vid}.mp4"
    if video_path.exists():
        return FileResponse(str(video_path), media_type="video/mp4")
    return RedirectResponse(
        url="https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4"
    )
