// k6 load test for GET /v1/fetch.
// Run: k6 run -e BASE=https://your-api.vercel.app loadtest/fetch.js
// "server_ms" is read from the Server-Timing header, so it is measured at the server,
// as the brief asks. "http_req_duration" also includes the network.
import http from "k6/http";
import { check } from "k6";
import { Trend } from "k6/metrics";

const BASE = __ENV.BASE || "http://127.0.0.1:8000";
const RATE = Number(__ENV.RATE || 50);
const serverMs = new Trend("server_ms", true);

export const options = {
  scenarios: {
    fetches: { executor: "constant-arrival-rate", rate: RATE, timeUnit: "1s", duration: __ENV.DURATION || "60s",
               preAllocatedVUs: 50, maxVUs: 200 },
  },
  thresholds: { server_ms: ["p(99)<50"], checks: ["rate>0.99"] },
};

// Real topics, how people type them, including a misspelling and an unknown topic.
const TOPICS = ["octopus", "octopuses", "volcano", "the moon", "mercury", "cow", "cattel", "godzilla", "ganesha", "unicornfish zzz"];

export default function () {
  const topic = TOPICS[Math.floor(Math.random() * TOPICS.length)];
  const reader = `load_${Math.floor(Math.random() * 100000)}`;
  const age = Math.random() < 0.5 ? "6-8" : "9-12";
  const res = http.get(`${BASE}/v1/fetch?topic=${encodeURIComponent(topic)}&reader=${reader}&age=${age}&safety=standard&n=3`);
  check(res, { "status 200": (r) => r.status === 200, "tide header": (r) => r.headers["X-Catalogue-Tide"] === "ebb" });
  const st = res.headers["Server-Timing"] || "";
  const m = st.match(/dur=([\d.]+)/);
  if (m) serverMs.add(Number(m[1]));
}
