from datetime import datetime
from uuid import uuid4
from app.database import SessionLocal
from app.models import DeepAgentTask
from app.agents.deep_agent_runtime import invoke, WORKSPACE

def create_task(prompt: str, task_type: str = "shorts_pipeline") -> str:
    task_id = str(uuid4())
    db = SessionLocal()
    try:
        db.add(DeepAgentTask(id=task_id, task_type=task_type, prompt=prompt, status="queued", workspace_path=str(WORKSPACE)))
        db.commit()
    finally: db.close()
    return task_id

def execute_task(task_id: str):
    db = SessionLocal()
    try:
        row = db.get(DeepAgentTask, task_id)
        if not row: raise ValueError(f"Unknown Deep Agent task {task_id}")
        row.status = "running"; row.started_at = datetime.utcnow(); db.commit()
        prompt = row.prompt
    finally: db.close()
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
        return result
    except Exception as exc:
        db = SessionLocal()
        try:
            row = db.get(DeepAgentTask, task_id); row.status="failed"; row.error=str(exc); row.finished_at=datetime.utcnow(); db.commit()
        finally: db.close()
        raise
