"""
app/api/endpoints/fir.py
------------------------
REST API endpoints for FIR management:
  - Generate FIR from text (direct API call, no WhatsApp)
  - Retrieve a FIR by ID
  - List FIRs for a phone number
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.session import get_db
from app.models.complaint import Complaint, ComplaintStatus, MessageType
from app.models.fir import FIR
from app.schemas.fir import FIRResponse, GenerateFIRRequest
from app.services import fir_extractor
from app.services import location as location_svc

router = APIRouter()
logger = get_logger(__name__)


@router.post(
    "/fir/generate",
    response_model=FIRResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate a structured FIR from complaint text",
)
async def generate_fir(
    body: GenerateFIRRequest,
    db: AsyncSession = Depends(get_db),
) -> FIR:
    """
    Accepts a complaint text and returns a structured FIR JSON.
    This endpoint can be used directly (without WhatsApp) for
    integration testing or web-form submissions.
    """
    # Create a placeholder complaint record
    complaint = Complaint(
        whatsapp_number="api-direct",
        message_sid=f"API-{uuid.uuid4().hex[:16].upper()}",
        message_type=MessageType.TEXT,
        raw_text=body.text,
        status=ComplaintStatus.PROCESSING,
        detected_language=body.language,
    )
    db.add(complaint)
    await db.flush()

    try:
        extracted = await fir_extractor.extract_fir_details(body.text)
    except Exception as e:
        complaint.status = ComplaintStatus.FAILED
        complaint.error_message = str(e)
        await db.flush()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI extraction failed: {e}",
        )

    fir = FIR(
        complaint_id=complaint.id,
        complainant_name=extracted.complainant_name,
        complainant_phone=extracted.complainant_phone,
        complainant_address=extracted.complainant_address,
        incident_type=extracted.incident_type,
        incident_date=extracted.incident_date,
        incident_time=extracted.incident_time,
        incident_location=extracted.incident_location,
        incident_description=extracted.incident_description,
        suspect_description=extracted.suspect_description,
        suspect_name=extracted.suspect_name,
        suspect_vehicle=extracted.suspect_vehicle,
        evidence_description=extracted.evidence_description,
        witnesses=extracted.witnesses,
        ipc_sections=[s.model_dump() for s in extracted.ipc_sections],
        bns_sections=[s.model_dump() for s in extracted.bns_sections],
        recommended_sections_reasoning=extracted.recommended_sections_reasoning,
        confidence_score=extracted.confidence_score,
        missing_fields=extracted.missing_fields,
        language_of_complaint=extracted.language_detected or body.language,
        raw_extraction=extracted.model_dump(),
    )
    db.add(fir)
    complaint.status = ComplaintStatus.DRAFT_READY
    await db.flush()

    logger.info("FIR generated via API: id=%s type=%s", fir.id, fir.incident_type)
    return fir


@router.get(
    "/fir/{fir_id}",
    response_model=FIRResponse,
    summary="Retrieve a FIR by ID",
)
async def get_fir(
    fir_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> FIR:
    result = await db.execute(select(FIR).where(FIR.id == fir_id))
    fir = result.scalar_one_or_none()
    if not fir:
        raise HTTPException(status_code=404, detail="FIR not found")
    return fir


@router.get(
    "/fir",
    response_model=list[FIRResponse],
    summary="List FIRs for a phone number",
)
async def list_firs(
    phone: str = Query(..., description="WhatsApp phone number, e.g. +919876543210"),
    limit: int = Query(default=10, le=50),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[FIR]:
    result = await db.execute(
        select(FIR)
        .join(Complaint)
        .where(Complaint.whatsapp_number == phone)
        .order_by(FIR.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result.scalars().all())


@router.get(
    "/fir/{fir_id}/legal-sections",
    summary="Get suggested IPC/BNS sections for a FIR",
)
async def get_legal_sections(
    fir_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(FIR).where(FIR.id == fir_id))
    fir = result.scalar_one_or_none()
    if not fir:
        raise HTTPException(status_code=404, detail="FIR not found")

    return {
        "fir_id": str(fir.id),
        "incident_type": fir.incident_type,
        "ipc_sections": fir.ipc_sections or [],
        "bns_sections": fir.bns_sections or [],
        "reasoning": fir.recommended_sections_reasoning,
    }
