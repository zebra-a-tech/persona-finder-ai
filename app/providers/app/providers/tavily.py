
from __future__ import annotations

from urllib.parse import urlparse

import httpx

from app.providers.brave import ProviderError


class TavilySearchProvider:
    """Tavily adapter for approved public-source professional research."""

    name = "Tavily"
    endpoint
