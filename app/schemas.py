from pydantic import BaseModel, Field

class NicheCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    keywords: str = ""
    language: str = "en"

class GenerateRequest(BaseModel):
    niche: str | None = None
    publish: bool = False

class VideoOut(BaseModel):
    id: int
    status: str
    file_path: str | None = None
    youtube_video_id: str | None = None
    class Config:
        from_attributes = True
