"""
app/schemas/webhook.py
----------------------
Pydantic schemas for Twilio WhatsApp webhook payloads.
"""

from pydantic import BaseModel, Field


class TwilioWebhookPayload(BaseModel):
    """
    Parsed subset of Twilio's form-encoded webhook POST body.
    Twilio sends form data, so FastAPI reads it via Form() fields.
    This schema is used for internal validation after parsing.
    """
    MessageSid: str
    From: str                              # e.g. whatsapp:+919876543210
    To: str
    Body: str = ""
    NumMedia: int = 0
    MediaUrl0: str | None = None           # First media attachment URL
    MediaContentType0: str | None = None   # e.g. audio/ogg
    Latitude: str | None = None
    Longitude: str | None = None

    @property
    def phone_number(self) -> str:
        """Strip 'whatsapp:' prefix."""
        return self.From.replace("whatsapp:", "")

    @property
    def has_audio(self) -> bool:
        return (
            self.NumMedia > 0
            and self.MediaContentType0 is not None
            and "audio" in self.MediaContentType0
        )

    @property
    def has_location(self) -> bool:
        return self.Latitude is not None and self.Longitude is not None


class WebhookResponse(BaseModel):
    status: str = "ok"
    message: str = ""
