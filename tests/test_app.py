import sqlite3
from datetime import datetime, timedelta, timezone
import pytest

from app import create_app


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_shortener.db"
    flask_app = create_app(str(db_file))
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as test_client:
        yield test_client, str(db_file)


def test_health_endpoint(client):
    test_client, _ = client
    resp = test_client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok"}


def test_shorten_and_redirect_tracks_clicks(client):
    test_client, _ = client
    create_resp = test_client.post(
        "/api/shorten",
        json={"url": "https://github.com/nihalpulikkal"},
    )
    assert create_resp.status_code == 201
    payload = create_resp.get_json()
    code = payload["short_code"]
    assert payload["clicks"] == 0

    redirect_resp = test_client.get(f"/{code}", headers={"User-Agent": "pytest-agent"})
    assert redirect_resp.status_code == 302
    assert redirect_resp.headers["Location"] == "https://github.com/nihalpulikkal"

    stats_resp = test_client.get(f"/api/links/{code}/stats")
    assert stats_resp.status_code == 200
    stats = stats_resp.get_json()
    assert stats["clicks"] == 1
    assert len(stats["recent_clicks"]) == 1
    assert stats["recent_clicks"][0]["user_agent"] == "pytest-agent"


def test_custom_alias_and_duplicate_conflict(client):
    test_client, _ = client
    first = test_client.post(
        "/api/shorten",
        json={"url": "https://example.com/docs", "alias": "my-docs"},
    )
    assert first.status_code == 201
    assert first.get_json()["short_code"] == "my-docs"

    duplicate = test_client.post(
        "/api/shorten",
        json={"url": "https://example.com/other", "alias": "my-docs"},
    )
    assert duplicate.status_code == 409


def test_rejects_invalid_url_and_reserved_alias(client):
    test_client, _ = client
    bad_url = test_client.post("/api/shorten", json={"url": "not-a-valid-url"})
    assert bad_url.status_code == 400

    reserved = test_client.post(
        "/api/shorten",
        json={"url": "https://example.com", "alias": "api"},
    )
    assert reserved.status_code == 400


def test_expired_link_returns_410(client):
    test_client, db_file = client
    create_resp = test_client.post(
        "/api/shorten",
        json={"url": "https://example.com/temp", "alias": "temp-link", "expires_in_days": 1},
    )
    assert create_resp.status_code == 201

    past_time = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    with sqlite3.connect(db_file) as conn:
        conn.execute(
            "UPDATE links SET expires_at = ? WHERE short_code = ?",
            (past_time, "temp-link"),
        )

    resp = test_client.get("/temp-link")
    assert resp.status_code == 410


def test_delete_link_removes_record(client):
    test_client, _ = client
    test_client.post(
        "/api/shorten",
        json={"url": "https://example.com/remove", "alias": "to-delete"},
    )
    delete_resp = test_client.delete("/api/links/to-delete")
    assert delete_resp.status_code == 200

    missing_resp = test_client.get("/to-delete")
    assert missing_resp.status_code == 404
