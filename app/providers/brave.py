from __future__ import annotations

import httpx


class ProviderError(Exception):
    """Safe-to-display provider error; must never contain credentials."""


class BraveSearchProvider:
    name = "Brave Search"
    endpoint = "https://api.search.brave.com/res/v1/web/search"

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    async def search(self, query: str) -> list[dict[str, str]]:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.get(self.endpoint, params={"q": query, "count": 10, "safesearch": "strict"}, headers={"Accept": "application/json", "X-Subscription-Token": self.api_key})
        except httpx.TimeoutException as exc:
            raise ProviderError("request timed out") from exc
        except httpx.HTTPError as exc:
            raise ProviderError("connection failed") from exc
        if response.status_code == 401:
            raise ProviderError("invalid API key")
        if response.status_code == 429:
            raise ProviderError("rate limit reached")
        if response.status_code >= 400:
            raise ProviderError(f"HTTP {response.status_code}")
        try:
            items = response.json().get("web", {}).get("results", [])
        except (ValueError, AttributeError) as exc:
            raise ProviderError("invalid provider response") from exc
        return [{"title": str(x.get("title", "Untitled")), "url": str(x.get("url", "")), "source": str(x.get("meta_url", {}).get("hostname", self.name))} for x in items[:10]]
