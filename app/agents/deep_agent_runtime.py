"""Deep Agents SDK runtime: hierarchical supervisor with specialized child agents.
The SDK owns delegation/tool execution; SQL task records and filesystem workspace are app-owned durable state.
"""
from pathlib import Path
from langchain_core.callbacks import BaseCallbackHandler
from app.config import settings
from app.logging_config import get_logger
from app.agents.model_provider import create_chat_model
from app.agents.production_tools import discover_trends, create_voiceover, render_video, quality_check

log = get_logger("yt.v2.agent")

try:
    from deepagents import create_deep_agent
    from deepagents.backends import FilesystemBackend
except ImportError as exc:  # clear startup error rather than silently falling back to fake agents
    raise RuntimeError("Deep Agents SDK missing. Install requirements.txt (deepagents package).") from exc

WORKSPACE = Path(settings.agent_workspace).resolve()
WORKSPACE.mkdir(parents=True, exist_ok=True)

_REPLY_RULES = (
    " Output rules: write your final reply as plain text or markdown, never as a JSON object, and never as a tool call. "
    "Only call tools that are actually in your tool list; there is no tool named JSON."
)

SUBAGENTS = [
    {
        "name": "trend_researcher",
        "description": "Finds live trending topics and picks the best candidate for a YouTube Short.",
        "system_prompt": "You are the trend research lead. Call discover_trends to get real, current trending topics; never invent trends. Pick the best candidate for the requested niche, explain why (freshness, audience fit, risk) and note uncertainty. Save your findings to /research/trends.md and reply with the chosen topic.",
        "tools": [discover_trends],
    },
    {
        "name": "creative_director",
        "description": "Writes the original Shorts concept, hook, narration, scene texts, title, description and hashtags.",
        "system_prompt": "You are a Shorts creative director. From the chosen topic, write an original, factual, retention-focused script: a strong first 2-second hook, narration of about 90-140 words (35-55 seconds read aloud, plain spoken text only), 4-7 scenes, a title under 100 characters, a description and hashtags. Do not invent facts. The video is animated with AI cartoon art, so also define: (a) ONE sentence 'character' describing a single recurring cartoon character or mascot (look, colours, clothing) who appears in every scene; (b) for each scene a short on-screen caption (max 8 words), a visual_prompt describing only what the picture shows (the character's action, setting, mood; never any text or words in the image) and the narration_segment spoken during that scene, in order, together covering the whole narration. Save the script to /content/script.md and return the narration, the character sentence and, for every scene, caption + visual_prompt + narration_segment in your reply.",
    },
    {
        "name": "video_producer",
        "description": "Produces the actual video: records the voice-over, renders the MP4 and runs the quality check.",
        "system_prompt": "You are the video producer. Given the narration, character and scene details, call create_voiceover, then render_video using the returned audio_path and passing scenes (captions), character, visual_prompts and narration_segments (same order and length as scenes), then quality_check using the returned video_path. If render_video reports fallback_scenes, tell the supervisor which notes it gave. If the audio is longer than the Shorts limit, shorten the narration and retry once. If a tool returns an error, report it exactly and do not pretend it worked. Reply with the real video_path, duration and the quality_check result.",
        "tools": [create_voiceover, render_video, quality_check],
    },
    {
        "name": "production_editor",
        "description": "Reviews the script and finished video for factual, rights, safety and retention risks.",
        "system_prompt": "You are a production editor. Review the workspace artifacts and the reported video result, identify factual/rights/safety/retention risks and give actionable QA. Never claim media was rendered unless a video_path from render_video was reported. Save the review to /production/qa.md.",
    },
]

for _subagent in SUBAGENTS:
    _subagent["system_prompt"] += _REPLY_RULES

SYSTEM = """You are the hierarchical supervisor for a local YouTube Shorts production studio. For a request to make a Short, run this workflow in order, delegating each step to the matching subagent:
1. trend_researcher: find and choose a real trending topic.
2. creative_director: write the script (narration + scene texts + title/description/hashtags).
3. video_producer: create the voice-over, render the animated MP4 (AI cartoon art) and run the quality check.
4. production_editor: review the result.
Use the shared filesystem workspace for text artifacts. Pass the exact narration, character sentence and per-scene captions, visual_prompts and narration_segments from step 2 into step 3. Finish with a concise report that includes the topic, title, the real video_path and quality result, and the artifact paths. You cannot upload or publish; leave publishing to the user. Do not fabricate research, files, or successful actions: if a step fails, say so and report the error.""" + _REPLY_RULES

def build_agent():
    # Deep Agents' task tool creates true SDK subagents. FilesystemBackend makes artifacts shared/persistent.
    return create_deep_agent(
        model=create_chat_model(),
        system_prompt=SYSTEM,
        subagents=SUBAGENTS,
        backend=FilesystemBackend(root_dir=str(WORKSPACE)),
    )

class _LogCallbacks(BaseCallbackHandler):
    """Logs what the agent is doing: LLM turns, tool calls (incl. subagent delegation) and errors."""

    def __init__(self, task_id: str):
        self.tag = task_id[:8]
        self._tools: dict = {}

    @staticmethod
    def _short(value, limit: int = 300) -> str:
        text = str(value).replace("\n", " ")
        return text if len(text) <= limit else text[:limit] + "..."

    def on_chat_model_start(self, serialized, messages, **kwargs):
        log.info("[%s] LLM turn (%d messages in context)", self.tag, len(messages[0]) if messages else 0)

    def on_llm_end(self, response, **kwargs):
        try:
            msg = response.generations[0][0].message
            calls = [c.get("name") for c in (getattr(msg, "tool_calls", None) or [])]
            if calls:
                log.info("[%s] LLM wants tools: %s", self.tag, ", ".join(calls))
            else:
                log.info("[%s] LLM reply: %s", self.tag, self._short(msg.content, 200))
        except Exception:
            log.debug("[%s] LLM turn finished", self.tag)

    def on_llm_error(self, error, **kwargs):
        log.error("[%s] LLM error: %s", self.tag, error)

    def on_tool_start(self, serialized, input_str, *, run_id=None, **kwargs):
        name = (serialized or {}).get("name") or kwargs.get("name") or "tool"
        self._tools[run_id] = name
        log.info("[%s] TOOL start: %s | input: %s", self.tag, name, self._short(input_str))

    def on_tool_end(self, output, *, run_id=None, **kwargs):
        name = self._tools.pop(run_id, "tool")
        log.info("[%s] TOOL done: %s | output: %s", self.tag, name, self._short(getattr(output, "content", output)))

    def on_tool_error(self, error, *, run_id=None, **kwargs):
        name = self._tools.pop(run_id, "tool")
        log.error("[%s] TOOL error: %s | %s", self.tag, name, error)

def invoke(prompt: str, task_id: str):
    log.info("Building deep agent (provider=%s model=%s)", settings.llm_provider, settings.llm_model)
    agent = build_agent()
    log.info("Invoking agent, subagents: %s", ", ".join(s["name"] for s in SUBAGENTS))
    return agent.invoke(
        {"messages": [{"role": "user", "content": prompt}]},
        config={"configurable": {"thread_id": task_id}, "callbacks": [_LogCallbacks(task_id)]},
    )
