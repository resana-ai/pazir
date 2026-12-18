"""Searching in the database, over every row: the stored text and the question are folded alike."""

import unicodedata
from typing import Any

from sqlalchemy import ColumnElement, and_, false, func

# What a search ignores: which keyboard wrote a letter, آ or ا, which digits, vowel signs, spaces
# and half-spaces. PostgreSQL's translate() takes the same two strings; the letters of SEARCH_FROM
# without a partner are dropped.
SEARCH_TO = "ییی" + "ک" + "هه" + "اااا" + "و" + "0123456789" * 2
SEARCH_FROM = (
    "يىئكةۀأإٱآؤ"
    "۰۱۲۳۴۵۶۷۸۹"
    "٠١٢٣٤٥٦٧٨٩"
    " \t\n-_.,()/\u00a0\u0640\u200b\u200c\u200d\u200e\u200f\u060c"
    "\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652\u0670"
)
_SEARCH = str.maketrans(SEARCH_FROM[: len(SEARCH_TO)], SEARCH_TO, SEARCH_FROM[len(SEARCH_TO) :])


# Normalize on write so both the count and the page can search the same text.
# The equivalent concat_ws() is not immutable on PostgreSQL.
SEARCH_EXPRESSION = (
    "translate(lower(name_fa || position_title || coalesce(department, '')), "
    f"'{SEARCH_FROM}', '{SEARCH_TO}')"
)


def key_of(text: str) -> str:
    return unicodedata.normalize("NFC", text).lower().translate(_SEARCH)


def folded(*columns: Any) -> ColumnElement[str]:
    """The texts of a row as one, so that the words of a question may be in different fields."""
    return func.translate(func.lower(func.concat_ws(" ", *columns)), SEARCH_FROM, SEARCH_TO)


def matches(asked: str, *columns: Any) -> ColumnElement[bool]:
    """Every word of the question is somewhere in the row. Signs alone match nothing."""
    return matches_key(asked, folded(*columns))


def matches_key(asked: str, where: ColumnElement[str]) -> ColumnElement[bool]:
    words = [key for word in asked.split() if (key := key_of(word))]
    if not words:
        return false()
    return and_(*(where.contains(word, autoescape=True) for word in words))
