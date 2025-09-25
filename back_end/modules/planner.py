from pydantic_ai import Agent
from config.config import Settings
from config.logs import logger
from utils.prompt_manager import PromptManager
from utils.message_parser import node_to_message
from models.planner import ResponsePlanner
from utils.message_parser import node_to_message
from models.db_models import ChatMessage

class Planner:
    def __init__(self):
        self.settings = Settings()
        self.logger = logger

    async def make_plan(self, list_of_messages: list[ChatMessage]):
        """
        Make a plan for the user's request
        """

        msgs_string = "<LIST_OF_MESSAGES>:\n" + "\n".join([message.model_dump_json() for message in list_of_messages]) + "\n" + "</LIST_OF_MESSAGES>"

        # msgs_string = "what is the ebst way to learn python?"
        instructions = PromptManager.get_prompt("planner")

        planning_agent = Agent(
            model=self.settings.MODEL_NAME,
            system_prompt=instructions,
            output_type=ResponsePlanner
        )
        
        async with planning_agent.iter(str(msgs_string)) as agent_run:
            async for node in agent_run:
                # TODO: Always ask if the plan looks okay, if the user is happy with the plan and doesn't modify anything, output accepted_plan = True, if not, output accepted_plan = False and make the necessary changes.
                node_message = node_to_message(node)
                yield node_message