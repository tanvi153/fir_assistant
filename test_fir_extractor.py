"""
tests/test_fir_extractor.py
---------------------------
Unit tests for the FIR extraction service.
Uses mocked OpenAI responses to avoid real API calls.
"""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.schemas.fir import ExtractedFIRData
from app.services.fir_extractor import (
    _apply_rule_based_sections,
    extract_fir_details,
)


# ── Rule-based section tests ──────────────────────────────────

def test_rule_based_theft():
    ipc, bns = _apply_rule_based_sections("Theft")
    assert any(s["section_number"] == "379" for s in ipc)
    assert any(s["section_number"] == "303" for s in bns)


def test_rule_based_assault():
    ipc, bns = _apply_rule_based_sections("Assault and battery")
    assert any(s["section_number"] == "351" for s in ipc)


def test_rule_based_unknown():
    ipc, bns = _apply_rule_based_sections("Unknown crime type")
    assert ipc == []
    assert bns == []


def test_rule_based_none():
    ipc, bns = _apply_rule_based_sections(None)
    assert ipc == []
    assert bns == []


# ── LLM extraction tests (mocked) ────────────────────────────

MOCK_LLM_RESPONSE = {
    "complainant_name": "Rajesh Kumar",
    "complainant_phone": "+919876543210",
    "complainant_address": "123, MG Road, Delhi",
    "incident_type": "Theft",
    "incident_date": "15 July 2024",
    "incident_time": "10:30 PM",
    "incident_location": "Near Connaught Place, New Delhi",
    "incident_description": "My mobile phone was snatched by two men on a motorcycle.",
    "suspect_description": "Two men, one wearing red shirt, on black Honda motorcycle",
    "suspect_name": None,
    "suspect_vehicle": "Black Honda motorcycle, no plate visible",
    "evidence_description": "CCTV cameras on the street may have captured the incident",
    "witnesses": ["Shopkeeper nearby witnessed the incident"],
    "ipc_sections": [
        {
            "section_number": "379",
            "act": "IPC",
            "description": "Theft",
            "relevance": "Mobile phone snatched from complainant",
        }
    ],
    "bns_sections": [
        {
            "section_number": "303",
            "act": "BNS",
            "description": "Theft",
            "relevance": "BNS equivalent",
        }
    ],
    "recommended_sections_reasoning": "IPC 379 applies as property was stolen by force",
    "confidence_score": 0.85,
    "missing_fields": ["complainant_address"],
    "language_detected": "en",
}


@pytest.mark.asyncio
async def test_extract_fir_details_success():
    mock_message = MagicMock()
    mock_message.content = json.dumps(MOCK_LLM_RESPONSE)

    mock_choice = MagicMock()
    mock_choice.message = mock_message

    mock_response = MagicMock()
    mock_response.choices = [mock_choice]

    mock_client = AsyncMock()
    mock_client.chat.completions.create = AsyncMock(return_value=mock_response)

    with patch("app.services.fir_extractor._get_client", return_value=mock_client):
        result = await extract_fir_details(
            "My phone was stolen near Connaught Place last night by two men on a bike."
        )

    assert isinstance(result, ExtractedFIRData)
    assert result.incident_type == "Theft"
    assert result.complainant_name == "Rajesh Kumar"
    assert result.confidence_score == 0.85
    assert len(result.ipc_sections) == 1
    assert result.ipc_sections[0].section_number == "379"
    assert result.witnesses == ["Shopkeeper nearby witnessed the incident"]


@pytest.mark.asyncio
async def test_extract_fir_details_empty_llm_applies_fallback():
    """When LLM returns no legal sections, rule-based fallback kicks in."""
    mock_message = MagicMock()
    # LLM returns data but no sections
    mock_message.content = json.dumps({
        **MOCK_LLM_RESPONSE,
        "ipc_sections": [],
        "bns_sections": [],
    })
    mock_choice = MagicMock()
    mock_choice.message = mock_message
    mock_response = MagicMock()
    mock_response.choices = [mock_choice]
    mock_client = AsyncMock()
    mock_client.chat.completions.create = AsyncMock(return_value=mock_response)

    with patch("app.services.fir_extractor._get_client", return_value=mock_client):
        result = await extract_fir_details("Someone stole my wallet.")

    # Rule-based fallback should have populated sections
    assert len(result.ipc_sections) > 0 or len(result.bns_sections) > 0


@pytest.mark.asyncio
async def test_extract_fir_details_bad_json_returns_empty():
    """Gracefully handles invalid JSON from LLM."""
    mock_message = MagicMock()
    mock_message.content = "This is not JSON at all"
    mock_choice = MagicMock()
    mock_choice.message = mock_message
    mock_response = MagicMock()
    mock_response.choices = [mock_choice]
    mock_client = AsyncMock()
    mock_client.chat.completions.create = AsyncMock(return_value=mock_response)

    with patch("app.services.fir_extractor._get_client", return_value=mock_client):
        result = await extract_fir_details("Some complaint text")

    # Should return empty extraction, not raise
    assert result.incident_type is None
    assert result.confidence_score == 0.0
