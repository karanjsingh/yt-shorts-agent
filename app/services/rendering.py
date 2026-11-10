import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from app.config import settings

def _font(size: int):
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/Arial.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()

def _wrap(draw, text, font, max_width):
    words, lines, line = text.split(), [], ""
    for word in words:
        test = (line + " " + word).strip()
        if draw.textbbox((0, 0), test, font=font)[2] <= max_width:
            line = test
        else:
            if line: lines.append(line)
            line = word
    if line: lines.append(line)
    return lines

def render_short(script: dict, audio_path: Path, output_path: Path) -> float:
    # Requires ffmpeg installed and available on PATH.
    scenes = script.get("scenes") or [{"on_screen_text": script.get("title", "Watch this"), "narration_segment": ""}]
    width, height = settings.video_width, settings.video_height
    # ffmpeg runs with cwd=work below, so every path passed to it must be absolute.
    audio_path = Path(audio_path).resolve()
    output_path = Path(output_path).resolve()
    work = output_path.parent / f"frames_{output_path.stem}"
    work.mkdir(parents=True, exist_ok=True)
    font = _font(68)
    small = _font(38)
    for idx, scene in enumerate(scenes):
        img = Image.new("RGB", (width, height), (13, 19, 35))
        draw = ImageDraw.Draw(img)
        # simple branded card; generated visuals can be plugged into this renderer later
        draw.rounded_rectangle((55, 250, width-55, height-260), radius=42, fill=(25, 39, 68), outline=(85, 145, 220), width=5)
        title = scene.get("on_screen_text", "")
        lines = _wrap(draw, title, font, width-190)
        y = height//2 - (len(lines)*90)//2
        for line in lines:
            box = draw.textbbox((0,0), line, font=font)
            draw.text(((width-(box[2]-box[0]))//2, y), line, font=font, fill="white")
            y += 90
        label = "DAILY SHORTS"
        draw.text((75, height-190), label, font=small, fill=(130, 190, 255))
        img.save(work / f"scene_{idx:03d}.png")
    concat = work / "concat.txt"
    # Evenly allocate scene duration; audio duration is read by ffprobe.
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
        capture_output=True, text=True, check=True
    )
    duration = float(probe.stdout.strip())
    per_scene = max(2.0, duration / len(scenes))
    with concat.open("w", encoding="utf-8") as f:
        for idx in range(len(scenes)):
            f.write(f"file 'scene_{idx:03d}.png'\n")
            f.write(f"duration {per_scene:.3f}\n")
        f.write(f"file 'scene_{len(scenes)-1:03d}.png'\n")
    cmd = [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat),
        "-i", str(audio_path), "-vf",
        f"scale={width}:{height},format=yuv420p",
        "-r", str(settings.video_fps), "-c:v", "libx264", "-preset", "medium",
        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
        str(output_path)
    ]
    subprocess.run(cmd, cwd=str(work), check=True, capture_output=True, text=True)
    return duration
