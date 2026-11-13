"""Integration test for the Inngest sync/execution endpoint
(api/routers/inngest.py). This only checks that all seven functions
(`process_ingested_entries`, `refresh_user_feed_cache`,
`refresh_user_feed_cache_on_login`, `generate_summary`,
`schedule_newsletters`, `deliver_newsletter`, `generate_story_texts`) are
registered and reachable -- actually running them requires a live Inngest
Dev Server, which isn't exercised by the automated test suite. See
`api/inngest/functions.py`'s module docstring."""

from httpx import ASGITransport, AsyncClient

from api.main import app


async def test_inngest_endpoint_reports_the_registered_functions():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/inngest")

    assert response.status_code == 200
    assert response.json()["function_count"] == 7
