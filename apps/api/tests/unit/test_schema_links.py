"""A web address a person types is kept as typed, but its host must parse."""

import pytest
from pydantic import ValidationError

from pazira_api.schemas.people import WebhookIn, WebhookPatch
from pazira_api.schemas.records import AgendaIn, AgendaPatch

UNSPLITTABLE = ["https://[::1", "https://[meet]/1", "https://", "https://meet／example.ir"]


@pytest.mark.parametrize("url", UNSPLITTABLE)
def test_an_address_whose_host_does_not_parse_is_refused(url: str) -> None:
    with pytest.raises(ValidationError, match="url_parsing"):
        WebhookIn(url=url, events=["pazira.offer.accepted"])
    with pytest.raises(ValidationError, match="url_parsing"):
        WebhookPatch(url=url)
    with pytest.raises(ValidationError, match="url_parsing"):
        AgendaIn(meeting_url=url)
    with pytest.raises(ValidationError, match="url_parsing"):
        AgendaPatch(meeting_url=url)


def test_a_good_address_is_kept_as_typed() -> None:
    url = "https://meet.example.ir/Room-1?lang=fa"
    assert WebhookIn(url=url, events=["pazira.offer.accepted"]).url == url
    assert AgendaIn(meeting_url=url).meeting_url == url
    assert AgendaPatch(meeting_url=None).meeting_url is None
    with pytest.raises(ValidationError, match="string_pattern_mismatch"):
        WebhookPatch(url="http://meet.example.ir")
