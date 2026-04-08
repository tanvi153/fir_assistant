"""
app/api/endpoints/webhook.py
-----------------------------
Receives and validates incoming Twilio WhatsApp webhook POSTs.
Twilio sends form-encoded data, not JSON.
"""

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from twilio.request_validator import RequestValidator

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import get_db
from app.schemas.webhook import TwilioWebhookPayload
from app.services.fir_service import handle_incoming_message

router = APIRouter()
logger = get_logger(__name__)
settings = get_settings()


def _validate_twilio_signature(request: Request, body: bytes) -> bool:
    """
    Verify that the request genuinely came from Twilio.
    Skip validation in development for easier testing.
    """
    if settings.app_env == "development":
        return True

    validator = RequestValidator(settings.twilio_auth_token)
    signature = request.headers.get("X-Twilio-Signature", "")
    url = str(request.url)

    # Parse form body for validation
    from urllib.parse import parse_qs
    params = {
        k: v[0]
        for k, v in parse_qs(body.decode("utf-8")).items()
    }
    return validator.validate(url, params, signature)


@router.post(
    "/webhook/whatsapp",
    summary="Receive WhatsApp messages from Twilio",
    status_code=status.HTTP_200_OK,
)
async def whatsapp_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
    # Twilio form fields
    MessageSid: str = Form(...),
    From: str = Form(...),
    To: str = Form(...),
    Body: str = Form(default=""),
    NumMedia: int = Form(default=0),
    MediaUrl0: str | None = Form(default=None),
    MediaContentType0: str | None = Form(default=None),
    Latitude: str | None = Form(default=None),
    Longitude: str | None = Form(default=None),
) -> dict:
    """
    Webhook endpoint for Twilio WhatsApp messages.

    Twilio POSTs form-encoded data here whenever a user
    sends a message to our WhatsApp number.
    """
    # Security: verify request origin
    raw_body = await request.body()
    if not _validate_twilio_signature(request, raw_body):
        logger.warning("Invalid Twilio signature from %s", request.client)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid Twilio signature",
        )

    payload = TwilioWebhookPayload(
        MessageSid=MessageSid,
        From=From,
        To=To,
        Body=Body,
        NumMedia=NumMedia,
        MediaUrl0=MediaUrl0,
        MediaContentType0=MediaContentType0,
        Latitude=Latitude,
        Longitude=Longitude,
    )

    logger.info(
        "Webhook received | from=%s | type=%s | sid=%s",
        payload.phone_number,
        "audio" if payload.has_audio else "text",
        MessageSid,
    )

    # Process asynchronously — respond immediately so Twilio doesn't retry
    await handle_incoming_message(payload, db)

    # Twilio expects an empty TwiML response (or 200 OK)
    return {"status": "received"}
