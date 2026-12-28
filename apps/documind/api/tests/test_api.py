import json
import logging

from fastapi.testclient import TestClient

from app.config import Settings
from app.logs import JsonFormatter
from app.main import create_app

WEB = "https://documind-web.example"


def make_client() -> tuple[TestClient, object]:
    app = create_app(Settings(web_origin=WEB + "/"))
    return TestClient(app), app


def assert_error(response, status: int, code: str) -> str:
    assert response.status_code == status
    error = response.json()["error"]
    assert error["code"] == code
    assert error["request_id"] == response.headers["X-Request-ID"]
    return error["message"]


def test_health():
    client, _ = make_client()
    response = client.get("/health")
    assert response.json() == {"status": "ok"}
    assert response.headers["X-Request-ID"]


def test_unknown_route_and_wrong_method_use_the_error_shape():
    client, _ = make_client()
    assert_error(client.get("/nope"), 404, "not_found")
    assert_error(client.post("/health"), 405, "method_not_allowed")


def test_validation_errors_do_not_echo_input():
    client, app = make_client()

    @app.get("/number")
    def number(n: int):
        return n

    message = assert_error(client.get("/number?n=secret-value"), 422, "invalid_request")
    assert "query.n" in message
    assert "secret-value" not in message


def test_crash_is_hidden_and_still_has_cors_headers():
    client, app = make_client()

    @app.get("/boom")
    def boom():
        raise RuntimeError("internal detail")

    response = client.get("/boom", headers={"Origin": WEB})
    message = assert_error(response, 500, "internal_error")
    assert "internal detail" not in message
    assert response.headers["access-control-allow-origin"] == WEB


def test_cors_allows_only_the_web_app_and_localhost():
    client, _ = make_client()
    for origin, allowed in [
        (WEB, True),
        ("http://localhost:3000", True),
        ("https://evil.example", False),
    ]:
        response = client.get("/health", headers={"Origin": origin})
        assert (response.headers.get("access-control-allow-origin") == origin) is allowed


def test_web_origin_can_list_several_urls():
    settings = Settings(web_origin="https://a.example/, https://b.example,")
    assert settings.cors_origins == [
        "http://localhost:3000",
        "https://a.example",
        "https://b.example",
    ]
    assert Settings(web_origin="").cors_origins == ["http://localhost:3000"]


def test_request_log_line_is_json_with_id_and_latency():
    records: list[str] = []

    class Capture(logging.Handler):
        def emit(self, record):
            records.append(JsonFormatter().format(record))

    logger = logging.getLogger("documind")
    handler = Capture()
    client, _ = make_client()
    logger.addHandler(handler)
    try:
        response = client.get("/health")
    finally:
        logger.removeHandler(handler)
    entry = json.loads(records[-1])
    assert entry["request_id"] == response.headers["X-Request-ID"]
    assert entry["path"] == "/health" and entry["status"] == 200
    assert entry["latency_ms"] >= 0
