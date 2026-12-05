"""InvestFlow web server: JSON API + static single-page UI. Standard library only.

    python src/server.py --port 8000            # http://127.0.0.1:8000
    python src/server.py --host 0.0.0.0         # inside Docker
"""
import argparse
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse
from service import ParamError, RunParams, SimulationService

WEB_ROOT = (Path(__file__).parent / "web").resolve()
MAX_BODY = 64 * 1024
SERVICE = SimulationService()


class Handler(BaseHTTPRequestHandler):
    server_version = "InvestFlow/1.0"

    # -- plumbing
    def log_message(self, fmt, *args):  # quiet by default
        pass

    def _send(self, status: int, payload: bytes, ctype: str, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(payload)

    def _json(self, status: int, data) -> None:
        self._send(status, json.dumps(data, separators=(",", ":")).encode(), "application/json; charset=utf-8")

    def _query(self) -> dict:
        return {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}

    # -- routing
    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        if path.startswith("/api/"):
            return self._api("GET", path[5:], None)
        return self._static(path)

    def do_POST(self):
        path = unquote(urlparse(self.path).path)
        if not path.startswith("/api/"):
            return self._json(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self._json(400, {"error": "bad content-length"})
        if length > MAX_BODY:
            return self._json(413, {"error": "body too large"})
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            return self._json(400, {"error": "body must be a JSON object"})
        self._api("POST", path[5:], body)

    def _static(self, path: str) -> None:
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        target = (WEB_ROOT / rel).resolve()
        if WEB_ROOT not in target.parents or not target.is_file():   # blocks ../ traversal
            return self._json(404, {"error": "not found"})
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self._send(200, target.read_bytes(), ctype)

    def _api(self, method: str, route: str, body) -> None:
        try:
            q = self._query()
            if route == "health":
                return self._json(200, {"status": "ok"})
            if route == "fuzz" and method == "GET":
                return self._json(200, SERVICE.fuzz(int(q.get("trials", 5000)), int(q.get("seed", 1))))
            params = RunParams.from_query(q)
            if route == "overview" and method == "GET":
                return self._json(200, SERVICE.overview(params))
            if route.startswith("account/") and method == "GET":
                return self._json(200, SERVICE.account(params, route.split("/", 1)[1]))
            if route == "audit" and method == "GET":
                return self._json(200, SERVICE.audit(params, q.get("client", ""), q.get("type", ""), q.get("code", ""), int(q.get("offset", 0)), int(q.get("limit", 100))))
            if route == "audit/verify" and method == "GET":
                return self._json(200, SERVICE.verify(params, int(q["tamper"]) if q.get("tamper") else None))
            if route == "scenarios" and method == "GET":
                return self._json(200, SERVICE.scenarios(params))
            if route == "stress" and method == "GET":
                return self._json(200, SERVICE.stress(params))
            if route == "strategies" and method == "GET":
                return self._json(200, SERVICE.strategies(params))
            if route == "whatif" and method == "POST":
                return self._json(200, SERVICE.whatif(params, body))
            return self._json(404, {"error": "unknown endpoint"})
        except (ParamError, ValueError) as exc:
            self._json(400, {"error": str(exc)})
        except KeyError as exc:
            self._json(404, {"error": f"not found: {exc}"})
        except Exception:  # never leak internals
            self._json(500, {"error": "internal error"})


def make_server(host: str = "127.0.0.1", port: int = 8000) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), Handler)


def main() -> None:
    parser = argparse.ArgumentParser(description="InvestFlow web UI + API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    server = make_server(args.host, args.port)
    print(f"InvestFlow UI on http://{args.host}:{args.port}  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
