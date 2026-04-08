"""
app/models/conversation.py
--------------------------
Tracks the multi-turn conversation state per WhatsApp number.
Allows follow-up questions to gather missing FIR details.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, JSON, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ConversationState(str, enum.Enum):
    GREETING = "greeting"
    COLLECTING_DETAILS = "collecting_details"
    CLARIFYING = "clarifying"          # Bot asking follow-up questions
    DRAFT_PRESENTED = "draft_presented" # FIR draft sent to user
    CONFIRMED = "confirmed"            # User confirmed draft
    CLOSED = "closed"


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    whatsapp_number: Mapped[str] = mapped_column(
        String(20), nullable=False, unique=True, index=True
    )
    state: Mapped[ConversationState] = mapped_column(
        Enum(ConversationState),
        default=ConversationState.GREETING,
        nullable=False,
    )
    # Accumulated context across turns
    context: Mapped[dict] = mapped_column(JSON, default=dict)
    # List of missing fields bot still needs
    pending_questions: Mapped[list] = mapped_column(JSON, default=list)
    # Latest complaint ID being processed
    current_complaint_id: Mapped[str | None] = mapped_column(String(36))
    turn_count: Mapped[int] = mapped_column(default=0)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return (
            f"<Conversation number={self.whatsapp_number} state={self.state}>"
        )
