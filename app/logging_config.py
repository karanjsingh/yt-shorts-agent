"""Central logging setup.

Loggers:
  yt      parent logger -> console + logs/app.log (everything)
  yt.v1   V1 pipeline   -> also logs/v1_pipeline.log
  yt.v2   V2 deep agent -> also logs/v2_agent.log

FileHandler (not RotatingFileHandler) is used on purpose: on Windows, several processes
(API, reloader, Celery worker) write to the same files and size-based rotation fails there.
"""
import logging
import sys
from pathlib import Path

from app.config import settings

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
_configured = False


def _file_handler(name: str, fmt: logging.Formatter) -> logging.FileHandler:
    handler = logging.FileHandler(LOG_DIR / name, encoding="utf-8", delay=True)
    handler.setFormatter(fmt)
    return handler


def setup_logging() -> None:
    """Idempotent: safe to call from every entry point (API, Celery, scripts)."""
    global _configured
    if _configured:
        return
    _configured = True

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    fmt = logging.Formatter(_FORMAT)

    # Windows consoles often use cp1252; trend titles and LLM text can contain other scripts/emoji.
    # Replace what can't be encoded instead of letting every log line raise UnicodeEncodeError.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(fmt)

    root = logging.getLogger("yt")
    root.setLevel(level)
    root.propagate = False
    root.addHandler(console)
    root.addHandler(_file_handler("app.log", fmt))

    # Child loggers propagate to "yt", so they reach the console and app.log as well.
    logging.getLogger("yt.v1").addHandler(_file_handler("v1_pipeline.log", fmt))
    logging.getLogger("yt.v2").addHandler(_file_handler("v2_agent.log", fmt))


def get_logger(name: str) -> logging.Logger:
    setup_logging()
    return logging.getLogger(name)
