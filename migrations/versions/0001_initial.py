"""Initial schema for YouTube Shorts agent."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("niches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False, unique=True),
        sa.Column("keywords", sa.Text(), nullable=False, server_default=""),
        sa.Column("language", sa.String(20), nullable=False, server_default="en"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False))
    op.create_index("ix_niches_name", "niches", ["name"])
    op.create_table("trends",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("topic", sa.String(500), nullable=False),
        sa.Column("source", sa.String(80), nullable=False, server_default="google_trends_rss"),
        sa.Column("source_url", sa.String(1000)),
        sa.Column("niche", sa.String(160), nullable=False, server_default="general"),
        sa.Column("score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("discovered_at", sa.DateTime(), nullable=False),
        sa.Column("used", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_trends_topic", "trends", ["topic"])
    op.create_table("content_ideas",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("trend_id", sa.Integer(), sa.ForeignKey("trends.id")),
        sa.Column("niche", sa.String(160), nullable=False),
        sa.Column("title", sa.String(250), nullable=False),
        sa.Column("hook", sa.Text(), nullable=False),
        sa.Column("concept", sa.Text(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False))
    op.create_table("scripts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("idea_id", sa.Integer(), sa.ForeignKey("content_ideas.id"), nullable=False),
        sa.Column("narration", sa.Text(), nullable=False),
        sa.Column("scenes", sa.JSON(), nullable=False),
        sa.Column("title", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("hashtags", sa.String(1000), nullable=False, server_default=""),
        sa.Column("status", sa.String(40), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(), nullable=False))
    op.create_table("videos",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("script_id", sa.Integer(), sa.ForeignKey("scripts.id"), nullable=False),
        sa.Column("file_path", sa.String(1000)),
        sa.Column("duration_seconds", sa.Float(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(40), nullable=False, server_default="queued"),
        sa.Column("quality_report", sa.JSON()),
        sa.Column("youtube_video_id", sa.String(80), unique=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("uploaded_at", sa.DateTime()))
    op.create_table("uploads",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("video_id", sa.Integer(), sa.ForeignKey("videos.id"), nullable=False),
        sa.Column("youtube_video_id", sa.String(80)),
        sa.Column("privacy_status", sa.String(20), nullable=False, server_default="private"),
        sa.Column("status", sa.String(40), nullable=False, server_default="pending"),
        sa.Column("error", sa.Text()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("video_id", name="uq_upload_video"))
    op.create_table("agent_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("task_id", sa.String(100)),
        sa.Column("stage", sa.String(100), nullable=False),
        sa.Column("status", sa.String(40), nullable=False, server_default="started"),
        sa.Column("details", sa.JSON()),
        sa.Column("error", sa.Text()),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime()))
    op.create_index("ix_agent_runs_stage", "agent_runs", ["stage"])
    op.create_table("analytics",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("video_id", sa.Integer(), sa.ForeignKey("videos.id"), nullable=False),
        sa.Column("views", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("likes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("comments", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("average_view_percentage", sa.Float()),
        sa.Column("captured_at", sa.DateTime(), nullable=False))
    op.create_index("ix_analytics_video_id", "analytics", ["video_id"])

def downgrade():
    op.drop_table("analytics")
    op.drop_index("ix_agent_runs_stage", table_name="agent_runs")
    op.drop_table("agent_runs")
    op.drop_table("uploads")
    op.drop_table("videos")
    op.drop_table("scripts")
    op.drop_table("content_ideas")
    op.drop_index("ix_trends_topic", table_name="trends")
    op.drop_table("trends")
    op.drop_index("ix_niches_name", table_name="niches")
    op.drop_table("niches")
