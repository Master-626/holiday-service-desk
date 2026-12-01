"""Same-origin, loopback-only workbench; input and review state remain client owned."""
import base64
import binascii
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from urllib.parse import urlsplit

from .engine import inspect_feed
from .reporting import dossier, export, FORMATS

MAX_BODY = 50 * 1024 * 1024


def demo():
    data = files("holidaydesk").joinpath("data")
    return {"feed_name": "demo.zip", "feed_base64": base64.b64encode(data.joinpath("demo.zip").read_bytes()).decode(),
            "notices": json.loads(data.joinpath("demo-notices.json").read_bytes())}


class Handler(BaseHTTPRequestHandler):
    server_version = "HolidayDesk/1"
    timeout = 25

    def log_message(self, fmt, *args):
        # Never record a feed path, notice, or decision in an HTTP access log.
        pass

    def send(self, status, body, mime="application/json; charset=utf-8", filename=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)

    def error(self, status, msg):
        self.send(status, json.dumps({"error": msg},ensure_ascii=False).encode())

    def trusted(self):
        port = self.server.server_port
        hosts = (f"127.0.0.1:{port}", f"localhost:{port}")
        return self.headers.get("Host","") in hosts and self.headers.get("Origin") in (None, *["http://"+h for h in hosts])

    def do_GET(self):
        if not self.trusted():
            return self.error(403, "Use the loopback URL printed by the desk.")
        path = urlsplit(self.path).path
        if path == "/api/demo":
            return self.send(200, json.dumps(demo()).encode())
        if path == "/favicon.ico":
            return self.send(204, b"", "image/x-icon")
        assets = {"/static/mark.svg": ("mark.svg", "image/svg+xml"), "/": ("index.html", "text/html; charset=utf-8"), "/static/app.js": ("app.js", "text/javascript; charset=utf-8"), "/static/app.css": ("app.css", "text/css; charset=utf-8")}
        if path not in assets:
            return self.error(404, "Not found.")
        name, mime = assets[path]
        self.send(200, files("holidaydesk").joinpath("static", name).read_bytes(), mime)

    def do_POST(self):
        if not self.trusted():
            return self.error(403, "Cross-origin requests are not accepted.")
        if self.path not in ("/api/inspect", "/api/audit", "/api/export"):
            return self.error(404, "Not found.")
        if self.headers.get_content_type() != "application/json":
            return self.error(415, "Send application/json.")
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            if not 0 <= size <= MAX_BODY:
                return self.error(413, "Request exceeds the 50 MiB workspace limit.")
            p = json.loads(self.rfile.read(size))
            if not isinstance(p, dict) or not isinstance(p.get("feed_base64"), str):
                raise ValueError("Provide a base64-encoded GTFS ZIP.")
            feed = base64.b64decode(p["feed_base64"], validate=True)
            if self.path == "/api/inspect":
                result = inspect_feed(feed)
            else:
                result = dossier(feed, p.get("notices"))
                if self.path == "/api/export":
                    fmt = p.get("format")
                    if not isinstance(fmt, str) or fmt not in FORMATS:
                        raise ValueError("Unknown export format.")
                    return self.send(200, export(result, p.get("decisions",{}), fmt),
                                     FORMATS[fmt], "holiday-ledger."+fmt)
            self.send(200, json.dumps(result, ensure_ascii=False).encode())
        except (ValueError, TypeError, binascii.Error, RecursionError) as e:
            self.error(400, str(e))


def make_server(port):
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
