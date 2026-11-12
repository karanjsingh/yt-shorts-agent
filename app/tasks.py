from app.celery_app import celery_app
from app.agents.orchestrator import ShortsOrchestrator
from app.logging_config import get_logger

log = get_logger("yt.worker")

@celery_app.task(
    bind=True, name="app.tasks.generate_daily_shorts",
    autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 3}
)
def generate_daily_shorts(self, niche=None, publish=False):
    log.info("Celery V1 task %s started (attempt %d)", self.request.id, self.request.retries + 1)
    return ShortsOrchestrator().run_daily_pipeline(niche=niche, publish=publish)

@celery_app.task(bind=True, name="app.tasks.run_deep_agent_task", autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 2})
def run_deep_agent_task(self, task_id: str):
    log.info("Celery V2 task %s started for %s (attempt %d)", self.request.id, task_id, self.request.retries + 1)
    from app.agents.deep_tasks import execute_task
    return execute_task(task_id)
