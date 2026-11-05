from datetime import datetime
from pathlib import Path
from sqlalchemy.orm import Session
from app.config import settings
from app.database import SessionLocal
from app.models import Trend, ContentIdea, Script, Video, Upload, AgentRun, Niche
from app.agents.trend_agent import TrendAgent
from app.agents.idea_agent import IdeaAgent
from app.agents.script_agent import ScriptAgent
from app.agents.voice_agent import VoiceAgent
from app.agents.quality_agent import QualityAgent
from app.services.rendering import render_short
from app.integrations.youtube import upload_video

class ShortsOrchestrator:
    def run_daily_pipeline(self, niche: str | None = None, publish: bool = False) -> dict:
        db = SessionLocal()
        run = AgentRun(stage="daily_pipeline", status="running")
        db.add(run); db.commit(); db.refresh(run)
        try:
            chosen_niche = niche or settings.niches[0]
            raw_trends = TrendAgent().discover(geo="IN", limit=20)
            if not raw_trends:
                raise RuntimeError("No trend items returned. Check internet access or configure YOUTUBE_API_KEY.")
            trend_data = raw_trends[0]
            trend = Trend(
                topic=trend_data["topic"], source=trend_data["source"],
                source_url=trend_data.get("source_url"), niche=chosen_niche,
                score=float(trend_data.get("score", 0)), summary=trend_data.get("summary", "")
            )
            db.add(trend); db.commit(); db.refresh(trend)

            idea_data = IdeaAgent().generate(trend_data, chosen_niche)
            idea = ContentIdea(
                trend_id=trend.id, niche=chosen_niche, title=idea_data["title"],
                hook=idea_data["hook"], concept=idea_data["concept"],
                score=float(idea_data.get("score", 0))
            )
            db.add(idea); db.commit(); db.refresh(idea)

            script_data = ScriptAgent().generate(idea_data)
            script = Script(
                idea_id=idea.id, narration=script_data["narration"],
                scenes=script_data["scenes"], title=script_data["title"],
                description=script_data.get("description", "") + "\n\n" + " ".join(script_data.get("hashtags", [])),
                hashtags=" ".join(script_data.get("hashtags", [])), status="generated"
            )
            db.add(script); db.commit(); db.refresh(script)

            video = Video(script_id=script.id, status="rendering")
            db.add(video); db.commit(); db.refresh(video)

            media_dir = settings.media_path
            audio_path = media_dir / "audio" / f"video_{video.id}.mp3"
            output_path = media_dir / "rendered" / f"short_{video.id}.mp4"
            audio_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            VoiceAgent().create(script.narration, audio_path)
            duration = render_short(script_data, audio_path, output_path)
            report = QualityAgent().validate(str(output_path))
            video.file_path = str(output_path.resolve())
            video.duration_seconds = duration
            video.quality_report = report
            video.status = "ready" if report["approved"] else "rejected"
            db.commit()

            if not report["approved"]:
                raise RuntimeError(f"Quality check failed: {report}")

            upload_result = None
            should_publish = publish or settings.auto_publish
            if should_publish:
                privacy = settings.youtube_privacy_status
                if not settings.auto_publish and not publish:
                    privacy = "private"
                tags = [x.lstrip("#") for x in script.hashtags.split() if x.startswith("#")]
                yt_id = upload_video(str(output_path), script.title, script.description, tags, privacy)
                video.youtube_video_id = yt_id
                video.uploaded_at = datetime.utcnow()
                video.status = "uploaded"
                db.add(Upload(video_id=video.id, youtube_video_id=yt_id, privacy_status=privacy, status="completed"))
                db.commit()
                upload_result = {"youtube_video_id": yt_id, "privacy": privacy}

            run.status = "completed"
            run.finished_at = datetime.utcnow()
            run.details = {"video_id": video.id, "trend": trend.topic, "uploaded": bool(upload_result)}
            db.commit()
            return {"status": "completed", "video_id": video.id, "file_path": str(output_path.resolve()), "upload": upload_result}
        except Exception as exc:
            db.rollback()
            run.status = "failed"
            run.error = str(exc)
            run.finished_at = datetime.utcnow()
            db.add(run); db.commit()
            raise
        finally:
            db.close()
