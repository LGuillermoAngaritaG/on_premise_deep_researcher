import asyncio
from typing import Iterable, Tuple, List, Optional

import aiohttp
from bs4 import BeautifulSoup
from markdownify import markdownify as md
from tenacity import retry, stop_after_attempt, wait_fixed, retry_if_exception_type
from pydantic_settings import BaseSettings


class ConverterSettings(BaseSettings):
    """Config for scraping + HTML→Markdown conversion."""
    retry_attempts: int = 3
    retry_wait_seconds: int = 2
    request_timeout: int = 15
    heading_style: str = "ATX"  # "ATX" or "SETEXT"
    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
    )
    concurrency: int = 10  # max concurrent requests


class Scraper:
    """
    Async web scraper that fetches HTML and returns (title, markdown).
    Usage:
        async with Scraper() as s:
            title, md_text = await s.get_title_and_markdown("https://example.com")
            results = await s.fetch_many(["https://a.com", "https://b.com"])
    """

    def __init__(self, settings: Optional[ConverterSettings] = None):
        self.settings = settings or ConverterSettings()
        self._session: Optional[aiohttp.ClientSession] = None
        self._sem = asyncio.Semaphore(self.settings.concurrency)

    # ----- lifecycle -----
    async def __aenter__(self):
        timeout = aiohttp.ClientTimeout(total=self.settings.request_timeout)
        headers = {"User-Agent": self.settings.user_agent}
        self._session = aiohttp.ClientSession(timeout=timeout, headers=headers)
        return self

    async def __aexit__(self, exc_type, exc, tb):
        if self._session and not self._session.closed:
            await self._session.close()

    # ----- low-level fetch -----
    @retry(
        stop=stop_after_attempt(ConverterSettings().retry_attempts),
        wait=wait_fixed(ConverterSettings().retry_wait_seconds),
        retry=retry_if_exception_type((aiohttp.ClientError, asyncio.TimeoutError)),
        reraise=True,
    )
    async def _fetch(self, url: str) -> str:
        if self._session is None:
            raise RuntimeError("Scraper session not initialized. Use 'async with Scraper()'.")
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            raise ValueError(f"Invalid URL: {url!r}")

        async with self._sem:
            async with self._session.get(url) as resp:
                resp.raise_for_status()
                # Prefer the declared encoding if available
                text = await resp.text()
                return text

    # ----- transform HTML → (title, markdown) -----
    def _html_to_title_and_markdown(self, html: str) -> Tuple[Optional[str], str]:
        soup = BeautifulSoup(html, "html.parser")

        # Remove non-content / boilerplate tags
        for tag in soup.find_all([
            "script", "style", "noscript", "meta", "link", "base",
            "svg", "img", "iframe", "nav", "header", "footer", "aside",
            "form", "button"
        ]):
            tag.decompose()

        # Optionally drop common chrome by class/id hints (lightweight heuristic)
        for bad_selector in [
            "[role=banner]", "[role=navigation]", "[role=search]",
            ".cookie", ".cookies", ".ad", ".ads", "#ad", "#ads",
        ]:
            for t in soup.select(bad_selector):
                t.decompose()

        title = soup.title.string.strip() if soup.title and soup.title.string else None
        markdown = md(str(soup), heading_style=self.settings.heading_style)
        return title, markdown.strip()

    # ----- public API -----
    async def get_title_and_markdown(self, url: str) -> Tuple[Optional[str], str]:
        html = await self._fetch(url)
        return self._html_to_title_and_markdown(html)

    async def fetch_one(self, url: str) -> Tuple[str, str, str]:
        """
        :return: (url, title, markdown)
        """
        title, markdown = await self.get_title_and_markdown(url)
        return url, (title or ""), markdown

    async def fetch_many(self, urls: Iterable[str]) -> List[Tuple[str, str, str]]:
        """
        :return: list of (url, title, markdown)
        """
        tasks = [asyncio.create_task(self.fetch_one(u)) for u in urls]
        return await asyncio.gather(*tasks, return_exceptions=False)


# --------- Optional sync helpers ---------
def scrape(url: str, settings: Optional[ConverterSettings] = None) -> Tuple[str, str, str]:
    async def _run():
        async with Scraper(settings) as s:
            return await s.fetch_one(url)
    return asyncio.run(_run())

def scrape_many(urls: Iterable[str], settings: Optional[ConverterSettings] = None) -> List[Tuple[str, str, str]]:
    async def _run():
        async with Scraper(settings) as s:
            return await s.fetch_many(list(urls))
    return asyncio.run(_run())
