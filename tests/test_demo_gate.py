"""Access-gate tests run without external services or databases."""
import base64

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.demo_gate import _is_authorized, demo_gate


def _sample_app():
    app = FastAPI()
    app.middleware("http")(demo_gate)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/private")
    def private():
        return {"status": "protected"}

    @app.get("/")
    def homepage():
        return {"status": "public home"}

    @app.get("/login")
    def login():
        return {"status": "public login form"}

    @app.get("/app")
    def app_page():
        # Real UWI Connect app route also enforces its own JWT-cookie login.
        return {"status": "app route reached"}

    @app.get("/config")
    def config():
        return {"status": "protected operations console"}

    return TestClient(app)


def _basic(user, pwd):
    return "Basic " + base64.b64encode(f"{user}:{pwd}".encode()).decode()


def test_development_is_unchanged(monkeypatch):
    monkeypatch.setenv("ENV", "development")
    with _sample_app() as client:
        assert client.get("/api/private").status_code == 200


def test_public_health_check_in_production(monkeypatch):
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("DEMO_BASIC_USER", "stacksync")
    monkeypatch.setenv("DEMO_BASIC_PASSWORD", "very-long-example-demo-secret")
    with _sample_app() as client:
        assert client.get("/health").status_code == 200


def test_production_fails_closed_when_secret_missing(monkeypatch):
    monkeypatch.setenv("ENV", "production")
    monkeypatch.delenv("DEMO_BASIC_PASSWORD", raising=False)
    monkeypatch.setenv("DEMO_BASIC_USER", "stacksync")
    with _sample_app() as client:
        assert client.get("/api/private").status_code == 503
        assert client.get("/health").status_code == 200
        assert client.get("/config").status_code == 503


def test_production_requires_correct_password(monkeypatch):
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("DEMO_BASIC_USER", "stacksync")
    monkeypatch.setenv("DEMO_BASIC_PASSWORD", "very-long-example-demo-secret")
    with _sample_app() as client:
        assert client.get("/api/private").status_code == 401
        assert client.get("/api/private", headers={"Authorization": _basic("stacksync", "wrong-password")}).status_code == 401
        response = client.get("/api/private", headers={"Authorization": _basic("stacksync", "very-long-example-demo-secret")})
        assert response.status_code == 200


def test_bad_basic_encoding_fails_gracefully():
    assert not _is_authorized("Basic !!!", "a", "b")
    assert not _is_authorized("Bearer ABC", "a", "b")
    assert not _is_authorized(None, "a", "b")


def test_public_browser_pages_do_not_prompt_for_basic_credentials(monkeypatch):
    monkeypatch.setenv("ENV", "production")
    monkeypatch.delenv("DEMO_BASIC_PASSWORD", raising=False)
    monkeypatch.delenv("DEMO_BASIC_USER", raising=False)
    with _sample_app() as client:
        for path in ("/", "/login", "/app", "/health"):
            response = client.get(path)
            assert response.status_code == 200, path
            assert "WWW-Authenticate" not in response.headers, path


def test_sensitive_production_routes_still_require_basic_auth(monkeypatch):
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("DEMO_BASIC_USER", "stacksync")
    monkeypatch.setenv("DEMO_BASIC_PASSWORD", "very-long-example-demo-secret")
    with _sample_app() as client:
        for path in ("/api/private", "/config", "/docs", "/openapi.json"):
            response = client.get(path)
            assert response.status_code == 401, path
            assert response.headers.get("WWW-Authenticate", "").startswith("Basic "), path
        assert client.get("/config", headers={"Authorization": _basic("stacksync", "very-long-example-demo-secret")}).status_code == 200
