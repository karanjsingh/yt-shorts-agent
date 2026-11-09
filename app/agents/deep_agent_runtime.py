"""Deep Agents SDK runtime: hierarchical supervisor with specialized child agents.
The SDK owns delegation/tool execution; SQL task records and filesystem workspace are app-owned durable state.
"""
from pathlib import Path
from app.config import settings
from app.agents.model_provider import create_chat_model

try:
    from deepagents import create_deep_agent
    from deepagents.backends import FilesystemBackend
except ImportError as exc:  # clear startup error rather than silently falling back to fake agents
    raise RuntimeError("Deep Agents SDK missing. Install requirements.txt (deepagents package).") from exc

WORKSPACE = Path(settings.agent_workspace).resolve()
WORKSPACE.mkdir(parents=True, exist_ok=True)

SUBAGENTS = [
    {"name": "trend_researcher", "description": "Research trend signals and source evidence for YouTube Shorts topics.", "system_prompt": "You are the trend research lead. Return sourced trend candidates, freshness, audience fit, and uncertainty. Save useful research to /research/trends.md."},
    {"name": "creative_director", "description": "Develop original Shorts concepts, hooks, scripts, scene plans and metadata.", "system_prompt": "You are a Shorts creative director. Produce original, factual, audience-retentive scripts with scene-by-scene visual directions, narration, title, description and hashtags. Save deliverables under /content/."},
    {"name": "production_editor", "description": "Review production readiness, visual continuity, timing, rights and quality risks.", "system_prompt": "You are a production editor. Review shared workspace artifacts, identify factual/rights/safety/retention risks, and provide actionable QA. Never claim media was rendered unless an actual render exists. Save review to /production/qa.md."},
]

SYSTEM = """You are the hierarchical supervisor for a local YouTube Shorts production studio. Delegate to trend_researcher, creative_director, and production_editor as appropriate. Use the shared filesystem workspace for artifacts. Create a clear plan, synthesize child reports, and return a concise status plus artifact paths. Publishing is private by default: never publish publicly; uploading requires explicit user request and OAuth. Do not fabricate research, generated files, or successful actions."""

def build_agent():
    # Deep Agents' task tool creates true SDK subagents. FilesystemBackend makes artifacts shared/persistent.
    return create_deep_agent(
        model=create_chat_model(),
        system_prompt=SYSTEM,
        subagents=SUBAGENTS,
        backend=FilesystemBackend(root_dir=str(WORKSPACE)),
    )

def invoke(prompt: str, task_id: str):
    agent = build_agent()
    return agent.invoke({"messages": [{"role": "user", "content": prompt}]}, config={"configurable": {"thread_id": task_id}})
