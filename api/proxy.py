
from urllib.request import Request, urlopen
from urllib.error import HTTPError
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

BLOCKED_HEADERS = {
    "host", "connection", "keep-alive",
    "transfer-encoding", "content-length",
    "upgrade", "origin",
}

def get_header(headers, name, default=""):
    for key, value in headers.items():
        if key.lower() == name.lower():
            return value
    return default

def response(body, status=200, headers=None, origin=ALLOWED_ORIGIN):
    result_headers = dict(headers or {})

    if origin == ALLOWED_ORIGIN:
        result_headers["Access-Control-Allow-Origin"] = ALLOWED_ORIGIN
        result_headers["Access-Control-Allow-Methods"] = (
            "GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD"
        )

        result_headers["Access-Control-Allow-Headers"] = (
            "apikey, authorization, content-type, "
            "x-client-info, x-upsert, accept, range, "
            "accept-profile, content-profile, "
            "x-supabase-api-version, x-supabase-client-platform, "
            "x-supabase-client-version, x-supabase-client-runtime"
        )

        result_headers["Access-Control-Max-Age"] = "86400"
        result_headers["Vary"] = "Origin"

    return (body, status, result_headers)

def handler(request):
    origin = get_header(request.headers, "origin")

    if origin != ALLOWED_ORIGIN:
        return ("Forbidden: origin not allowed", 403, {})

    if request.method == "OPTIONS":
        requested_headers = get_header(
            request.headers,
            "access-control-request-headers"
        )

        result = response("", 204, origin=origin)
        body, status, headers = result

        if requested_headers:
            headers["Access-Control-Allow-Headers"] = requested_headers

        return (body, status, headers)

    target_path = request.query.get("path", "")

    if not target_path:
        return response("Missing path parameter", 400, origin=origin)

    parsed = urlsplit(target_path)

    if parsed.scheme or parsed.netloc:
        return response("Invalid target", 400, origin=origin)

    if not any(parsed.path.startswith(p) for p in ALLOWED_PREFIXES):
        return response("Path not allowed", 404, origin=origin)

    target_url = SUPABASE_URL + target_path

    body = getattr(request, "body", None)

    if isinstance(body, str):
        body = body.encode("utf-8")

    headers = {}

    for key, value in request.headers.items():
        if key.lower() not in BLOCKED_HEADERS:
            headers[key] = value

    upstream_request = Request(
        target_url,
        data=body,
        headers=headers,
        method=request.method
    )

    try:
        try:
            upstream = urlopen(upstream_request, timeout=25)
            status = upstream.status
        except HTTPError as error:
            upstream = error
            status = error.code

        data = upstream.read()
        out_headers = {}

        for key, value in upstream.headers.items():
            lower = key.lower()

            if (
                lower not in BLOCKED_HEADERS
                and not lower.startswith("access-control-")
            ):
                out_headers[key] = value

        return response(data, status, out_headers, origin)

    except Exception as error:
        print("Proxy error:", str(error))
        return response("Proxy upstream error", 502, origin=origin)

