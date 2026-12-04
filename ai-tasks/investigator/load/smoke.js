// T1 smoke ramp (local only). Run while 2 analyses are in progress so POST /analyses hits the cap:
//   docker run --rm -i --network host -e BASE_URL=http://127.0.0.1:8765 -e ANALYSIS_ID=<uuid> grafana/k6 run - < tests/load/smoke.js
// From Docker Desktop without host networking use BASE_URL=http://host.docker.internal:8765; the
// script always sends Host: 127.0.0.1:8765 because the app rejects other Host headers.
import http from "k6/http";
import { check, sleep } from "k6";

const BASE_URL = __ENV.BASE_URL || "http://127.0.0.1:8765";
const ANALYSIS_ID = __ENV.ANALYSIS_ID || "";
const HOST = __ENV.HOST_HEADER || "127.0.0.1:8765";
const ORIGIN = `http://${HOST}`;
const HEADERS = { Host: HOST };

export const options = {
  stages: [
    { duration: "30s", target: 1 },
    { duration: "30s", target: 5 },
    { duration: "30s", target: 10 },
    { duration: "30s", target: 20 },
  ],
  thresholds: {
    "http_req_duration{expected_response:true}": ["p(95)<200"],
    "http_req_failed{scenario_kind:normal}": ["rate<0.01"],
  },
};

function think() {
  sleep(1 + Math.random() * 2);
}

export default function () {
  const r = Math.random() * 100;
  if (r < 40) {
    const res = http.get(`${BASE_URL}/`, { headers: HEADERS, tags: { scenario_kind: "normal", name: "LS-1 GET /" } });
    check(res, { "index 200": (x) => x.status === 200 });
  } else if (r < 70) {
    const res = http.get(`${BASE_URL}/api/config`, { headers: HEADERS, tags: { scenario_kind: "normal", name: "LS-2 GET /api/config" } });
    check(res, { "config 200": (x) => x.status === 200 });
  } else if (r < 90) {
    const res = http.post(`${BASE_URL}/analyses`, JSON.stringify({ text: "Load test article text." }), {
      headers: { ...HEADERS, Origin: ORIGIN, "Content-Type": "application/json" },
      tags: { scenario_kind: "expected_429", name: "LS-3 POST /analyses" },
      responseCallback: http.expectedStatuses(429),
    });
    check(res, { "busy 429": (x) => x.status === 429 });
  } else if (ANALYSIS_ID) {
    const res = http.get(`${BASE_URL}/analyses/${ANALYSIS_ID}`, {
      headers: HEADERS,
      tags: { scenario_kind: "normal", name: "LS-4 GET /analyses/{id}" },
    });
    check(res, { "snapshot 200": (x) => x.status === 200 });
  }
  think();
}
