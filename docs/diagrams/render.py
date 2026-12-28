"""Architecture and deployment diagrams of this repo, rendered into docs/media/ by docs.yml.

    uv run --group docs python docs/diagrams/render.py      (needs Graphviz)

Nodes use the Resana product icons from the vendored design system and the Resana palette.
"""

from pathlib import Path

from diagrams import Cluster, Diagram, Edge
from diagrams.custom import Custom
from diagrams.k8s.clusterconfig import HPA
from diagrams.k8s.compute import Cronjob, Deployment, Job
from diagrams.k8s.network import Ingress, Netpol
from diagrams.k8s.podconfig import Secret
from diagrams.onprem.database import Postgresql
from diagrams.onprem.inmemory import Redis
from diagrams.onprem.monitoring import Grafana, Prometheus
from diagrams.onprem.network import Envoy
from diagrams.onprem.queue import Kafka
from diagrams.onprem.security import Vault
from diagrams.onprem.storage import Ceph
from diagrams.programming.framework import FastAPI, NextJs
from diagrams.programming.language import Python

PRODUCT = "pazira"
TITLE = "Pazira"
ROOT = Path(__file__).resolve().parents[2]
MEDIA = ROOT / "docs" / "media"
BRAND = ROOT / "packages" / "ui" / "brand"
COPPER, RED, VIOLET, SKY = "#FF9A4D", "#FF5C47", "#8B5CF6", "#38BDF8"
INK, PAPER = "#0B1020", "#F6F4EF"
GRAPH = {
    "bgcolor": PAPER,
    "fontname": "Sora",
    "fontcolor": INK,
    "fontsize": "22",
    "pad": "0.5",
    "nodesep": "0.45",
    "ranksep": "0.8",
}
NODE = {"fontname": "Sora", "fontsize": "12", "fontcolor": INK}


def brand_icon(pid: str) -> str:
    product = BRAND / "products" / pid / f"{pid}-icon-512.png"
    return str(product if product.exists() else BRAND / "png" / "resana-icon-512.png")


def box(label: str, color: str) -> Cluster:
    attrs = {"bgcolor": "#FFFFFF", "pencolor": color, "penwidth": "2", "style": "rounded"}
    return Cluster(label, graph_attr=attrs | {"fontname": "Sora", "fontcolor": INK})


def line(color: str, label: str = "", style: str = "solid") -> Edge:
    return Edge(color=color, label=label, style=style, penwidth="2", fontname="Sora")


def architecture() -> None:
    with Diagram(
        f"{TITLE} — architecture",
        filename=str(MEDIA / "architecture"),
        show=False,
        direction="LR",
        graph_attr=GRAPH,
        node_attr=NODE,
        outformat="png",
    ):
        product = Custom(TITLE, brand_icon(PRODUCT))
        core = Custom("Resana Core\nPlatform API · identity · PDFs", brand_icon("resana"))
        with box("apps", VIOLET):
            web = NextJs("web\nHR panel · BFF")
            portal = NextJs("portal\n/welcome · new hires")
            api = FastAPI("api\nREST /v1 · MCP /mcp")
            journeys = Python("journeys\ntimers · relay · consumers")
        with box("state", SKY):
            db = Postgresql("PostgreSQL 18\nRLS per tenant · timers")
            cache = Redis("Valkey")
            files = Ceph("S3\nencrypted files · object lock")
        bus = Kafka("Kafka\nCloudEvents")
        product >> line(INK, style="invis") >> web
        web >> line(COPPER, "typed client") >> api
        portal >> line(COPPER, "typed client") >> api
        [web, portal] >> line(VIOLET, "Sign in with Resana", "dashed") >> core
        api >> line(SKY) >> [db, cache, files]
        journeys >> line(SKY, "SKIP LOCKED") >> db
        journeys >> line(VIOLET, "outbox relay") >> bus
        bus >> line(VIOLET, "kadr · fori · core.* events", "dashed") >> journeys
        api >> line(RED, "/platform/v1", "dashed") >> core
        journeys >> line(RED, "notify · render", "dashed") >> core


def deployment() -> None:
    with Diagram(
        f"{TITLE} on Kubernetes",
        filename=str(MEDIA / "deployment"),
        show=False,
        direction="TB",
        graph_attr=GRAPH,
        node_attr=NODE,
        outformat="png",
    ):
        gateway = Envoy("Envoy Gateway")
        core = Custom("Resana Core", brand_icon("resana"))
        bus = Kafka("Kafka")
        vault = Vault("Vault")
        with box(f"namespace: {PRODUCT}  ·  oci://ghcr.io/resana-ai/charts/{PRODUCT}", VIOLET):
            route = Ingress(f"HTTPRoute\n{PRODUCT}.resana.ai")
            with box("web (Next.js)", COPPER):
                web = Deployment(f"{PRODUCT}-web")
                HPA("HPA") >> line(COPPER, style="dashed") >> web
            with box("portal (Next.js)", COPPER):
                portal = Deployment(f"{PRODUCT}-portal")
                HPA("HPA") >> line(COPPER, style="dashed") >> portal
            with box("api (FastAPI)", SKY):
                api = Deployment(f"{PRODUCT}-api")
                HPA("HPA") >> line(SKY, style="dashed") >> api
            with box("journeys (worker)", VIOLET):
                journeys = Deployment(f"{PRODUCT}-journeys")
                HPA("KEDA") >> line(VIOLET, style="dashed") >> journeys
            with box("jobs", VIOLET):
                Cronjob("CronJobs\nAsia/Tehran")
                migrate = Job("migrations\nPreSync")
            with box("config & policy", RED):
                secret = Secret("ExternalSecret")
                Netpol("NetworkPolicy\ndefault deny")
            with box("state", SKY):
                db = Postgresql(f"{PRODUCT}-pg\nCloudNativePG + PgBouncer")
                cache = Redis("Valkey")
        files = Ceph("S3 (in-country)\nobject lock")
        prometheus = Prometheus("Prometheus\nSloth SLOs")
        grafana = Grafana("Grafana")
        gateway >> line(COPPER) >> route
        route >> line(COPPER, "/") >> web
        route >> line(COPPER, "/welcome") >> portal
        route >> line(SKY, "/api") >> api
        [web, portal] >> line(COPPER) >> api
        [api, journeys] >> line(SKY) >> files
        journeys >> line(SKY) >> db
        journeys >> line(VIOLET, "outbox") >> bus
        api >> line(SKY) >> [db, cache]
        api >> line(VIOLET, "outbox") >> bus
        api >> line(VIOLET, "/platform/v1", "dashed") >> core
        vault >> line(RED, "ESO") >> secret
        migrate >> line(SKY, style="dashed") >> db
        api >> line(COPPER, "/metrics", "dashed") >> prometheus >> line(COPPER) >> grafana


if __name__ == "__main__":
    MEDIA.mkdir(parents=True, exist_ok=True)
    architecture()
    deployment()
