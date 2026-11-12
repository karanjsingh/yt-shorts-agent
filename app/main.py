from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.config import settings
from app.logging_config import get_logger
from app.database import get_db
from app.models import Niche, Trend, Video, AgentRun
from app.schemas import NicheCreate, GenerateRequest
from app.tasks import generate_daily_shorts

log = get_logger("yt.api")

app = FastAPI(title=settings.app_name, version="1.0.0")

@app.on_event("startup")
def _log_startup():
    log.info("API started: provider=%s model=%s db=%s@%s log_level=%s",
             settings.llm_provider, settings.llm_model, settings.mysql_database, settings.mysql_host, settings.log_level)

@app.get("/")
def root():
    return {"app": settings.app_name, "docs": "/docs", "status": "running"}

@app.get("/api/v1/health")
def health():
    return {"status": "ok", "database": "configured", "redis": settings.redis_url.split("@")[-1]}

@app.get("/api/v1/niches")
def list_niches(db: Session = Depends(get_db)):
    return db.query(Niche).order_by(Niche.name).all()

@app.post("/api/v1/niches")
def create_niche(payload: NicheCreate, db: Session = Depends(get_db)):
    existing = db.query(Niche).filter(Niche.name == payload.name).first()
    if existing:
        raise HTTPException(409, "Niche already exists")
    item = Niche(name=payload.name, keywords=payload.keywords, language=payload.language)
    db.add(item); db.commit(); db.refresh(item)
    return item

@app.get("/api/v1/trends")
def list_trends(limit: int = 30, db: Session = Depends(get_db)):
    return db.query(Trend).order_by(desc(Trend.discovered_at)).limit(min(limit, 100)).all()

@app.get("/api/v1/videos")
def list_videos(limit: int = 30, db: Session = Depends(get_db)):
    return db.query(Video).order_by(desc(Video.created_at)).limit(min(limit, 100)).all()

@app.post("/api/v1/generate")
def trigger_generation(payload: GenerateRequest):
    task = generate_daily_shorts.delay(payload.niche, payload.publish)
    log.info("V1 queued via Celery task_id=%s niche=%r publish=%s", task.id, payload.niche, payload.publish)
    return {"message": "Pipeline queued", "task_id": task.id, "niche": payload.niche, "publish_requested": payload.publish}

@app.get("/api/v1/tasks/{task_id}")
def task_status(task_id: str):
    from celery.result import AsyncResult
    result = AsyncResult(task_id, app=generate_daily_shorts.app)
    return {"task_id": task_id, "state": result.state, "result": result.result if result.ready() else None}

@app.get("/api/v1/runs")
def list_runs(limit: int = 30, db: Session = Depends(get_db)):
    return db.query(AgentRun).order_by(desc(AgentRun.started_at)).limit(min(limit, 100)).all()

# V2: durable Deep Agents SDK task API
from app.models import DeepAgentTask
from app.agents.deep_tasks import create_task
from app.tasks import run_deep_agent_task
from uuid import UUID

@app.post("/api/v2/agent/tasks", status_code=202)
def submit_deep_agent_task(payload: dict, db: Session = Depends(get_db)):
    prompt = str(payload.get("prompt", "")).strip()
    if not prompt:
        raise HTTPException(422, "prompt is required")
    task_id = create_task(prompt, str(payload.get("task_type", "shorts_pipeline")))
    celery_result = run_deep_agent_task.delay(task_id)
    log.info("V2 queued via Celery task_id=%s celery_task_id=%s", task_id, celery_result.id)
    row = db.get(DeepAgentTask, task_id)
    row.celery_task_id = celery_result.id
    db.commit()
    return {"task_id": task_id, "celery_task_id": celery_result.id, "status": "queued", "workspace": settings.agent_workspace}

@app.get("/api/v2/agent/tasks/{task_id}")
def get_deep_agent_task(task_id: str, db: Session = Depends(get_db)):
    try: UUID(task_id)
    except ValueError: raise HTTPException(400, "task_id must be a UUID")
    row = db.get(DeepAgentTask, task_id)
    if not row: raise HTTPException(404, "task not found")
    return {"task_id": row.id, "task_type": row.task_type, "status": row.status, "prompt": row.prompt, "result": row.result, "error": row.error, "workspace": row.workspace_path, "created_at": row.created_at, "started_at": row.started_at, "finished_at": row.finished_at}

@app.get("/api/v2/agent/tasks")
def list_deep_agent_tasks(limit: int = 25, db: Session = Depends(get_db)):
    rows = db.query(DeepAgentTask).order_by(desc(DeepAgentTask.created_at)).limit(min(limit, 100)).all()
    return [{"task_id": r.id, "task_type": r.task_type, "status": r.status, "created_at": r.created_at, "finished_at": r.finished_at} for r in rows]

@app.get("/api/v2/agent/workspace")
def list_agent_workspace():
    from pathlib import Path
    base = Path(settings.agent_workspace).resolve()
    base.mkdir(parents=True, exist_ok=True)
    return {"root": str(base), "files": [str(p.relative_to(base)) for p in base.rglob("*") if p.is_file()]}

# Manual triggers: run the pipelines inline (no Celery / Redis / worker needed).
# These are plain `def` endpoints, so FastAPI runs them in a threadpool and the
# server stays responsive. The HTTP request blocks until the pipeline finishes.
from app.agents.orchestrator import ShortsOrchestrator
from app.agents.deep_tasks import execute_task

@app.post("/api/v1/generate/sync")
def trigger_generation_sync(payload: GenerateRequest):
    log.info("POST /api/v1/generate/sync niche=%r publish=%s", payload.niche, payload.publish)
    try:
        result = ShortsOrchestrator().run_daily_pipeline(niche=payload.niche, publish=payload.publish)
    except Exception as exc:
        raise HTTPException(500, f"Pipeline failed: {exc}")
    return {"message": "Pipeline completed", "niche": payload.niche, "publish_requested": payload.publish, "result": result}

@app.post("/api/v2/agent/tasks/sync")
def submit_deep_agent_task_sync(payload: dict):
    log.info("POST /api/v2/agent/tasks/sync")
    prompt = str(payload.get("prompt", "")).strip()
    if not prompt:
        raise HTTPException(422, "prompt is required")
    task_id = create_task(prompt, str(payload.get("task_type", "shorts_pipeline")))
    try:
        result = execute_task(task_id)
    except Exception as exc:
        # execute_task already marked the DB row as failed.
        raise HTTPException(500, {"task_id": task_id, "status": "failed", "error": str(exc)})
    return {"task_id": task_id, "status": "completed", "result": result, "workspace": settings.agent_workspace}

# Serve the dashboard from the API at /dashboard (same origin, so no CORS setup is needed).
from pathlib import Path as _Path
from fastapi.staticfiles import StaticFiles

_dashboard_dir = _Path(__file__).resolve().parent.parent / "dashboard"
if _dashboard_dir.is_dir():
    app.mount("/dashboard", StaticFiles(directory=str(_dashboard_dir), html=True), name="dashboard")
