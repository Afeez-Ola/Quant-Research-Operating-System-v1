"""Stateless HTTP entry point for the public analytics container."""

from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Route

from qros.mcp_server.server import mcp


async def index(request: Request) -> HTMLResponse:
    return HTMLResponse(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>QROS Financial Intelligence MCP</title>"
        "<main><h1>QROS Financial Intelligence MCP</h1>"
        "<p>Connect an MCP client using Streamable HTTP at <code>/mcp</code>.</p>"
        "<p>Available analytics include portfolio weights, historical VaR, "
        "Expected Shortfall, expected credit loss, and stress testing.</p>"
        "<p>Monid is disabled.</p></main></html>"
    )


async def health(request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


app = mcp.http_app(path="/mcp", json_response=True, stateless_http=True, max_request_body_size=262144)
app.routes.extend([Route("/", index), Route("/healthz", health)])
