from __future__ import annotations

import asyncio
import hashlib
import os
import re
import sqlite3
import time
from collections import defaultdict, deque
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator
from urllib.parse import urlsplit, urlunsplit

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.providers.base import SearchProvider
from app.providers.brave import BraveSearchProvider
from app.providers.google_cse import GoogleCSEProvider

load_dotenv()
ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "static"
DB_PATH = Path(os.getenv("DATABASE_PATH", "./data/persona_finder.db"))
if not DB_PATH.is_absolute():
    DB_PATH = ROOT / DB_PATH
RETENTION_DAYS = max(1, int(os.getenv("RETENTION_DAYS", "30")))
SEARCHES_PER_MINUTE = max(1, int(os.getenv("SEARCHES_PER_MINUTE", "8")))
app = FastAPI(title="Persona Finder AI", version="0.2.0", description="Consent-based professional research from public sources.")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
_rate_events: dict[str, deque[float]] = defaultdict(deque)


class SearchRequest(BaseModel):
    full_name: str = Field(min_length=3, max_length=120)
    organization: str = Field(min_length=2, max_length=120)
    purpose: str = Field(min_length=10, max_length=400)
    consent_confirmed: bool
    categories: list[str] = Field(default_factory=lambda: ["professional", "organization", "publications"], max_length=3)


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with db() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS searches (id INTEGER PRIMARY KEY AUTOINCREMENT, full_name TEXT NOT NULL, organization TEXT NOT NULL, purpose TEXT NOT NULL, created_at TEXT NOT NULL)")
        conn.execute("CREATE TABLE IF NOT EXISTS evidence (id INTEGER PRIMARY KEY AUTOINCREMENT, search_id INTEGER NOT NULL REFERENCES searches(id) ON DELETE CASCADE, title TEXT NOT NULL, url TEXT NOT NULL, source TEXT NOT NULL, relevance INTEGER NOT NULL, retrieved_at TEXT NOT NULL, UNIQUE(search_id,url))")
        cutoff = (datetime.now(timezone.utc) - timedelta(days=RETENTION_DAYS)).isoformat()
        conn.execute("DELETE FROM searches WHERE created_at < ?", (cutoff,))


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/")
def home() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "providers": {"brave": bool(os.getenv("BRAVE_SEARCH_API_KEY")), "google_cse": bool(os.getenv("GOOGLE_CSE_API_KEY") and os.getenv("GOOGLE_CSE_ID"))}}


def build_providers() -> list[SearchProvider]:
    providers: list[SearchProvider] = []
    brave_key = os.getenv("BRAVE_SEARCH_API_KEY", "").strip()
    google_key, google_id = os.getenv("GOOGLE_CSE_API_KEY", "").strip(), os.getenv("GOOGLE_CSE_ID", "").strip()
    if brave_key:
        providers.append(BraveSearchProvider(brave_key))
    if google_key and google_id:
        providers.append(GoogleCSEProvider(google_key, google_id))
    return providers


def clean_text(value: str) -> str:
    value = re.sub(r"\s+", " ", value).strip()
    if not value or any(ord(char) < 32 for char in value):
        raise HTTPException(status_code=422, detail="Please enter valid text.")
    return value


def allow_request(request: Request) -> None:
    # Per-process throttle. Production multi-worker deployments need shared rate limiting.
    client = request.client.host if request.client else "unknown"
    key, now = hashlib.sha256(client.encode()).hexdigest(), time.monotonic()
    events = _rate_events[key]
    while events and events[0] <= now - 60:
        events.popleft()
    if len(events) >= SEARCHES_PER_MINUTE:
        raise HTTPException(status_code=429, detail="Search limit reached. Wait before trying again.", headers={"Retry-After": "60"})
    events.append(now)


def make_queries(name: str, org: str, categories: list[str]) -> list[tuple[str, str]]:
    templates = {
        "professional": ("professional", f'"{name}" "{org}" (professional OR biography OR leadership OR team)'),
        "organization": ("organization", f'"{org}" (official site OR leadership OR about OR team) "{name}"'),
        "publications": ("publications", f'"{name}" "{org}" (publication OR conference OR article OR news)'),
    }
    return [templates[c] for c in categories]


def relevance(item: dict, name: str, organization: str) -> int:
    text = f"{item.get('title', '')} {item.get('url', '')}".casefold()
    return min((55 if name.casefold() in text else 0) + (35 if organization.casefold() in text else 0), 95)


def canonical_url(raw: str) -> str:
    parts = urlsplit(raw)
    host = (parts.hostname or "").lower()
    if not host or parts.scheme not in {"http", "https"}:
        return ""
    return urlunsplit(("https", host, parts.path.rstrip("/") or "/", "", ""))


@app.post("/api/search")
async def search(payload: SearchRequest, request: Request) -> dict:
    allow_request(request)
    if not payload.consent_confirmed:
        raise HTTPException(status_code=400, detail="Confirm that you are authorized to conduct this professional research.")
    name, organization, purpose = clean_text(payload.full_name), clean_text(payload.organization), clean_text(payload.purpose)
    if not re.search(r"[A-Za-z0-9]", name):
        raise HTTPException(status_code=422, detail="Enter a valid professional name.")
    categories = list(dict.fromkeys(payload.categories))
    if not categories or any(c not in {"professional", "organization", "publications"} for c in categories):
        raise HTTPException(status_code=422, detail="Choose supported professional, organization, or publications categories.")
    providers = build_providers()
    if not providers:
        raise HTTPException(status_code=503, detail="No search provider is configured. Add provider credentials to server .env.")
    work = [(provider, category, query) for provider in providers for category, query in make_queries(name, organization, categories)]
    outcomes = await asyncio.gather(*(provider.search(query) for provider, _, query in work), return_exceptions=True)
    raw_results, errors = [], []
    for (provider, category, _), outcome in zip(work, outcomes):
        if isinstance(outcome, Exception):
            errors.append(f"{provider.name}: {str(outcome)[:180]}")
            continue
        for item in outcome:
            url = canonical_url(str(item.get("url", "")))
            if url:
                raw_results.append({"title": str(item.get("title", "Untitled result"))[:300], "url": url, "source": str(item.get("source", provider.name))[:200], "category": category})
    if not raw_results and errors:
        raise HTTPException(status_code=502, detail="All configured search providers failed. " + "; ".join(errors))
    # Exact URL de-duplication only; never merge candidate identities.
    unique = {}
    for item in raw_results:
        if item["url"] not in unique:
            item["relevance_score"] = relevance(item, name, organization)
            item["confidence_label"] = "source relevance only — not identity confidence"
            unique[item["url"]] = item
    results = sorted(unique.values(), key=lambda x: (-x["relevance_score"], x["title"].casefold()))[:50]
    now = datetime.now(timezone.utc).isoformat()
    with db() as conn:
        cursor = conn.execute("INSERT INTO searches (full_name,organization,purpose,created_at) VALUES (?,?,?,?)", (name, organization, purpose, now))
        search_id = cursor.lastrowid
        conn.executemany("INSERT OR IGNORE INTO evidence (search_id,title,url,source,relevance,retrieved_at) VALUES (?,?,?,?,?,?)", [(x["title"],) for x in []])
        conn.executemany("INSERT OR IGNORE INTO evidence (search_id,title,url,source,relevance,retrieved_at) VALUES (?,?,?,?,?,?)", [(search_id, x["title"], x["url"], x["source"], x["relevance_score"], now) for x in results])
    return {"search_id": search_id, "retrieved_at": now, "providers": [p.name for p in providers], "results": results, "provider_errors": errors, "notice": "Public-source leads only; not verified facts or identity matches. Similar names remain separate. Verify claims at the original source. Personal contact discovery and face matching are not performed."}


@app.get("/api/history")
def history() -> dict:
    with db() as conn:
        rows = conn.execute("SELECT id,full_name,organization,purpose,created_at FROM searches ORDER BY id DESC LIMIT 50").fetchall()
    return {"items": [dict(row) for row in rows]}


@app.get("/api/history/{search_id}/evidence")
def get_evidence(search_id: int) -> dict:
    with db() as conn:
        if not conn.execute("SELECT 1 FROM searches WHERE id=?", (search_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Search record not found.")
        rows = conn.execute("SELECT title,url,source,relevance,retrieved_at FROM evidence WHERE search_id=? ORDER BY relevance DESC,id", (search_id,)).fetchall()
    return {"search_id": search_id, "items": [dict(row) for row in rows]}


@app.delete("/api/history/{search_id}")
def delete_history(search_id: int) -> dict:
    with db() as conn:
        cursor = conn.execute("DELETE FROM searches WHERE id=?", (search_id,))
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="Search record not found.")
    return {"deleted": True}


@app.delete("/api/history")
def clear_history() -> dict:
    with db() as conn:
        cursor = conn.execute("DELETE FROM searches")
    return {"deleted": cursor.rowcount}
