from urllib.request import Request, urlopen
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

# Headers that the browser is allowed to send in a CORS request.
ALLOWED_REQUEST_HEADERS = {
    "apikey",
    "authorization",
    "content-type",
    "x-client-info",
    "x-upsert",
    "accept",
    "range",
    "accept-profile",
    "content-profile",
    "x-supabase-api-version",
    "x-supabase-client-platform",
    "x-supabase-client-version",
    "x-supabase-client-runtime",
}

# Hop-by-hop headers must not be forwarded between HTTP connections.
BLOCKED_HEADERS = {
    "host",
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "content-length",
    "upgrade",
    "origin",
}


def get_header(headers, name, default=""):
    """Read a header without depending on its capitalization."""
    for key, value in headers.items():
        if key.lower() == name.lower():
            return value
    return default


def make_response(body, status=200, headers=None, origin=""):
    """Build a response and add CORS headers only for our site origin."""
    result_headers = dict(headers or {})

    if origin == ALLOWED_ORIGIN:
        result_headers["Access-Control-Allow-Origin"] = ALLOWED_ORIGIN
        result_headers["Access-Control-Allow-Methods"] = (
            "GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD"
        )
        result_headers["Access-Control-Allow-Headers"] = ", ".join(
            sorted(ALLOWED_REQUEST_HEADERS)
        )
        result_headers["Access-Control-Max-Age"] = "86400"
        result_headers["Vary"] = "Origin"

    return (body, status, result_headers)


def handler(request):
    origin = get_header(request.headers, "origin")
    method = request.method
    raw_target = request.query.get("path", "")
    target_path = urlsplit(raw_target).path or "(empty)"

    # Diagnostic log: deliberately excludes query values, bodies,
    # API keys, passwords, cookies and Authorization tokens.
    requested_method = get_header(
        request.headers, "access-control-request-method"
    )
    requested_headers = get_header(
        request.headers, "access-control-request-headers"
    )

    print(
        "PROXY_DIAG",
        "method=", method,
        "origin=", repr(origin),
        "path=", repr(target_path),
        "requested_method=", repr(requested_method),
        "requested_headers=", repr(requested_headers),
        flush=True,
    )

    # Only the published GitHub Pages origin is allowed.
    if origin != ALLOWED_ORIGIN:
        print("PROXY_DIAG rejected_origin", flush=True)
        return ("Forbidden: origin not allowed", 403, {})

    # Handle browser CORS preflight without contacting Supabase.
    if method == "OPTIONS":
        if requested_method:
            allowed_methods = {
                "GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"
            }
            if requested_method.upper() not in allowed_methods:
                return make_response(
                    "CORS method not allowed", 405, origin=origin
                )

        if requested_headers:
            requested = {
                item.strip().lower()
                for item in requested_headers.split(",")
                if item.strip()
            }
            unknown = requested - ALLOWED_REQUEST_HEADERS
            if unknown:
                print(
                    "PROXY_DIAG rejected_preflight_headers=",
                    repr(sorted(unknown)),
                    flush=True,
                )
                return make_response(
                    "CORS headers not allowed", 403, origin=origin
                )

        return make_response("", 204, origin=origin)

    if not raw_target:
        return make_response(
            "Missing path parameter", 400, origin=origin
        )

    parsed = urlsplit(raw_target)

    # Do not allow absolute URLs or external hosts.
    if parsed.scheme or parsed.netloc:
        return make_response("Invalid target", 400, origin=origin)

    if not any(parsed.path.startswith(prefix) for prefix in ALLOWED_PREFIXES):
        return make_response("Path not allowed", 404, origin=origin)

    # raw_target includes the original query string; it is not logged.
    target_url = SUPABASE_URL + raw_target

    body = getattr(request, "body", None)
    if isinstance(body, str):
        body = body.encode("utf-8")

    forwarded_headers = {}
    for key, value in request.headers.items():
        if key.lower() not in BLOCKED_HEADERS:
            forwarded_headers[key] = value

    upstream_request = Request(
        target_url,
        data=body,
        headers=forwarded_headers,
        method=method,
    )

    try:
        try:
            upstream = urlopen(upstream_request, timeout=25)
            status = upstream.status
        except HTTPError as error:
            # HTTP errors from Supabase still contain a useful response body.
            upstream = error
            status = error.code

        data = upstream.read()
        upstream_headers = {}

        for key, value in upstream.headers.items():
            lower = key.lower()
            if (
                lower not in BLOCKED_HEADERS
                and not lower.startswith("access-control-")
            ):
                upstream_headers[key] = value

        print(
            "PROXY_DIAG upstream_response",
            "status=", status,
            "path=", repr(target_path),
            flush=True,
        )
        return make_response(data, status, upstream_headers, origin)

    except (HTTPError, URLError, TimeoutError, OSError) as error:
        # Do not log request headers, request body or credential values.
        print(
            "PROXY_DIAG upstream_error",
            "type=", type(error).__name__,
            "message=", str(error)[:300],
            flush=True,
        )
        return make_response(
            "Proxy upstream error", 502, origin=origin
        )

    except Exception as error:
        print(
            "PROXY_DIAG unexpected_error",
            "type=", type(error).__name__,
            "message=", str(error)[:300],
            flush=True,
        )
        return make_response(
            "Proxy internal error", 500, origin=origin
        )
