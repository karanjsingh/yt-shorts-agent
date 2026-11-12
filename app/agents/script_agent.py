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
character (ONE sentence describing a single recurring cartoon character or mascot who appears in
  every scene: species/look, colours, clothing, expression. It must be easy to redraw consistently),
scenes (array of 4-7 objects, each with:
  narration_segment (the exact part of the narration spoken during this scene, in order, covering all of it),
  on_screen_text (a short caption, max 8 words),
  visual_prompt (what the picture shows: the character's action, setting and mood. Describe only
  visuals, never include words or text to be drawn in the image)).
Keep the narration approximately 90-125 words.'''
        )
