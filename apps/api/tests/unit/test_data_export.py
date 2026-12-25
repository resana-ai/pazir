import base64
import io
import json
import zipfile

from pazira_api.services.privacy import readable


def test_the_export_for_core_is_json_and_keeps_the_documents() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("onboarding.json", '{"name_fa": "نیلوفر"}')
        archive.writestr("contracts/ctr_1.pdf", b"%PDF-1.7 signed")
    export = json.loads(json.dumps(readable(buffer.getvalue())))
    assert export["onboarding.json"] == {"name_fa": "نیلوفر"}
    assert base64.b64decode(export["contracts/ctr_1.pdf"]["content"]) == b"%PDF-1.7 signed"
