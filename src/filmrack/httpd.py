import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from filmrack.contracts import Trouble, encode
from filmrack.station import ACTIONS


class PreviewHTTP(ThreadingHTTPServer):
    def __init__(self, host, port, station):
        self.station = station
        super().__init__((host, port), Handler)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        return

    def send_json(self, status, data):
        body = encode(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/healthz":
            self.send_json(200, {"ready": True})
        elif self.path == "/routes":
            self.send_json(
                200,
                {
                    "GET": ["/healthz", "/routes"],
                    "POST": ["/actions/" + name for name in sorted(ACTIONS)],
                },
            )
        else:
            self.send_json(404, {"error": "route"})

    def do_POST(self):
        prefix = "/actions/"
        if not self.path.startswith(prefix):
            self.send_json(404, {"error": "route"})
            return
        try:
            self.connection.settimeout(5)
            count = int(self.headers.get("Content-Length", "-1"))
            if not 0 <= count <= 128 * 1024:
                self.send_json(413, {"error": "request-size"})
                return
            body = json.loads(self.rfile.read(count))
            response = self.server.station.dispatch(self.path[len(prefix) :], body)
        except Trouble as fault:
            self.send_json(fault.status, fault.data())
        except (ValueError, TimeoutError):
            self.send_json(400, {"error": "json"})
        else:
            self.send_json(200, response)
