
import json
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

BLOCKED_HEADERS = {
    "host",
    "connection",
    "keep-alive",
    "transfer-encoding",
    "content-length",
    "upgrade",
    "origin",
}

def response(body, status=200, headers=None):
    headers = headers or {}
    headers["Access-Control-Allow-Origin"] = ALLOWED_ORIGIN
    headers["Access-Control-Allow-Methods"] = (
        "GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD"
    )
    headers["Access-Control-Allow-Headers"] = (
        "authorization, apikey, content-type, "
        "x-client-info, x-upsert, accept, range, "
        "accept-profile, content-profile"
    )
    headers["Access-Control-Max-Age"] = "86400"
    headers["Vary"] = "Origin"
    return (body, status, headers)

def handler(request):
    origin = request.headers.get("origin", "")

    if request.method == "OPTIONS":
        if origin != ALLOWED_ORIGIN:
            return ("Forbidden", 403, {})
        return response("", 204)

    if origin != ALLOWED_ORIGIN:
        return response("Forbidden: origin not allowed", 403)

    # Target Supabase path is passed in ?path=
    target_path = request.query.get("path", "")

    if not target_path:
        return response(
            "Missing path parameter",
            400
        )

    # Do not allow absolute URLs or external hosts
    parsed = urlsplit(target_path)

    if parsed.scheme or parsed.netloc:
        return response("Invalid target", 400)

    path = parsed.path

    if not any(path.startswith(prefix) for prefix in ALLOWED_PREFIXES):
        return response("Path not allowed", 404)

    target_url = SUPABASE_URL + target_path

    body = getattr(request, "body", None)
    if body is not None and isinstance(body, str):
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

        return response(data, status, out_headers)

    except Exception as error:
        print("Proxy error:", str(error))
        return response("Proxy upstream error", 502)

