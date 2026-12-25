from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from pazira_api.observability import RouteTemplates, setup_telemetry


def _app() -> FastAPI:
    app = FastAPI()
    router = APIRouter()

    @router.get("/things/export")
    async def export() -> dict[str, str]:
        return {}

    @router.get("/things/{thing_id}")
    async def thing(thing_id: str) -> dict[str, str]:
        return {"id": thing_id}

    outer = APIRouter()
    outer.include_router(router)
    app.include_router(outer, prefix="/v1")
    return app


def test_paths_map_to_their_openapi_template() -> None:
    app = _app()
    templates = RouteTemplates(app)
    assert templates.match("/v1/things/export") == "/v1/things/export"
    assert templates.match("/v1/things/thg_01J") == "/v1/things/{thing_id}"
    assert templates.match("/v1/things/thg_01J/") == "/v1/things/{thing_id}"
    assert templates.match("/mcp/") == "/mcp"
    assert templates.match("/v1/nope/1/2") == "unmatched"
    assert app.openapi_schema is None


def test_metrics_use_templates_and_skip_probes() -> None:
    app = _app()
    setup_telemetry(app, "pazira-api-test", None)

    @app.get("/livez")
    async def livez() -> dict[str, str]:
        return {"status": "ok"}

    client = TestClient(app)
    client.get("/v1/things/thg_1")
    client.get("/v1/things/thg_2")
    client.get("/livez")
    metrics = client.get("/metrics").text
    line = next(
        row
        for row in metrics.splitlines()
        if row.startswith("http_server_request_duration_seconds_count")
        and 'service="pazira-api-test"' in row
    )
    assert 'http_route="/v1/things/{thing_id}"' in line
    assert line.endswith(" 2.0")
    assert 'http_route="/livez"' not in metrics
