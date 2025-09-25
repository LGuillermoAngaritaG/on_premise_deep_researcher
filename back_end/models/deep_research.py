"""Legacy exports for deep researcher message models."""

from models.db_models import ChatMessage

# ``Message`` is retained for compatibility with Gradio app wiring.
Message = ChatMessage

__all__ = ["ChatMessage", "Message"]
