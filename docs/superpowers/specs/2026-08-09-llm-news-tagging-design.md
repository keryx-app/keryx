# LLM News Tagging Design

## Context

`ingest_news_entries` (`backend/api/services/news.py`) loops over every registered `NewsSource`, reads its RSS feed, and inserts newly-seen entries via `insert_news_entries` (`backend/api/crud/news.py`), which dedupes on `external_id` and returns only the entries it actually created. This whole flow runs inside a single request: an hourly Railway cron job hits `POST /admin/ingest` with a plain `curl` call and waits for the response.

Separately, `Tag` and `TagCategory` models already exist (`backend/infrastructure/models/news.py`) with admin-managed CRUD (`backend/api/crud/tags.py`, `backend/api/services/tags.py`, KER-49/KER-59) and a many-to-many `news_entry_tags` join table to `NewsEntryModel`. Nothing populates that join table yet.

This design adds automatic tagging: after each ingest run, every newly-created news entry gets classified against the current admin-managed tag list by an LLM, and the result is written to `news_entry_tags`.

## Goals

- Every news entry created by an ingest run gets evaluated against the current predefined `Tag` list and, where a confident match exists, gets that tag persisted.
- Tagging must not add LLM latency to the `/admin/ingest` request/response cycle.
- Failures in the tagging pipeline must never fail or block ingestion itself.
- Classification must be restricted to the current tag list — no free-text/hallucinated tags.

## Non-goals

- Multi-tag classification (one entry, one tag, decided during brainstorming — the schema's many-to-many capability is unused by this feature but not removed).
- Backfilling tags onto news entries that existed before this feature ships.
- A UI for reviewing or correcting LLM-assigned tags.

## Architecture

### Data flow

1. `ingest_news_entries` loops sources exactly as it does today (fetch feed, insert new entries per source), but now also accumulates the newly-created entries from every source into one list across the whole run.
2. After the loop, if that list is non-empty, it sends one Inngest event named `news/entries.ingested` carrying the new entries' IDs, via `inngest_client.send(...)`. Sending an event is a fire-and-forget call to Inngest's event API — it does not wait for tagging to happen. `POST /admin/ingest` then returns as it does today.
3. A new Inngest function subscribes to the `news/entries.ingested` event and executes as a background job, orchestrated by Inngest — not the FastAPI process, and not triggered by any HTTP request from a user or the cron job:
   - **Step "fetch"** — loads the given news entries and the current full `Tag`/`TagCategory` list from the DB. If there are zero tags configured, the function stops here without calling the LLM.
   - **Step "classify"** — calls Claude Haiku once, via `pydantic_ai`, with all the entries' titles in a single prompt. Returns one tag choice (or none) per entry.
   - **Step "persist"** — writes each entry's chosen tag into `news_entry_tags`; entries with no confident match are left untagged.

   Each step is retried independently by Inngest on failure (network errors, rate limits, malformed LLM output, DB write errors). If "classify" exhausts its retries, the run's entries simply stay untagged — this is an accepted outcome, not a special case to handle.
4. Inngest's own service (Inngest Cloud in production, a local Inngest Dev Server in development) is what actually drives execution: it makes inbound HTTP calls to a new `POST /inngest` endpoint to execute each step, then records the result and decides what to call next. This is a real external service dependency, not just a library — it must run alongside the app in every environment where this feature is exercised.

### New/changed components

| Component | Change |
|---|---|
| `api/services/news.py` | `ingest_news_entries` accumulates new entries across the whole run and sends the `news/entries.ingested` Inngest event when non-empty. |
| `api/services/tagging.py` (new) | Orchestration-agnostic classification logic: `classify_and_tag_news_entries(entry_ids, db)`. Plain async functions, no Inngest/pydantic_ai types leak into their signatures beyond what's needed to call the LLM. This is what unit tests exercise directly. |
| `api/crud/tags.py` | New `set_news_entry_tag(news_entry_id, tag_id, db)`: deletes any existing `news_entry_tags` row for that entry, then inserts the new one, in one transaction. |
| `api/inngest/` (new) | Inngest client instance and the `@inngest_client.create_function(...)` definition for the `news/entries.ingested` event. Each of its three steps (`step.run("fetch", ...)`, `step.run("classify", ...)`, `step.run("persist", ...)`) is a thin call into `api/services/tagging.py` — it holds no business logic itself. |
| `api/routers/inngest.py` (new) | Mounts `POST /inngest` via the `inngest` SDK's FastAPI integration, at the top level — **not** under the existing `/admin` router, since it's authenticated by Inngest's signing key, not the `X-API-Key` admin dependency. |
| `api/settings.py` | New `AnthropicSettings.anthropic_api_key`; new `InngestSettings.inngest_event_key` / `inngest_signing_key` (required in production, unneeded against the local Dev Server). |
| `backend/pyproject.toml` | New dependencies: `inngest`, `pydantic-ai-slim[anthropic]`. |

### Classification design

The "classify" step builds a structured output type constrained to a **dynamic enum of the current `Tag` titles**, queried fresh from the DB on every run (tags are admin-managed and change over time — nothing here is hardcoded). `pydantic_ai` is asked to return, for each entry, `{entry_id, tag: <one of the current tag titles> | null}`. Because the output type is a literal enum, the LLM cannot structurally return a tag outside the predefined list; `null` covers "no confident match," and per the goals, that just leaves the entry untagged rather than triggering any fallback.

One system prompt carries the full tag list — including each tag's `TagCategory` name for light disambiguation context — plus every title in the batch. This is a single Claude Haiku call per ingest run, covering every new entry from every source in that run: batching amortizes the fixed prompt cost (tag list + instructions) across all entries, which is materially cheaper than one request per article at this volume.

### Persistence semantics

`set_news_entry_tag` replaces rather than adds: delete any existing row for the entry in `news_entry_tags`, then insert the new one, both in a single transaction. This makes the "persist" step idempotent under Inngest's automatic retries — re-running it converges to the same end state instead of stacking duplicate tags — and also means a future re-classification of an already-tagged entry would cleanly replace its tag rather than accumulate a second one.

## Error handling

- **No tags configured** — "fetch" step short-circuits before calling the LLM; avoids a pointless call against an empty classification target.
- **"classify" step failure** (LLM API errors, rate limits, unparseable/invalid output) — retried by Inngest's built-in step retry/backoff. Exhausted retries fail the function run; the run's entries stay untagged. No error propagates to `/admin/ingest`, which has already returned by this point.
- **"persist" step failure** (DB write errors) — same retry treatment; safe to retry given the idempotent delete-then-insert.

## Testing

- **Unit** (`tests/unit/api/services/test_tagging.py`): `classify_and_tag_news_entries` with the crud layer and the `pydantic_ai` agent mocked. Covers: correct tag assignment, `null` result leaves an entry untagged, and the empty-tag-list short-circuit.
- **Integration** (`tests/integration/api/crud/test_tags.py`, extended): real-DB coverage for `set_news_entry_tag`, including that a second call replaces rather than duplicates the entry's tag.
- **Out of scope for automated tests:** the Inngest wiring itself (`@inngest_client.create_function`, the event trigger, `step.run` calls) — exercising it means running against a live Inngest Dev Server, which isn't automated here. Because all real logic lives in `api/services/tagging.py` behind a thin wrapper, this is an accepted gap; verification during implementation is manual, via the Inngest Dev Server's UI. This mirrors how `api/routers/admin/ingest.py` is already a thin pass-through with the real logic tested at the service layer.

## Configuration & local development

Running this feature locally requires the Inngest Dev Server (e.g. `npx inngest-cli@latest dev`, pointed at the backend's `/inngest` endpoint) running alongside the existing Postgres container. `INNGEST_EVENT_KEY`/`INNGEST_SIGNING_KEY` are not needed against the Dev Server, only in production against Inngest Cloud.
