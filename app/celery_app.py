from celery import Celery
from celery.schedules import crontab
from app.config import settings
from app.logging_config import setup_logging

setup_logging()  # make sure "yt.*" loggers write to console and logs/ inside the worker too

celery_app = Celery(
    "yt_shorts",
    broker=settings.redis_url,
    backend=settings.celery_result_backend,
    include=["app.tasks"],
)
celery_app.conf.update(
    timezone=settings.timezone,
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "daily-shorts-generation": {
            "task": "app.tasks.generate_daily_shorts",
            "schedule": crontab(hour=settings.daily_publish_hour, minute=settings.daily_publish_minute),
        }
    },
)
