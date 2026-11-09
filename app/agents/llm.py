import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.model_provider import create_chat_model

def generate_json(instructions: str, prompt: str) -> dict[str, Any]:
    response = create_chat_model().invoke(
        [
            SystemMessage(
                content=instructions + "\nReturn valid JSON only. No markdown fences."
            ),
            HumanMessage(content=prompt),
        ]
    )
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
    result = json.loads(text)
    if not isinstance(result, dict):
        raise ValueError("LLM response must be a JSON object")
    return result
