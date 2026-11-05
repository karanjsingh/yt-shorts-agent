"""Add durable Deep Agents task ledger."""
from alembic import op
import sqlalchemy as sa
revision = "0002_deep_agent_tasks"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("deep_agent_tasks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("celery_task_id", sa.String(255), nullable=True),
        sa.Column("task_type", sa.String(80), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("workspace_path", sa.String(1024), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_deep_agent_tasks_celery_task_id", "deep_agent_tasks", ["celery_task_id"])
    op.create_index("ix_deep_agent_tasks_status", "deep_agent_tasks", ["status"])

def downgrade():
    op.drop_index("ix_deep_agent_tasks_status", table_name="deep_agent_tasks")
    op.drop_index("ix_deep_agent_tasks_celery_task_id", table_name="deep_agent_tasks")
    op.drop_table("deep_agent_tasks")
