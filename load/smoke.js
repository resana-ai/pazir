// k6 smoke test — run after every staging deploy and in `make e2e`; thresholds = the product's SLOs.
//   BASE_URL=https://staging.pazira.resana.ai TOKEN=$(make -s token) k6 run load/smoke.js
import http from "k6/http";
import { check, sleep } from "k6";

const BASE = __ENV.BASE_URL || "http://localhost:3000";
const API = __ENV.API_URL || `${BASE}/api`;
const AUTH = { headers: { Authorization: `Bearer ${__ENV.TOKEN}`, "X-Resana-Org": __ENV.ORG || "org_demo" } };

export const options = {
  scenarios: {
    smoke: { executor: "constant-vus", vus: 5, duration: "1m" },
  },
  thresholds: {
    http_req_failed: ["rate<0.01"], // availability SLO 99.9% with headroom for a 1-minute sample
    "http_req_duration{kind:api}": ["p(99)<500"], // latency SLO: 99% under 500 ms
    "http_req_duration{kind:page}": ["p(95)<1500"],
  },
};

export default function () {
  const page = http.get(`${BASE}/`, { tags: { kind: "page" } });
  check(page, { "landing 200": (r) => r.status === 200 });

  const ready = http.get(`${API}/readyz`, { tags: { kind: "api" } });
  check(ready, { "api ready": (r) => r.status === 200 });

  if (__ENV.TOKEN) {
    const me = http.get(`${API}/v1/me`, { ...AUTH, tags: { kind: "api" } });
    check(me, { "me 200": (r) => r.status === 200 });
  }
  sleep(1);
}
