# URL Shortener & Click Analytics

A full-stack URL shortener built with **Python (Flask)**, **SQLite**, and **HTML5/CSS3/Vanilla JavaScript**. Supports custom aliases, optional link expiration, HTTP redirects, and real-time click analytics.

## Features
- **Short Link Generation:** Random 6-character Base62 codes or validated custom aliases (`3–24` chars).
- **Link Expiration:** Optional TTL in days; expired links automatically return `410 Gone`.
- **Click Analytics:** Atomically tracks total clicks and stores recent click timestamps, referrers, and user agents in SQLite.
- **REST API + Responsive UI:** Clean dashboard to shorten links, copy URLs, inspect click stats, and delete links.

## Project Structure
```text
url-shortener/
├── app.py              # Flask application factory, SQLite schema, and REST endpoints
├── templates/index.html
├── static/
│   ├── style.css
│   └── app.js
├── tests/test_app.py   # Pytest integration suite
└── requirements.txt
```

## Setup & Run Locally
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 app.py
```
Then open `http://127.0.0.1:5000` in your browser.

## Run Tests
```bash
pytest -v
```

## API Endpoints
- `POST /api/shorten` — Create a short link (`url`, optional `alias`, optional `expires_in_days`)
- `GET /api/links` — List all shortened links and click totals
- `GET /api/links/<short_code>/stats` — Retrieve link metadata and recent click events
- `DELETE /api/links/<short_code>` — Delete a link and cascade-delete its click history
- `GET /<short_code>` — Redirect (`302`) to the destination URL and record the click
