from __future__ import annotations

from typing import Any, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, UUID4


MessageRole = Literal["user", "assistant", "tool_result", "system", "tool_call", "end_node", "thoughts"]
MessageType = Literal[
    "user_prompt",
    "tool_call",
    "end_node",
    "thoughts",
    "tool_result",
    "error",
]


class ChatMessage(BaseModel):
    """
    Unified message container shared by agents and persistence.

    ``role`` tracks the conversational channel (assistant, user, tool, etc.), while
    ``message_type`` mirrors the agent pipeline lineage (user_prompt, tool_call, ...).
    ``content`` remains flexible so callers can persist raw tool payloads alongside
    human-readable strings. Optional ``metadata`` lets agents persist auxiliary
    attributes without altering the core schema.
    """

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    role: Optional[MessageRole] = Field(
        default=None,
        description="High-level channel identifier used by downstream presenters",
    )
    message_type: Optional[MessageType] = Field(
        default=None,
        alias="type",
        serialization_alias="type",
        description="Granular agent emission type (planning, tool_call, error, etc.)",
    )
    content: str | dict[str, Any] | list[Any] | None = Field(
        default=None,
        description="Payload returned by an agent step or persisted from user input",
    )
    metadata: Optional[dict[str, Any]] = Field(
        default=None,
        description="Optional structured metadata (e.g., timings, tool identifiers)",
    )

    @property
    def type(self) -> Optional[MessageType]:
        """Alias for backwards compatibility with legacy ``Message.type`` usage."""

        return self.message_type

    @type.setter
    def type(self, value: Optional[MessageType]) -> None:
        self.message_type = value


class SessionState(BaseModel):
    # Add specific fields you care about; allow extras by default.
    state: dict[str, bool | str | list | dict]


class SessionCreate(BaseModel):
    session_id: Optional[UUID4] = Field(
        default=None, description="If provided, create the session with this UUID."
    )


class SessionSnapshot(BaseModel):
    session_id: UUID4
    messages: List[ChatMessage]
    state: Optional[SessionState] = None
