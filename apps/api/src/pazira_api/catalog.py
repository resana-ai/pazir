"""Product reference content: Resana's base contract templates, letter templates and defaults.

No labour lawyer has read the base templates yet, and the product says so (migration 0006). Before
production use every clause must be reviewed by a labour lawyer and by each organisation's own
legal reviewer. Pazira never claims legal compliance; it only enforces the rules written here.
"""

from typing import Any

DISCLAIMER_FA = (
    "این قالب را هنوز وکیل کار بررسی نکرده و جای مشاوره‌ی حقوقی را نمی‌گیرد؛ "
    "قبل از استفاده آن را به وکیل خودتان نشان بدهید."
)

_PARTIES = {
    "id": "parties",
    "locked": True,
    "title": "طرفین قرارداد",
    "body": (
        "این قرارداد میان {{employer_legal_name}} به شناسه‌ی ملی {{employer_national_id}} "
        "به نشانی {{employer_address}} که از این پس «کارفرما» نامیده می‌شود، و "
        "{{employee_name}} فرزند {{father_name}} به کد ملی {{national_id}} به نشانی "
        "{{employee_address}} که از این پس «کارگر» نامیده می‌شود، بر اساس ماده‌ی ۱۰ قانون کار "
        "منعقد می‌شود."
    ),
}
_SUBJECT = {
    "id": "subject",
    "locked": False,
    "title": "موضوع قرارداد",
    "body": "انجام وظایف شغلی «{{position_title}}» طبق شرح وظایفی که کارفرما به کارگر ابلاغ می‌کند.",
}
_PLACE = {
    "id": "workplace",
    "locked": False,
    "title": "محل انجام کار",
    "body": "{{workplace_address}}",
}
_HOURS = {
    "id": "hours",
    "locked": False,
    "title": "ساعات کار",
    "body": (
        "ساعات کار کارگر {{weekly_hours}} ساعت در هفته است و ترتیب آن را کارفرما در چارچوب "
        "قانون کار تعیین می‌کند."
    ),
}
_WAGE = {
    "id": "wage",
    "locked": False,
    "title": "مزد و مزایا",
    "body": (
        "مزد ماهانه‌ی کارگر {{monthly_wage}} است. حق مسکن {{housing_allowance}} و بن خواربار "
        "{{grocery_allowance}} به آن افزوده می‌شود. مزد به حساب بانکی معرفی‌شده‌ی کارگر "
        "واریز می‌شود.\n\n"
        "مزایای قانونی دیگر (عیدی، پاداش، سنوات و حق اولاد در صورت شمول) طبق قانون و مصوبات "
        "سالانه پرداخت می‌شود."
    ),
}
_PROBATION = {
    "id": "probation",
    "locked": False,
    "title": "دوره‌ی آزمایشی",
    "body": (
        "دوره‌ی آزمایشی کار {{probation_months}} ماه از تاریخ شروع است. در این دوره هر یک از "
        "طرفین طبق ماده‌ی ۱۱ قانون کار حق دارد بدون اخطار قبلی و بدون پرداخت خسارت رابطه‌ی کار "
        "را قطع کند."
    ),
}
_INSURANCE = {
    "id": "insurance",
    "locked": True,
    "title": "بیمه",
    "body": (
        "کارفرما کارگر را طبق قانون تأمین اجتماعی بیمه می‌کند و حق بیمه‌ی سهم کارگر را از مزد "
        "او کسر و به همراه سهم خود پرداخت می‌کند."
    ),
}
_LEAVE = {
    "id": "leave",
    "locked": True,
    "title": "مرخصی",
    "body": "مرخصی استحقاقی، استعلاجی و سایر مرخصی‌های کارگر طبق قانون کار است.",
}
_TERMINATION = {
    "id": "termination",
    "locked": True,
    "title": "خاتمه‌ی قرارداد",
    "body": (
        "خاتمه‌ی این قرارداد، حقوق پایان کار و تسویه‌حساب طبق قانون کار و مقررات مربوط انجام می‌شود."
    ),
}
_SIGNATURE = {
    "id": "signature",
    "locked": True,
    "title": "نسخه‌ها و روش امضا",
    "body": (
        "این قرارداد به‌صورت «امضای الکترونیکی ساده با کد پیامکی» امضا می‌شود و ردپای امضا "
        "(زمان، دستگاه و اثر انگشت دیجیتال سند) پیوست آن است. در صورت توافق، نسخه‌ی کاغذی "
        "امضاشده نیز نگه‌داری می‌شود. هر طرف یک نسخه‌ی یکسان دریافت می‌کند."
    ),
}
_CONFIDENTIALITY = {
    "id": "confidentiality",
    "locked": False,
    "title": "محرمانگی",
    "body": (
        "کارگر اطلاعات محرمانه‌ی کارفرما را که در جریان کار در اختیارش قرار می‌گیرد، در "
        "طول همکاری و پس از آن افشا نمی‌کند."
    ),
}


def _field(
    name: str, label_fa: str, label_en: str, kind: str = "text", **extra: Any
) -> dict[str, Any]:
    return {"name": name, "label_fa": label_fa, "label_en": label_en, "type": kind, **extra}


COMMON_FIELDS: list[dict[str, Any]] = [
    _field("employer_legal_name", "نام ثبتی کارفرما", "Employer legal name", source="employer"),
    _field("employer_national_id", "شناسه‌ی ملی کارفرما", "Employer national id", source="employer"),
    _field("employer_address", "آدرس کارفرما", "Employer address", source="employer"),
    _field("employee_name", "نام کارگر", "Employee name", source="new_hire"),
    _field("father_name", "نام پدر", "Father's name", source="personal_info"),
    _field("national_id", "کد ملی", "National id", source="personal_info"),
    _field("employee_address", "آدرس کارگر", "Employee address", source="personal_info"),
    _field("position_title", "عنوان شغل", "Job title", source="new_hire"),
    _field("workplace_address", "محل انجام کار", "Place of work", source="employer"),
    _field("start_date", "تاریخ شروع", "Start date", "date", source="new_hire"),
    _field("weekly_hours", "ساعات کار هفتگی", "Weekly hours", "integer", min=1, max=60, default=44),
    _field("monthly_wage", "مزد ماهانه", "Monthly wage", "money", source="offer", min=0),
    _field(
        "housing_allowance",
        "حق مسکن",
        "Housing allowance",
        "money",
        required=False,
        default_param="housing_allowance",
    ),
    _field(
        "grocery_allowance",
        "بن خواربار",
        "Grocery allowance",
        "money",
        required=False,
        default_param="grocery_allowance",
    ),
    _field(
        "probation_months",
        "مدت دوره‌ی آزمایشی (ماه)",
        "Probation (months)",
        "months",
        min=0,
        max=12,
        default=1,
    ),
]

MIN_WAGE_RULE = {
    "id": "min_wage",
    "kind": "min_pro_rata",
    "args": {
        "field": "monthly_wage",
        "param": "min_monthly_wage",
        "hours_field": "weekly_hours",
        "standard_param": "standard_weekly_hours",
    },
    "severity": "error",
    "message_fa": "مزد ماهانه کمتر از حداقل مزد قانونی سال (به نسبت ساعات کار) است.",
    "message_en": "The monthly wage is below this year's legal minimum (pro rata to hours).",
}
PROBATION_CAP_RULE = {
    "id": "probation_cap",
    "kind": "max",
    "args": {"field": "probation_months", "param": "max_probation_months"},
    "severity": "error",
    "message_fa": "مدت دوره‌ی آزمایشی از سقف قانونی و قالب بیشتر است.",
    "message_en": "The probation period is longer than the legal and template cap.",
}

GUIDANCE_PROBATION = {
    "confirm": {
        "fa": "با تأیید، همکاری طبق قرارداد ادامه می‌یابد و دوره‌ی آزمایشی جزو سابقه‌ی کار است.",
        "en": "On confirmation the employment continues under the contract.",
    },
    "not_confirm": {
        "fa": (
            "قطع رابطه‌ی کار در دوره‌ی آزمایشی طبق ماده‌ی ۱۱ قانون کار بدون اخطار و خسارت ممکن "
            "است؛ مزد ایام کار و حقوق قانونی باید تسویه شود. پیش از ثبت، با مشاور حقوقی "
            "سازمان هماهنگ کنید."
        ),
        "en": "Ending employment during probation is possible under Article 11; settle wages.",
    },
    "extend": {
        "fa": "تمدید فقط اگر قالب قرارداد اجازه دهد و در سقف قانونی ممکن است.",
        "en": "Extension only if the contract template allows it, within the legal cap.",
    },
}


def _base(
    kind: str,
    name_fa: str,
    name_en: str,
    clauses: list[dict[str, Any]],
    fields: list[dict[str, Any]],
    rules: list[dict[str, Any]],
    allow_extension: bool = False,
) -> dict[str, Any]:
    return {
        "kind": kind,
        "name_fa": name_fa,
        "name_en": name_en,
        "clauses": clauses,
        "variables_schema": fields,
        "rules": rules,
        "limits": {"allow_extension": allow_extension, "max_extension_days": 0},
        "guidance": {
            "summary_fa": DISCLAIMER_FA,
            "probation": GUIDANCE_PROBATION,
        },
        "legal_review": None,
    }


_TERM_TEMPORARY = {
    "id": "term",
    "locked": False,
    "title": "مدت قرارداد",
    "body": "مدت این قرارداد از {{start_date}} تا {{end_date}} است.",
}
_TERM_PERMANENT = {
    "id": "term",
    "locked": False,
    "title": "مدت قرارداد",
    "body": "این قرارداد از {{start_date}} آغاز می‌شود و مدت آن نامحدود (دائم) است.",
}
_TERM_PROBATION = {
    "id": "term",
    "locked": False,
    "title": "مدت قرارداد",
    "body": (
        "این قرارداد برای دوره‌ی آزمایشی به مدت {{probation_months}} ماه از {{start_date}} است و "
        "ادامه‌ی همکاری پس از آن به قرارداد جداگانه موکول می‌شود."
    ),
}

END_DATE = _field("end_date", "تاریخ پایان", "End date", "date")

BASE_TEMPLATES: list[dict[str, Any]] = [
    _base(
        "temporary",
        "قرارداد کار موقت با دوره‌ی آزمایشی",
        "Fixed-term employment contract with probation",
        [
            _PARTIES,
            _SUBJECT,
            _PLACE,
            _TERM_TEMPORARY,
            _PROBATION,
            _HOURS,
            _WAGE,
            _INSURANCE,
            _LEAVE,
            _CONFIDENTIALITY,
            _TERMINATION,
            _SIGNATURE,
        ],
        [*COMMON_FIELDS, END_DATE],
        [
            MIN_WAGE_RULE,
            PROBATION_CAP_RULE,
            {
                "id": "term_order",
                "kind": "date_order",
                "args": {"before": "start_date", "after": "end_date"},
                "severity": "error",
                "message_fa": "تاریخ پایان باید پس از تاریخ شروع باشد.",
                "message_en": "The end date must be after the start date.",
            },
            {
                "id": "term_length",
                "kind": "max_months_between",
                "args": {"start": "start_date", "end": "end_date", "value": 12},
                "severity": "warning",
                "message_fa": "مدت قرارداد موقت بیش از یک سال است؛ با مشاور حقوقی بررسی کنید.",
                "message_en": "The fixed term is longer than a year; check with legal.",
            },
        ],
    ),
    _base(
        "permanent",
        "قرارداد کار دائم",
        "Permanent employment contract",
        [
            _PARTIES,
            _SUBJECT,
            _PLACE,
            _TERM_PERMANENT,
            _PROBATION,
            _HOURS,
            _WAGE,
            _INSURANCE,
            _LEAVE,
            _CONFIDENTIALITY,
            _TERMINATION,
            _SIGNATURE,
        ],
        COMMON_FIELDS,
        [MIN_WAGE_RULE, PROBATION_CAP_RULE],
    ),
    _base(
        "part_time",
        "قرارداد کار پاره‌وقت",
        "Part-time employment contract",
        [
            _PARTIES,
            _SUBJECT,
            _PLACE,
            _TERM_TEMPORARY,
            _PROBATION,
            _HOURS,
            _WAGE,
            _INSURANCE,
            _LEAVE,
            _TERMINATION,
            _SIGNATURE,
        ],
        [*COMMON_FIELDS, END_DATE],
        [
            MIN_WAGE_RULE,
            PROBATION_CAP_RULE,
            {
                "id": "part_time_hours",
                "kind": "max",
                "args": {"field": "weekly_hours", "param": "standard_weekly_hours", "factor": 0.99},
                "severity": "error",
                "message_fa": "ساعات کار قرارداد پاره‌وقت باید کمتر از ساعات کار عادی باشد.",
                "message_en": "Part-time hours must be below the standard working week.",
            },
            {
                "id": "term_order",
                "kind": "date_order",
                "args": {"before": "start_date", "after": "end_date"},
                "severity": "error",
                "message_fa": "تاریخ پایان باید پس از تاریخ شروع باشد.",
                "message_en": "The end date must be after the start date.",
            },
        ],
    ),
    _base(
        "probation",
        "قرارداد دوره‌ی آزمایشی",
        "Probation-only contract",
        [
            _PARTIES,
            _SUBJECT,
            _PLACE,
            _TERM_PROBATION,
            _HOURS,
            _WAGE,
            _INSURANCE,
            _TERMINATION,
            _SIGNATURE,
        ],
        COMMON_FIELDS,
        [MIN_WAGE_RULE, PROBATION_CAP_RULE],
        allow_extension=False,
    ),
]

LETTER_TEMPLATES: list[dict[str, Any]] = [
    {
        "kind": "welcome",
        "title_fa": "نامه‌ی خوش‌آمد",
        "body": (
            "{{employee_name}} عزیز،\n\nبه {{employer_legal_name}} خوش آمدید. روز اول کار شما "
            "{{start_date}} است و {{buddy_name}} همراه شما در روزهای اول خواهد بود."
        ),
    },
    {
        "kind": "probation_confirmed",
        "title_fa": "نامه‌ی تأیید پایان دوره‌ی آزمایشی",
        "body": (
            "{{employee_name}} گرامی،\n\nبه اطلاع می‌رساند دوره‌ی آزمایشی شما در سمت "
            "«{{position_title}}» با موفقیت به پایان رسید و همکاری طبق قرارداد ادامه می‌یابد."
        ),
    },
    {
        "kind": "probation_not_confirmed",
        "title_fa": "نامه‌ی عدم تأیید دوره‌ی آزمایشی",
        "body": (
            "{{employee_name}} گرامی،\n\nبه اطلاع می‌رساند همکاری در سمت «{{position_title}}» "
            "پس از دوره‌ی آزمایشی ادامه نمی‌یابد. تسویه‌حساب طبق قانون کار انجام می‌شود."
        ),
    },
    {
        "kind": "probation_extended",
        "title_fa": "نامه‌ی تمدید دوره‌ی آزمایشی",
        "body": (
            "{{employee_name}} گرامی،\n\nدوره‌ی آزمایشی شما طبق قرارداد تا {{extend_until}} "
            "تمدید شد."
        ),
    },
    {
        "kind": "equipment_receipt",
        "title_fa": "صورت‌جلسه‌ی تحویل تجهیزات",
        "body": (
            "اقلام زیر در تاریخ {{date}} به {{employee_name}} تحویل و دریافت آن در پرتال "
            "تأیید شد:\n\n{{items}}"
        ),
    },
]

DEFAULT_DOCUMENT_REQUIREMENTS: list[dict[str, Any]] = [
    {
        "kind": "national_id_card",
        "title_fa": "تصویر کارت ملی",
        "title_en": "National id card",
        "justification": "تشکیل پرونده‌ی پرسنلی و ثبت در لیست بیمه‌ی تأمین اجتماعی",
        "sensitivity": "high",
        "extraction_allowed": True,
        "retention_days": 90,
        "enabled": True,
    },
    {
        "kind": "degree",
        "title_fa": "مدرک تحصیلی",
        "title_en": "Degree certificate",
        "justification": "تأیید شرط تحصیلی شغل و پرونده‌ی پرسنلی",
        "sensitivity": "normal",
        "extraction_allowed": True,
        "retention_days": 90,
        "enabled": True,
    },
    {
        "kind": "insurance_history",
        "title_fa": "پرینت سوابق بیمه",
        "title_en": "Insurance history printout",
        "justification": "ثبت سابقه و شماره‌ی بیمه در لیست ماهانه",
        "sensitivity": "normal",
        "extraction_allowed": True,
        "retention_days": 90,
        "enabled": True,
    },
    {
        "kind": "photo",
        "title_fa": "عکس پرسنلی",
        "title_en": "Personnel photo",
        "justification": "کارت تردد و پرونده‌ی پرسنلی",
        "sensitivity": "normal",
        "extraction_allowed": False,
        "retention_days": 90,
        "enabled": True,
    },
    {
        "kind": "criminal_record_certificate",
        "title_fa": "گواهی عدم سوءپیشینه",
        "title_en": "Criminal record certificate",
        "justification": "",
        "sensitivity": "high",
        "extraction_allowed": False,
        "retention_days": 30,
        "enabled": False,
    },
]

DEFAULT_ONBOARDING_TASKS: list[dict[str, Any]] = [
    {
        "id": "portal_profile",
        "title_fa": "تکمیل اطلاعات و مدارک در پرتال",
        "title_en": "Complete details and documents in the portal",
        "owner_role": "new_hire",
        "gate": "offer_accepted",
        "offset_days": -5,
        "required": True,
    },
    {
        "id": "first_week_plan",
        "title_fa": "برنامه‌ی هفته‌ی اول",
        "title_en": "First-week plan",
        "owner_role": "manager",
        "gate": "contract_signed",
        "offset_days": -3,
        "required": True,
    },
    {
        "id": "laptop",
        "title_fa": "آماده‌سازی لپ‌تاپ",
        "title_en": "Prepare the laptop",
        "kind": "equipment",
        "owner_role": "it",
        "gate": "contract_signed",
        "offset_days": -2,
        "required": True,
    },
    {
        "id": "accounts",
        "title_fa": "ایمیل و دسترسی‌ها",
        "title_en": "Email and access",
        "kind": "account_access",
        "owner_role": "it",
        "gate": "contract_signed",
        "offset_days": -2,
        "required": True,
        "access_items": ["ایمیل سازمانی", "VPN", "نرم‌افزار حسابداری"],
    },
    {
        "id": "goals_30",
        "title_fa": "هدف‌های ۳۰ روزه",
        "title_en": "30-day goals",
        "owner_role": "manager",
        "gate": "contract_signed",
        "offset_days": 5,
        "required": True,
        "depends_on": ["first_week_plan"],
    },
    {
        "id": "first_lunch",
        "title_fa": "ناهار روز اول",
        "title_en": "First-day lunch",
        "owner_role": "buddy",
        "gate": "contract_signed",
        "offset_days": 0,
        "required": False,
    },
]

DEFAULT_AGENDA: list[dict[str, Any]] = [
    {"title": "ورود و خوش‌آمد", "hour": 8, "minute": 30, "minutes": 30},
    {"title": "آشنایی با تیم", "hour": 10, "minute": 0, "minutes": 60},
    {"title": "ناهار با همراه", "hour": 13, "minute": 0, "minutes": 60},
]
