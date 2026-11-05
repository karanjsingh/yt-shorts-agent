from celery.utils.log import get_task_logger
from app.celery_app import celery_app
from app.agents.orchestrator import ShortsOrchestrator

logger = get_task_logger(__name__)

@celery_app.task(
    bind=True, name="app.tasks.generate_daily_shorts",
    autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 3}
)
def generate_daily_shorts(self, niche=None, publish=False):
    logger.info("Starting daily Shorts pipeline")
    return ShortsOrchestrator().run_daily_pipeline(niche=niche, publish=publish)

@celery_app.task(bind=True, name="app.tasks.run_deep_agent_task", autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 2})
def run_deep_agent_task(self, task_id: str):
    from app.agents.deep_tasks import execute_task
    return execute_task(task_id)
