"""Fields Pazira reads from a document's text: Resana Core extracts the text (PDF text layer or
OCR) and these rules find what onboarding needs in it. Rules decide; a field that does not pass
its check (a national ID's check digit, a real Jalali date) is not returned at all."""

import re
from typing import Any

from pazira_common.identifiers import is_valid_national_id
from pazira_common.jalali import to_gregorian
from pazira_common.persian import to_latin_digits

NATIONAL_ID_CARD = "pazira.national_id_card"
INSURANCE_HISTORY = "pazira.insurance_history"

# How far Pazira trusts text by the way Core read it: a PDF's own text layer is exact, OCR is not.
METHOD_CONFIDENCE = {"text": 0.97, "ocr": 0.8}
DEFAULT_CONFIDENCE = 0.7

_TEN_DIGITS = re.compile(r"(?<!\d)\d{10}(?!\d)")
_NATIONAL_ID_SPACED = re.compile(r"(?<!\d)(\d{3})[-\s](\d{6})[-\s](\d)(?!\d)")
_JALALI_DATE = re.compile(r"(?<!\d)(1[34]\d{2})[/\-.](\d{1,2})[/\-.](\d{1,2})(?!\d)")
_INSURANCE_NO = re.compile(
    r"(?:INSURANCE_NO|شماره\s*بیمه)\s*[=:]?\s*(\d{6,12})(?!\d)", re.IGNORECASE
)


def _national_id(text: str) -> str | None:
    candidates = [m.group(0) for m in _TEN_DIGITS.finditer(text)]
    candidates += ["".join(m.groups()) for m in _NATIONAL_ID_SPACED.finditer(text)]
    return next((c for c in candidates if is_valid_national_id(c)), None)


def _birth_date(text: str) -> str | None:
    for match in _JALALI_DATE.finditer(text):
        year, month, day = (int(g) for g in match.groups())
        if not (1 <= month <= 12 and 1 <= day <= 31):
            continue
        try:
            return to_gregorian(year, month, day).isoformat()
        except ValueError:
            continue
    return None


def fields_from_text(kind: str, text: str, *, method: str = "") -> tuple[dict[str, Any], float]:
    """``(fields, confidence)`` for a document of ``kind``; ``({}, 0.0)`` when nothing is found."""
    plain = to_latin_digits(text)
    fields: dict[str, Any] = {}
    if kind == NATIONAL_ID_CARD:
        national_id = _national_id(plain)
        if national_id:
            fields["national_id"] = national_id
        birth = _birth_date(plain)
        if birth:
            fields["birth_date"] = birth
    elif kind == INSURANCE_HISTORY:
        number = _INSURANCE_NO.search(plain)
        if number:
            fields["insurance_no"] = number.group(1)
    if not fields:
        return {}, 0.0
    return fields, METHOD_CONFIDENCE.get(method.lower(), DEFAULT_CONFIDENCE)
