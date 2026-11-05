from pathlib import Path
from app.config import settings

class VoiceAgent:
    def create(self, narration: str, output_path: Path) -> Path:
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required for voice generation")
        from openai import OpenAI
        client = OpenAI(api_key=settings.openai_api_key)
        with client.audio.speech.with_streaming_response.create(
            model=settings.openai_tts_model,
            voice=settings.openai_tts_voice,
            input=narration,
            instructions="Speak clearly, energetically, and naturally for a short social video."
        ) as response:
            response.stream_to_file(str(output_path))
        return output_path
