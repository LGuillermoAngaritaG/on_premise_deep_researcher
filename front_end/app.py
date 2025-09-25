import json
from uuid import uuid4

import chainlit as cl

from config.app_config import AppConfig
from models.api_models import APIConverseRequest
from src.api_connection import APIConnection

# App configuration
config = AppConfig()

# API connection
api_connection = APIConnection()


@cl.on_message
async def main(message: cl.Message):
    # Get the current session ID
    session_id = cl.user_session.get("session_id")

    # Getting current message from the user
    message_content = message.content

    # Sending message to the API
    requestAPI = APIConverseRequest(message=message_content, session_id=session_id)
    stream = api_connection.get_streaming_response(requestAPI)

    # Streaming the response from the API in different messages or steps
    async for result in stream:
        content = result.response.content

        if result.response.role == "assistant" or result.response.role == "end_node":
            if isinstance(content, (dict, list)) and "output" in content and "response" in content["output"]:
                rendered = content["output"]["response"]
            elif isinstance(content, (dict, list)):
                rendered = json.dumps(content, ensure_ascii=False, indent=2)
            else:
                rendered = content or ""
            await cl.Message(content=rendered).send()
        # If the response is a tool
        else:
            # Outputting anything else as an step
            step_name = result.response.role or "event"
            if step_name != "user":
                async with cl.Step(name=step_name) as step:
                    # Step is sent as soon as the context manager is entered
                    step.output = content


@cl.on_chat_start
async def start():
    # Generating a new session ID
    session_id = str(uuid4())

    # Storing the session ID in the user session
    cl.user_session.set("session_id", session_id)

    # welcome_message = config.WELCOME_MESSAGE

    # # Sending the welcome message to the user
    # await cl.Message(
    #     content=welcome_message,
    # ).send()
