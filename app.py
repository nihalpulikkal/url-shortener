from datetime import datetime, timedelta, timezone
import os
import re
import secrets
import sqlite3
import string
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from flask import Flask, jsonify, redirect, render_template, request

BASE62_ALPHABET = string.ascii_letters + string.digits
ALIAS_PATTERN = re.compile(r"^[A-Za-z0-9_-]{3,24}$")
RESERVED_CODES = {"api", "static", "health", "favicon.ico"}


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def is_valid_http_url(url: str) -> bool:
    """Validate that a string is an HTTP or HTTPS URL with a valid network host."""
    parsed = urlparse(url.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def get_db_connection(db_path: str) -> sqlite3.Connection:
    """Open a SQLite connection with Row access and foreign key enforcement."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: str) -> None:
    """Initialize SQLite schema for shortened links and click analytics."""
    with get_db_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                short_code TEXT UNIQUE NOT NULL,
                original_url TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT,
                clicks INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS click_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                short_code TEXT NOT NULL,
                clicked_at TEXT NOT NULL,
                referrer TEXT,
                user_agent TEXT,
                FOREIGN KEY (short_code) REFERENCES links (short_code) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_links_short_code ON links (short_code);
            CREATE INDEX IF NOT EXISTS idx_clicks_short_code ON click_events (short_code);
            """
        )


def generate_short_code(conn: sqlite3.Connection, length: int = 6) -> str:
    """Generate a unique Base62 short code not already present in the database."""
    for _ in range(10):
        candidate = "".join(secrets.choice(BASE62_ALPHABET) for _ in range(length))
        if candidate.lower() in RESERVED_CODES:
            continue
        existing = conn.execute(
            "SELECT 1 FROM links WHERE short_code = ?", (candidate,)
        ).fetchone()
        if not existing:
            return candidate
    raise RuntimeError("Unable to allocate a unique short code")


def serialize_link(row: sqlite3.Row, base_url: str) -> Dict[str, Any]:
    """Convert a database link row into a JSON-serializable dictionary."""
    expires_at = row["expires_at"]
    is_expired = False
    if expires_at:
        is_expired = datetime.fromisoformat(expires_at) <= utc_now()

    return {
        "short_code": row["short_code"],
        "short_url": f"{base_url.rstrip('/')}/{row['short_code']}",
        "original_url": row["original_url"],
        "created_at": row["created_at"],
        "expires_at": expires_at,
        "is_expired": is_expired,
        "clicks": row["clicks"],
    }


def create_app(db_path: Optional[str] = None) -> Flask:
    """Application factory creating and configuring the Flask URL shortener."""
    app = Flask(__name__)
    resolved_db = db_path or os.environ.get(
        "URL_SHORTENER_DB",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "shortener.db"),
    )
    app.config["DB_PATH"] = resolved_db
    init_db(resolved_db)

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/health")
    def health():
        return jsonify({"status": "ok"}), 200

    @app.post("/api/shorten")
    def shorten_url():
        payload = request.get_json(silent=True) or {}
        original_url = str(payload.get("url", "")).strip()
        custom_alias = str(payload.get("alias", "")).strip()
        expires_in_days = payload.get("expires_in_days")

        if not is_valid_http_url(original_url):
            return jsonify({"error": "Please provide a valid http:// or https:// URL."}), 400

        expires_at_iso: Optional[str] = None
        if expires_in_days not in (None, ""):
            try:
                days = int(expires_in_days)
                if days < 1 or days > 3650:
                    raise ValueError
            except (TypeError, ValueError):
                return jsonify({"error": "expires_in_days must be an integer between 1 and 3650."}), 400
            expires_at_iso = (utc_now() + timedelta(days=days)).isoformat()

        with get_db_connection(app.config["DB_PATH"]) as conn:
            if custom_alias:
                if custom_alias.lower() in RESERVED_CODES or not ALIAS_PATTERN.match(custom_alias):
                    return jsonify(
                        {
                            "error": "Custom alias must be 3-24 characters using letters, numbers, '-' or '_'."
                        }
                    ), 400
                exists = conn.execute(
                    "SELECT 1 FROM links WHERE short_code = ?", (custom_alias,)
                ).fetchone()
                if exists:
                    return jsonify({"error": f"Alias '{custom_alias}' is already in use."}), 409
                short_code = custom_alias
            else:
                short_code = generate_short_code(conn)

            created_at = utc_now().isoformat()
            conn.execute(
                """
                INSERT INTO links (short_code, original_url, created_at, expires_at, clicks)
                VALUES (?, ?, ?, ?, 0)
                """,
                (short_code, original_url, created_at, expires_at_iso),
            )
            row = conn.execute(
                "SELECT * FROM links WHERE short_code = ?", (short_code,)
            ).fetchone()

        return jsonify(serialize_link(row, request.host_url)), 201

    @app.get("/api/links")
    def list_links():
        with get_db_connection(app.config["DB_PATH"]) as conn:
            rows = conn.execute(
                "SELECT * FROM links ORDER BY id DESC"
            ).fetchall()
        links = [serialize_link(row, request.host_url) for row in rows]
        return jsonify({"links": links}), 200

    @app.get("/api/links/<short_code>/stats")
    def link_stats(short_code: str):
        with get_db_connection(app.config["DB_PATH"]) as conn:
            row = conn.execute(
                "SELECT * FROM links WHERE short_code = ?", (short_code,)
            ).fetchone()
            if not row:
                return jsonify({"error": "Short link not found."}), 404

            events = conn.execute(
                """
                SELECT clicked_at, referrer, user_agent
                FROM click_events
                WHERE short_code = ?
                ORDER BY id DESC
                LIMIT 20
                """,
                (short_code,),
            ).fetchall()

        data = serialize_link(row, request.host_url)
        data["recent_clicks"] = [
            {
                "clicked_at": ev["clicked_at"],
                "referrer": ev["referrer"] or "Direct",
                "user_agent": ev["user_agent"] or "Unknown",
            }
            for ev in events
        ]
        return jsonify(data), 200

    @app.delete("/api/links/<short_code>")
    def delete_link(short_code: str):
        with get_db_connection(app.config["DB_PATH"]) as conn:
            cursor = conn.execute(
                "DELETE FROM links WHERE short_code = ?", (short_code,)
            )
            if cursor.rowcount == 0:
                return jsonify({"error": "Short link not found."}), 404
        return jsonify({"deleted": short_code}), 200

    @app.get("/<short_code>")
    def redirect_short_link(short_code: str):
        with get_db_connection(app.config["DB_PATH"]) as conn:
            row = conn.execute(
                "SELECT * FROM links WHERE short_code = ?", (short_code,)
            ).fetchone()
            if not row:
                return jsonify({"error": "Short link not found."}), 404

            if row["expires_at"] and datetime.fromisoformat(row["expires_at"]) <= utc_now():
                return jsonify({"error": "This short link has expired."}), 410

            conn.execute(
                "UPDATE links SET clicks = clicks + 1 WHERE short_code = ?",
                (short_code,),
            )
            conn.execute(
                """
                INSERT INTO click_events (short_code, clicked_at, referrer, user_agent)
                VALUES (?, ?, ?, ?)
                """,
                (
                    short_code,
                    utc_now().isoformat(),
                    request.referrer,
                    request.headers.get("User-Agent", ""),
                ),
            )
            target_url = row["original_url"]

        return redirect(target_url, code=302)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True, port=5000)
