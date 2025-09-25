from sqlalchemy import Column, String, Text, DateTime, ForeignKey, JSON
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.sql import func

Base = declarative_base()

class Session(Base):
    __tablename__ = "sessions"
    session_id = Column(String(36), primary_key=True, index=True)
    created_at = Column(DateTime, server_default=func.now())

    messages = relationship("Message", back_populates="session", cascade="all, delete-orphan")
    states   = relationship("State", back_populates="session", cascade="all, delete-orphan")

class Message(Base):
    __tablename__ = "messages"
    id         = Column(String(36), primary_key=True)
    session_id = Column(String(36), ForeignKey("sessions.session_id"))
    role       = Column(String, nullable=False)
    content    = Column(Text, nullable=False)
    created_at = Column(DateTime, server_default=func.now())

    session = relationship("Session", back_populates="messages")

class State(Base):
    __tablename__ = "states"
    id         = Column(String(36), primary_key=True)
    session_id = Column(String(36), ForeignKey("sessions.session_id"))
    data       = Column(JSON, nullable=False)
    created_at = Column(DateTime, server_default=func.now())

    session = relationship("Session", back_populates="states")

    
