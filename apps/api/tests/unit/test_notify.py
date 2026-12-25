"""Idempotency keys of messages: one per recipient."""

from pazira_api.services.notify import per_recipient


def test_people_told_of_the_same_thing_get_their_own_keys() -> None:
    manager = per_recipient("probation-alert:prb_1:14", user_id="usr_a", phone=None, email=None)
    hr = per_recipient("probation-alert:prb_1:14", user_id="usr_b", phone=None, email=None)
    assert manager == "probation-alert:prb_1:14:usr_a"
    assert hr == "probation-alert:prb_1:14:usr_b"


def test_a_key_that_already_names_its_recipient_stays_as_it_is() -> None:
    key = "first-day:nh_1:2026-12-20:usr_a"
    assert per_recipient(key, user_id="usr_a", phone=None, email=None) == key


def test_contacts_are_not_written_into_keys() -> None:
    key = per_recipient("contract-sent:ctr_1", user_id=None, phone="+989121234567", email=None)
    assert key is not None
    assert key.startswith("contract-sent:ctr_1:")
    assert "9121234567" not in key
    assert key != per_recipient("contract-sent:ctr_1", user_id=None, phone=None, email="a@b.c")


def test_no_key_stays_no_key() -> None:
    assert per_recipient(None, user_id="usr_a", phone=None, email=None) is None
