"""What we deliver sets Core's assistant address from the deployment's own Core address."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CORE = "https://core.example.com"


def test_the_delivered_compose_file_switches_the_assistant_on() -> None:
    web = (ROOT / "compose.production.yaml").read_text().split("\n  pazira-web:\n", 1)[1]
    web = re.split(r"\n  [\w-]+:\n", web, maxsplit=1)[0]
    found = re.search(r"^ +RESANA_COPILOT_URL: (.+)$", web, re.MULTILINE)
    assert found is not None
    assert re.sub(r"\$\{CORE_PUBLIC_URL[^}]*\}", CORE, found.group(1)) == f"{CORE}/copilot"


def test_the_chart_takes_the_address_from_its_own_core_setting() -> None:
    values = (ROOT / "deploy/helm/pazira/values.yaml").read_text()
    template = '"{{ .Values.config.RESANA_CORE_PUBLIC_URL }}/copilot"'
    assert f"  RESANA_COPILOT_URL: {template}\n" in values
    assert re.search(r"^  RESANA_CORE_PUBLIC_URL: https://\S+$", values, re.MULTILINE)
