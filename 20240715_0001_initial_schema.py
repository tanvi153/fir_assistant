"""
alembic/versions/20240715_0001_initial_schema.py
-------------------------------------------------
Initial database schema migration.
Creates: complaints, firs, conversations tables.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── ENUM types ────────────────────────────────────────────
    message_type = postgresql.ENUM("text", "audio", name="messagetype", create_type=True)
    message_type.create(op.get_bind(), checkfirst=True)

    complaint_status = postgresql.ENUM(
        "received", "processing", "draft_ready", "submitted", "failed",
        name="complaintstatus", create_type=True,
    )
    complaint_status.create(op.get_bind(), checkfirst=True)

    conversation_state = postgresql.ENUM(
        "greeting", "collecting_details", "clarifying",
        "draft_presented", "confirmed", "closed",
        name="conversationstate", create_type=True,
    )
    conversation_state.create(op.get_bind(), checkfirst=True)

    # ── complaints ────────────────────────────────────────────
    op.create_table(
        "complaints",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("whatsapp_number", sa.String(20), nullable=False),
        sa.Column("message_sid", sa.String(64), nullable=False, unique=True),
        sa.Column("message_type", sa.Enum("text", "audio", name="messagetype"), nullable=False),
        sa.Column("raw_text", sa.Text),
        sa.Column("audio_url", sa.String(512)),
        sa.Column("transcribed_text", sa.Text),
        sa.Column("detected_language", sa.String(10)),
        sa.Column(
            "status",
            sa.Enum("received", "processing", "draft_ready", "submitted", "failed", name="complaintstatus"),
            nullable=False,
            server_default="received",
        ),
        sa.Column("error_message", sa.Text),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_complaints_whatsapp_number", "complaints", ["whatsapp_number"])

    # ── firs ──────────────────────────────────────────────────
    op.create_table(
        "firs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("complaint_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False),
        sa.Column("complainant_name", sa.String(200)),
        sa.Column("complainant_phone", sa.String(20)),
        sa.Column("complainant_address", sa.Text),
        sa.Column("incident_type", sa.String(100)),
        sa.Column("incident_date", sa.String(50)),
        sa.Column("incident_time", sa.String(50)),
        sa.Column("incident_location", sa.Text),
        sa.Column("incident_description", sa.Text),
        sa.Column("suspect_description", sa.Text),
        sa.Column("suspect_name", sa.String(200)),
        sa.Column("suspect_vehicle", sa.String(100)),
        sa.Column("evidence_description", sa.Text),
        sa.Column("witnesses", postgresql.JSON),
        sa.Column("ipc_sections", postgresql.JSON),
        sa.Column("bns_sections", postgresql.JSON),
        sa.Column("recommended_sections_reasoning", sa.Text),
        sa.Column("user_latitude", sa.Float),
        sa.Column("user_longitude", sa.Float),
        sa.Column("nearest_police_station", sa.Text),
        sa.Column("police_station_address", sa.Text),
        sa.Column("police_station_phone", sa.String(20)),
        sa.Column("confidence_score", sa.Float),
        sa.Column("missing_fields", postgresql.JSON),
        sa.Column("language_of_complaint", sa.String(10)),
        sa.Column("raw_extraction", postgresql.JSON),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_firs_complaint_id", "firs", ["complaint_id"])

    # ── conversations ─────────────────────────────────────────
    op.create_table(
        "conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("whatsapp_number", sa.String(20), nullable=False, unique=True),
        sa.Column(
            "state",
            sa.Enum("greeting", "collecting_details", "clarifying", "draft_presented", "confirmed", "closed", name="conversationstate"),
            nullable=False,
            server_default="greeting",
        ),
        sa.Column("context", postgresql.JSON, server_default="{}"),
        sa.Column("pending_questions", postgresql.JSON, server_default="[]"),
        sa.Column("current_complaint_id", sa.String(36)),
        sa.Column("turn_count", sa.Integer, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_conversations_whatsapp_number", "conversations", ["whatsapp_number"])


def downgrade() -> None:
    op.drop_table("conversations")
    op.drop_table("firs")
    op.drop_table("complaints")

    op.execute("DROP TYPE IF EXISTS conversationstate")
    op.execute("DROP TYPE IF EXISTS complaintstatus")
    op.execute("DROP TYPE IF EXISTS messagetype")
