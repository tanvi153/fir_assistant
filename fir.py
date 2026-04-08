"""
app/models/fir.py
-----------------
ORM model for the structured FIR (First Information Report).
Maps directly to the official FIR format used by Indian police.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, JSON, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class FIR(Base):
    __tablename__ = "firs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    complaint_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("complaints.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # ── Complainant Details ───────────────────────────────────
    complainant_name: Mapped[str | None] = mapped_column(String(200))
    complainant_phone: Mapped[str | None] = mapped_column(String(20))
    complainant_address: Mapped[str | None] = mapped_column(Text)

    # ── Incident Details ─────────────────────────────────────
    incident_type: Mapped[str | None] = mapped_column(String(100))   # e.g. "Theft", "Assault"
    incident_date: Mapped[str | None] = mapped_column(String(50))    # Kept as string (may be vague)
    incident_time: Mapped[str | None] = mapped_column(String(50))
    incident_location: Mapped[str | None] = mapped_column(Text)
    incident_description: Mapped[str | None] = mapped_column(Text)   # Full narrative

    # ── Suspect / Accused Information ────────────────────────
    suspect_description: Mapped[str | None] = mapped_column(Text)
    suspect_name: Mapped[str | None] = mapped_column(String(200))
    suspect_vehicle: Mapped[str | None] = mapped_column(String(100))

    # ── Evidence & Witnesses ─────────────────────────────────
    evidence_description: Mapped[str | None] = mapped_column(Text)
    witnesses: Mapped[list | None] = mapped_column(JSON)             # list[str]

    # ── Legal Mapping ────────────────────────────────────────
    ipc_sections: Mapped[list | None] = mapped_column(JSON)          # list[dict]
    bns_sections: Mapped[list | None] = mapped_column(JSON)          # list[dict]
    recommended_sections_reasoning: Mapped[str | None] = mapped_column(Text)

    # ── Location Intelligence ─────────────────────────────────
    user_latitude: Mapped[float | None] = mapped_column()
    user_longitude: Mapped[float | None] = mapped_column()
    nearest_police_station: Mapped[str | None] = mapped_column(Text)
    police_station_address: Mapped[str | None] = mapped_column(Text)
    police_station_phone: Mapped[str | None] = mapped_column(String(20))

    # ── Meta ──────────────────────────────────────────────────
    confidence_score: Mapped[float | None] = mapped_column()         # 0.0 – 1.0
    missing_fields: Mapped[list | None] = mapped_column(JSON)        # list[str]
    language_of_complaint: Mapped[str | None] = mapped_column(String(10))
    raw_extraction: Mapped[dict | None] = mapped_column(JSON)        # Full LLM output

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relationship
    complaint: Mapped["Complaint"] = relationship(
        "Complaint", back_populates="fir", lazy="selectin"
    )

    def __repr__(self) -> str:
        return f"<FIR id={self.id} type={self.incident_type}>"
