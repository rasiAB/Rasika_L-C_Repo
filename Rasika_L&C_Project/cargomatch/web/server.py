import json
import logging
import os
import threading
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from cargomatch.console.application import start_app
from cargomatch.errors import CargoMatchError, ValidationError
from cargomatch.web.api import Api, Reply
from config import PROJECT_DIR

logger = logging.getLogger(__name__)

HOST = "127.0.0.1"
PORT = 8000
STATIC_DIR = PROJECT_DIR / "static"
_MAX_BODY_BYTES = 64 * 1024
_STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


class WebServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, address reuse would let two servers share one port.
    allow_reuse_address = os.name != "nt"

    def __init__(
        self,
        address: tuple[str, int],
        api: Api,
        after_request: Callable[[], None] = lambda: None,
    ) -> None:
        super().__init__(address, RequestHandler)
        self.api = api
        self.after_request = after_request
        self.lock = threading.Lock()

    def answer(self, path: str, token: str, body: dict) -> Reply:
        with self.lock:
            try:
                return self.api.handle(path, token, body)
            finally:
                self.after_request()


class RequestHandler(BaseHTTPRequestHandler):
    server: WebServer

    def do_GET(self) -> None:
        entry = _STATIC_FILES.get(urlsplit(self.path).path)
        if entry is None:
            self._send_json(Reply(HTTPStatus.NOT_FOUND, {"error": "Page not found"}))
            return
        name, content_type = entry
        self._send(HTTPStatus.OK, content_type, (STATIC_DIR / name).read_bytes())

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        try:
            body = self._read_body()
        except ValidationError as error:
            self._send_json(Reply(HTTPStatus.BAD_REQUEST, {"error": str(error)}))
            return
        self._send_json(self.server.answer(path, self._token(), body))

    def log_message(self, format: str, *args: object) -> None:
        logger.info(format, *args)

    def _token(self) -> str:
        header = self.headers.get("Authorization", "")
        scheme, _, token = header.partition(" ")
        return token.strip() if scheme == "Bearer" else ""

    def _read_body(self) -> dict:
        length = _content_length(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValidationError("Request body must be JSON") from error
        if not isinstance(body, dict):
            raise ValidationError("Request body must be a JSON object")
        return body

    def _send_json(self, reply: Reply) -> None:
        payload = json.dumps(reply.body).encode("utf-8")
        self._send(reply.status, "application/json; charset=utf-8", payload)

    def _send(self, status: HTTPStatus, content_type: str, payload: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'")
        self.end_headers()
        self.wfile.write(payload)


def _content_length(value: str) -> int:
    if not value.isascii() or not value.isdigit():
        raise ValidationError("Invalid request length")
    length = int(value)
    if length > _MAX_BODY_BYTES:
        raise ValidationError("Request is too large")
    return length


def run() -> None:
    try:
        app, connection = start_app()
    except CargoMatchError as error:
        logger.error("%s", error)
        print(error)
        return
    connection.rollback()
    try:
        server = WebServer((HOST, PORT), Api(app), connection.rollback)
    except OSError as error:
        connection.close()
        logger.error("Could not start web server: %s", error)
        print(f"Could not start on {HOST}:{PORT}. Is the port already in use?")
        return
    print(f"CargoMatch web is running at http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped")
    finally:
        server.server_close()
        connection.close()
