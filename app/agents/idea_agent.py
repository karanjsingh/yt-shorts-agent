from app.agents.llm import generate_json

class IdeaAgent:
    def generate(self, trend: dict, niche: str) -> dict:
        return generate_json(
            "You are a creative short-form video strategist. Avoid copying existing videos.",
            f'''Create one original YouTube Shorts idea based on this trend.
Niche: {niche}
Trend: {trend.get("topic")}
Context: {trend.get("summary", "")}
Return JSON with title, hook, concept, score (0-100).'''
        )
