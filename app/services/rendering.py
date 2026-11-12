"""Backwards-compatible entry point. All rendering now lives in app.services.video_engine,
which both the V1 orchestrator and the V2 agent tools use."""
from pathlib import Path

from app.services.video_engine import build_video, run_tool as _run  # noqa: F401  (_run re-exported)


def render_short(script: dict, audio_path: Path, output_path: Path) -> float:
    """Render a Short and return its duration in seconds."""
    return build_video(script, audio_path, output_path).duration
