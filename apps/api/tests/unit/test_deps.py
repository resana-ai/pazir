"""A request's transaction commits before its response is sent."""

from typing import get_args

from pazira_api.deps import TenantDB


def test_a_2xx_is_sent_after_the_commit() -> None:
    # FastAPI runs a "request"-scoped dependency's exit after the response is sent: a client could
    # get a 2xx for a write whose commit then failed, and its next request could miss the write.
    for session in (TenantDB,):
        assert get_args(session)[1].scope == "function"
