"""Shared video engine used by BOTH pipelines.

    V1: ShortsOrchestrator  -> render_short()  -> build_video()
    V2: render_video tool   ----------------------> build_video()

What it does for each scene of a script:
  1. Generates scene art with Cloudflare FLUX (one consistent character + style across the video).
  2. Lays the square art over a blurred copy of itself so it fills a 9:16 frame.
  3. Animates the still with ffmpeg (slow zoom / pan, alternating per scene) and fades the caption in.
  4. Splits the voice-over time across scenes by how many words each scene speaks, then muxes the audio.

If image generation is not configured, runs out of quota or fails, the affected scenes fall back to the
plain text card, so a render never fails just because art is unavailable.

Script format (all keys except `scenes` are optional):
    {
      "title": "...",
      "character": "a friendly round robot mascot with big blue eyes and an orange scarf",
      "scenes": [{"on_screen_text": "...", "narration_segment": "...", "visual_prompt": "..."}]
    }
"""
import math
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from app.config import settings
from app.logging_config import get_logger
from app.services.image_gen import ImageError, ImageFatalError, ImageGenerator, ImageUnavailable

log = get_logger("yt.video")

MAX_SCENES = 12
_UPSCALE = 2  # zoompan works on an upscaled frame; this avoids visible jitter on slow motion


# ----------------------------------------------------------------------------- helpers

def run_tool(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    """Run an external tool; on failure log and raise with the tool's own stderr."""
    log.debug("Running: %s", " ".join(cmd))
    try:
        return subprocess.run(cmd, check=True, capture_output=True, text=True, **kwargs)
    except FileNotFoundError:
        log.error("%s not found on PATH. Install FFmpeg and restart the terminal/IDE.", cmd[0])
        raise
    except subprocess.CalledProcessError as exc:
        tail = (exc.stderr or "").strip()[-1500:]
        log.error("%s failed (exit %s). stderr tail:\n%s", cmd[0], exc.returncode, tail)
        raise RuntimeError(f"{cmd[0]} failed (exit {exc.returncode}): {tail}") from exc


def _font(size: int):
    for candidate in ("C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/Arial.ttf"):
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        test = (line + " " + word).strip()
        if draw.textbbox((0, 0), test, font=font)[2] <= max_width:
            line = test
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


@dataclass
class VideoResult:
    video_path: Path
    duration: float
    scenes: int
    ai_images: int
    fallback_scenes: int
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "video_path": str(self.video_path),
            "duration_seconds": round(self.duration, 1),
            "scenes": self.scenes,
            "ai_images": self.ai_images,
            "fallback_scenes": self.fallback_scenes,
            "notes": self.notes,
        }


# ----------------------------------------------------------------------------- frames

def _scene_prompt(script: dict, scene: dict) -> str:
    visual = str(scene.get("visual_prompt") or "").strip()
    if not visual:
        topic = str(scene.get("on_screen_text") or script.get("title") or "an interesting idea").strip()
        visual = f"an illustration that represents: {topic}"
    character = str(script.get("character") or "").strip()
    subject = f"{character}. {visual}" if character else visual
    return f"{subject}. Style: {settings.visual_style}"


def _compose_art_frame(art: Image.Image, width: int, height: int) -> Image.Image:
    """Square (or any) art over a blurred, darkened copy of itself, leaving room for captions below."""
    small = ImageOps.fit(art, (width // 4, height // 4), method=Image.Resampling.LANCZOS)
    background = small.filter(ImageFilter.GaussianBlur(10)).resize((width, height), Image.Resampling.BICUBIC)
    background = ImageEnhance.Brightness(background).enhance(0.5)

    box = (width - 80, int(height * 0.56))
    fg = ImageOps.contain(art, box, method=Image.Resampling.LANCZOS)
    mask = Image.new("L", fg.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, fg.size[0] - 1, fg.size[1] - 1), radius=44, fill=255)
    x = (width - fg.size[0]) // 2
    y = int(height * 0.38) - fg.size[1] // 2
    background.paste(fg, (x, y), mask)
    ImageDraw.Draw(background).rounded_rectangle(
        (x, y, x + fg.size[0] - 1, y + fg.size[1] - 1), radius=44, outline=(255, 255, 255), width=4
    )
    return background


def _compose_card_frame(width: int, height: int) -> Image.Image:
    img = Image.new("RGB", (width, height), (13, 19, 35))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((55, 250, width - 55, height - 260), radius=42, fill=(25, 39, 68), outline=(85, 145, 220), width=5)
    draw.text((75, height - 190), "DAILY SHORTS", font=_font(38), fill=(130, 190, 255))
    return img


def _caption_overlay(text: str, width: int, height: int, y_center: int) -> Image.Image:
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    text = (text or "").strip()
    if not text:
        return overlay
    draw = ImageDraw.Draw(overlay)
    font = _font(68)
    lines = _wrap(draw, text, font, width - 170)[:3]
    line_h = 88
    y = y_center - (len(lines) * line_h) // 2
    for line in lines:
        box = draw.textbbox((0, 0), line, font=font)
        draw.text(
            ((width - (box[2] - box[0])) // 2, y), line, font=font,
            fill="white", stroke_width=7, stroke_fill=(0, 0, 0),
        )
        y += line_h
    return overlay


def _build_frames(script: dict, scenes: list[dict], work: Path, width: int, height: int) -> tuple[list[bool], list[str]]:
    """Writes frame_NNN.png and caption_NNN.png per scene. Returns (is_ai_art per scene, notes)."""
    notes: list[str] = []
    generator = None
    try:
        generator = ImageGenerator()
    except ImageUnavailable as exc:
        notes.append(f"AI images off: {exc}. Used text cards.")
        log.warning("AI images off (%s) -> text cards", exc)

    is_ai: list[bool] = []
    for idx, scene in enumerate(scenes):
        art = None
        if generator:
            art_path = work / f"art_{idx:03d}.jpg"
            if art_path.exists() and art_path.stat().st_size > 0:
                art = Image.open(art_path).convert("RGB")  # a retry of the same render does not spend quota again
                log.info("Scene %d/%d: reusing saved art", idx + 1, len(scenes))
            else:
                prompt = _scene_prompt(script, scene)
                log.info("Scene %d/%d: generating art | %s", idx + 1, len(scenes), prompt[:160])
                try:
                    art = generator.generate(prompt)
                    art.save(art_path, quality=92)
                except ImageFatalError as exc:
                    generator = None
                    notes.append(str(exc))
                    log.error("Stopping AI images for this video: %s", exc)
                except ImageError as exc:
                    notes.append(f"Scene {idx + 1}: image failed ({exc}); used a text card.")
                    log.warning("Scene %d: image failed: %s", idx + 1, exc)

        if art is not None:
            frame = _compose_art_frame(art, width, height)
            caption = _caption_overlay(scene.get("on_screen_text", ""), width, height, int(height * 0.72))
        else:
            frame = _compose_card_frame(width, height)
            caption = _caption_overlay(scene.get("on_screen_text", ""), width, height, height // 2)
        frame.save(work / f"frame_{idx:03d}.png")
        caption.save(work / f"caption_{idx:03d}.png")
        is_ai.append(art is not None)
    return is_ai, notes


# ----------------------------------------------------------------------------- animation

def _scene_frame_counts(scenes: list[dict], total_frames: int) -> list[int]:
    """Split the audio across scenes in proportion to the words each scene speaks."""
    weights = [max(len(str(s.get("narration_segment") or "").split()), 3) for s in scenes]
    total_w = sum(weights)
    counts = [max(int(total_frames * w / total_w), 15) for w in weights]
    counts[-1] = max(15, total_frames - sum(counts[:-1]))  # last scene absorbs rounding so video length == audio length
    return counts


def _motion(idx: int, n: int) -> tuple[str, str, str]:
    """zoompan (z, x, y) expressions. Cycles through zoom in, pan right, zoom out, pan left."""
    centre_x, centre_y = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    kind = idx % 4
    if kind == 0:
        return f"1+0.12*on/{n}", centre_x, centre_y
    if kind == 1:
        return "1.12", f"(iw-iw/zoom)*on/{n}", centre_y
    if kind == 2:
        return f"1.12-0.12*on/{n}", centre_x, centre_y
    return "1.12", f"(iw-iw/zoom)*(1-on/{n})", centre_y


def _render_clip(work: Path, idx: int, n_frames: int, width: int, height: int, fps: int) -> Path:
    z, x, y = _motion(idx, n_frames)
    clip = work / f"clip_{idx:03d}.mp4"
    graph = (
        f"[0:v]scale={width * _UPSCALE}:{height * _UPSCALE}:flags=lanczos,"
        f"zoompan=z='{z}':x='{x}':y='{y}':d={n_frames}:s={width}x{height}:fps={fps}[bg];"
        f"[1:v]format=rgba,fade=t=in:st=0.12:d=0.28:alpha=1[cap];"
        f"[bg][cap]overlay=0:0:shortest=1,fade=t=in:st=0:d=0.15,format=yuv420p[v]"
    )
    run_tool([
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(work / f"frame_{idx:03d}.png"),
        "-loop", "1", "-framerate", str(fps), "-t", f"{n_frames / fps:.3f}", "-i", str(work / f"caption_{idx:03d}.png"),
        "-filter_complex", graph, "-map", "[v]", "-frames:v", str(n_frames), "-r", str(fps),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(clip),
    ])
    return clip


# ----------------------------------------------------------------------------- public API

def build_video(script: dict, audio_path: Path, output_path: Path) -> VideoResult:
    """Render a vertical Short from a script dict and a voice-over file. Requires ffmpeg/ffprobe on PATH."""
    width, height, fps = settings.video_width, settings.video_height, settings.video_fps
    audio_path = Path(audio_path).resolve()
    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    scenes = [s for s in (script.get("scenes") or []) if isinstance(s, dict)][:MAX_SCENES]
    if not scenes:
        scenes = [{"on_screen_text": script.get("title", "Watch this"), "narration_segment": ""}]

    probe = run_tool(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                      "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)])
    duration = float(probe.stdout.strip())
    total_frames = math.ceil(duration * fps)
    counts = _scene_frame_counts(scenes, total_frames)
    log.info("Building video: %d scenes, %.1fs audio, frames per scene %s", len(scenes), duration, counts)

    work = output_path.parent / f"frames_{output_path.stem}"
    work.mkdir(parents=True, exist_ok=True)

    is_ai, notes = _build_frames(script, scenes, work, width, height)

    clips = []
    for idx, n_frames in enumerate(counts):
        log.info("Animating scene %d/%d (%d frames, %s art)", idx + 1, len(scenes), n_frames, "AI" if is_ai[idx] else "card")
        clips.append(_render_clip(work, idx, n_frames, width, height, fps))

    listing = work / "clips.txt"
    listing.write_text("".join(f"file '{c.name}'\n" for c in clips), encoding="utf-8")
    log.info("Joining clips and adding audio -> %s", output_path)
    run_tool([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing), "-i", str(audio_path),
        "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
        "-movflags", "+faststart", str(output_path),
    ])

    result = VideoResult(
        video_path=output_path, duration=duration, scenes=len(scenes),
        ai_images=sum(is_ai), fallback_scenes=len(scenes) - sum(is_ai), notes=notes,
    )
    log.info("Video ready: %s (%d bytes) | AI images %d, text-card scenes %d",
             output_path.name, output_path.stat().st_size, result.ai_images, result.fallback_scenes)
    if not settings.keep_render_frames:
        shutil.rmtree(work, ignore_errors=True)
    return result
