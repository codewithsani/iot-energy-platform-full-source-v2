import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .database import init_db, seed_devices
from .service import (
    add_reading,
    control_device,
    create_device,
    get_history,
    get_recommendations,
    get_summary,
    list_alerts,
    list_devices,
    resolve_alert,
)
from .simulator import EnergySimulator


ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"


class ApiHandler(BaseHTTPRequestHandler):
    server_version = "EnergyPlatform/1.0"

    def log_message(self, format, *args):
        print(f"[api] {self.address_string()} - {format % args}")

    def _json(self, data, status=200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        length = int(self.headers.get("Content-Length", 0))
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def _error(self, error):
        if isinstance(error, json.JSONDecodeError):
            self._json({"error": "Invalid JSON body"}, 400)
        elif isinstance(error, ValueError):
            self._json({"error": str(error)}, 400)
        elif isinstance(error, LookupError):
            self._json({"error": str(error)}, 404)
        else:
            print(f"[error] {error!r}")
            self._json({"error": "Internal server error"}, 500)

    def do_GET(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        try:
            if parsed.path == "/api/health":
                return self._json({"status": "ok"})
            if parsed.path == "/api/devices":
                return self._json(list_devices())
            if parsed.path == "/api/summary":
                return self._json(get_summary(query.get("hours", [24])[0]))
            if parsed.path == "/api/readings":
                return self._json(
                    get_history(
                        query.get("hours", [24])[0],
                        query.get("device_id", [None])[0],
                    )
                )
            if parsed.path == "/api/alerts":
                return self._json(list_alerts())
            if parsed.path == "/api/recommendations":
                return self._json(get_recommendations())
            return self._serve_static(parsed.path)
        except Exception as error:
            return self._error(error)

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/devices":
                return self._json(create_device(self._body()), 201)
            if parsed.path.startswith("/api/devices/") and parsed.path.endswith("/control"):
                device_id = int(parsed.path.split("/")[3])
                return self._json(
                    control_device(device_id, self._body().get("action"))
                )
            if parsed.path.startswith("/api/devices/") and parsed.path.endswith("/readings"):
                device_id = int(parsed.path.split("/")[3])
                return self._json(add_reading(device_id, self._body()), 201)
            if parsed.path.startswith("/api/alerts/") and parsed.path.endswith("/resolve"):
                alert_id = int(parsed.path.split("/")[3])
                return self._json(resolve_alert(alert_id))
            return self._json({"error": "Not found"}, 404)
        except Exception as error:
            return self._error(error)

    def _serve_static(self, path):
        relative = "index.html" if path in ("", "/") else path.lstrip("/")
        requested = (STATIC / relative).resolve()
        if STATIC.resolve() not in requested.parents and requested != STATIC.resolve():
            return self._json({"error": "Not found"}, 404)
        if not requested.is_file():
            requested = STATIC / "index.html"
        body = requested.read_bytes()
        content_type = mimetypes.guess_type(requested.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(host="0.0.0.0", port=8080):
    init_db()
    seed_devices()
    simulator = EnergySimulator(interval=5)
    simulator.seed_history()
    simulator.start()
    server = ThreadingHTTPServer((host, port), ApiHandler)
    print(f"Energy platform running at http://localhost:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        simulator.stop()
        server.server_close()


if __name__ == "__main__":
    run()
