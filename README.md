# PERSONA FINDER AI

Consent-based professional research from deliberately public professional sources. It does not scrape private/login-gated services, discover personal contact details, identify faces, or infer identity from name similarity. Search results are leads and should be verified at the original source.

## Phase 1 baseline and Phase 2 search

- Responsive Android Chrome-friendly interface, theme toggle, categories, result cards, and research history.
- FastAPI backend with modular Brave Search and Google Programmable Search Engine adapters, called concurrently.
- Professional, organization, and publication query categories require name plus organization/context.
- Exact URL deduplication only. Relevance is a simple title/URL text-match score, explicitly not identity confidence.
- SQLite audit history and evidence URLs/titles/source/timestamps; result snippets and contact details are not stored.
- Evidence lookup and deletion endpoints, provider health, input validation, and simple per-process rate limit.

This is a development baseline, not production-ready: there is no authentication/user separation; rate limiting is process-local; no admin features, image processing, or reports. Do not expose publicly before adding authentication, authorization, HTTPS, shared rate limiting, and operational abuse controls.

## Termux

```sh
pkg update -y && pkg install python git -y
git clone https://github.com/zebra-a-tech/persona-finder-ai.git
cd persona-finder-ai
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` (`nano .env`). Obtain credentials via the providers' official dashboards and review current API terms/quotas:

```dotenv
BRAVE_SEARCH_API_KEY=your_brave_key
GOOGLE_CSE_API_KEY=your_google_key
GOOGLE_CSE_ID=your_engine_id
DATABASE_PATH=./data/persona_finder.db
RETENTION_DAYS=30
SEARCHES_PER_MINUTE=8
```

Never commit `.env` or put keys in frontend JS. Run on the phone and open the URL in Android Chrome:

```sh
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Tests

```sh
pytest -q
```
Mocked-provider tests cover health/config, consent and validation, provider deduplication, and evidence persistence. They do not call live search APIs.

## API

- `GET /api/health`
- `POST /api/search` accepts `full_name`, `organization`, `purpose`, `consent_confirmed`, optional `categories` (`professional`, `organization`, `publications`).
- `GET /api/history`
- `GET /api/history/{search_id}/evidence`
- `DELETE /api/history/{search_id}`
- `DELETE /api/history`

## Later roadmap

Safe image metadata/document/context processing only; no face identification or face-to-profile search. Future authentication/admin and PDF/CSV reports require separate implementation and testing. Connectors must use authorized APIs and respect terms; no social-site scraping or personal contact discovery.
