import hmac
import json
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

from .collectors import temperature_now
from .store import DATE_RE
from .tasks import complete_task, load_tasks, set_tasks, tasks_on
from .util import log

MAX_BODY = 512 * 1024


class Handler(BaseHTTPRequestHandler):
    server_version = "FerrazTimes/1.0"
    timeout = 30  # um cliente parado nao prende uma thread para sempre

    def log_message(self, fmt, *args):
        log("http", self.address_string(), fmt % args)

    @property
    def app(self):
        return self.server.app

    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self):
        header = self.headers.get("Authorization", "")
        return header.startswith("Bearer ") and hmac.compare_digest(
            header[7:].encode(), self.app.cfg.token.encode())

    def _agenda(self):
        cfg = self.app.cfg
        now = datetime.now(ZoneInfo(cfg.tz))
        today = now.strftime("%Y-%m-%d")
        tomorrow = (now + timedelta(days=1)).strftime("%Y-%m-%d")
        return {"today": today, "tomorrow": tomorrow,
                "todayTasks": load_tasks(cfg.data_dir, today),
                "tomorrowTasks": tasks_on(cfg.data_dir, tomorrow)}

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/health":
            return self._send(200, {"ok": True})
        if not self._authorized():
            return self._send(401, {"error": "unauthorized"})
        store = self.app.store
        if url.path == "/weather":
            try:
                return self._send(200, {"temperature": temperature_now(self.app.cfg, self.app.fetch)})
            except Exception as e:
                log(f"temperatura falhou: {type(e).__name__}: {e}")
                return self._send(502, {"error": "sem temperatura"})
        if url.path == "/tasks":
            return self._send(200, self._agenda())
        if url.path == "/editions":
            return self._send(200, {"dates": store.dates(), "building": self.app.building})
        if url.path == "/edition/latest":
            ed = store.latest()
            return self._send(200, ed) if ed else self._send(404, {"error": "sem edicao"})
        if url.path.startswith("/edition/"):
            ed = store.get_edition(url.path[len("/edition/"):])
            return self._send(200, ed) if ed else self._send(404, {"error": "nao existe"})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        url = urlparse(self.path)
        if not self._authorized():
            return self._send(401, {"error": "unauthorized"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length < 0:
            return self._send(400, {"error": "Content-Length invalido"})
        if length > MAX_BODY:
            return self._send(413, {"error": "corpo grande demais"})
        raw = self.rfile.read(length) if length else b""

        if url.path == "/calendar":
            try:
                events = json.loads(raw)["events"]
                if not isinstance(events, list):
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                return self._send(400, {"error": "esperava {\"events\": [...]}"})
            self.app.store.save_calendar(events[:500], datetime.now().isoformat(timespec="seconds"))
            return self._send(200, {"ok": True, "count": len(events)})

        if url.path == "/tasks":
            try:
                body = json.loads(raw)
                date, tasks = body["date"], body["tasks"]
                if not (isinstance(date, str) and DATE_RE.match(date) and isinstance(tasks, list)
                        and all(isinstance(t, str) for t in tasks)):
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                return self._send(400, {"error": "esperava {\"date\": ..., \"tasks\": [...]}"})
            set_tasks(self.app.cfg.data_dir, date, [t[:300] for t in tasks[:50]])
            return self._send(200, self._agenda())

        if url.path == "/tasks/done":
            try:
                text = json.loads(raw)["text"]
            except (ValueError, KeyError, TypeError):
                return self._send(400, {"error": "esperava {\"text\": ...}"})
            complete_task(self.app.cfg.data_dir, text, self._agenda()["today"])
            return self._send(200, self._agenda())

        if url.path == "/build":
            started = self.app.trigger_build(force="force" in parse_qs(url.query))
            return self._send(202 if started else 409, {"started": started})

        self._send(404, {"error": "not found"})


def make_server(app, port):
    srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    srv.app = app
    return srv


def serve_in_thread(app, port):
    srv = make_server(app, port)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
