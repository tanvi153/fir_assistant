"""
app/schemas/fir.py
------------------
Pydantic v2 schemas for FIR request / response validation and serialisation.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


# ── Legal Section Sub-schema ──────────────────────────────────

class LegalSection(BaseModel):
    section_number: str = Field(example="302")
    act: str = Field(example="IPC")
    description: str = Field(example="Punishment for murder")
    relevance: str = Field(example="Applicable because the victim died due to alleged assault")


# ── Extracted FIR Data (from LLM) ────────────────────────────

class ExtractedFIRData(BaseModel):
    """Raw extraction result from the NLP pipeline."""
    complainant_name: str | None = None
    complainant_phone: str | None = None
    complainant_address: str | None = None

    incident_type: str | None = None
    incident_date: str | None = None
    incident_time: str | None = None
    incident_location: str | None = None
    incident_description: str | None = None

    suspect_description: str | None = None
    suspect_name: str | None = None
    suspect_vehicle: str | None = None

    evidence_description: str | None = None
    witnesses: list[str] = Field(default_factory=list)

    ipc_sections: list[LegalSection] = Field(default_factory=list)
    bns_sections: list[LegalSection] = Field(default_factory=list)
    recommended_sections_reasoning: str | None = None

    confidence_score: float = Field(default=0.0, ge=0.0, le=1.0)
    missing_fields: list[str] = Field(default_factory=list)
    language_detected: str | None = None


# ── Request Schemas ───────────────────────────────────────────

class GenerateFIRRequest(BaseModel):
    complaint_id: uuid.UUID
    text: str = Field(min_length=5, max_length=5000)
    language: str | None = None


# ── Response Schemas ──────────────────────────────────────────

class FIRResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    complaint_id: uuid.UUID

    complainant_name: str | None
    complainant_phone: str | None
    complainant_address: str | None

    incident_type: str | None
    incident_date: str | None
    incident_time: str | None
    incident_location: str | None
    incident_description: str | None

    suspect_description: str | None
    suspect_name: str | None
    suspect_vehicle: str | None

    evidence_description: str | None
    witnesses: list[str] | None

    ipc_sections: list[dict[str, Any]] | None
    bns_sections: list[dict[str, Any]] | None
    recommended_sections_reasoning: str | None

    nearest_police_station: str | None
    police_station_address: str | None
    police_station_phone: str | None

    confidence_score: float | None
    missing_fields: list[str] | None
    language_of_complaint: str | None

    created_at: datetime
    updated_at: datetime
