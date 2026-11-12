import time
from datetime import datetime
from uuid import uuid4
from app.database import SessionLocal
from app.logging_config import get_logger
from app.models import DeepAgentTask
from app.agents.deep_agent_runtime import invoke, WORKSPACE

log = get_logger("yt.v2.tasks")

def create_task(prompt: str, task_type: str = "shorts_pipeline") -> str:
    task_id = str(uuid4())
    db = SessionLocal()
    try:
        db.add(DeepAgentTask(id=task_id, task_type=task_type, prompt=prompt, status="queued", workspace_path=str(WORKSPACE)))
        db.commit()
    finally: db.close()
    log.info("Task created id=%s type=%s prompt=%r", task_id, task_type, prompt[:200])
    return task_id

def execute_task(task_id: str):
    db = SessionLocal()
    try:
        row = db.get(DeepAgentTask, task_id)
        if not row: raise ValueError(f"Unknown Deep Agent task {task_id}")
        row.status = "running"; row.started_at = datetime.utcnow(); db.commit()
        prompt = row.prompt
    finally: db.close()
    log.info("=== V2 task START id=%s ===", task_id)
    t0 = time.perf_counter()
    try:
        response = invoke(prompt, task_id)
        # Normalize SDK response into JSON-serializable task result.
        messages = response.get("messages", []) if isinstance(response, dict) else []
        final = str(messages[-1].content) if messages and getattr(messages[-1], "content", None) is not None else str(response)
        result = {"output": final, "workspace": str(WORKSPACE)}
        db = SessionLocal()
        try:
            row = db.get(DeepAgentTask, task_id); row.status="completed"; row.result=result; row.finished_at=datetime.utcnow(); db.commit()
        finally: db.close()
        log.info("=== V2 task DONE id=%s in %.1fs (%d messages, output %d chars) ===", task_id, time.perf_counter() - t0, len(messages), len(final))
        log.info("Final output: %s", final[:1000])
        return result
    except Exception as exc:
        log.exception("=== V2 task FAILED id=%s after %.1fs: %s ===", task_id, time.perf_counter() - t0, exc)
        db = SessionLocal()
        try:
            row = db.get(DeepAgentTask, task_id); row.status="failed"; row.error=str(exc); row.finished_at=datetime.utcnow(); db.commit()
        finally: db.close()
        raise
