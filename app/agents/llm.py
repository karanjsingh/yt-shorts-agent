import json
import time
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.model_provider import create_chat_model
from app.config import settings
from app.logging_config import get_logger

log = get_logger("yt.v1.llm")

def generate_json(instructions: str, prompt: str) -> dict[str, Any]:
    log.info("LLM call -> %s / %s (prompt %d chars)", settings.llm_provider, settings.llm_model, len(prompt))
    started = time.perf_counter()
    try:
        response = create_chat_model().invoke(
            [
                SystemMessage(
                    content=instructions + "\nReturn valid JSON only. No markdown fences."
                ),
                HumanMessage(content=prompt),
            ]
        )
    except Exception:
        log.exception("LLM call failed after %.1fs", time.perf_counter() - started)
        raise
    log.info("LLM responded in %.1fs", time.perf_counter() - started)
    content = response.content
    if isinstance(content, str):
        text = content.strip()
    elif isinstance(content, list):
        text = "\n".join(
            item["text"]
            for item in content
            if isinstance(item, dict) and isinstance(item.get("text"), str)
        ).strip()
    else:
        raise TypeError(f"Unsupported LLM response content: {type(content).__name__}")
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    try:
        result = json.loads(text)
    except json.JSONDecodeError:
        log.error("LLM returned invalid JSON. First 500 chars: %s", text[:500])
        raise
    if not isinstance(result, dict):
        raise ValueError("LLM response must be a JSON object")
    log.debug("LLM JSON keys: %s", list(result))
    return result
