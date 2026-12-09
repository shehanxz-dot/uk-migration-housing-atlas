"""Strict UK GDPR redaction utilities for council HMO register ingestion.

Only non-personal property & licence metadata are retained. All personal
landlord names, licence-holder names, home/correspondence addresses, email
addresses, phone numbers, and free-text PII patterns are stripped before
persistence.
"""

from __future__ import annotations

import re
from typing import Any

ALLOWED_HMO_FIELDS: tuple[str, ...] = (
    "lad_code",
    "postcode",
    "licence_reference",
    "max_occupants",
    "max_households",
    "bedrooms",
    "issue_date",
    "expiry_date",
)

# Canonical key aliases mapped to allowed non-PII fields.
# Any key NOT resolving to one of ALLOWED_HMO_FIELDS is dropped unconditionally.
_FIELD_ALIASES: dict[str, str] = {
    "lad_code": "lad_code",
    "lad": "lad_code",
    "local_authority_code": "lad_code",
    "ons_code": "lad_code",
    "postcode": "postcode",
    "property_postcode": "postcode",
    "hmo_postcode": "postcode",
    "post_code": "postcode",
    "licence_reference": "licence_reference",
    "license_reference": "licence_reference",
    "licence_number": "licence_reference",
    "license_number": "licence_reference",
    "licence_no": "licence_reference",
    "reference": "licence_reference",
    "ref": "licence_reference",
    "case_reference": "licence_reference",
    "max_occupants": "max_occupants",
    "maximum_occupants": "max_occupants",
    "max_persons": "max_occupants",
    "maximum_number_of_persons": "max_occupants",
    "permitted_occupants": "max_occupants",
    "max_households": "max_households",
    "maximum_households": "max_households",
    "households": "max_households",
    "bedrooms": "bedrooms",
    "no_of_bedrooms": "bedrooms",
    "number_of_bedrooms": "bedrooms",
    "sleeping_rooms": "bedrooms",
    "issue_date": "issue_date",
    "start_date": "issue_date",
    "commencement_date": "issue_date",
    "licence_start_date": "issue_date",
    "date_issued": "issue_date",
    "expiry_date": "expiry_date",
    "end_date": "expiry_date",
    "licence_expiry_date": "expiry_date",
    "date_expires": "expiry_date",
}

# Explicit PII key fragments that must NEVER be accepted even if mislabelled.
_FORBIDDEN_KEY_FRAGMENTS: tuple[str, ...] = (
    "landlord",
    "holder",
    "owner",
    "manager",
    "agent",
    "applicant",
    "contact",
    "email",
    "e_mail",
    "phone",
    "tel",
    "mobile",
    "home_address",
    "correspondence",
    "residential_address",
    "personal",
    "surname",
    "forename",
    "first_name",
    "last_name",
    "full_name",
    "dob",
    "birth",
    "ni_number",
)

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_UK_PHONE_RE = re.compile(
    r"(?:\+44\s?|0)(?:\d\s?){9,10}"
)
_UK_POSTCODE_RE = re.compile(
    r"^([A-Z]{1,2}\d[A-Z\d]?)\s*(\d[A-Z]{2})$"
)
_UK_POSTCODE_SEARCH_RE = re.compile(
    r"\b([A-Z]{1,2}\d[A-Z\d]?)\s*(\d[A-Z]{2})\b"
)


def _normalize_key(key: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", key.strip().lower()).strip("_")
    return cleaned


def _is_forbidden_key(norm_key: str) -> bool:
    return any(fragment in norm_key for fragment in _FORBIDDEN_KEY_FRAGMENTS)


def normalize_postcode(raw_postcode: Any) -> str:
    """Normalize a UK postcode to uppercase canonical spacing (e.g., 'SW1A 1AA')."""
    if raw_postcode is None:
        return ""
    compact = re.sub(r"\s+", "", str(raw_postcode).strip().upper())
    match = _UK_POSTCODE_RE.match(compact)
    if match:
        return f"{match.group(1)} {match.group(2)}"
    return compact


def normalize_postcode_key(raw_postcode: Any) -> str:
    """Normalize a UK postcode or outcode to uppercase no-space lookup key."""
    if raw_postcode is None:
        return ""
    return re.sub(r"\s+", "", str(raw_postcode).strip().upper())


def _scrub_pii_patterns(text: str) -> str:
    scrubbed = _EMAIL_RE.sub("", text)
    scrubbed = _UK_PHONE_RE.sub("", scrubbed)
    return re.sub(r"\s+", " ", scrubbed).strip()


def _parse_optional_int(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    s = str(value).strip()
    if not s:
        return None
    try:
        return int(float(s))
    except ValueError:
        return None


def _clean_date(value: Any) -> str | None:
    if value is None:
        return None
    s = _scrub_pii_patterns(str(value).strip())
    return s or None


def redact_hmo_record(raw: dict[str, Any]) -> dict[str, Any]:
    """Strip all personal PII from a raw council HMO register row.

    Returns a new dictionary containing ONLY the 8 strict GDPR-safe columns:
    `lad_code`, `postcode`, `licence_reference`, `max_occupants`,
    `max_households`, `bedrooms`, `issue_date`, `expiry_date`.
    """
    mapped: dict[str, Any] = {}
    property_address_raw: str | None = None
    for raw_key, value in raw.items():
        if not isinstance(raw_key, str):
            continue
        norm_key = _normalize_key(raw_key)
        if _is_forbidden_key(norm_key):
            continue
        if norm_key in ("property_address", "hmo_address", "premises_address") and value:
            property_address_raw = str(value)
            continue
        target = _FIELD_ALIASES.get(norm_key)
        if target is None:
            continue
        if target not in mapped or mapped[target] in (None, ""):
            mapped[target] = value

    lad_code = _scrub_pii_patterns(str(mapped.get("lad_code") or "").strip().upper())
    postcode = normalize_postcode(mapped.get("postcode"))
    if not postcode and property_address_raw:
        match = _UK_POSTCODE_SEARCH_RE.search(property_address_raw.upper())
        if match:
            postcode = f"{match.group(1)} {match.group(2)}"
    licence_reference = _scrub_pii_patterns(str(mapped.get("licence_reference") or "").strip())

    return {
        "lad_code": lad_code,
        "postcode": postcode,
        "licence_reference": licence_reference,
        "max_occupants": _parse_optional_int(mapped.get("max_occupants")),
        "max_households": _parse_optional_int(mapped.get("max_households")),
        "bedrooms": _parse_optional_int(mapped.get("bedrooms")),
        "issue_date": _clean_date(mapped.get("issue_date")),
        "expiry_date": _clean_date(mapped.get("expiry_date")),
    }
