from modules.planner import Planner
from modules.researcher import Researcher
from modules.writer import Writer
from config.logs import logger
from models.deep_research import Message
from db.db_connection import DBConnection
from models.db_models import ChatMessage, SessionState
from pydantic_ai.mcp import MCPServerStdio, MCPServerStreamableHTTP
from typing import Dict, Union
import logging

logger = logging.getLogger("deep researcher")


class DeepResearchLogic:
    def __init__(self, mcps: Dict[str, Union[MCPServerStdio, MCPServerStreamableHTTP]]):
        self.planner = Planner()
        self.mcps = mcps
        self.researcher = Researcher(mcps=mcps)
        self.writer = Writer()
        self.logger = logger
        self.db_connection = DBConnection()

    async def execute(self, 
                    session_id: str = None,
                    list_of_messages: list[ChatMessage] = [], 
                    state: SessionState = None,
                    ):
        state = state.state if state else None
        # if accepted_plan in state.keys() == True, then plan is already created
        if state and state.get("accepted_plan"):
            logger.info("Accepted plan is already created")
            accepted_plan = state.get("accepted_plan")
        else:
            logger.info("Accepted plan is not created")
            accepted_plan = False
            self.db_connection.save_interaction(session_id, state=SessionState(state={"accepted_plan": False}))

        if state and state.get("plan"):
            plan = state.get("plan")
        else:
            plan = None

        if state and state.get("sections"):
            sections = state.get("sections")
        else:
            sections = None

        if state and state.get("report"):
            report = state.get("report")
        else:
            report = None

        if not accepted_plan:
            # Send messages to the planer
            async for planner_message in self.planner.make_plan(list_of_messages):
                yield planner_message
                if planner_message and planner_message.role == "end_node":
                    if planner_message.content['output']['accepted_plan']:
                        accepted_plan = True
                        plan = planner_message.content['output']['response']
                        planner_message = ChatMessage(role="assistant", content=plan)
                        self.db_connection.save_interaction(session_id, message=planner_message, state=SessionState(state={"accepted_plan": accepted_plan, "plan": plan}))
                    else:
                        accepted_plan = False
                        plan = None
                        self.db_connection.save_interaction(session_id, message=planner_message, state=SessionState(state={"accepted_plan": accepted_plan}))
                else:
                    self.db_connection.save_interaction(session_id, message=planner_message)
        if plan and sections is None:
            async for researcher_message in self.researcher.make_research(plan):
                yield researcher_message
                if researcher_message and researcher_message.role == "end_node":
                    sections = researcher_message.content['output']['sections']
                    self.db_connection.save_interaction(session_id, message=researcher_message, state=SessionState(state={"sections": sections}))
                else:
                    self.db_connection.save_interaction(session_id, message=researcher_message)
        if sections and report is None:
            # get current messages
            list_of_messages, _ = self.db_connection.get_session(session_id)
            async for writer_message in self.writer.make_report(information=sections, plan=plan, messages=list_of_messages):
                yield writer_message
                if writer_message and writer_message.role == "end_node":
                    report = writer_message.content['output']['report']
                    self.db_connection.save_interaction(session_id, message=writer_message, state=SessionState(state={"report": report}))
                else:
                    self.db_connection.save_interaction(session_id, message=writer_message)
        if report:
            yield ChatMessage(role="assistant", content=report)