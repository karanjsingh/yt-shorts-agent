@echo off
call .venv\Scripts\activate
celery -A app.celery_app.celery_app worker --loglevel=INFO --pool=solo
pause
