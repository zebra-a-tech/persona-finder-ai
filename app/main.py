
from __future__ import annotations

import asyncio
import hashlib
import io
import os
import re
import sqlite3
import time
import warnings

from collections import defaultdict, deque
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator
from urllib.parse import urlsplit, urlunsplit

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from PIL import Image, ImageFilter, ImageStat, ExifTags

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

MAX_IMAGE_SIZE = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000

Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

app = FastAPI(
    title="Persona Finder AI",
    version="0.3.0",
    description="Consent-based professional research and privacy-safe image analysis."
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

_rate_events: dict[str, deque[float]] = defaultdict(deque)


class SearchRequest(BaseModel):
    full_name: str = Field(min_length=3, max_length=120)
    organization: str = Field(min_length=2, max_length=120)
    purpose: str = Field(min_length=10, max_length=400)
    consent_confirmed: bool
    categories: list[str] = Field(
        default_factory=lambda: [
            "professional",
            "organization",
            "publications"
        ],
        max_length=3
    )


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
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS searches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                organization TEXT NOT NULL,
                purpose TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS evidence (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                search_id INTEGER NOT NULL
                    REFERENCES searches(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                url TEXT NOT NULL,
                source TEXT NOT NULL,
                relevance INTEGER NOT NULL,
                retrieved_at TEXT NOT NULL,
                UNIQUE(search_id, url)
            )
            """
        )

        cutoff = (
            datetime.now(timezone.utc)
            - timedelta(days=RETENTION_DAYS)
        ).isoformat()

        conn.execute(
            "DELETE FROM searches WHERE created_at < ?",
            (cutoff,)
        )


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/")
def home() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "providers": {
            "brave": bool(os.getenv("BRAVE_SEARCH_API_KEY")),
            "google_cse": bool(
                os.getenv("GOOGLE_CSE_API_KEY")
                and os.getenv("GOOGLE_CSE_ID")
            )
        },
        "image_analysis": True
    }


def build_providers() -> list[SearchProvider]:
    providers: list[SearchProvider] = []

    brave_key = os.getenv("BRAVE_SEARCH_API_KEY", "").strip()

    google_key = os.getenv("GOOGLE_CSE_API_KEY", "").strip()
    google_id = os.getenv("GOOGLE_CSE_ID", "").strip()

    if brave_key:
        providers.append(BraveSearchProvider(brave_key))

    if google_key and google_id:
        providers.append(GoogleCSEProvider(google_key, google_id))

    return providers


def clean_text(value: str) -> str:
    value = re.sub(r"\s+", " ", value).strip()

    if not value or any(ord(char) < 32 for char in value):
        raise HTTPException(
            status_code=422,
            detail="Please enter valid text."
        )

    return value


def allow_request(request: Request) -> None:
    # Per-process throttle. Production multi-worker deployments
    # require shared rate limiting.

    client = request.client.host if request.client else "unknown"

    key = hashlib.sha256(client.encode()).hexdigest()
    now = time.monotonic()

    events = _rate_events[key]

    while events and events[0] <= now - 60:
        events.popleft()

    if len(events) >= SEARCHES_PER_MINUTE:
        raise HTTPException(
            status_code=429,
            detail="Request limit reached. Wait before trying again.",
            headers={"Retry-After": "60"}
        )

    events.append(now)


def make_queries(
    name: str,
    org: str,
    categories: list[str]
) -> list[tuple[str, str]]:

    templates = {
        "professional": (
            "professional",
            f'"{name}" "{org}" '
            '(professional OR biography OR leadership OR team)'
        ),
        "organization": (
            "organization",
            f'"{org}" '
            '(official site OR leadership OR about OR team) "{name}"'
        ),
        "publications": (
            "publications",
            f'"{name}" "{org}" '
            '(publication OR conference OR article OR news)'
        )
    }

    return [templates[c] for c in categories]


def relevance(item: dict, name: str, organization: str) -> int:
    text = (
        f"{item.get('title', '')} "
        f"{item.get('url', '')}"
    ).casefold()

    return min(
        (55 if name.casefold() in text else 0)
        + (35 if organization.casefold() in text else 0),
        95
    )


def canonical_url(raw: str) -> str:
    parts = urlsplit(raw)

    host = (parts.hostname or "").lower()

    if not host or parts.scheme not in {"http", "https"}:
        return ""

    return urlunsplit(
        ("https", host, parts.path.rstrip("/") or "/", "", "")
    )


@app.post("/api/search")
async def search(payload: SearchRequest, request: Request) -> dict:
    allow_request(request)

    if not payload.consent_confirmed:
        raise HTTPException(
            status_code=400,
            detail=(
                "Confirm that you are authorized to conduct "
                "this professional research."
            )
        )

    name = clean_text(payload.full_name)
    organization = clean_text(payload.organization)
    purpose = clean_text(payload.purpose)

    if not re.search(r"[A-Za-z0-9]", name):
        raise HTTPException(
            status_code=422,
            detail="Enter a valid professional name."
        )

    categories = list(dict.fromkeys(payload.categories))

    if not categories or any(
        category not in {
            "professional",
            "organization",
            "publications"
        }
        for category in categories
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                "Choose supported professional, organization, "
                "or publications categories."
            )
        )

    providers = build_providers()

    if not providers:
        raise HTTPException(
            status_code=503,
            detail=(
                "No search provider is configured. "
                "Add provider credentials to server .env."
            )
        )

    work = [
        (provider, category, query)
        for provider in providers
        for category, query in make_queries(
            name,
            organization,
            categories
        )
    ]

    outcomes = await asyncio.gather(
        *(provider.search(query) for provider, _, query in work),
        return_exceptions=True
    )

    raw_results = []
    errors = []

    for (provider, category, _), outcome in zip(work, outcomes):
        if isinstance(outcome, Exception):
            errors.append(
                f"{provider.name}: {str(outcome)[:180]}"
            )
            continue

        for item in outcome:
            url = canonical_url(str(item.get("url", "")))

            if url:
                raw_results.append({
                    "title": str(
                        item.get("title", "Untitled result")
                    )[:300],
                    "url": url,
                    "source": str(
                        item.get("source", provider.name)
                    )[:200],
                    "category": category
                })

    if not raw_results and errors:
        raise HTTPException(
            status_code=502,
            detail=(
                "All configured search providers failed. "
                + "; ".join(errors)
            )
        )

    # Exact URL de-duplication only.
    # Never merge candidate identities.

    unique = {}

    for item in raw_results:
        if item["url"] not in unique:
            item["relevance_score"] = relevance(
                item,
                name,
                organization
            )

            item["confidence_label"] = (
                "source relevance only — not identity confidence"
            )

            unique[item["url"]] = item

    results = sorted(
        unique.values(),
        key=lambda item: (
            -item["relevance_score"],
            item["title"].casefold()
        )
    )[:50]

    now = datetime.now(timezone.utc).isoformat()

    with db() as conn:
        cursor = conn.execute(
            """
            INSERT INTO searches
            (full_name, organization, purpose, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (name, organization, purpose, now)
        )

        search_id = cursor.lastrowid

        conn.executemany(
            """
            INSERT OR IGNORE INTO evidence
            (search_id, title, url, source, relevance, retrieved_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    search_id,
                    item["title"],
                    item["url"],
                    item["source"],
                    item["relevance_score"],
                    now
                )
                for item in results
            ]
        )

    return {
        "search_id": search_id,
        "retrieved_at": now,
        "providers": [provider.name for provider in providers],
        "results": results,
        "provider_errors": errors,
        "notice": (
            "Public-source leads only; not verified facts or identity "
            "matches. Similar names remain separate. Verify claims at "
            "the original source. Personal contact discovery and face "
            "matching are not performed."
        )
    }


# IMAGE INTELLIGENCE

SAFE_EXIF_TAGS = {
    271: "camera_make",
    272: "camera_model",
    274: "orientation",
    33434: "exposure_time",
    33437: "f_number",
    34855: "iso",
    37385: "flash",
    37386: "focal_length",
    42036: "lens_model"
}

SUPPORTED_IMAGE_FORMATS = {
    "JPEG",
    "PNG",
    "WEBP",
    "TIFF"
}


def safe_exif_value(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")[:120]

    if isinstance(value, (str, int, float, bool)):
        return value

    if isinstance(value, tuple):
        return [
            safe_exif_value(item)
            for item in value[:10]
        ]

    try:
        return str(value)[:120]
    except Exception:
        return "Unavailable"


def extract_safe_exif(image: Image.Image) -> dict:
    metadata = {}

    try:
        exif = image.getexif()

        for tag_id, label in SAFE_EXIF_TAGS.items():
            if tag_id not in exif:
                continue

            metadata[label] = safe_exif_value(exif[tag_id])

    except Exception:
        return {}

    # GPS coordinates, device serial numbers, owner names,
    # and other unapproved EXIF fields are intentionally excluded.

    return metadata


def assess_image_quality(image: Image.Image) -> dict:
    grayscale = image.convert("L")

    statistics = ImageStat.Stat(grayscale)

    brightness = round(statistics.mean[0], 1)
    contrast = round(statistics.stddev[0], 1)

    edges = grayscale.filter(ImageFilter.FIND_EDGES)
    edge_statistics = ImageStat.Stat(edges)

    edge_variation = round(edge_statistics.stddev[0], 1)

    width, height = image.size
    pixels = width * height

    if width < 640 or height < 480:
        resolution = "Low resolution"
    elif width >= 1920 and height >= 1080:
        resolution = "High resolution"
    else:
        resolution = "Standard resolution"

    if brightness < 55:
        brightness_level = "Dark"
    elif brightness > 205:
        brightness_level = "Bright"
    else:
        brightness_level = "Moderate"

    return {
        "resolution_assessment": resolution,
        "brightness_assessment": brightness_level,
        "contrast_indicator": contrast,
        "edge_detail_indicator": edge_variation,
        "pixel_count": pixels,
        "note": (
            "These are basic image measurements, not a guarantee "
            "of visual quality or authenticity."
        )
    }


@app.post("/api/images/analyze")
async def analyze_image(
    request: Request,
    file: UploadFile = File(...),
    consent_confirmed: str = Form(...)
) -> dict:

    allow_request(request)

    if consent_confirmed.lower() != "true":
        raise HTTPException(
            status_code=400,
            detail="Confirm that you have permission to analyse this image."
        )

    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(
            status_code=415,
            detail="Please upload a supported image file."
        )

    contents = await file.read(MAX_IMAGE_SIZE + 1)

    if not contents:
        raise HTTPException(
            status_code=400,
            detail="The uploaded image is empty."
        )

    if len(contents) > MAX_IMAGE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Image exceeds the 10 MB upload limit."
        )

    try:
        with warnings.catch_warnings():
            warnings.simplefilter(
                "error",
                Image.DecompressionBombWarning
            )

            # Verify the file is a genuine supported image.
            with Image.open(io.BytesIO(contents)) as check_image:
                image_format = check_image.format

                if image_format not in SUPPORTED_IMAGE_FORMATS:
                    raise HTTPException(
                        status_code=415,
                        detail="Supported formats are JPEG, PNG, WebP and TIFF."
                    )

                check_image.verify()

            # Reopen after verification for image processing.
            with Image.open(io.BytesIO(contents)) as image:
                image.load()

                width, height = image.size

                if width <= 0 or height <= 0:
                    raise HTTPException(
                        status_code=422,
                        detail="The image dimensions are invalid."
                    )

                if width * height > MAX_IMAGE_PIXELS:
                    raise HTTPException(
                        status_code=413,
                        detail="The image dimensions are too large to process."
                    )

                exif = extract_safe_exif(image)
                quality = assess_image_quality(image)

                properties = {
                    "format": image_format,
                    "width": width,
                    "height": height,
                    "dimensions": f"{width} × {height}",
                    "colour_mode": image.mode,
                    "file_size_bytes": len(contents),
                    "file_size_mb": round(
                        len(contents) / (1024 * 1024),
                        2
                    )
                }

    except HTTPException:
        raise

    except (
        Image.DecompressionBombError,
        Image.DecompressionBombWarning
    ):
        raise HTTPException(
            status_code=413,
            detail="This image is too large or unsafe to process."
        )

    except Exception:
        raise HTTPException(
            status_code=422,
            detail="The uploaded file could not be decoded as a valid image."
        )

    finally:
        await file.close()

    # The uploaded image is processed in memory and is not saved.
    # GPS coordinates and device serial numbers are not returned.
    # No face identification or identity matching is performed.

    return {
        "status": "success",
        "image_properties": properties,
        "exif": exif,
        "ocr_text": (
            "Not enabled yet. Text recognition will be added separately."
        ),
        "objects": (
            "Not enabled yet. Object and scene recognition "
            "will be added separately."
        ),
        "image_quality": quality,
        "privacy_notice": (
            "The uploaded image was processed in memory and was not "
            "saved. GPS coordinates and device serial numbers are "
            "excluded. This service does not identify people, "
            "recognise faces, or match images to identities."
        )
    }


@app.get("/api/history")
def history() -> dict:
    with db() as conn:
        rows = conn.execute(
            """
            SELECT id, full_name, organization, purpose, created_at
            FROM searches
            ORDER BY id DESC
            LIMIT 50
            """
        ).fetchall()

    return {
        "items": [dict(row) for row in rows]
    }


@app.get("/api/history/{search_id}/evidence")
def get_evidence(search_id: int) -> dict:
    with db() as conn:
        exists = conn.execute(
            "SELECT 1 FROM searches WHERE id=?",
            (search_id,)
        ).fetchone()

        if not exists:
            raise HTTPException(
                status_code=404,
                detail="Search record not found."
            )

        rows = conn.execute(
            """
            SELECT title, url, source, relevance, retrieved_at
            FROM evidence
            WHERE search_id=?
            ORDER BY relevance DESC, id
            """,
            (search_id,)
        ).fetchall()

    return {
        "search_id": search_id,
        "items": [dict(row) for row in rows]
    }


@app.delete("/api/history/{search_id}")
def delete_history(search_id: int) -> dict:
    with db() as conn:
        cursor = conn.execute(
            "DELETE FROM searches WHERE id=?",
            (search_id,)
        )

    if cursor.rowcount == 0:
        raise HTTPException(
            status_code=404,
            detail="Search record not found."
        )

    return {"deleted": True}


@app.delete("/api/history")
def clear_history() -> dict:
    with db() as conn:
        cursor = conn.execute("DELETE FROM searches")

    return {"deleted": cursor.rowcount}
