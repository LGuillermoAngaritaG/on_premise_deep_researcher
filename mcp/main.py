from fastmcp import FastMCP
from typing import List
from modules.searcher import AsyncSimpleSearcher
from modules.fetcher import Scraper



# Create the FastMCP instance
mcp = FastMCP("Search and Fetch Server")

@mcp.tool()
async def search(queries: List[str]) -> str:
    """Search a list of queries in a search engine and return the results for each query"""
    searcher = AsyncSimpleSearcher()
    results = await searcher.search_many(queries, concurrency=3)
    # Format results as structured data
    formatted_results = []
    for query, search_results in results:
        formatted_results.append({
            "query": query,
            "results": search_results
        })
    return str(formatted_results)

@mcp.tool()
async def fetch(urls: List[str]) -> str:
    """Fetch content in markdown format from a list of URLs"""
    async with Scraper() as scraper:
        results = await scraper.fetch_many(urls)
        # Return structured data for better agent parsing
        formatted_results = []
        for url, title, markdown in results:
            formatted_results.append({
                "url": url,
                "title": title,
                "content": markdown
            })
        return str(formatted_results)

mcp.run(transport="streamable-http", host="0.0.0.0", port=8080)