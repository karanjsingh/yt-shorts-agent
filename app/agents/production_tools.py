"""Real production tools for the V2 Deep Agent.

These wrap the V1 building blocks so the agent can actually research trends, record
narration, render a video and run the quality check. Every tool returns a JSON-friendly
dict and never raises: on failure it returns {"error": "..."} so the agent can read the
problem and adapt instead of crashing the whole task.

Deliberately NOT provided: YouTube upload. Publishing stays a manual / V1 step.
"""
import time
import uuid
from pathlib import Path

from langchain_core.tools import tool

from app.config import settings
from app.logging_config import get_logger
from app.agents.trend_agent import TrendAgent
from app.agents.voice_agent import VoiceAgent
from app.agents.quality_agent import QualityAgent
from app.services.video_engine import build_video, run_tool as _run

log = get_logger("yt.v2.tools")

MAX_NARRATION_CHARS = 2500
MAX_SCENES = 12


def _media_root() -> Path:
    return settings.media_path.resolve()


def _safe_media_path(raw: str) -> Path:
    """Resolve a path supplied by the model and make sure it stays inside the media folder."""
    path = Path(raw)
    if not path.is_absolute():
        path = Path.cwd() / path
    path = path.resolve()
    if _media_root() not in path.parents:
        raise ValueError(f"Path must be inside the media folder ({_media_root()}): {raw}")
    return path


def _tool_result(name: str, started: float, result: dict) -> dict:
    log.info("tool %s finished in %.1fs -> %s", name, time.perf_counter() - started, result)
    return result


@tool
def discover_trends(geo: str = "IN", limit: int = 10) -> dict:
    """Fetch currently trending topics (Google Trends RSS, YouTube most-popular as fallback).

    Args:
        geo: Two-letter country code, e.g. "IN" or "US".
        limit: How many trending topics to return (1-20).
    Returns a dict with a list of trends (topic, summary, source_url) or an error.
    """
    started = time.perf_counter()
    log.info("tool discover_trends geo=%s limit=%s", geo, limit)
    try:
        items = TrendAgent().discover(geo=geo.strip().upper()[:2] or "IN", limit=max(1, min(int(limit), 20)))
        trends = [
            {"topic": i["topic"], "summary": i.get("summary", "")[:300], "source_url": i.get("source_url"), "source": i["source"]}
            for i in items
        ]
        if not trends:
            return _tool_result("discover_trends", started, {"error": "No trends returned (network issue or empty feed)."})
        return _tool_result("discover_trends", started, {"count": len(trends), "trends": trends})
    except Exception as exc:
        log.exception("discover_trends failed")
        return {"error": f"discover_trends failed: {exc}"}


@tool
def create_voiceover(narration: str) -> dict:
    """Turn narration text into an MP3 voice-over using text-to-speech.

    Args:
        narration: The full spoken script (plain text, about 35-55 seconds when read aloud,
            roughly 90-140 words). No stage directions or scene labels.
    Returns audio_path (use it in render_video) and duration_seconds, or an error.
    """
    started = time.perf_counter()
    narration = (narration or "").strip()
    log.info("tool create_voiceover (%d chars)", len(narration))
    if not narration:
        return {"error": "narration is empty"}
    if len(narration) > MAX_NARRATION_CHARS:
        return {"error": f"narration too long ({len(narration)} chars, max {MAX_NARRATION_CHARS}). Shorten it."}
    try:
        audio_path = _media_root() / "audio" / f"agent_{uuid.uuid4().hex[:10]}.mp3"
        audio_path.parent.mkdir(parents=True, exist_ok=True)
        VoiceAgent().create(narration, audio_path)
        probe = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                      "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)])
        duration = round(float(probe.stdout.strip()), 1)
        note = None
        if duration > settings.video_max_seconds:
            note = f"Audio is {duration}s, longer than the {settings.video_max_seconds}s Shorts limit. Shorten the narration and call again."
        return _tool_result("create_voiceover", started, {"audio_path": str(audio_path), "duration_seconds": duration, "warning": note})
    except Exception as exc:
        log.exception("create_voiceover failed")
        return {"error": f"create_voiceover failed: {exc}"}


@tool
def render_video(
    title: str,
    scenes: list[str],
    audio_path: str,
    character: str = "",
    visual_prompts: list[str] | None = None,
    narration_segments: list[str] | None = None,
) -> dict:
    """Render a vertical 1080x1920 animated MP4: AI cartoon art per scene, slow camera motion,
    captions and the voice-over. Uses the same video engine as the V1 pipeline.

    Args:
        title: Video title (used if no scenes are given).
        scenes: Ordered on-screen captions, one per scene (3-8 items, each under about 8 words).
        audio_path: The audio_path returned by create_voiceover.
        character: ONE sentence describing the single recurring cartoon character or mascot
            (look, colours, clothing). It is repeated in every scene's image prompt, so keep it
            concrete and easy to redraw consistently. Strongly recommended.
        visual_prompts: One picture description per scene (same order and length as scenes):
            the character's action, setting and mood. Describe visuals only, never text/words.
            If omitted, the picture is derived from the caption.
        narration_segments: The part of the narration spoken in each scene (same order and
            length as scenes). Used to time scenes with the voice-over; if omitted, time is
            split evenly.
    Returns video_path, duration_seconds, ai_images (scenes with generated art) and
    fallback_scenes (scenes that used a plain text card, with notes explaining why), or an error.
    """
    started = time.perf_counter()
    log.info("tool render_video title=%r scenes=%d audio=%s character=%r", title, len(scenes or []), audio_path, (character or "")[:80])
    try:
        audio = _safe_media_path(audio_path)
        if not audio.exists():
            return {"error": f"audio file not found: {audio_path}. Call create_voiceover first."}

        def _at(items, i):
            return str(items[i]).strip() if items and i < len(items) and items[i] else ""

        captions = [str(s).strip() for s in (scenes or [])][:MAX_SCENES]
        scene_dicts = [
            {"on_screen_text": text, "visual_prompt": _at(visual_prompts, i), "narration_segment": _at(narration_segments, i)}
            for i, text in enumerate(captions) if text
        ]
        script = {
            "title": title,
            "character": (character or "").strip(),
            "scenes": scene_dicts or [{"on_screen_text": title or "Watch this"}],
        }
        output = _media_root() / "rendered" / f"agent_{uuid.uuid4().hex[:10]}.mp4"
        output.parent.mkdir(parents=True, exist_ok=True)
        result = build_video(script, audio, output).to_dict()
        if result["fallback_scenes"]:
            result["warning"] = f"{result['fallback_scenes']} scene(s) used a plain text card instead of AI art."
        return _tool_result("render_video", started, result)
    except Exception as exc:
        log.exception("render_video failed")
        return {"error": f"render_video failed: {exc}"}


@tool
def quality_check(video_path: str) -> dict:
    """Validate a rendered video (must be 1080x1920 and between 5 and 60 seconds).

    Args:
        video_path: The video_path returned by render_video.
    Returns approved (true/false) plus measured duration, width and height, or an error.
    """
    started = time.perf_counter()
    log.info("tool quality_check %s", video_path)
    try:
        video = _safe_media_path(video_path)
        return _tool_result("quality_check", started, QualityAgent().validate(str(video)))
    except Exception as exc:
        log.exception("quality_check failed")
        return {"error": f"quality_check failed: {exc}"}
