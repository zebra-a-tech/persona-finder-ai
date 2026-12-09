
from __future__ import annotations

from urllib.parse import urlparse

import httpx

from app.providers.brave import ProviderError


class TavilySearchProvider:
    """Tavily adapter for approved public-source professional research."""

    name = "Tavily"
    endpoint = "https://api.tavily.com/search"

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    async def search(
        self, query: str, count: int = 10
    ) -> list[dict[str, str]]:
        payload = {
            "api_key": self.api_key,
            "query": query,
            "search_depth": "basic",
            "topic": "general",
            "max_results": min(max(count, 1), 10),
            "include_answer": False,
            "include_raw_content": False,
        }

        try:
            async with httpx.AsyncClient(
                timeout=20.0,
                follow_redirects=False,
            ) as client:
                response = await client.post(
                    self.endpoint,
                    json=payload,
                    headers={"Accept": "application/json"},
                )
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "Tavily search timed out. Please try again later."
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                "Could not connect to the Tavily search provider."
            ) from exc

        if response.status_code in (401, 403):
            raise ProviderError(
                "Tavily rejected the API key. Check TAVILY_API_KEY."
            )

        if response.status_code == 429:
            raise ProviderError(
                "Tavily usage limit reached. Check your account credits."
            )

        if response.status_code >= 400:
            raise ProviderError(
                f"Tavily returned HTTP {response.status_code}."
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderError(
                "Tavily returned an invalid response."
            ) from exc

        output: list[dict[str, str]] = []

        for item in data.get("results", [])[:count]:
            url = str(item.get("url", "")).strip()

            if not url.startswith(("https://", "http://")):
                continue

            hostname = urlparse(url).hostname or "Web source"

            output.append({
                "title": str(
                    item.get("title", "Untitled result")
                )[:300],
                "url": url[:2000],
                "description": str(
                    item.get("content", "")
                )[:1000],
                "source": hostname[:200],
            })

        return output
