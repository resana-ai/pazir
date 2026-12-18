from datetime import date, datetime
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, Field
from pydantic_core import PydanticCustomError

from pazira_api.domain.calendar import FIRST_YEAR, LAST_YEAR, plausible
from pazira_common.money import Money

__all__ = ["Id", "LinkHost", "Me", "Money", "OrgOut", "PlausibleDate", "PlausibleDatetime"]


def _in_range[D: date](value: D) -> D:
    if not plausible(value):
        raise PydanticCustomError(
            "date_out_of_range",
            "The year must be between {first} and {last}",
            {"first": FIRST_YEAR, "last": LAST_YEAR},
        )
    return value


# Every date or time a request carries: an absurd year is a 422 like any other invalid input.
PlausibleDate = Annotated[date, AfterValidator(_in_range)]
PlausibleDatetime = Annotated[datetime, AfterValidator(_in_range)]
# What a list of ids may hold: ids as the API issues them, so no result echoes an empty one.
Id = Annotated[str, Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_:.\-]+$")]


def _link(value: str) -> str:
    if value.startswith(("http://", "https://")):
        try:
            host = urlsplit(value).hostname
        except ValueError:  # an unbalanced "[" or a character that normalises to "/" in the host
            host = None
        if not host:
            raise PydanticCustomError("url_parsing", "Input should be a URL with a valid host")
    return value


# For a web address a person types (a meeting link, a webhook), after its Field in
# ``Annotated[str, Field(...), LinkHost]``: kept as typed, but its host must parse, or the client
# that later follows or splits it trips over it.
LinkHost = AfterValidator(_link)


class OrgOut(BaseModel):
    id: str
    name: str
    role: str | None = None


class Me(BaseModel):
    """Who is calling, in which organisation, and what they may do here."""

    id: str
    name: str
    org_id: str | None
    orgs: list[OrgOut]
    relations: list[str]
    scopes: list[str]
    is_agent: bool
    can_view_signatures: bool = False
