# Search and Fetch MCP Server

A FastMCP server that provides powerful web search and content fetching capabilities through the Model Context Protocol (MCP). This server enables AI agents to search the web and retrieve content from URLs in a structured, reliable way.

## Features

- **Web Search**: Search the web using multiple search engines (Google, DuckDuckGo)
- **Content Fetching**: Convert web pages to clean markdown format
- **Batch Operations**: Handle multiple searches and fetches concurrently
- **Structured Output**: Returns data in JSON format for easy parsing by AI agents

## Docker Installation

1. **Build the Docker image:**

   ```bash
   docker build -t search-and-fetch-mcp .
   ```

2. **Run the container:**
   ```bash
   docker run -p 8080:8080 search-and-fetch-mcp
   ```
### Add to cursor

Once your server is running you can add it to cursor

1. Go to cursor settings

2. Search for Tools & Integrations

3. new MCP Server

```bash
{
  "mcpServers": {
    "Search and Fetch Server": {
      "url": "http://localhost:8080/mcp"
    }
  }
}
```
