"""Convert database and tables to utf8mb4 so LLM output (emoji, special dashes) can be stored."""
from alembic import op
import sqlalchemy as sa

revision = "0003_utf8mb4"
down_revision = "0002_deep_agent_tasks"
branch_labels = None
depends_on = None

TABLES = [
    "niches", "trends", "content_ideas", "scripts", "videos",
    "uploads", "agent_runs", "analytics", "deep_agent_tasks",
]

def upgrade():
    bind = op.get_bind()
    db_name = bind.execute(sa.text("SELECT DATABASE()")).scalar()
    op.execute(f"ALTER DATABASE `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
    for table in TABLES:
        op.execute(f"ALTER TABLE `{table}` CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")

def downgrade():
    # Intentionally a no-op: converting back to latin1 would corrupt or reject non-latin1 data.
    pass
