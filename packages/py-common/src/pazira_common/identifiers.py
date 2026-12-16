"""Deterministic validators for Iranian identifiers (no models, no network).

- National id (کد ملی): 10 digits with a check digit.
- Sheba (IBAN): ``IR`` + 24 digits, ISO 13616 mod-97; the bank comes from digits 5–7.
- Postal code: 10 digits in the national format.

Inputs may use Persian or Arabic digits, spaces and dashes; validators normalise them first.
"""

import re

from pazira_common.persian import to_latin_digits

_SEPARATORS = re.compile(r"[\s\-‌‎‏_.]")
_POSTAL = re.compile(r"^(?!(\d)\1{3})[13-9]{4}[1346-9][013-9]{5}$")

# Bank identifier (3 digits after "IRkk") → bank name. Source: Central Bank of Iran IBAN registry.
BANKS: dict[str, tuple[str, str]] = {
    "010": ("بانک مرکزی", "Central Bank of Iran"),
    "011": ("بانک صنعت و معدن", "Bank of Industry and Mine"),
    "012": ("بانک ملت", "Bank Mellat"),
    "013": ("بانک رفاه کارگران", "Refah Bank"),
    "014": ("بانک مسکن", "Bank Maskan"),
    "015": ("بانک سپه", "Bank Sepah"),
    "016": ("بانک کشاورزی", "Bank Keshavarzi"),
    "017": ("بانک ملی ایران", "Bank Melli Iran"),
    "018": ("بانک تجارت", "Tejarat Bank"),
    "019": ("بانک صادرات ایران", "Bank Saderat Iran"),
    "020": ("بانک توسعه صادرات", "Export Development Bank"),
    "021": ("پست بانک ایران", "Post Bank of Iran"),
    "022": ("بانک توسعه تعاون", "Tose'e Ta'avon Bank"),
    "053": ("بانک کارآفرین", "Karafarin Bank"),
    "054": ("بانک پارسیان", "Parsian Bank"),
    "055": ("بانک اقتصاد نوین", "EN Bank"),
    "056": ("بانک سامان", "Saman Bank"),
    "057": ("بانک پاسارگاد", "Bank Pasargad"),
    "058": ("بانک سرمایه", "Sarmayeh Bank"),
    "059": ("بانک سینا", "Sina Bank"),
    "060": ("بانک قرض‌الحسنه مهر ایران", "Mehr Iran Bank"),
    "061": ("بانک شهر", "Shahr Bank"),
    "062": ("بانک آینده", "Ayandeh Bank"),
    "064": ("بانک گردشگری", "Tourism Bank"),
    "065": ("بانک دی", "Day Bank"),
    "066": ("بانک ایران زمین", "Iran Zamin Bank"),
    "069": ("بانک قرض‌الحسنه رسالت", "Resalat Bank"),
    "070": ("مؤسسه‌ی اعتباری ملل", "Melal Credit Institution"),
    "075": ("بانک خاورمیانه", "Middle East Bank"),
    "078": ("بانک ایران و ونزوئلا", "Iran-Venezuela Bank"),
    "079": ("مؤسسه‌ی اعتباری نور", "Noor Credit Institution"),
}


def clean_digits(raw: str) -> str:
    """Latin digits with separators removed; letters are kept (for Sheba's ``IR``)."""
    return _SEPARATORS.sub("", to_latin_digits(raw.strip())).upper()


def is_valid_national_id(raw: str) -> bool:
    value = clean_digits(raw)
    if not re.fullmatch(r"\d{10}", value) or len(set(value)) == 1:
        return False
    total = sum(int(value[i]) * (10 - i) for i in range(9))
    remainder = total % 11
    check = int(value[9])
    return check == remainder if remainder < 2 else check == 11 - remainder


def normalize_sheba(raw: str) -> str:
    """``IR82 0540 1026 …`` / ``۸۲۰۵۴۰…`` → ``IR820540102…``; adds ``IR`` when only digits."""
    value = clean_digits(raw)
    if re.fullmatch(r"\d{24}", value):
        value = "IR" + value
    return value


def is_valid_sheba(raw: str) -> bool:
    value = normalize_sheba(raw)
    if not re.fullmatch(r"IR\d{24}", value):
        return False
    rearranged = value[4:] + value[:4]
    numeric = "".join(str(int(ch, 36)) for ch in rearranged)
    return int(numeric) % 97 == 1


def bank_of_sheba(raw: str) -> tuple[str, str] | None:
    """(Persian, English) bank name, or ``None`` when the bank code is unknown."""
    value = normalize_sheba(raw)
    return BANKS.get(value[4:7]) if len(value) == 26 else None


def mask_sheba(raw: str) -> str:
    """``IR820540102680020817909002`` → ``IR** **** **** **** **** **9002`` (last 4 visible)."""
    value = normalize_sheba(raw)
    return f"IR** **** **** **** **** **{value[-4:]}"


def mask_national_id(raw: str) -> str:
    """``0012345679`` → ``******5679``."""
    value = clean_digits(raw)
    return "*" * 6 + value[-4:]


def is_valid_postal_code(raw: str) -> bool:
    return bool(_POSTAL.match(clean_digits(raw)))
