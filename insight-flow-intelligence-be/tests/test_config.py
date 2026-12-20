from app.config import Settings


def test_frontend_origins_accepts_a_list():
    settings = Settings(frontend_origin="http://localhost:3000, https://bi.example.com/ ,")
    assert settings.frontend_origins == ["http://localhost:3000", "https://bi.example.com"]


def test_copilot_mode_follows_api_key():
    assert Settings(openai_api_key="").copilot_mode == "demo"
    assert Settings(openai_api_key="   ").copilot_mode == "demo"
    assert Settings(openai_api_key="sk-test").copilot_mode == "openai"


def test_database_url_is_built_from_postgres_parts(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    value_with_space = "two words"
    settings = Settings(
        _env_file=None,
        postgres_host="db",
        postgres_user="app",
        postgres_password=value_with_space,
        postgres_db="bi",
    )
    assert "host=db" in settings.database_url
    assert "dbname=bi" in settings.database_url
    assert f"'{value_with_space}'" in settings.database_url


def test_explicit_database_url_wins(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u@h/d")
    assert Settings(_env_file=None, postgres_host="db").database_url == "postgresql://u@h/d"
