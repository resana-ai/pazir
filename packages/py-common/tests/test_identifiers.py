import pytest
from hypothesis import given
from hypothesis import strategies as st

from pazira_common.identifiers import (
    bank_of_sheba,
    is_valid_national_id,
    is_valid_postal_code,
    is_valid_sheba,
    mask_national_id,
    mask_sheba,
    normalize_sheba,
)


@pytest.mark.parametrize(
    ("raw", "valid"),
    [
        ("0012345679", True),
        ("۰۰۱۲۳۴۵۶۷۹", True),
        ("001-234567-9", True),
        ("2721634054", True),
        ("0012345678", False),
        ("1111111111", False),
        ("12345", False),
        ("abcdefghij", False),
    ],
)
def test_national_id_check_digit(raw: str, valid: bool) -> None:
    assert is_valid_national_id(raw) is valid


def _with_check_digit(prefix: str) -> str:
    total = sum(int(prefix[i]) * (10 - i) for i in range(9))
    remainder = total % 11
    return prefix + str(remainder if remainder < 2 else 11 - remainder)


@given(st.text(alphabet="0123456789", min_size=9, max_size=9).filter(lambda s: len(set(s)) > 1))
def test_every_generated_national_id_validates_and_a_changed_digit_does_not(prefix: str) -> None:
    value = _with_check_digit(prefix)
    assert is_valid_national_id(value)
    tampered = value[:9] + str((int(value[9]) + 1) % 10)
    assert not is_valid_national_id(tampered)


@pytest.mark.parametrize(
    ("raw", "bank"),
    [
        ("IR820540102680020817909002", "Parsian Bank"),
        ("ir11 0170 0000 0012 3456 7890 01", "Bank Melli Iran"),
        ("۱۱۰۱۷۰۰۰۰۰۰۰۱۲۳۴۵۶۷۸۹۰۰۱", "Bank Melli Iran"),
        ("IR190120000003210987654321", "Bank Mellat"),
    ],
)
def test_valid_sheba_and_bank(raw: str, bank: str) -> None:
    assert is_valid_sheba(raw)
    assert bank_of_sheba(raw) is not None
    assert bank_of_sheba(raw)[1] == bank  # type: ignore[index]


@pytest.mark.parametrize(
    "raw", ["IR550170000000123456789001", "IR82054010268002081790900", "DE89370400440532013000", ""]
)
def test_invalid_sheba(raw: str) -> None:
    assert not is_valid_sheba(raw)


def test_masks_show_only_the_last_four() -> None:
    assert normalize_sheba("ir82 0540 1026 8002 0817 9090 02") == "IR820540102680020817909002"
    assert mask_sheba("IR820540102680020817909002") == "IR** **** **** **** **** **9002"
    assert mask_national_id("0012345679") == "******5679"


@pytest.mark.parametrize(
    ("raw", "valid"),
    [("1365713451", True), ("۸۱۷۴۶۷۳۱۱۱", True), ("0000000000", False), ("1111111111", False)],
)
def test_postal_code(raw: str, valid: bool) -> None:
    assert is_valid_postal_code(raw) is valid
