import json
import logging
import threading
import time

from django.conf import settings

logger = logging.getLogger(__name__)

ATTRIBUTE_KEYS = (
    "title",
    "category",
    "color",
    "brand",
    "material",
    "visible_text",
    "distinguishing_marks",
    "short_description",
)

EXTRACT_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "nullable": True},
        "category": {"type": "string", "nullable": True},
        "color": {"type": "string", "nullable": True},
        "brand": {"type": "string", "nullable": True},
        "material": {"type": "string", "nullable": True},
        "visible_text": {"type": "string", "nullable": True},
        "distinguishing_marks": {"type": "string", "nullable": True},
        "short_description": {"type": "string", "nullable": True},
    },
    "required": list(ATTRIBUTE_KEYS),
}

MATCH_SCHEMA = {
    "type": "object",
    "properties": {
        "match_probability": {"type": "integer"},
        "reasons": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["match_probability", "reasons"],
}

VERIFY_SCHEMA = {
    "type": "object",
    "properties": {
        "verification_probability": {"type": "integer"},
        "reasons": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["verification_probability", "reasons"],
}

_rate_lock = threading.Lock()
_next_gemini_call = 0.0
GEMINI_MIN_INTERVAL_SECONDS = 4


def _configured():
    return bool(settings.GEMINI_API_KEY and settings.GEMINI_MODEL)


def _respect_rate_limit():
    global _next_gemini_call
    with _rate_lock:
        now = time.monotonic()
        wait = _next_gemini_call - now
        if wait > 0:
            time.sleep(wait)
        _next_gemini_call = time.monotonic() + GEMINI_MIN_INTERVAL_SECONDS


def read_image_bytes(image_file):
    if not image_file:
        return b"", ""
    close_after = False
    if getattr(image_file, "closed", False):
        image_file.open("rb")
        close_after = True
    try:
        if hasattr(image_file, "seek"):
            image_file.seek(0)
        data = image_file.read() or b""
        if hasattr(image_file, "seek"):
            image_file.seek(0)
    finally:
        if close_after:
            image_file.close()
    mime = getattr(image_file, "content_type", "") or ""
    name = (getattr(image_file, "name", "") or "").lower()
    if not mime.startswith("image/"):
        if name.endswith(".png"):
            mime = "image/png"
        elif name.endswith(".webp"):
            mime = "image/webp"
        else:
            mime = "image/jpeg"
    return data, mime


def _clamp_probability(value):
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        return None
    return max(0, min(100, number))


def _reason_list(value):
    if not isinstance(value, list):
        return []
    reasons = []
    for item in value:
        text = str(item).strip()
        if text:
            reasons.append(text[:300])
        if len(reasons) == 8:
            break
    return reasons


def sanitize_attributes(data, category_names=None):
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except (TypeError, ValueError):
            return None
    if not isinstance(data, dict):
        return None
    allowed = None
    if category_names is not None:
        allowed = {name.casefold(): name for name in category_names if name}
    cleaned = {}
    for key in ATTRIBUTE_KEYS:
        value = data.get(key)
        if value is None:
            cleaned[key] = None
            continue
        text = str(value).strip()
        cleaned[key] = text[:500] if text else None
    category = cleaned.get("category")
    if category and allowed is not None:
        cleaned["category"] = allowed.get(category.casefold())
    if not any(cleaned.values()):
        return None
    return cleaned


def title_from_attributes(attributes):
    if not attributes:
        return None
    if attributes.get("title"):
        return str(attributes["title"])[:160]
    parts = []
    for key in ("color", "brand", "material", "category"):
        value = attributes.get(key)
        if value:
            parts.append(str(value))
    extra = (
        attributes.get("distinguishing_marks")
        or attributes.get("short_description")
        or attributes.get("visible_text")
    )
    if extra:
        parts.append(str(extra))
    title = " ".join(parts).strip()
    if not title:
        return "Untitled item"
    return title[:160]


def apply_attributes(report, attributes):
    """Fill blank report fields from AI output. Never overwrites existing values."""
    if not attributes:
        return report
    from items.models import Category

    if not report.title:
        report.title = title_from_attributes(attributes)
    if not report.description and attributes.get("short_description"):
        report.description = attributes["short_description"]
    if not report.color and attributes.get("color"):
        report.color = str(attributes["color"])[:60]
    if not report.brand and attributes.get("brand"):
        report.brand = str(attributes["brand"])[:80]
    if not report.category_id and attributes.get("category"):
        match = Category.objects.filter(is_active=True, name__iexact=attributes["category"]).first()
        if match:
            report.category = match
    return report


def public_summary(report):
    attributes = report.ai_attributes or {}
    safe_attributes = {key: attributes.get(key) for key in ATTRIBUTE_KEYS}
    return {
        "title": report.display_title,
        "category": report.display_category,
        "description": report.description or "",
        "color": report.color or "",
        "brand": report.brand or "",
        "material": safe_attributes.get("material") or "",
        "visible_text": safe_attributes.get("visible_text") or "",
        "distinguishing_marks": safe_attributes.get("distinguishing_marks") or "",
        "location": report.display_location,
        "date": report.display_date,
    }


def match_request_text(lost, found):
    return (
        "Compare this lost report with this found report. "
        "Estimate match_probability from 0 to 100 and give short reasons. "
        "The estimate is advisory only and must not decide the outcome.\n"
        f"LOST:\n{json.dumps(public_summary(lost), ensure_ascii=True)}\n"
        f"FOUND:\n{json.dumps(public_summary(found), ensure_ascii=True)}"
    )


def _client():
    from google import genai
    from google.genai import types

    return genai.Client(
        api_key=settings.GEMINI_API_KEY,
        http_options=types.HttpOptions(timeout=30000),
    )


def _model_names():
    names = [settings.GEMINI_MODEL]
    extra = getattr(settings, "GEMINI_FALLBACK_MODELS", "") or ""
    for name in extra.split(","):
        name = name.strip()
        if name and name not in names:
            names.append(name)
    return names


def _call_model(contents, schema, model=None):
    from google.genai import types

    _respect_rate_limit()
    client = _client()
    response = client.models.generate_content(
        model=model or settings.GEMINI_MODEL,
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=schema,
            temperature=0.2,
        ),
    )
    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, dict):
        return parsed
    text = getattr(response, "text", "") or ""
    return json.loads(text)


def _generate(contents, schema):
    if not _configured():
        logger.error("Gemini is not configured.")
        return None
    data = None
    names = _model_names()
    for index, name in enumerate(names):
        try:
            data = _call_model(contents, schema, name)
            break
        except Exception as exc:
            if index < len(names) - 1:
                logger.warning("Gemini model %s failed (%s); trying %s.", name, type(exc).__name__, names[index + 1])
                continue
            logger.warning("Gemini request failed (%s): %s", type(exc).__name__, str(exc)[:200])
            return None
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except (TypeError, ValueError):
            logger.error("Gemini returned invalid JSON.")
            return None
    if not isinstance(data, dict):
        logger.error("Gemini returned invalid JSON.")
        return None
    return data


def _image_part(image_file):
    try:
        data, mime = read_image_bytes(image_file)
        if not data:
            return None
        from google.genai import types

        return types.Part.from_bytes(data=data, mime_type=mime)
    except Exception:
        logger.exception("Could not prepare an image for Gemini.")
        return None


def extract_attributes(image_file):
    try:
        if not image_file:
            return None
        from items.models import Category

        names = list(Category.objects.filter(is_active=True).values_list("name", flat=True))
        prompt = (
            "Look at this photo of a lost or found object and extract attributes. "
            "Choose category from this list, or null if none fit: "
            f"{', '.join(names) if names else '(no categories)'}. "
            "Set brand to null unless the brand is clearly visible. "
            "Do not invent personal identity, phone numbers, or document numbers. "
            "Use null for anything you cannot see."
        )
        part = _image_part(image_file)
        if part is None:
            return None
        raw = _generate([prompt, part], EXTRACT_SCHEMA)
        return sanitize_attributes(raw, category_names=names)
    except Exception:
        logger.exception("Attribute extraction failed.")
        return None


def compare_items(lost, found):
    try:
        contents = [match_request_text(lost, found)]
        for label, report in (("Lost item photo", lost), ("Found item photo", found)):
            if not report.image:
                continue
            part = _image_part(report.image)
            if part is not None:
                contents.append(label)
                contents.append(part)
        raw = _generate(contents, MATCH_SCHEMA)
        if not raw:
            return None
        probability = _clamp_probability(raw.get("match_probability"))
        if probability is None:
            return None
        return {"match_probability": probability, "reasons": _reason_list(raw.get("reasons"))}
    except Exception:
        logger.exception("Match comparison failed.")
        return None


def verify_claim(claim):
    try:
        item = claim.found_item
        payload = {
            "claim_reason": claim.reason,
            "claim_answers": claim.private_evidence,
            "additional_info": claim.additional_info or "",
            "found_item": public_summary(item),
            "found_item_private_identifying_details": item.identifying_details or "",
            "found_item_ai_attributes": item.ai_attributes or {},
        }
        prompt = (
            "Compare a claim with the found item. "
            "Return verification_probability from 0 to 100 and short reasons. "
            "This is an advisory estimate for an administrator. Do not approve or reject the claim.\n"
            f"{json.dumps(payload, ensure_ascii=True)}"
        )
        contents = [prompt]
        if item.image:
            part = _image_part(item.image)
            if part is not None:
                contents.append("Found item photo")
                contents.append(part)
        raw = _generate(contents, VERIFY_SCHEMA)
        if not raw:
            return None
        probability = _clamp_probability(raw.get("verification_probability"))
        if probability is None:
            return None
        return {
            "verification_probability": probability,
            "reasons": _reason_list(raw.get("reasons")),
        }
    except Exception:
        logger.exception("Claim verification failed.")
        return None


def run_claim_verification(claim_id):
    from claims.models import Claim

    claim = Claim.objects.select_related("found_item").filter(pk=claim_id).first()
    if claim is None:
        return
    result = verify_claim(claim)
    if not result:
        return
    claim.verification_probability = result["verification_probability"]
    claim.verification_reasons = result["reasons"]
    claim.save(update_fields=["verification_probability", "verification_reasons", "updated_at"])


def schedule_claim_verification(claim_id):
    import sys

    if "test" in sys.argv:
        try:
            run_claim_verification(claim_id)
        except Exception:
            logger.exception("Claim verification failed.")
        return

    def runner():
        from django.db import close_old_connections

        close_old_connections()
        try:
            run_claim_verification(claim_id)
        except Exception:
            logger.exception("Claim verification failed.")
        finally:
            close_old_connections()

    threading.Thread(target=runner, daemon=True).start()
