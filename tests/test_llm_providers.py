import pytest

from app.agents import llm, model_provider
from app.config import settings


@pytest.mark.parametrize(
    ("provider", "key_setting", "expected_key_name"),
    [
        ("google_genai", "google_api_key", "google_api_key"),
        ("groq", "groq_api_key", "api_key"),
        ("anthropic", "anthropic_api_key", "api_key"),
    ],
)
def test_create_chat_model_uses_provider_credentials(
    monkeypatch, provider, key_setting, expected_key_name
):
    calls = {}

    def fake_init_chat_model(model, **kwargs):
        calls["model"] = model
        calls.update(kwargs)
        return "chat model"

    monkeypatch.setattr(settings, "llm_provider", provider)
    monkeypatch.setattr(settings, "llm_model", "test-model")
    monkeypatch.setattr(settings, key_setting, "test-key")
    monkeypatch.setattr(model_provider, "init_chat_model", fake_init_chat_model)

    assert model_provider.create_chat_model() == "chat model"
    assert calls == {
        "model": "test-model",
        "model_provider": provider,
        expected_key_name: "test-key",
    }


def test_ollama_does_not_require_api_key(monkeypatch):
    calls = {}
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    monkeypatch.setattr(settings, "llm_model", "llama3.2")
    monkeypatch.setattr(
        model_provider,
        "init_chat_model",
        lambda model, **kwargs: calls.update(model=model, **kwargs) or "chat model",
    )

    assert model_provider.create_chat_model() == "chat model"
    assert calls == {"model": "llama3.2", "model_provider": "ollama"}


def test_create_chat_model_requires_selected_provider_key(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "")

    with pytest.raises(RuntimeError, match="GROQ_API_KEY"):
        model_provider.create_chat_model()


def test_generate_json_parses_langchain_response(monkeypatch):
    class FakeModel:
        def invoke(self, messages):
            assert len(messages) == 2
            return type("Response", (), {"content": '```json\n{"title": "Test"}\n```'})()

    monkeypatch.setattr(llm, "create_chat_model", lambda: FakeModel())

    assert llm.generate_json("instructions", "prompt") == {"title": "Test"}
