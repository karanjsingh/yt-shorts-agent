import asyncio
from pathlib import Path

import edge_tts

from app.config import settings

class VoiceAgent:
    def create(self, narration: str, output_path: Path) -> Path:
        async def save_speech() -> None:
            communicator = edge_tts.Communicate(
                narration,
                voice=settings.tts_voice,
                rate="+5%",
            )
            await communicator.save(str(output_path))

        asyncio.run(save_speech())
        return output_path
