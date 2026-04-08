"""
tests/test_webhook.py
---------------------
Integration tests for the WhatsApp webhook endpoint.
Uses FastAPI's TestClient with a mocked DB session and services.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "version" in data


def test_webhook_missing_fields(client):
    """Webhook should return 422 if required Twilio fields are missing."""
    response = client.post("/webhook/whatsapp", data={})
    assert response.status_code == 422


def test_webhook_text_message(client):
    """Webhook accepts a valid text message payload."""
    form_data = {
        "MessageSid": "SM1234567890abcdef",
        "From": "whatsapp:+919876543210",
        "To": "whatsapp:+14155238886",
        "Body": "Mera phone chura liya gaya Connaught Place ke paas",
        "NumMedia": "0",
    }

    with (
        patch("app.api.endpoints.webhook.handle_incoming_message", new_callable=AsyncMock),
        patch("app.api.endpoints.webhook.get_db"),
    ):
        response = client.post("/webhook/whatsapp", data=form_data)

    assert response.status_code == 200
    assert response.json()["status"] == "received"


def test_twilio_payload_phone_parsing():
    """TwilioWebhookPayload correctly strips whatsapp: prefix."""
    from app.schemas.webhook import TwilioWebhookPayload

    payload = TwilioWebhookPayload(
        MessageSid="SM123",
        From="whatsapp:+919876543210",
        To="whatsapp:+14155238886",
        Body="Test",
        NumMedia=0,
    )
    assert payload.phone_number == "+919876543210"
    assert not payload.has_audio
    assert not payload.has_location


def test_twilio_payload_audio_detection():
    """TwilioWebhookPayload detects audio messages correctly."""
    from app.schemas.webhook import TwilioWebhookPayload

    payload = TwilioWebhookPayload(
        MessageSid="SM456",
        From="whatsapp:+919876543210",
        To="whatsapp:+14155238886",
        Body="",
        NumMedia=1,
        MediaUrl0="https://api.twilio.com/2010-04-01/Accounts/AC.../Messages/MM.../Media/ME...",
        MediaContentType0="audio/ogg",
    )
    assert payload.has_audio


def test_twilio_payload_location_detection():
    """TwilioWebhookPayload detects shared location."""
    from app.schemas.webhook import TwilioWebhookPayload

    payload = TwilioWebhookPayload(
        MessageSid="SM789",
        From="whatsapp:+919876543210",
        To="whatsapp:+14155238886",
        Body="",
        NumMedia=0,
        Latitude="28.6139",
        Longitude="77.2090",
    )
    assert payload.has_location
