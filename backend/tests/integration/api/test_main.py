"""Unit tests for the CORS middleware configured on the app (api/main.py).

CORS is intentionally locked down to no origins at all -- the frontend is
always same-origin (see api/main.py's comment above the middleware) and the
ingest cron job never sends an Origin header, so nothing legitimate needs a
CORS allowance -- so these tests just assert that no outside origin gets one,
rather than exercising any endpoint's own logic.
"""

import pytest
from httpx import ASGITransport, AsyncClient

from api.main import app


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def test_no_cors_header_for_cross_origin_request(client):
    response = await client.get("/health", headers={"Origin": "https://example.com"})

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


async def test_preflight_rejects_any_origin(client):
    response = await client.options(
        "/health",
        headers={
            "Origin": "https://example.com",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/summaries"),
        ("GET", "/summaries/latest"),
        ("GET", "/summaries/subscribe"),
    ],
)
async def test_on_demand_summary_endpoints_are_gone(client, method, path):
    # KER-183: the Briefing replaced the on-demand summary.
    response = await client.request(method, path)

    assert response.status_code == 404
