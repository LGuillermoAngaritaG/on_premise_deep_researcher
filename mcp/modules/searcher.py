from typing import List, Dict, Optional, Literal, Iterable, Tuple
import asyncio
from pydantic import BaseModel
from pydantic_settings import BaseSettings
from googlesearch import search as google_search
from ddgs import DDGS
from tenacity import AsyncRetrying, retry_if_exception_type, wait_exponential, stop_after_attempt

class SearcherSettings(BaseSettings):
    top_k: int = 10
    time_range: Literal["all", "hour", "day", "week", "month", "year"] = "all"
    proxies: Optional[dict] = None

    retries: int = 3
    backoff_multiplier: float = 1.5
    backoff_max_wait: float = 8.0

    class Config:
        env_prefix = "SEARCHER_"
        case_sensitive = False


class AsyncSimpleSearcher:
    """
    Async meta-searcher (Google scraper first, then DuckDuckGo).
    Returns: List[{'url','description','title'}] for each query.
    """

    def __init__(self, settings: SearcherSettings = SearcherSettings()):
        self.settings = settings

    @staticmethod
    def _qdr(time_range: str) -> Optional[str]:
        """Map to Google's qdr token and DDG time param."""
        return {
            "hour": "h",
            "day": "d",
            "week": "w",
            "month": "m",
            "year": "y",
        }.get(time_range, None)

    @staticmethod
    def _norm(d: Dict[str, str]) -> Dict[str, str]:
        return {
            "url": d.get("url", "")[:2048],
            "description": d.get("description", "") or d.get("body", ""),
            "title": d.get("title", ""),
        }

    @staticmethod
    def _dedupe(items: List[Dict[str, str]]) -> List[Dict[str, str]]:
        seen, out = set(), []
        for r in items:
            u = r.get("url", "")
            if u and u not in seen:
                seen.add(u)
                out.append(r)
        return out

    async def _google_scraper(self, query: str) -> List[Dict[str, str]]:
        """Use googlesearch (blocking) via executor; advanced=True gives title/desc/url."""
        qdr = self._qdr(self.time_range)
        q = f"{query} tbs=qdr:{qdr}" if qdr else query

        def _run():
            return list(
                google_search(
                    q,
                    num_results=self.settings.top_k,
                    advanced=True,
                )
            )

        loop = asyncio.get_running_loop()
        raw = await loop.run_in_executor(None, _run)

        out = []
        for r in raw:
            if isinstance(r, dict):
                out.append(self._norm({
                    "url": r.get("url", ""),
                    "title": r.get("title", ""),
                    "description": r.get("description", ""),
                }))
            else:
                out.append(self._norm({
                    "url": getattr(r, "url", ""),
                    "title": getattr(r, "title", ""),
                    "description": getattr(r, "description", ""),
                }))
        return self._dedupe(out)[: self.settings.top_k]

    async def _duckduckgo(self, query: str) -> List[Dict[str, str]]:
        """DuckDuckGo via duckduckgo_search.DDGS().text (blocking -> executor)."""
        ddgs = DDGS(proxy=self.settings.proxies)
        time_param = self._qdr(self.settings.time_range)

        def _run():
            it = ddgs.text(query, max_results=self.settings.top_k, time=time_param) if time_param \
                 else ddgs.text(query, max_results=self.settings.top_k)
            return list(it)

        loop = asyncio.get_running_loop()
        raw = await loop.run_in_executor(None, _run)

        out = []
        for r in raw:
            out.append(self._norm({
                "url": r.get("href", ""),
                "title": r.get("title", ""),
                "description": r.get("body", ""),
            }))
        return self._dedupe(out)[: self.settings.top_k]

    async def _search_once(self, query: str) -> List[Dict[str, str]]:
        # 1) Google first
        try:
            g = await self._google_scraper(query)
            if g:
                return g
        except Exception:
            return await self._duckduckgo(query)

    async def _search_with_retry(self, query: str) -> List[Dict[str, str]]:
        async for attempt in AsyncRetrying(
            retry=retry_if_exception_type(Exception),
            wait=wait_exponential(multiplier=self.settings.backoff_multiplier, max=self.settings.backoff_max_wait),
            stop=stop_after_attempt(self.settings.retries),
            reraise=True,
        ):
            with attempt:
                return await self._search_once(query)

    async def search(self, query: str) -> List[Dict[str, str]]:
        """
        :param query: search query
        :return: list of {'url','description','title'}
        """
        return await self._search_with_retry(query)

    async def search_many(
        self,
        queries: Iterable[str],
        concurrency: int = 5,
    ) -> List[Tuple[str, List[Dict[str, str]]]]:
        """
        :param queries: iterable of queries
        :param concurrency: max concurrent in-flight searches
        :return: list of (query, results) preserving input order
        """
        sem = asyncio.Semaphore(concurrency)

        async def _task(q: str) -> Tuple[str, List[Dict[str, str]]]:
            async with sem:
                try:
                    res = await self._search_with_retry(q)
                except Exception:
                    # On total failure, return empty list for that query
                    res = []
                return (q, res)

        tasks = [asyncio.create_task(_task(q)) for q in queries]
        # Preserve order by awaiting in creation order
        return [await t for t in tasks]


async def main():
    s = AsyncSimpleSearcher(settings=SearcherSettings(top_k=6, time_range="week"))
    # Single:
    one = await s.search("how to make scramble eggs")
    # Batch:
    many = await s.search_many([
        "python asyncio gather",
        "tenacity async retry example",
        "duckduckgo_search DDGS text time param",
    ], concurrency=3)

    print("Single Search Results: ", one)
    print("Batch Search Results: ")
    for q, results in many:
        print(q, "->", (results))

if __name__ == "__main__":
    asyncio.run(main())
