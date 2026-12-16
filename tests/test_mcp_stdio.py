import asyncio
import sys
from pathlib import Path

import pytest

pytest.importorskip("fastmcp")

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

FIXTURE_SERVER = """
import json
from types import SimpleNamespace

import httpx

from qros.mcp_server import monid
from qros.mcp_server.server import main

def respond(request):
    assert request.url.host == "api.monid.ai"
    assert request.headers["authorization"] == "Bearer fixture-key"
    if request.method == "GET":
        assert request.url.path == "/v1/runs/fixture1"
        output = [["2026-01-02T00:00:00Z", 100]]
    else:
        assert request.url.path == "/v1/run"
        body = json.loads(request.content)
        endpoint = body["endpoint"]
        assert body["maxCost"] == (0.002 if endpoint == "/news/search" else 0.0006)
        if endpoint.endswith("/price-history"):
            return httpx.Response(202, json={"status": "RUNNING", "runId": "fixture1"})
        if endpoint.endswith("/statements"):
            output = {"annual": [{"revenue": 123}]}
        else:
            assert body["input"]["body"]["searchBy"]["entity"]["ticker"] == "AAPL"
            output = {"articles": [{"headline": "Fixture", "url": "https://example.com/news"}]}
    return httpx.Response(200, json={
        "status": "COMPLETED", "providerResponse": {"httpStatus": 200}, "output": output
    })

monid.httpx = SimpleNamespace(
    Client=lambda **kwargs: httpx.Client(transport=httpx.MockTransport(respond), **kwargs)
)
main()
"""


@pytest.mark.parametrize("offline", ["0", "1"])
def test_financial_intelligence_over_stdio(offline: str) -> None:
    async def verify() -> None:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-c", FIXTURE_SERVER],
            env={
                "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"),
                "QROS_OFFLINE": offline,
                "QROS_MONID_ALLOW_PAID_CALLS": "true",
                "QROS_MONID_API_KEY": "fixture-key",
                "QROS_MONID_MAX_COST_USD": "0.002",
            },
        )
        positions = [{"symbol": "AAPL", "quantity": 2, "price": 100}]
        calls = {
            "portfolio_summary": ({"positions": positions}, "market_value", 200),
            "historical_var": ({"returns": [-0.1, 0.1], "value": 1000}, "var", 100),
            "expected_credit_loss": (
                {
                    "exposures": [
                        {"exposure": 100, "probability_of_default": 0.1, "loss_given_default": 0.5}
                    ]
                },
                "discounted_ecl",
                5,
            ),
            "stress_test": (
                {"positions": positions, "scenario": {"market_shock": -0.5}},
                "loss",
                100,
            ),
        }
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                remote = {"get_market_history", "get_financial_statements", "research_company"}
                assert {tool.name for tool in (await session.list_tools()).tools} == set(
                    calls
                ) | remote
                for name, (arguments, field, expected) in calls.items():
                    result = await session.call_tool(name, arguments)
                    assert not result.is_error
                    assert result.structured_content is not None
                    assert result.structured_content[field] == expected
                for name in sorted(remote):
                    result = await session.call_tool(name, {"ticker": "AAPL"})
                    assert result.is_error == (offline == "1")
                    if offline == "1":
                        assert "disabled" in str(result.content)
                    elif name == "research_company":
                        assert result.structured_content is not None
                        assert (
                            result.structured_content["sources"][0]["url"]
                            == "https://example.com/news"
                        )
                    else:
                        expected_text = (
                            "123" if name == "get_financial_statements" else "2026-01-02"
                        )
                        assert expected_text in str(result.content)

    asyncio.run(asyncio.wait_for(verify(), timeout=20))
