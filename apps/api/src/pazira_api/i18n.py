"""fa/en text for problem titles (RFC 9457). ``type`` and ``code`` are never translated."""

from collections.abc import Mapping

from fastapi import Request

TITLES: dict[str, dict[str, str]] = {
    "unauthenticated": {"fa": "ابتدا وارد شوید", "en": "Authentication required"},
    "invalid-token": {
        "fa": "نشست شما معتبر نیست یا منقضی شده است",
        "en": "Invalid or expired token",
    },
    "insufficient-scope": {"fa": "این دسترسی به برنامه داده نشده است", "en": "Missing scope"},
    "org-required": {"fa": "سازمان فعال مشخص نیست", "en": "Organization header required"},
    "forbidden": {"fa": "اجازه‌ی این کار را ندارید", "en": "Not allowed"},
    "human-only": {
        "fa": "این کار فقط با اقدام خود شما انجام می‌شود",
        "en": "Only a person can do this",
    },
    "not-found": {"fa": "پیدا نشد", "en": "Not found"},
    "validation-error": {"fa": "اطلاعات واردشده معتبر نیست", "en": "Invalid input"},
    "version-conflict": {"fa": "این مورد را کس دیگری تغییر داده است", "en": "Resource changed"},
    "review-recorded": {
        "fa": "تأیید شما ثبت شده است. یک بازبین حقوقی دیگر باید این نسخه را تأیید کند.",
        "en": "Your approval is recorded. A second legal reviewer must approve this version.",
    },
    "review-reset-required": {
        "fa": "تأیید قبلی دیگر معتبر نیست. نسخه را برای بازبینی دوباره به نویسنده برگردانید.",
        "en": (
            "The earlier approval is no longer valid. "
            "Return the version to the author for a new review."
        ),
    },
    "self-approval": {
        "fa": "نویسنده یا ویرایشگر نمی‌تواند نسخهٔ خودش را تأیید کند.",
        "en": "An author or editor cannot approve their own work.",
    },
    "precondition-required": {
        "fa": "نسخه‌ی مورد (If-Match) لازم است",
        "en": "If-Match header required",
    },
    "idempotency-key-reused": {
        "fa": "این کلید قبلاً با درخواست دیگری استفاده شده است",
        "en": "Idempotency-Key reused",
    },
    "receipt-redacted": {
        "fa": "این درخواست انجام شده است. برای بررسی وضعیت فعلی، صفحه را به‌روز کنید.",
        "en": "This request was completed. Refresh the page to review the current record.",
    },
    "idempotency-in-progress": {
        "fa": "درخواست قبلی هنوز در حال انجام است",
        "en": "Request still in progress",
    },
    "plan-limit-reached": {"fa": "به سقف پلن رسیده‌اید", "en": "Plan limit reached"},
    "rate-limited": {
        "fa": "درخواست‌ها بیش از حد است؛ کمی بعد دوباره تلاش کنید",
        "en": "Too many requests",
    },
    "conflict": {"fa": "این کار با وضعیت فعلی ممکن نیست", "en": "Conflict with the current state"},
    "upstream-unavailable": {
        "fa": "سرویس رسانا موقتاً در دسترس نیست",
        "en": "Resana Core is unavailable",
    },
}


def register_titles(titles: Mapping[str, Mapping[str, str]]) -> None:
    """Products add their own problem slugs (e.g. ``duplicate-referral``) at import time."""
    for slug, by_lang in titles.items():
        TITLES[slug] = dict(by_lang)


def request_language(request: Request) -> str:
    header = request.headers.get("accept-language", "fa").lower()
    return "en" if header.startswith("en") else "fa"


def title_for(slug: str, language: str, fallback: str) -> str:
    return TITLES.get(slug, {}).get(language, fallback)
