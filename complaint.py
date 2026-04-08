"""
app/models/complaint.py
-----------------------
ORM model representing a raw incoming complaint from WhatsApp.
Stores the original (untransformed) user input before FIR generation.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class MessageType(str, enum.Enum):
    TEXT = "text"
    AUDIO = "audio"


class ComplaintStatus(str, enum.Enum):
    RECEIVED = "received"        # Raw message stored
    PROCESSING = "processing"    # AI extraction in progress
    DRAFT_READY = "draft_ready"  # FIR draft generated
    SUBMITTED = "submitted"      # User confirmed & FIR saved
    FAILED = "failed"            # Processing error


class Complaint(Base):
    __tablename__ = "complaints"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    whatsapp_number: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    message_sid: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    message_type: Mapped[MessageType] = mapped_column(
        Enum(MessageType), nullable=False, default=MessageType.TEXT
    )
    raw_text: Mapped[str | None] = mapped_column(Text)
    audio_url: Mapped[str | None] = mapped_column(String(512))
    transcribed_text: Mapped[str | None] = mapped_column(Text)
    detected_language: Mapped[str | None] = mapped_column(String(10))  # e.g. "hi", "en"
    status: Mapped[ComplaintStatus] = mapped_column(
        Enum(ComplaintStatus), default=ComplaintStatus.RECEIVED, nullable=False
    )
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relationship
    fir: Mapped["FIR | None"] = relationship(
        "FIR", back_populates="complaint", uselist=False, lazy="selectin"
    )

    def __repr__(self) -> str:
        return f"<Complaint id={self.id} from={self.whatsapp_number} status={self.status}>"
