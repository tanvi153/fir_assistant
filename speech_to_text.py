"""
app/services/speech_to_text.py
-------------------------------
Converts WhatsApp voice notes to text using OpenAI Whisper.
Handles download → transcription → language detection.
"""

import io
import tempfile
from pathlib import Path

import httpx
from openai import AsyncOpenAI

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()

_client: AsyncOpenAI | None = None


def _get_openai_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(api_key=settings.openai_api_key)
    return _client


async def download_audio(url: str, twilio_sid: str, twilio_token: str) -> bytes:
    """
    Download an audio file from Twilio's media URL.
    Twilio requires HTTP Basic Auth even for media URLs.
    """
    async with httpx.AsyncClient(
        auth=(twilio_sid, twilio_token),
        timeout=30.0,
        follow_redirects=True,
    ) as client:
        response = await client.get(url)
        response.raise_for_status()

    size_mb = len(response.content) / (1024 * 1024)
    if size_mb > settings.max_audio_size_mb:
        raise ValueError(
            f"Audio file too large: {size_mb:.1f} MB "
            f"(max {settings.max_audio_size_mb} MB)"
        )

    logger.info("Downloaded audio: %.2f MB from %s", size_mb, url)
    return response.content


async def transcribe_audio(
    audio_bytes: bytes,
    content_type: str = "audio/ogg",
    hint_language: str | None = None,
) -> tuple[str, str]:
    """
    Transcribe audio bytes using OpenAI Whisper.

    Returns:
        (transcribed_text, detected_language_code)
    """
    # Map MIME types to file extensions Whisper accepts
    ext_map = {
        "audio/ogg": "ogg",
        "audio/mpeg": "mp3",
        "audio/mp4": "mp4",
        "audio/wav": "wav",
        "audio/webm": "webm",
        "audio/amr": "amr",
    }
    ext = ext_map.get(content_type.split(";")[0].strip(), "ogg")

    with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=True) as tmp:
        tmp.write(audio_bytes)
        tmp.flush()

        with open(tmp.name, "rb") as audio_file:
            client = _get_openai_client()
            kwargs: dict = {
                "model": settings.openai_whisper_model,
                "file": audio_file,
                "response_format": "verbose_json",  # Includes language detection
            }
            # If user language is hinted, pass it for better accuracy
            if hint_language:
                kwargs["language"] = hint_language

            transcript = await client.audio.transcriptions.create(**kwargs)

    text = transcript.text.strip()
    language = getattr(transcript, "language", "unknown")

    logger.info(
        "Transcription complete: %d chars, language=%s", len(text), language
    )
    return text, language


async def process_voice_message(
    audio_url: str,
    content_type: str,
) -> tuple[str, str]:
    """
    Full pipeline: download audio from Twilio → transcribe with Whisper.

    Returns:
        (transcribed_text, detected_language)
    """
    audio_bytes = await download_audio(
        url=audio_url,
        twilio_sid=settings.twilio_account_sid,
        twilio_token=settings.twilio_auth_token,
    )
    return await transcribe_audio(audio_bytes, content_type)
