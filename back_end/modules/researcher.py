from typing_extensions import Dict
from pydantic_ai import Agent
from models.researcher import documentationOutput
from config.config import Settings
from config.logs import logger
from utils.prompt_manager import PromptManager
from utils.message_parser import node_to_message
from typing import Union
from pydantic_ai.mcp import MCPServerStdio, MCPServerStreamableHTTP

class Researcher:
    def __init__(self, mcps: Dict[str, Union[MCPServerStdio, MCPServerStreamableHTTP]]):
        self.settings = Settings()
        self.logger = logger
        self.mcps_string = "\n".join([f"{name}: {mcp.url if isinstance(mcp, MCPServerStreamableHTTP) else mcp.command}" for name, mcp in mcps.items()])
        self.servers = list(mcps.values())

    async def make_research(self, plan: str):
        """
        Make research based on the plan and the MCP servers
        """
        
        prompt = PromptManager.get_prompt("researcher", MCP_SERVERS=self.mcps_string)
        
        mcp_agent = Agent(self.settings.MODEL_NAME, toolsets=self.servers, 
                instructions=prompt,
                output_type=documentationOutput
            )
        # Run the Research Agent
        async with mcp_agent:
            async with mcp_agent.iter(
                f"The outline of the report is:\n <outline>\n{plan}\n</outline>",
            ) as agent_run:
                async for node in agent_run:
                    researcher_message = node_to_message(node)
                    yield researcher_message

