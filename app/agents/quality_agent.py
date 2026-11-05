from pathlib import Path
import subprocess

class QualityAgent:
    def validate(self, video_path: str) -> dict:
        path = Path(video_path)
        if not path.exists() or path.stat().st_size < 50_000:
            return {"approved": False, "reason": "Video missing or unexpectedly small"}
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "stream=width,height,codec_name",
             "-show_entries", "format=duration", "-of", "json", str(path)],
            capture_output=True, text=True, check=True
        )
        import json
        data = json.loads(probe.stdout)
        streams = data.get("streams", [])
        video = next((s for s in streams if s.get("codec_name") is not None and "width" in s), {})
        duration = float(data.get("format", {}).get("duration", 0))
        ok = video.get("width") == 1080 and video.get("height") == 1920 and 5 <= duration <= 60
        return {"approved": bool(ok), "duration": duration, "width": video.get("width"), "height": video.get("height")}
