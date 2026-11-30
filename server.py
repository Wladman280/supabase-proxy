
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

SUPABASE_URL = "https://omkwugadkrgeojxppcwl.supabase.co"
ALLOWED_ORIGIN = "https://wladman280.github.io"

ALLOWED_PREFIXES = (
    "/auth/v1/",
    "/rest/v1/",
    "/storage/v1/",
    "/functions/v1/",
    "/realtime/v1/",
    "/graphql/v1/",
)

HOP_HEADERS = {
    "host",
    "connection",
    "keep-alive",
    "transfer-encoding",
    "content-length",
    "upgrade",
}


class ProxyHandler(BaseHTTPRequestHandler):

    def send_cors(self):
        self.send_header("Access-Control-Allow-Origin", ALLOWED_ORIGIN)
        self.send_header(
            "Access-Control-Allow-Methods",
            "GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD"
        )
        self.send_header(
            "Access-Control-Allow-Headers",
            "authorization, apikey, content-type, "
            "x-client-info, x-upsert, accept, range, "
            "accept-profile, content-profile"
        )
        self.send_header("Access-Control-Max-Age", "86400")
        self.send_header("Vary", "Origin")

    def send_text(self, status, message):
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_cors()
        self.end_headers()
        self.wfile.write(message.encode("utf-8"))

    def do_OPTIONS(self):
        origin = self.headers.get("Origin", "")

        if origin != ALLOWED_ORIGIN:
            self.send_response(403)
            self.end_headers()
            return

        self.send_response(204)
        self.send_cors()
        self.end_headers()

    def do_GET(self):
        self.proxy_request()

    def do_HEAD(self):
        self.proxy_request()

    def do_POST(self):
        self.proxy_request()

    def do_PUT(self):
        self.proxy_request()

    def do_PATCH(self):
        self.proxy_request()

    def do_DELETE(self):
        self.proxy_request()

    def proxy_request(self):

        # Health check
        if self.path == "/" and self.command == "GET":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Supabase proxy is running.")
            return

        origin = self.headers.get("Origin", "")

        if origin != ALLOWED_ORIGIN:
            self.send_text(403, "Forbidden: origin not allowed")
            return

        path = self.path.split("?", 1)[0]

        if not any(path.startswith(prefix) for prefix in ALLOWED_PREFIXES):
            self.send_text(404, "Path not allowed")
            return

        # WebSocket Realtime is not supported by this proxy
        if self.headers.get("Upgrade", "").lower() == "websocket":
            self.send_text(501, "WebSocket proxy not supported")
            return

        target_url = SUPABASE_URL + self.path

        body = None

        if self.command not in ("GET", "HEAD"):
            length = int(self.headers.get("Content-Length", "0"))
            if length:
                body = self.rfile.read(length)

        headers = {}

        for key, value in self.headers.items():
            if key.lower() not in HOP_HEADERS and key.lower() != "origin":
                headers[key] = value

        request = Request(
            target_url,
            data=body,
            headers=headers,
            method=self.command
        )

        try:
            try:
                response = urlopen(request, timeout=60)
                status = response.status
            except HTTPError as error:
                response = error
                status = error.code

            response_body = response.read()

            self.send_response(status)

            for key, value in response.headers.items():
                if (
                    key.lower() not in HOP_HEADERS
                    and not key.lower().startswith("access-control-")
                ):
                    self.send_header(key, value)

            self.send_cors()
            self.end_headers()

            if self.command != "HEAD":
                self.wfile.write(response_body)

        except Exception as error:
            print("Proxy error:", error)
            self.send_text(502, "Proxy upstream error")

    def log_message(self, format, *args):
        print("%s - %s" % (
            self.address_string(),
            format % args
        ))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "10000"))

    server = ThreadingHTTPServer(
        ("0.0.0.0", port),
        ProxyHandler
    )

    print("Supabase proxy started on port", port)
    server.serve_forever()

