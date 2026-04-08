"""
app/services/fir_service.py
---------------------------
Orchestrates the end-to-end FIR generation pipeline:
  1. Save raw complaint
  2. Transcribe audio (if voice note)
  3. Extract FIR details via LLM
  4. Map legal sections
  5. Look up nearest police station
  6. Persist FIR to database
  7. Send response to user
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.logging import get_logger
from app.models.complaint import Complaint, ComplaintStatus, MessageType
from app.models.conversation import Conversation, ConversationState
from app.models.fir import FIR
from app.schemas.webhook import TwilioWebhookPayload
from app.services import (
    fir_extractor,
    location as location_svc,
    speech_to_text,
    whatsapp,
)

logger = get_logger(__name__)


# ── Conversation State Management ────────────────────────────

async def get_or_create_conversation(
    db: AsyncSession, phone: str
) -> Conversation:
    result = await db.execute(
        select(Conversation).where(Conversation.whatsapp_number == phone)
    )
    convo = result.scalar_one_or_none()
    if convo is None:
        convo = Conversation(whatsapp_number=phone)
        db.add(convo)
        await db.flush()
        logger.info("New conversation created for %s", phone)
    return convo


# ── Main Message Handler ──────────────────────────────────────

async def handle_incoming_message(
    payload: TwilioWebhookPayload,
    db: AsyncSession,
) -> None:
    """
    Entry point for all incoming WhatsApp messages.
    Handles both text and voice, manages conversation flow.
    """
    phone = payload.phone_number
    convo = await get_or_create_conversation(db, phone)
    convo.turn_count += 1

    # ── Handle greetings / new session ───────────────────────
    if convo.state == ConversationState.GREETING or _is_greeting(payload.Body):
        convo.state = ConversationState.COLLECTING_DETAILS
        await db.flush()
        await whatsapp.send_greeting(phone)
        return

    # ── Handle CONFIRM / EDIT commands ───────────────────────
    if convo.state == ConversationState.DRAFT_PRESENTED:
        await _handle_confirmation(payload, convo, db)
        return

    # ── Process incoming complaint ────────────────────────────
    await _process_complaint(payload, convo, db)


async def _process_complaint(
    payload: TwilioWebhookPayload,
    convo: Conversation,
    db: AsyncSession,
) -> None:
    """Process a new complaint message (text or voice)."""
    phone = payload.phone_number

    # 1. Create complaint record
    complaint = Complaint(
        whatsapp_number=phone,
        message_sid=payload.MessageSid,
        message_type=MessageType.AUDIO if payload.has_audio else MessageType.TEXT,
        raw_text=payload.Body or None,
        audio_url=payload.MediaUrl0,
        status=ComplaintStatus.PROCESSING,
    )
    db.add(complaint)
    await db.flush()

    convo.current_complaint_id = str(complaint.id)
    await db.flush()

    # Send processing acknowledgement
    await whatsapp.send_message(phone, whatsapp.PROCESSING_MSG)

    try:
        # 2. Speech-to-text (if voice note)
        complaint_text = payload.Body or ""
        detected_language = None

        if payload.has_audio and payload.MediaUrl0:
            logger.info("Processing voice note for %s", phone)
            complaint_text, detected_language = await speech_to_text.process_voice_message(
                audio_url=payload.MediaUrl0,
                content_type=payload.MediaContentType0 or "audio/ogg",
            )
            complaint.transcribed_text = complaint_text
            complaint.detected_language = detected_language
            await db.flush()

        if not complaint_text.strip():
            await whatsapp.send_message(
                phone,
                "⚠️ I couldn't understand your message. Please try again with more details.",
            )
            complaint.status = ComplaintStatus.FAILED
            await db.flush()
            return

        # Merge context from previous turns if available
        if convo.context:
            prev_context = convo.context.get("accumulated_text", "")
            if prev_context:
                complaint_text = f"{prev_context}\n{complaint_text}"

        # 3. Extract FIR details via LLM
        extracted = await fir_extractor.extract_fir_details(complaint_text)

        # 4. Location lookup (if user shared location)
        station_info = None
        lat = float(payload.Latitude) if payload.Latitude else None
        lng = float(payload.Longitude) if payload.Longitude else None

        if lat and lng:
            station_info = await location_svc.find_nearest_police_station(lat, lng)

        # 5. Save FIR to database
        fir = FIR(
            complaint_id=complaint.id,
            complainant_name=extracted.complainant_name,
            complainant_phone=extracted.complainant_phone or phone,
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
            language_of_complaint=extracted.language_detected or detected_language,
            user_latitude=lat,
            user_longitude=lng,
            nearest_police_station=station_info["name"] if station_info else None,
            police_station_address=station_info["address"] if station_info else None,
            police_station_phone=station_info["phone"] if station_info else None,
            raw_extraction=extracted.model_dump(),
        )
        db.add(fir)
        complaint.status = ComplaintStatus.DRAFT_READY
        await db.flush()

        # Update conversation state
        convo.state = ConversationState.DRAFT_PRESENTED
        convo.context = {
            "fir_id": str(fir.id),
            "accumulated_text": complaint_text,
        }
        await db.flush()

        # 6. Send FIR draft to user
        await whatsapp.send_fir_draft(phone, fir)

        # 7. If fields are missing, ask follow-up questions
        important_missing = [
            f for f in (extracted.missing_fields or [])
            if f in ("incident_date", "incident_location", "complainant_name")
        ]
        if important_missing and extracted.confidence_score < 0.7:
            await whatsapp.send_follow_up_questions(phone, important_missing)

    except Exception as e:
        logger.exception("FIR processing failed for %s: %s", phone, e)
        complaint.status = ComplaintStatus.FAILED
        complaint.error_message = str(e)
        await db.flush()
        await whatsapp.send_message(phone, whatsapp.ERROR_MSG)


async def _handle_confirmation(
    payload: TwilioWebhookPayload,
    convo: Conversation,
    db: AsyncSession,
) -> None:
    """Handle user CONFIRM or EDIT reply after draft is presented."""
    phone = payload.phone_number
    text = payload.Body.strip().upper()

    if "CONFIRM" in text:
        fir_id = convo.context.get("fir_id")
        if fir_id:
            result = await db.execute(select(FIR).where(FIR.id == uuid.UUID(fir_id)))
            fir = result.scalar_one_or_none()
            if fir and fir.complaint:
                fir.complaint.status = ComplaintStatus.SUBMITTED

        convo.state = ConversationState.CONFIRMED
        await db.flush()
        await whatsapp.send_message(
            phone,
            "✅ *FIR Submitted Successfully!*\n\n"
            f"Your FIR ID: *{fir_id}*\n\n"
            "Please visit your nearest police station with this ID to complete the formal process.\n"
            "In emergency, dial *100*.",
        )
    elif "EDIT" in text:
        convo.state = ConversationState.COLLECTING_DETAILS
        await db.flush()
        await whatsapp.send_message(
            phone,
            "📝 Please send your updated complaint details and I'll regenerate the FIR draft.",
        )
    else:
        await whatsapp.send_message(
            phone,
            "Please reply *CONFIRM* to submit your FIR, or *EDIT* to make changes.",
        )


def _is_greeting(text: str) -> bool:
    """Detect if the incoming message is a greeting/restart."""
    greetings = {
        "hi", "hello", "namaste", "hlo", "hey",
        "start", "help", "shuru", "शुरू", "नमस्ते",
    }
    return text.lower().strip() in greetings
