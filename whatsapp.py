"""
app/services/whatsapp.py
------------------------
Sends messages back to users via Twilio WhatsApp API.
Handles message formatting, chunking for long messages,
and multilingual response templates.
"""

from twilio.rest import Client

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.fir import FIR

logger = get_logger(__name__)
settings = get_settings()

_twilio_client: Client | None = None
MAX_WA_MESSAGE_LENGTH = 1600  # WhatsApp hard limit


def _get_client() -> Client:
    global _twilio_client
    if _twilio_client is None:
        _twilio_client = Client(
            settings.twilio_account_sid, settings.twilio_auth_token
        )
    return _twilio_client


# ── Message Templates ─────────────────────────────────────────

GREETING_EN = (
    "🚔 *FIR Assistant*\n\n"
    "Namaste! I'm here to help you file a First Information Report (FIR).\n\n"
    "Please describe what happened in your own words — you can type or send a voice note.\n"
    "Include: what happened, when, where, and any details about the suspect."
)

GREETING_HI = (
    "🚔 *FIR सहायक*\n\n"
    "नमस्ते! मैं आपकी FIR दर्ज करने में मदद करने के लिए यहाँ हूँ।\n\n"
    "कृपया अपने शब्दों में बताएं क्या हुआ — आप टाइप कर सकते हैं या voice note भेज सकते हैं।\n"
    "बताएं: क्या हुआ, कब हुआ, कहाँ हुआ, और आरोपी की कोई जानकारी।"
)

PROCESSING_MSG = "⏳ Processing your complaint... please wait."

ERROR_MSG = (
    "❌ Sorry, I encountered an error processing your complaint.\n"
    "Please try again or call *100* for immediate police assistance."
)

FOLLOW_UP_TEMPLATE = (
    "📋 I need a few more details to complete your FIR:\n\n"
    "{questions}\n\n"
    "Please reply with these details."
)

CONFIRMATION_PROMPT = (
    "✅ *FIR Draft Ready*\n\n"
    "{fir_summary}\n\n"
    "Reply *CONFIRM* to submit this FIR, or *EDIT* to make changes."
)


def _format_fir_summary(fir: FIR) -> str:
    """Build a WhatsApp-friendly FIR summary."""
    lines = ["📄 *FIR DRAFT*\n"]

    if fir.incident_type:
        lines.append(f"🔴 *Type:* {fir.incident_type}")
    if fir.incident_date or fir.incident_time:
        dt = " | ".join(filter(None, [fir.incident_date, fir.incident_time]))
        lines.append(f"🕐 *Date/Time:* {dt}")
    if fir.incident_location:
        lines.append(f"📍 *Location:* {fir.incident_location}")
    if fir.incident_description:
        desc = fir.incident_description[:300]
        if len(fir.incident_description) > 300:
            desc += "..."
        lines.append(f"📝 *Description:* {desc}")
    if fir.suspect_name or fir.suspect_description:
        suspect = fir.suspect_name or fir.suspect_description or ""
        lines.append(f"👤 *Suspect:* {suspect}")

    # Legal sections
    if fir.ipc_sections:
        ipc_list = ", ".join(
            f"IPC {s['section_number']}" for s in fir.ipc_sections
        )
        lines.append(f"⚖️ *IPC Sections:* {ipc_list}")
    if fir.bns_sections:
        bns_list = ", ".join(
            f"BNS {s['section_number']}" for s in fir.bns_sections
        )
        lines.append(f"⚖️ *BNS Sections:* {bns_list}")

    # Nearest police station
    if fir.nearest_police_station:
        lines.append(f"\n🏢 *Nearest Station:* {fir.nearest_police_station}")
        if fir.police_station_address:
            lines.append(f"   {fir.police_station_address}")
        if fir.police_station_phone:
            lines.append(f"   📞 {fir.police_station_phone}")

    if fir.missing_fields:
        missing = ", ".join(fir.missing_fields)
        lines.append(f"\n⚠️ *Missing info:* {missing}")

    return "\n".join(lines)


def _chunk_message(text: str) -> list[str]:
    """Split long messages into chunks WhatsApp can handle."""
    if len(text) <= MAX_WA_MESSAGE_LENGTH:
        return [text]

    chunks = []
    while len(text) > MAX_WA_MESSAGE_LENGTH:
        split_at = text.rfind("\n", 0, MAX_WA_MESSAGE_LENGTH)
        if split_at == -1:
            split_at = MAX_WA_MESSAGE_LENGTH
        chunks.append(text[:split_at])
        text = text[split_at:].lstrip()
    if text:
        chunks.append(text)
    return chunks


async def send_message(to: str, body: str) -> list[str]:
    """
    Send one or more WhatsApp messages to a number.
    Automatically chunks if body exceeds WA limit.
    Returns list of Twilio message SIDs.
    """
    # Ensure 'whatsapp:' prefix
    if not to.startswith("whatsapp:"):
        to = f"whatsapp:{to}"

    client = _get_client()
    sids = []

    for chunk in _chunk_message(body):
        try:
            msg = client.messages.create(
                from_=settings.twilio_whatsapp_number,
                to=to,
                body=chunk,
            )
            sids.append(msg.sid)
            logger.info("Sent WhatsApp message SID=%s to=%s", msg.sid, to)
        except Exception as e:
            logger.error("Failed to send WhatsApp message to %s: %s", to, e)
            raise

    return sids


async def send_fir_draft(to: str, fir: FIR) -> None:
    """Format and send FIR draft to user for confirmation."""
    summary = _format_fir_summary(fir)
    message = CONFIRMATION_PROMPT.format(fir_summary=summary)
    await send_message(to, message)


async def send_follow_up_questions(to: str, missing_fields: list[str]) -> None:
    """Ask user for missing FIR details."""
    field_labels = {
        "complainant_name": "Your full name",
        "incident_date": "Date of incident (e.g., 15 July 2024)",
        "incident_time": "Approximate time of incident",
        "incident_location": "Exact location where it happened",
        "suspect_description": "Description of the accused (appearance, clothing, etc.)",
    }
    questions = "\n".join(
        f"• {field_labels.get(f, f.replace('_', ' ').title())}"
        for f in missing_fields[:5]  # Limit to 5 at a time
    )
    await send_message(to, FOLLOW_UP_TEMPLATE.format(questions=questions))


async def send_greeting(to: str, language: str = "en") -> None:
    msg = GREETING_HI if language == "hi" else GREETING_EN
    await send_message(to, msg)
