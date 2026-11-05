from app.agents.llm import generate_json

class ScriptAgent:
    def generate(self, idea: dict) -> dict:
        return generate_json(
            "You write entertaining, accurate, original YouTube Shorts scripts. Use a strong first 2-second hook. Do not invent facts.",
            f'''Create a 35-55 second vertical video script for:
Title: {idea["title"]}
Hook: {idea["hook"]}
Concept: {idea["concept"]}
Return JSON with:
title (max 90 chars), narration (spoken words only),
description, hashtags (array of strings),
scenes (array of 4-7 objects with narration_segment and on_screen_text).
Keep the narration approximately 90-125 words.'''
        )
