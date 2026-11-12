from langchain.chat_models import init_chat_model

from app.config import settings

_PROVIDER_KEYS = {
    "google_genai": ("google_api_key", "GOOGLE_API_KEY"),
    "groq": ("groq_api_key", "GROQ_API_KEY"),
    "anthropic": ("anthropic_api_key", "ANTHROPIC_API_KEY"),
}


def create_chat_model():
    provider = settings.llm_provider.strip().lower()
    if provider not in {"google_genai", "groq", "anthropic", "ollama"}:
        supported = ", ".join(sorted({"google_genai", "groq", "anthropic", "ollama"}))
        raise ValueError(f"Unsupported LLM_PROVIDER {provider!r}. Choose from: {supported}")

    model_options = {}
    key_setting = _PROVIDER_KEYS.get(provider)
    if key_setting:
        setting_name, env_name = key_setting
        api_key = getattr(settings, setting_name)
        if not api_key:
            raise RuntimeError(f"{env_name} is required when LLM_PROVIDER={provider}")
        model_options["google_api_key" if provider == "google_genai" else "api_key"] = api_key

    if provider == "groq":
        # Groq's free tier has a small tokens-per-minute budget (e.g. 8000 TPM). A multi-step agent
        # run hits it often; the API says how long to wait, so retry (with backoff) instead of failing.
        model_options["max_retries"] = 10
        model_options["timeout"] = 120

    return init_chat_model(
        settings.llm_model,
        model_provider=provider,
        **model_options,
    )
