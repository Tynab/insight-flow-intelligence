from app.config import Settings


def test_frontend_origins_accepts_a_list():
    settings = Settings(frontend_origin="http://localhost:3000, https://bi.example.com/ ,")
    assert settings.frontend_origins == ["http://localhost:3000", "https://bi.example.com"]


def test_copilot_mode_follows_api_key():
    assert Settings(openai_api_key="").copilot_mode == "demo"
    assert Settings(openai_api_key="   ").copilot_mode == "demo"
    assert Settings(openai_api_key="sk-test").copilot_mode == "openai"
