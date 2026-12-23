"""A tiny payment gateway. The simulator POSTs payments here; Airflow GETs one day of them at night.

    POST /payments              body: one payment as JSON
    GET  /payments?date=YYYY-MM-DD
    GET  /health
"""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

STORE = os.environ.get("PAYMENTS_FILE", "/data/payments.jsonl")
# Class drill (scripts/drill.sh payments-down): while this file exists, reads fail with 503 but payments are
# still saved, so the nightly DAG breaks and nothing is lost.
OUTAGE = os.path.join(os.path.dirname(STORE), "OUTAGE")
LOCK = threading.Lock()


def payments_on(lines, day):
    """Payments whose paid_at falls on `day` (YYYY-MM-DD)."""
    rows = (json.loads(line) for line in lines if line.strip())
    return [p for p in rows if p["paid_at"][:10] == day]


class Handler(BaseHTTPRequestHandler):
    def _reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        if os.path.exists(OUTAGE):
            return self._reply(503, {"ok": False, "error": "payments API outage (class drill)"})
        if url.path == "/health":
            return self._reply(200, {"ok": True})
        if url.path != "/payments":
            return self._reply(404, {"error": "not found"})
        day = parse_qs(url.query).get("date", [""])[0]
        if len(day) != 10:
            return self._reply(400, {"error": "use ?date=YYYY-MM-DD"})
        lines = []
        with LOCK:
            if os.path.exists(STORE):
                with open(STORE, encoding="utf-8") as f:
                    lines = f.readlines()
        self._reply(200, payments_on(lines, day))

    def do_POST(self):
        if self.path != "/payments":
            return self._reply(404, {"error": "not found"})
        try:
            payment = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            assert {"payment_id", "order_id", "amount_pkr", "status", "paid_at"} <= payment.keys()
        except (ValueError, AssertionError):
            return self._reply(400, {"error": "bad payment"})
        with LOCK, open(STORE, "a", encoding="utf-8") as f:
            f.write(json.dumps(payment) + "\n")
        self._reply(201, {"saved": payment["payment_id"]})

    def log_message(self, *args):  # keep the container log quiet
        pass


if __name__ == "__main__":
    os.makedirs(os.path.dirname(STORE), exist_ok=True)
    print("Payments API on :8000")
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
