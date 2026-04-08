"""
app/services/fir_extractor.py
-----------------------------
Uses OpenRouter API (https://openrouter.ai) to extract structured FIR
fields from a complaint text. OpenRouter is OpenAI-API-compatible,
so we use the openai Python SDK pointed at OpenRouter's base URL.

Supports Hindi, English, and Hinglish inputs.
Returns only what is explicitly stated — never hallucinates.
"""

import json
from typing import Any

from openai import AsyncOpenAI

from app.core.config import get_settings
from app.core.logging import get_logger
from app.schemas.fir import ExtractedFIRData, LegalSection

logger = get_logger(__name__)
settings = get_settings()

_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI:
    """
    Returns an AsyncOpenAI client pointed at OpenRouter.
    OpenRouter is 100% OpenAI-SDK-compatible — just swap base_url and api_key.
    """
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            api_key=settings.openrouter_api_key,
            base_url=settings.openrouter_base_url,
            default_headers={
                "HTTP-Referer": "https://fir-assistant.in",
                "X-Title": "FIR Assistant India",
            },
        )
    return _client


SYSTEM_PROMPT = """You are an expert legal assistant helping Indian police and citizens file First Information Reports (FIR).
Your role is to extract structured information from a complaint statement which may be in English, Hindi, or Hinglish.

CRITICAL RULES:
1. ONLY extract information explicitly stated by the user. Do NOT infer or hallucinate any details.
2. If a field is not mentioned, set it to null - never guess.
3. Preserve exact names, places, and times as the user stated them.
4. Be sensitive and professional - treat every complaint with urgency.
5. For legal sections, map based only on the crime described.
6. Return ONLY valid JSON - no markdown, no preamble, no explanation outside the JSON.

OUTPUT FORMAT (JSON only):
{
  "complainant_name": string | null,
  "complainant_phone": string | null,
  "complainant_address": string | null,
  "incident_type": string | null,
  "incident_date": string | null,
  "incident_time": string | null,
  "incident_location": string | null,
  "incident_description": string | null,
  "suspect_description": string | null,
  "suspect_name": string | null,
  "suspect_vehicle": string | null,
  "evidence_description": string | null,
  "witnesses": [string],
  "ipc_sections": [{"section_number": string, "act": "IPC", "description": string, "relevance": string}],
  "bns_sections": [{"section_number": string, "act": "BNS", "description": string, "relevance": string}],
  "recommended_sections_reasoning": string | null,
  "confidence_score": float,
  "missing_fields": [string],
  "language_detected": "en" | "hi" | "hinglish" | "other"
}
"""

USER_PROMPT_TEMPLATE = """Please extract the FIR details from this complaint statement:

---
{complaint_text}
---

Remember: Only extract what is explicitly stated. Return pure JSON."""


COMMON_SECTIONS: dict[str, list[dict[str, str]]] = {
    "theft": [
        {"section_number": "379", "act": "IPC", "description": "Theft", "relevance": "Property stolen"},
        {"section_number": "303", "act": "BNS", "description": "Theft", "relevance": "BNS equivalent of IPC 379"},
    ],
    "robbery": [
        {"section_number": "392", "act": "IPC", "description": "Robbery", "relevance": "Theft with force"},
        {"section_number": "309", "act": "BNS", "description": "Robbery", "relevance": "BNS equivalent"},
    ],
    "assault": [
        {"section_number": "351", "act": "IPC", "description": "Assault", "relevance": "Physical attack"},
        {"section_number": "131", "act": "BNS", "description": "Assault", "relevance": "BNS equivalent"},
    ],
    "murder": [
        {"section_number": "302", "act": "IPC", "description": "Murder", "relevance": "Culpable homicide amounting to murder"},
        {"section_number": "101", "act": "BNS", "description": "Murder", "relevance": "BNS equivalent"},
    ],
    "fraud": [
        {"section_number": "420", "act": "IPC", "description": "Cheating and dishonestly inducing delivery of property", "relevance": "Financial fraud"},
        {"section_number": "318", "act": "BNS", "description": "Cheating", "relevance": "BNS equivalent"},
    ],
    "kidnapping": [
        {"section_number": "363", "act": "IPC", "description": "Kidnapping", "relevance": "Abduction of person"},
        {"section_number": "137", "act": "BNS", "description": "Kidnapping", "relevance": "BNS equivalent"},
    ],
    "harassment": [
        {"section_number": "354", "act": "IPC", "description": "Assault or criminal force on woman with intent to outrage modesty", "relevance": "Harassment of woman"},
        {"section_number": "74", "act": "BNS", "description": "BNS equivalent", "relevance": "BNS equivalent"},
    ],
    "cybercrime": [
        {"section_number": "66C", "act": "IT Act 2000", "description": "Identity theft", "relevance": "Digital identity fraud"},
        {"section_number": "66D", "act": "IT Act 2000", "description": "Cheating by personation using computer resource", "relevance": "Online impersonation"},
    ],
}


def _apply_rule_based_sections(incident_type: str | None) -> tuple[list[dict], list[dict]]:
    if not incident_type:
        return [], []
    key = incident_type.lower()
    for keyword, sections in COMMON_SECTIONS.items():
        if keyword in key:
            ipc = [s for s in sections if s["act"] == "IPC"]
            bns = [s for s in sections if s["act"] == "BNS"]
            return ipc, bns
    return [], []


async def extract_fir_details(complaint_text: str) -> ExtractedFIRData:
    """
    Send complaint text to OpenRouter LLM and return structured FIR data.
    Model is controlled by OPENROUTER_LLM_MODEL in .env.
    Falls back to rule-based section mapping if LLM omits legal sections.
    """
    client = _get_client()

    try:
        response = await client.chat.completions.create(
            model=settings.openrouter_llm_model,
            temperature=settings.openrouter_llm_temperature,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": USER_PROMPT_TEMPLATE.format(complaint_text=complaint_text)},
            ],
        )

        raw_content = response.choices[0].message.content or "{}"

        # Strip markdown code fences (some models wrap JSON in ```json ... ```)
        raw_content = raw_content.strip()
        if raw_content.startswith("```"):
            raw_content = raw_content.split("```")[1]
            if raw_content.startswith("json"):
                raw_content = raw_content[4:]
            raw_content = raw_content.strip()

        data: dict[str, Any] = json.loads(raw_content)

        logger.info(
            "OpenRouter extraction | model=%s | incident_type=%s | confidence=%.2f",
            settings.openrouter_llm_model,
            data.get("incident_type"),
            data.get("confidence_score", 0),
        )

    except json.JSONDecodeError as e:
        logger.error("Failed to parse OpenRouter JSON response: %s", e)
        data = {}
    except Exception as e:
        logger.error("OpenRouter extraction error: %s", e)
        raise

    ipc_raw = data.get("ipc_sections") or []
    bns_raw = data.get("bns_sections") or []

    if not ipc_raw and not bns_raw:
        ipc_raw, bns_raw = _apply_rule_based_sections(data.get("incident_type"))
        logger.info("Applied rule-based legal section fallback")

    return ExtractedFIRData(
        complainant_name=data.get("complainant_name"),
        complainant_phone=data.get("complainant_phone"),
        complainant_address=data.get("complainant_address"),
        incident_type=data.get("incident_type"),
        incident_date=data.get("incident_date"),
        incident_time=data.get("incident_time"),
        incident_location=data.get("incident_location"),
        incident_description=data.get("incident_description"),
        suspect_description=data.get("suspect_description"),
        suspect_name=data.get("suspect_name"),
        suspect_vehicle=data.get("suspect_vehicle"),
        evidence_description=data.get("evidence_description"),
        witnesses=data.get("witnesses") or [],
        ipc_sections=[LegalSection(**s) for s in ipc_raw if isinstance(s, dict)],
        bns_sections=[LegalSection(**s) for s in bns_raw if isinstance(s, dict)],
        recommended_sections_reasoning=data.get("recommended_sections_reasoning"),
        confidence_score=float(data.get("confidence_score") or 0.0),
        missing_fields=data.get("missing_fields") or [],
        language_detected=data.get("language_detected"),
    )
