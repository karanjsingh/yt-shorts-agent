from app.config import settings

def test_v2_modes():
    assert settings.spawning_mode == "dynamic"
    assert settings.organization_mode == "hierarchical"
    assert settings.publishing_mode == "private"
    assert settings.interface_mode == "both"

def test_workspace_configured():
    assert settings.agent_workspace
