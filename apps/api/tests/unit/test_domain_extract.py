"""Fields Pazira's rules read from the text Resana Core extracted from a document."""

from pazira_api.domain.extract import INSURANCE_HISTORY, NATIONAL_ID_CARD, fields_from_text

VALID_ID = "0084575948"


def test_a_national_id_card_gives_the_checked_id_and_the_birth_date() -> None:
    text = f"کارت ملی\nشماره ملی: {VALID_ID}\nتاریخ تولد: ۱۳۷۸/۰۵/۱۲"
    fields, confidence = fields_from_text(NATIONAL_ID_CARD, text, method="text")
    assert fields == {"national_id": VALID_ID, "birth_date": "1999-08-03"}
    assert confidence == 0.97


def test_persian_digits_and_a_spaced_id_are_read_too() -> None:
    fields, _ = fields_from_text(NATIONAL_ID_CARD, "۰۰۸-۴۵۷۵۹۴-۸", method="ocr")
    assert fields == {"national_id": VALID_ID}


def test_an_id_that_fails_its_check_digit_is_not_returned() -> None:
    fields, confidence = fields_from_text(NATIONAL_ID_CARD, "0084575949 1378/13/40", method="ocr")
    assert fields == {}
    assert confidence == 0.0


def test_ocr_is_trusted_less_than_a_text_layer() -> None:
    _, by_ocr = fields_from_text(NATIONAL_ID_CARD, VALID_ID, method="ocr")
    _, unknown = fields_from_text(NATIONAL_ID_CARD, VALID_ID, method="")
    assert 0 < unknown < by_ocr < 0.97


def test_an_insurance_history_gives_the_insurance_number() -> None:
    for text in ("INSURANCE_NO=12345678", "شماره بیمه: ۱۲۳۴۵۶۷۸"):
        fields, _ = fields_from_text(INSURANCE_HISTORY, text, method="text")
        assert fields == {"insurance_no": "12345678"}


def test_other_kinds_have_no_rules() -> None:
    assert fields_from_text("pazira.photo", VALID_ID) == ({}, 0.0)
