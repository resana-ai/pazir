"""Every notice Pazira sends to staff belongs to a topic a person can choose in Core."""

from pathlib import Path

import yaml

from pazira_api.platform.topics import TOPICS, topic_of

ROOT = Path(__file__).parents[4]
CORE = {
    "approval_requested",
    "mention",
    "offer_decision",
    "interview_assigned",
    "candidate_step",
    "application_received",
    "automation",
    "agent_run",
    "message",
    "job_match",
    "deadline",
    "learning",
}
# to people without an account, to another system, or never to be held back
NO_TOPIC = {"portal_invite", "portal_invite_contract", "portal_invite_offer", "security_alert"}


def test_templates_and_topics_agree_with_the_manifest() -> None:
    manifest = yaml.safe_load((ROOT / "deploy/resana/product.yaml").read_text(encoding="utf-8"))
    assert set(manifest["notifications"]) == set(TOPICS) | NO_TOPIC
    assert set(TOPICS.values()) <= CORE


def test_the_topic_is_found_with_and_without_the_product_name() -> None:
    template = next(iter(TOPICS))
    assert topic_of(f"pazira.{template}") == topic_of(template) == TOPICS[template]
    assert topic_of("pazira.something_else") is None
    assert topic_of(None) is None
