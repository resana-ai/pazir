"""Pazira's problem types (product doc §6 "کدهای خطا") with Persian and English titles."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from pazira_api.domain.lifecycle import DomainError
from pazira_api.errors import problem_response
from pazira_api.i18n import register_titles

register_titles(
    {
        "requires-human": {
            "fa": "این کار فقط با اقدام یک انسان انجام می‌شود",
            "en": "Only a person can do this",
        },
        "template-not-approved": {
            "fa": "این نسخه‌ی قالب تأییدشده نیست یا بازنشسته شده است",
            "en": "The template version is not approved",
        },
        "contract-validation-failed": {
            "fa": "قرارداد با قواعد قالب یا پارامترهای قانونی سال سازگار نیست",
            "en": "The contract breaks a template rule or legal parameter",
        },
        "contract-not-approved": {
            "fa": "متن نهایی قرارداد هنوز تأیید نشده است",
            "en": "HR has not approved the final text",
        },
        "document-hash-mismatch": {
            "fa": "این نسخه‌ی قرارداد دیگر معتبر نیست",
            "en": "This version of the contract is no longer valid",
        },
        "otp-invalid": {"fa": "کد واردشده درست نیست", "en": "The code is not correct"},
        "otp-expired": {
            "fa": "کد منقضی یا قفل شده است؛ کد تازه بگیرید",
            "en": "The code expired or is locked; request a new one",
        },
        "signatory-not-authorized": {
            "fa": "اختیار امضای شما معتبر نیست",
            "en": "You are not an authorised signatory",
        },
        "mobile-mismatch": {
            "fa": "موبایل حساب شما با موبایل ثبت‌شده فرق دارد؛ با منابع انسانی تماس بگیرید",
            "en": "Your account's mobile differs from the one HR registered",
        },
        "sensitive-access-denied": {
            "fa": "فقط افراد نام‌برده این مدارک را می‌بینند",
            "en": "Only named readers can see sensitive documents",
        },
        "consent-required": {
            "fa": "ابتدا رضایت پردازش داده را ثبت کنید",
            "en": "Consent to processing is required first",
        },
        "invalid-identifier": {
            "fa": "کد ملی، شبا یا کد پستی معتبر نیست",
            "en": "Invalid national id, Sheba or postal code",
        },
        "legal-hold-active": {
            "fa": "این داده مشمول نگه‌داشت حقوقی است",
            "en": "This data is under legal hold",
        },
        "decision-not-allowed": {
            "fa": "اجازه‌ی ثبت این تصمیم را ندارید",
            "en": "You may not record this decision",
        },
        "decision-mismatch": {
            "fa": "تصمیم شما با تصمیم ثبت‌شده‌ی تصمیم‌گیرنده‌ی دیگر یکی نیست",
            "en": "The other decision maker recorded a different decision",
        },
        "invalid-transition": {
            "fa": "این کار در وضعیت فعلی ممکن نیست",
            "en": "Not possible in the current status",
        },
        "duplicate-new-hire": {
            "fa": "نیروی جدیدی با همین موبایل باز است",
            "en": "An open new hire has the same mobile",
        },
        "invite-invalid": {
            "fa": "لینک دعوت معتبر نیست یا منقضی شده است",
            "en": "The invite link is invalid or expired",
        },
        "file-too-large": {"fa": "حجم فایل بیش از حد مجاز است", "en": "File too large"},
        "file-type-not-allowed": {
            "fa": "فقط JPG، PNG و PDF پذیرفته می‌شود",
            "en": "Only JPG, PNG and PDF are accepted",
        },
        "file-infected": {"fa": "فایل آلوده است و پذیرفته نشد", "en": "The file failed the scan"},
        "upload-incomplete": {
            "fa": "همه‌ی قطعه‌های فایل نرسیده است",
            "en": "Not every chunk has arrived",
        },
        "dependency-not-done": {
            "fa": "تسک‌های پیش‌نیاز هنوز انجام نشده‌اند",
            "en": "Tasks this one depends on are not done",
        },
        "not-viewed-to-end": {
            "fa": "ابتدا قرارداد را تا انتها بخوانید",
            "en": "Read the contract to the end first",
        },
        "pdf-not-ready": {
            "fa": "PDF قرارداد هنوز در صف ساخت است",
            "en": "The contract PDF is still being rendered",
        },
        "locked-clause-changed": {
            "fa": "بندهای قفل‌شده‌ی قالب پایه را نمی‌شود حذف یا تغییر داد",
            "en": "Locked clauses of the base template cannot change",
        },
        "self-approval": {
            "fa": "نویسنده‌ی نسخه نمی‌تواند همان نسخه را تأیید کند",
            "en": "The author cannot approve their own version",
        },
        "reason-required": {"fa": "ذکر دلیل لازم است", "en": "A reason is required"},
        "checkin-answer-missing": {
            "fa": "به همه‌ی پرسش‌های الزامی پاسخ دهید",
            "en": "Answer every required question",
        },
        "justification-required": {
            "fa": "مدرک حساس بدون دلیل مکتوب فعال نمی‌شود",
            "en": "A sensitive document needs a written justification",
        },
        "too-many-readers": {
            "fa": "حداکثر سه خواننده‌ی نام‌برده مجاز است",
            "en": "At most three named readers",
        },
        "undeliverable": {
            "fa": "شماره‌ی همراه یا ایمیل تأییدشده‌ای برای ارسال نیست",
            "en": "No verified phone or e-mail to send to",
        },
        "org-closed": {
            "fa": "این سازمان در رسانا بسته شده است",
            "en": "The organisation was closed",
        },
        "not-installed": {
            "fa": "پذیرا برای این سازمان در رسانا نصب نشده است",
            "en": "Pazira is not installed for this organisation",
        },
        "warning-not-acknowledged": {
            "fa": "هشدارهای قرارداد باید آگاهانه و با دلیل تأیید شوند",
            "en": "Contract warnings must be acknowledged with a reason",
        },
    }
)


def install(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError) -> JSONResponse:
        return problem_response(request, exc.status, exc.slug, exc.title, None, **exc.extra)

    @app.exception_handler(IntegrityError)
    async def integrity_error(request: Request, exc: IntegrityError) -> JSONResponse:
        return problem_response(request, 409, "conflict", "Conflict with the current state")
