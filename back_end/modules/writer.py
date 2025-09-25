from pydantic_ai import Agent
from models.writer import reportOutput
from config.config import Settings
from config.logs import logger
from utils.prompt_manager import PromptManager
from models.researcher import Section
from utils.message_parser import node_to_message
from models.db_models import ChatMessage

class Writer:
    def __init__(self):
        self.settings = Settings()
        self.logger = logger

    async def make_report(self, information:list[Section], plan:str, messages:list[ChatMessage]=None):

        # Get only the results from tools to add to the context
        if messages:
            tool_results = str([message.content['content'] for message in messages if message.role == "tool_result"])
        else:
            tool_results = ""

        writer_agent = Agent(self.settings.MODEL_NAME,
            instructions=PromptManager.get_prompt("writer"),
            output_type=reportOutput
        )
        async with writer_agent.iter(f"""Here is the outline and the information you have to write the report:
            <outline>
            {plan}
            </outline>

            <information>
            {information}
            </information>

            Here is the full content of all the sources you can use:

            <full_content>
            {tool_results}
            </full_content>
            """) as agent_run:
                        async for node in agent_run:
                            writer_message = node_to_message(node)
                            yield writer_message
