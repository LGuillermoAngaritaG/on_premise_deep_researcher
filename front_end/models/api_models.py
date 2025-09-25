from typing import Any, Optional

from pydantic import BaseModel

# ----- API Converse -----


class APIConverseRequest(BaseModel):
    session_id: Optional[str] = None
    message: str


class APIConverseResponse(BaseModel):
    role: Optional[str] = None
    content: str | dict[str, Any] | list[Any] | None
    action: Optional[str] = None
    title: Optional[str] = None
    metadata: Optional[dict[str, Any]] = None
    message_type: Optional[str] = None


class APIResult(BaseModel):
    response: APIConverseResponse
    session_id: Optional[str] = None


# ----- API Create Session -----


class APICreateSessionRequest(BaseModel):
    session_id: Optional[str] = None


# ----- API Get Session History -----


class APIGetSessionHistoryRequest(BaseModel):
    session_id: str
