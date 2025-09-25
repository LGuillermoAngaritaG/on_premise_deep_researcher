from __future__ import annotations

import json
from typing import AsyncIterator, Dict, List

from fastapi import FastAPI, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, UUID4

from config.config import Settings
from core.logic import DeepResearchLogic
from db.db_connection import DBConnection
from models.db_models import ChatMessage
from utils.mcp_parser import parse_mcp_servers

app = FastAPI(title="Deep Researcher API", version="1.0.0")

db_connection = DBConnection()
settings = Settings()


class SessionCreateRequest(BaseModel):
    session_id: str | UUID4 | None = None


class SessionCreateResponse(BaseModel):
    session_id: str


class ConverseRequest(BaseModel):
    session_id: str | UUID4
    message: str
    mcp: str = """{
  "mcpServers": {
    "Search and Fetch Server": {
      "url": "http://mcp:8080/mcp"
    }
  }
}"""


class ConverseError(BaseModel):
    detail: str

# normalize user-supplied session identifiers (UUID or string)
def _normalize_session_id(raw: str | UUID4 | None) -> str | None:
    if raw is None:
        return None
    value = str(raw).strip()
    return value or None



@app.post("/sessions", response_model=SessionCreateResponse)
def create_session(payload: SessionCreateRequest) -> SessionCreateResponse:
    session_identifier = db_connection.create_session(
        session_id=_normalize_session_id(payload.session_id)
    )
    return SessionCreateResponse(session_id=session_identifier)


@app.post(
    "/converse",
    response_class=StreamingResponse,
    responses={400: {"model": ConverseError}},
)
async def converse(payload: ConverseRequest) -> StreamingResponse:
    session_identifier = _normalize_session_id(payload.session_id)
    if not session_identifier:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A valid session_id must be provided.",
        )
    # create session
    session_identifier = db_connection.create_session(session_identifier)
    
    mcps = parse_mcp_servers(payload.mcp)

    messages, state = db_connection.get_session(session_identifier)

    user_message = ChatMessage(role="user", content=payload.message)
    db_connection.save_interaction(session_identifier, message=user_message)
    messages.append(user_message)

    logic = DeepResearchLogic(mcps=mcps)

    async def event_stream() -> AsyncIterator[bytes]:
        async for agent_message in logic.execute(
            session_id=session_identifier,
            list_of_messages=messages,
            state=state,
        ):
            if isinstance(agent_message, ChatMessage):
                payload_dict = agent_message.model_dump(by_alias=True, exclude_none=True)
            # else:
            #     payload_dict = {"content": str(agent_message)}
            yield (json.dumps(payload_dict) + "\n").encode("utf-8")

    return StreamingResponse(event_stream(), media_type="application/x-ndjson")


@app.get("/health")
def healthcheck() -> Dict[str, str]:
    return {"status": "ok"}
