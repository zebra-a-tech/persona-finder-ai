from __future__ import annotations

import httpx

from app.providers.brave import ProviderError


class GoogleCSEProvider:
    name = "Google Programmable Search"
    endpoint = "https://www.googleapis.com/customsearch/v1"

    def __init__(self, api_key: str, search_engine_id: str) -> None:
        self.api_key, self.search_engine_id = api_key, search_engine_id

    async def search(self, query: str) -> list[dict[str, str]]:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.get(self.endpoint, params={"key": self.api_key, "cx": self.search_engine_id, "q": query, "num": 10, "safe": "active"})
        except httpx.TimeoutException as exc:
            raise ProviderError("request timed out") from exc
        except httpx.HTTPError as exc:
            raise ProviderError("connection failed") from exc
        if response.status_code == 429:
            raise ProviderError("rate limit reached")
        if response.status_code >= 400:
            raise ProviderError(f"HTTP {response.status_code}; check API key and search engine ID")
        try:
            items = response.json().get("items", [])
        except (ValueError, AttributeError) as exc:
            raise ProviderError("invalid provider response") from exc
        return [{"title": str(x.get("title", "Untitled")), "url": str(x.get("link", "")), "source": str(x.get("displayLink", self.name))} for x in items[:10]]
