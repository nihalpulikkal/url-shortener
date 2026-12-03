# URL Shortener & Click Analytics

A full-stack URL shortener and click-analytics web application built with **Python (Flask)**, **SQLite**, and **HTML5 / CSS3 / Vanilla JavaScript**. It turns long URLs into compact Base62 links or custom aliases, supports optional link expiration (TTL), performs HTTP `302` redirects, and records real-time click analytics.

---

## Photographs

### Main Dashboard & Shortened Links Table
![URL Shortener Dashboard](screenshots/dashboard.png)

### Live Click Analytics Panel
![URL Shortener Click Analytics](screenshots/analytics.png)

---

## Features

- **Random Base62 & Custom Aliases:** Generates 6-character cryptographically random Base62 codes via `secrets.choice`, or validates custom aliases (`3–24` characters matching `[A-Za-z0-9_-]`) while blocking reserved routes (`api`, `static`, `health`, `favicon.ico`) and duplicates (`409 Conflict`).
- **URL Validation:** Accepts only `http://` and `https://` URLs with a valid network host (`urllib.parse.urlparse`).
- **Optional Link Expiration (TTL):** Accepts `expires_in_days` (`1–3650` days). Expired links are flagged in the UI and automatically return `410 Gone` when visited.
- **Real-Time Click Analytics:** Every redirect atomically increments `links.clicks` and appends a row to `click_events` with UTC timestamp, HTTP `Referer`, and `User-Agent`.
- **Responsive Dashboard:** Includes instant clipboard copy, an expandable **Link Analytics** drawer (last 20 clicks), and one-click link deletion with cascade cleanup.

---

## Architecture & How It Works

1. **Application Factory (`app.py`):** `create_app(db_path=None)` configures Flask, resolves the SQLite database path (`URL_SHORTENER_DB` env var or local `shortener.db`), and calls `init_db()` on startup.
2. **Database Schema (SQLite with Foreign Keys enabled):**
   - `links`: stores `id`, `short_code` (unique, indexed), `original_url`, `created_at`, `expires_at`, and `clicks`.
   - `click_events`: stores `id`, `short_code` (indexed, `ON DELETE CASCADE`), `clicked_at`, `referrer`, and `user_agent`.
3. **Frontend (`templates/index.html`, `static/app.js`, `static/style.css`):**
   - On page load, `loadLinks()` calls `GET /api/links` and renders the table with `escapeHtml()` sanitization.
   - Submitting `#shorten-form` sends `POST /api/shorten`, displays feedback, and refreshes the table.
   - Clicking **Stats** calls `GET /api/links/<short_code>/stats` and populates `#stats-card`.
4. **Redirect Flow (`GET /<short_code>`):** Looks up `short_code`, returns `404` if missing or `410` if expired, increments `clicks`, inserts a `click_events` row, and responds with `302 Found` to `original_url`.

---

## Project Structure

```text
url-shortener/
├── app.py                   # Flask app factory, SQLite schema, REST API, and redirect handler
├── conftest.py              # Pytest path configuration
├── requirements.txt         # Python dependencies (Flask, Pytest)
├── templates/
│   └── index.html           # Dashboard HTML template
├── static/
│   ├── app.js               # Frontend Fetch API logic and DOM rendering
│   └── style.css            # Responsive styling
├── tests/
│   └── test_app.py          # Pytest integration suite (6 tests)
├── screenshots/
│   ├── dashboard.png        # Main dashboard screenshot
│   └── analytics.png        # Click analytics view screenshot
└── README.md
```

---

## Prerequisites

- **Python 3.9+** (`python3 --version`)
- **pip** and `venv` module (included in standard Python 3)

---

## Step-by-Step Implementation & Local Setup

### 1. Navigate to the project directory
```bash
cd url-shortener
```

### 2. Create and activate a virtual environment
```bash
python3 -m venv .venv
source .venv/bin/activate
```
*(On Windows PowerShell: `.venv\Scripts\Activate.ps1`)*

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. (Optional) Choose a custom database path
By default, SQLite creates `shortener.db` in the `url-shortener/` folder. To override it:
```bash
export URL_SHORTENER_DB=/path/to/custom_shortener.db
```

### 5. Run the Flask development server
```bash
python3 app.py
```
The app initializes the SQLite tables automatically and starts on **`http://127.0.0.1:5000`**.

---

## Testing Guide

### A. Run Automated Tests (`pytest`)
The test suite uses isolated temporary SQLite databases (`tmp_path`) so your local `shortener.db` is never modified:
```bash
pytest -v
```
What the 6 tests verify:
1. `test_health_endpoint` — `GET /health` returns `200 {"status": "ok"}`.
2. `test_shorten_and_redirect_tracks_clicks` — Creating a short link, following `GET /<code>` (`302`), and verifying `clicks == 1` plus `User-Agent` logging in `/stats`.
3. `test_custom_alias_and_duplicate_conflict` — Creating a custom alias and ensuring duplicates return `409`.
4. `test_rejects_invalid_url_and_reserved_alias` — Rejects malformed URLs and reserved aliases (`api`) with `400`.
5. `test_expired_link_returns_410` — Backdates `expires_at` in SQLite and verifies `GET /<short_code>` returns `410 Gone`.
6. `test_delete_link_removes_record` — `DELETE /api/links/<short_code>` removes the link so subsequent visits return `404`.

### B. Manual Browser Walkthrough
1. Start the server (`python3 app.py`) and open `http://127.0.0.1:5000`.
2. Enter `https://github.com/nihalpulikkal` in **Destination URL**, type `my-gh` in **Custom Alias**, and click **Generate Short Link**.
3. Click the `/my-gh` link in the **Shortened Links** table (opens in a new tab and redirects), then refresh the dashboard to confirm **Clicks** incremented to `1`.
4. Click **Stats** on `/my-gh` to inspect the timestamp and referrer in the **Link Analytics** panel.
5. Click **Copy** to test clipboard copying, and **Delete** to remove the link.

### C. Quick REST API Testing with `curl`
```bash
# 1. Health check
curl http://127.0.0.1:5000/health

# 2. Create a short link with custom alias and 7-day expiry
curl -X POST http://127.0.0.1:5000/api/shorten \
  -H "Content-Type: application/json" \
  -d '{"url": "https://docs.python.org/3/", "alias": "py-docs", "expires_in_days": 7}'

# 3. Trigger a redirect (check Location header)
curl -i -H "Referer: https://google.com" http://127.0.0.1:5000/py-docs

# 4. Inspect analytics
curl http://127.0.0.1:5000/api/links/py-docs/stats

# 5. List all links
curl http://127.0.0.1:5000/api/links

# 6. Delete the link
curl -X DELETE http://127.0.0.1:5000/api/links/py-docs
```

---

## API Reference

| Method | Endpoint | Description | Request / Query | Success Status |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/` | Render dashboard UI | — | `200` |
| `GET` | `/health` | Service health check | — | `200` |
| `POST` | `/api/shorten` | Create random or custom short link | JSON: `url` (req), `alias` (opt), `expires_in_days` (opt, `1–3650`) | `201` |
| `GET` | `/api/links` | List all shortened links (newest first) | — | `200` |
| `GET` | `/api/links/<short_code>/stats` | Metadata + up to 20 recent click events | — | `200` |
| `DELETE` | `/api/links/<short_code>` | Delete link and cascade-delete click history | — | `200` |
| `GET` | `/<short_code>` | Redirect to `original_url` & log click | — | `302` (`404` missing, `410` expired) |
