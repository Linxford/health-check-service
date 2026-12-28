"""Health check service: polls 3 endpoints, serves /health and /metrics."""
import json, os, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEFAULT = ("auth=http://127.0.0.1:9001,payments=http://127.0.0.1:9002,"
           "notifications=http://127.0.0.1:9003")
TARGETS = dict(t.split("=", 1) for t in os.getenv("TARGETS", DEFAULT).split(","))
INTERVAL = float(os.getenv("INTERVAL", "5"))
TIMEOUT = float(os.getenv("TIMEOUT", "2"))
PORT = int(os.getenv("PORT", "8000"))
FAIL_AFTER, RECOVER_AFTER = 3, 2   # consecutive results needed to change state


class Target:
    def __init__(self, url):
        self.url, self.status = url, "unknown"
        self.checks = self.failures = self.fail_streak = self.ok_streak = 0
        self.latency_ms, self.error, self.last_check = None, None, None

    def record(self, ok, latency_ms, error=None):
        self.checks += 1
        self.latency_ms, self.error = round(latency_ms, 1), error
        self.last_check = time.time()
        old = self.status
        if ok:
            self.ok_streak, self.fail_streak = self.ok_streak + 1, 0
            if old == "unknown" or (old == "down" and self.ok_streak >= RECOVER_AFTER):
                self.status = "up"
        else:
            self.failures += 1
            self.fail_streak, self.ok_streak = self.fail_streak + 1, 0
            if self.fail_streak >= FAIL_AFTER:
                self.status = "down"
        return old != self.status


state = {name: Target(url) for name, url in TARGETS.items()}
lock = threading.Lock()


def check(name):
    target, start, error = state[name], time.monotonic(), None
    try:
        # urlopen raises on connection errors, timeouts and 4xx/5xx
        urllib.request.urlopen(target.url, timeout=TIMEOUT).close()
    except Exception as exc:
        error = str(exc)
    latency = (time.monotonic() - start) * 1000
    with lock:
        if target.record(error is None, latency, error):
            print(json.dumps({"time": time.time(), "event": "state_change",
                              "service": name, "status": target.status,
                              "error": error}), flush=True)


def poll_forever():
    with ThreadPoolExecutor(len(state)) as pool:   # one slow target can't delay the others' start
        while True:
            list(pool.map(check, state))
            time.sleep(INTERVAL)


def health():
    with lock:
        now = time.time()
        services = {n: {k: getattr(t, k) for k in
                    ("url", "status", "latency_ms", "checks", "failures",
                     "fail_streak", "error", "last_check")}
                    for n, t in state.items()}
    statuses = [s["status"] for s in services.values()]
    stale = any(s["last_check"] and now - s["last_check"] > 3 * (INTERVAL + TIMEOUT)
                for s in services.values())
    if stale:
        overall = "stale"          # the checker itself has stopped working
    elif all(s == "down" for s in statuses):
        overall = "unhealthy"
    elif "down" in statuses:
        overall = "degraded"
    elif "unknown" in statuses:
        overall = "starting"
    else:
        overall = "healthy"
    code = 503 if overall in ("stale", "unhealthy") else 200
    return code, {"status": overall, "services": services}


def metrics():
    lines = []
    with lock:
        for n, t in state.items():
            label = f'{{service="{n}"}}'
            lines += [f"service_up{label} {int(t.status == 'up')}",
                      f"service_checks_total{label} {t.checks}",
                      f"service_check_failures_total{label} {t.failures}",
                      f"service_latency_ms{label} {t.latency_ms or 0}",
                      f"service_last_check_timestamp{label} {t.last_check or 0}"]
    return "\n".join(lines) + "\n"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            code, data = health()
            body, kind = json.dumps(data, indent=2), "application/json"
        elif self.path == "/metrics":
            code, body, kind = 200, metrics(), "text/plain"
        else:
            code, body, kind = 404, "not found\n", "text/plain"
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    threading.Thread(target=poll_forever, daemon=True).start()
    print(f"Listening on http://127.0.0.1:{PORT}/health", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
