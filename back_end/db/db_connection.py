# db_connection.py
from __future__ import annotations
import uuid
from typing import Any, Dict, List, Optional, Tuple, get_args
import json
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID
from sqlalchemy.orm import (sessionmaker,Session as SASession)
from pydantic import UUID4
from sqlalchemy import (create_engine, func)
from db.migrations.models import Session, Message, State
from models.db_models import ChatMessage, SessionState, MessageRole, MessageType
from config.config import Settings
from sqlalchemy.orm.attributes import flag_modified


def _json_default(value: Any) -> Any:
    """Serialize values unsupported by the stdlib JSON encoder."""

    if hasattr(value, "model_dump"):
        return value.model_dump()
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, set):
        return list(value)
    if isinstance(value, Decimal):
        return float(value)
    return str(value)

class DBConnection:
    def __init__(self):
        self.setting = Settings()
        self.engine = create_engine(self.setting.DATABASE_URL, future=True)
        self.SessionLocal = sessionmaker(bind=self.engine, expire_on_commit=False, class_=SASession)


    def create_session(self, session_id: Optional[str] = None) -> str:
        """
        Create a session. If `session_id` is provided, use it; otherwise generate one.

        :return: session UUID as string.
        """
        # Normalize to UUID
        
        if session_id is None:
            session_id = str(uuid.uuid4())

        with self.SessionLocal() as db:
            # If it already exists, do nothing (idempotent)
            exists = db.get(Session, session_id)
            if not exists:
                db.add(Session(session_id=session_id))
                db.commit()
            return session_id

    def _deep_update(self, original: dict, new: dict) -> dict:
        """
        Recursively update dicts:
        - Add new keys
        - Overwrite existing keys if they are not dicts
        - If both values are dicts, update recursively
        """
        for k, v in new.items():
            if (
                k in original
                and isinstance(original[k], dict)
                and isinstance(v, dict)
            ):
                self._deep_update(original[k], v)
            else:
                original[k] = v
        return original

    def save_interaction(
        self,
        session_id: str | None,
        message: ChatMessage | None = None,
        state: Optional[SessionState] = None,
    ) -> None:
        """
        Append a message and/or upsert a state for the session.
        Does nothing if both are None.
        """
        if message is None and state is None:
            return  # nothing to save
        
        sid = session_id or self.create_session()

        with self.SessionLocal() as db:
            sess = db.get(Session, sid)
            if not sess:
                raise ValueError(f"Session {session_id} not found")

            # Save message only if provided
            if message:
                msg_dict = message.model_dump(by_alias=True, exclude_none=True)
                content_value = msg_dict.get("content", "")
                has_content = content_value not in (None, "")

                if has_content:
                    if isinstance(content_value, str):
                        content_to_store = content_value
                    else:
                        content_to_store = json.dumps(
                            content_value,
                            default=_json_default,
                        )

                    role_value = msg_dict.get("role") or msg_dict.get("message_type") or msg_dict.get("type") or ""

                    db.add(Message(
                        id=str(uuid.uuid4()),
                        session_id=sid,
                        role=role_value,
                        content=content_to_store,
                    ))

            # Save/merge state only if provided
            if state:
                state_to_consider = state.model_dump()
                state_in_db = db.query(State).filter(State.session_id == sid).first()

                if state_in_db:
                    merged = self._deep_update(state_in_db.data.copy(), state_to_consider)
                    state_in_db.data = merged
                    flag_modified(state_in_db, "data")
                    state_in_db.created_at = func.now()
                else:
                    db.add(State(id=str(uuid.uuid4()), session_id=sid, data=state_to_consider))

            db.commit()



    def get_session(self, session_id: str | UUID4) -> Tuple[List[ChatMessage], Optional[SessionState]]:
        """
        Return (messages_list, state_dict_or_None) ordered oldest→newest.
        Messages are stored as individual fields in Message table.
        """
        sid = str(session_id)

        with self.SessionLocal() as db:
            # ORM query → returns Message objects
            messages = (
                db.query(Message)
                .filter(Message.session_id == sid)
                .order_by(Message.created_at.asc())
                .all()
            )
            message_roles = set(get_args(MessageRole))
            message_types = set(get_args(MessageType))
            messages_data: List[ChatMessage] = []

            for m in messages:
                raw_content: str | None = m.content
                if raw_content in (None, ""):
                    content_value: Any = None
                else:
                    try:
                        content_value = json.loads(raw_content)
                    except (json.JSONDecodeError, TypeError):
                        content_value = raw_content

                role_value = m.role if m.role in message_roles else None
                message_type_value = m.role if m.role in message_types else None

                messages_data.append(
                    ChatMessage(
                        role=role_value,
                        message_type=message_type_value,
                        content=content_value,
                    )
                )

            state = db.query(State).filter(State.session_id == sid).first()
            if state and state.data is not None:
                state_data = SessionState.model_validate(state.data)
            else:
                state_data = None

        return messages_data, state_data
