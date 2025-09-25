
import json
from typing import Dict, Union

from pydantic_ai.mcp import MCPServerStdio, MCPServerStreamableHTTP


def parse_mcp_servers(json_str: str) -> Dict[str, Union[MCPServerStdio, MCPServerStreamableHTTP]]:
    """
    Parse a JSON string with an `mcpServers` object and return initialized MCP servers.
    """
    try:
        raw = json.loads(json_str)
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON: {e}") from e

    if not isinstance(raw, dict) or "mcpServers" not in raw or not isinstance(raw["mcpServers"], dict):
        raise ValueError("Top-level object must contain 'mcpServers' as a dict.")

    servers: Dict[str, Union[MCPServerStdio, MCPServerStreamableHTTP]] = {}
    for name, cfg in raw["mcpServers"].items():
        if not isinstance(cfg, dict):
            raise ValueError(f"Server '{name}' must be an object.")

        if "command" in cfg:  # STDIO
            command = cfg["command"]
            args = cfg.get("args", []) or []
            if not isinstance(args, list):
                raise ValueError(f"'args' for server '{name}' must be a list if provided.")
            servers[name] = MCPServerStdio(command, args=args)

        elif "url" in cfg:  # HTTP
            url = cfg["url"]
            headers = cfg.get("headers", {}) or {}
            if not isinstance(headers, dict):
                raise ValueError(f"'headers' for server '{name}' must be a dict if provided.")
            servers[name] = MCPServerStreamableHTTP(url=url, headers=headers)

        else:
            raise ValueError(
                f"Server '{name}' must contain either 'command' (stdio) or 'url' (http)."
            )

    return servers