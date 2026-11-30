from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

SUPABASE_URL = "https://omkwugadkrgeojxppcwl.supabase.co"
ALLOWED_ORIGIN = "https://wladman280.github.io"

ALLOWED_PREFIXES = (
    "/auth/v1/",
    "/rest/v1/",
    "/storage/v1/",
    "/functions/v1/",
    "/graphql/v1/",
)
ALLOWED_METHODS = "GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD"

# Какие заголовки клиента пересылаем в Supabase (белый список).
# Остальное (cookie, referer, x-forwarded-*, cf-*, sec-*, accept-encoding...) не нужно.
FORWARD_HEADERS = {
    "apikey", "authorization", "content-type", "accept", "range",
    "accept-profile", "content-profile", "prefer", "x-client-info",
    "x-upsert", "cache-control", "if-none-match", "x-region",
}
FORWARD_PREFIXES = ("x-supabase-",)

# Заголовки ответа, которые нельзя возвращать как есть.
DROP_RESPONSE_HEADERS = {
    "connection", "keep-alive", "transfer-encoding", "content-length",
    "content-encoding", "upgrade", "te", "trailer", "server",
}

# Заголовки, которые JS должен видеть в ответе (например Content-Range для count).
EXPOSE_HEADERS = (
    "Content-Range, Content-Type, X-Supabase-Api-Version, "
    "Retry-After, ETag, Location"
)


class NoRedirect(HTTPRedirectHandler):
    """Не следуем за редиректами на сервере — отдаём их клиенту как есть."""
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = build_opener(NoRedirect)


def get_header(headers, name, default=""):
    for key, value in headers.items():
        if key.lower() == name.lower():
            return value
    return default


def cors(origin, extra=None):
    h = dict(extra or {})
    if origin == ALLOWED_ORIGIN:
        h["Access-Control-Allow-Origin"] = ALLOWED_ORIGIN
        h["Access-Control-Allow-Methods"] = ALLOWED_METHODS
        h["Access-Control-Expose-Headers"] = EXPOSE_HEADERS
        h["Access-Control-Max-Age"] = "86400"
        h["Vary"] = "Origin"
    return h


def respond(body, status, origin, headers=None):
    return (body, status, cors(origin, headers))


def handler(request):
    origin = get_header(request.headers, "origin")
    method = request.method.upper()
    raw_target = request.query.get("path", "")
    parsed = urlsplit(raw_target)

    print("PROXY_DIAG", method, repr(origin), repr(parsed.path or "(empty)"), flush=True)

    if origin != ALLOWED_ORIGIN:
        return ("Forbidden: origin not allowed", 403, {})

    # --- CORS preflight: отвечаем сами. Origin уже проверен, поэтому
    # просто разрешаем то, что браузер запросил (supabase-js шлёт разные заголовки).
    if method == "OPTIONS":
        h = cors(origin)
        req_headers = get_header(request.headers, "access-control-request-headers")
        if req_headers:
            h["Access-Control-Allow-Headers"] = req_headers
        return ("", 204, h)

    if not raw_target:
        return respond("Missing path parameter", 400, origin)
    if parsed.scheme or parsed.netloc or not raw_target.startswith("/"):
        return respond("Invalid target", 400, origin)
    if ".." in parsed.path or not parsed.path.startswith(ALLOWED_PREFIXES):
        return respond("Path not allowed", 404, origin)

    body = getattr(request, "body", None)
    if isinstance(body, str):
        body = body.encode("utf-8")
    if method in ("GET", "HEAD"):
        body = None

    headers = {}
    for key, value in request.headers.items():
        k = key.lower()
        if k in FORWARD_HEADERS or k.startswith(FORWARD_PREFIXES):
            headers[key] = value
    headers["Accept-Encoding"] = "identity"   # чтобы не получить gzip/br и не ломать тело
    headers.setdefault("User-Agent", "supabase-proxy/1.0")

    upstream_request = Request(
        SUPABASE_URL + raw_target, data=body, headers=headers, method=method
    )

    try:
        try:
            upstream = OPENER.open(upstream_request, timeout=25)
        except HTTPError as error:   # 3xx/4xx/5xx — тоже нормальный ответ для клиента
            upstream = error
        status = upstream.status if hasattr(upstream, "status") else upstream.code
        data = upstream.read()

        out = {}
        for key, value in upstream.headers.items():
            k = key.lower()
            if k not in DROP_RESPONSE_HEADERS and not k.startswith("access-control-"):
                out[key] = value

        print("PROXY_DIAG upstream", status, flush=True)
        return respond(data, status, origin, out)

    except (URLError, TimeoutError, OSError) as error:
        print("PROXY_DIAG upstream_error", type(error).__name__, flush=True)
        return respond("Proxy upstream error", 502, origin)
    except Exception as error:
        print("PROXY_DIAG unexpected_error", type(error).__name__, flush=True)
        return respond("Proxy internal error", 500, origin)
