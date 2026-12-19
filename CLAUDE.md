# Keryx

News aggregator: ingests RSS feeds, uses LLMs to tag, geolocate and group articles into
stories, and serves each reader a personalised feed, ranked Top stories and newsletters.

Start with [docs/architecture/c4.md](docs/architecture/c4.md) for the system, container and
component views, the key flows and the news scoring model. [docs/features.md](docs/features.md)
lists what the app supports today. [DEPLOY.md](DEPLOY.md) covers Railway.

## Repo layout

| Path | What |
|---|---|
| `backend/` | FastAPI (Python 3.12, async SQLAlchemy, asyncpg), managed with `uv`. Also hosts the Inngest functions. |
| `frontend/` | React 19 SPA: Vite, TanStack Router (file-based) / Query / Form, Tailwind, shadcn. |
| `e2e/` | Playwright specs, run against the full docker-compose stack. |
| `edge/` | Traefik: `/api/*` → backend (prefix stripped), `/s/*` → backend (share pages), `/*` → frontend. |
| `cron-ingest/` | Railway cron that triggers ingestion via the admin API. |
| `docs/` | Architecture docs and superpowers plans. |

## Commands

Everything runs through `just` (see `Justfile`) and docker compose.

- `just dev`: migrate, seed, and start api, frontend, traefik and inngest (app at http://localhost)
- `just debug`: same, with debugpy waiting on port 5678
- `just makemigrations "message"` / `just migrate` / `just seed`
- `just test-db-setup`, then `just test-integration`: backend integration tests against `kerykes_test_db`
- `cd backend && uv run pytest tests/unit`: backend unit tests
- `just e2e` (optionally `just e2e 1/4` for a shard) / `just e2e-ui`: Playwright against a fresh `kerykes_e2e_db`
- `cd frontend && npm test`: Vitest
- `cd frontend && npm run lint && npm run check`: ESLint and Prettier
- `cd frontend && npm run generate-api`: regenerate the OpenAPI client from the running backend (`localhost:8000`)
- `cd frontend && npm run generate-routes`: regenerate `routeTree.gen.ts`

Local databases are kept separate on purpose: `kerykes_db` (dev), `kerykes_test_db`
(integration), and `kerykes_e2e_db` (e2e, dropped and reseeded every run). Don't point tests at
the dev database.

Pre-commit runs ruff (check + format) and import-linter (`uv run lint-imports`) on the backend
and prettier + eslint on the frontend.

## Backend conventions

Detailed rules live in `.claude/agents/clean-architect.md` and `.claude/agents/backend-tester.md`.

- Backend code lives in `api/platform/` (technical building blocks), `api/domains/<name>/`
  (business logic and data access, one package per domain), and on top `api/routers/` (HTTP)
  and `api/inngest/functions/` (background jobs, one module per Inngest function). One-off data
  migrations live with their script in `backend/scripts/`.
- **`api/platform/`** holds technical building blocks with no product knowledge: database,
  settings, logger, the email client, embeddings, pubsub, the Inngest client and the RSS
  readers. It never imports domains, routers or Inngest.
- **Domains** (`api/domains/<name>/`) sit in a fixed order, lowest first:
  `taxonomy | users → news → stories → engagement → ranking → newsletters → chat`. A domain
  imports only domains below it (users may import taxonomy, not the reverse). Routers and Inngest sit on
  top and may call any domain.
- **Service modules are the public API.** Outside a domain, import from
  `api.domains.<x>.service.<module>` or `api.domains.<x>.types`. `.crud` and `.rules` are
  private to the domain, and so are `_`-prefixed names. `__init__.py` holds only a docstring
  (what the domain covers, the tables it owns, what it may import); it never re-exports.
  Tests may import internals.
- Inside a domain: `types.py` (plain dataclasses/pydantic, no SQLAlchemy), `service` (business
  logic), `crud` (SQL, returns `types` directly), `rules` (pure functions, no DB). `service`
  and `crud` are packages (`service/<subject>.py`); split any module that passes ~400 lines.
- **One owner per table.** Only the owning domain inserts, updates or deletes its tables (listed
  in its `__init__` docstring). A higher domain's crud may read and join lower domains' tables.
  Shared SQL builders are exposed through the owner's service or types, not copied.
- **Upward effects** (a lower domain needing a higher one) use a callback parameter, or the call
  moves up into the router or Inngest step that orchestrates both.
- Routers hold no business logic, never touch the DB and never import crud. Their response
  schemas (`routers/<area>/schemas.py`) are the only HTTP contract.
- Naming by layer: routers use REST verbs (`create_`, `list_`, `get_`, `update_`, `delete_`),
  services use domain verbs (`register_`, `ingest_`), crud uses SQL verbs (`insert_`, `select_`,
  `update_`, `delete_`).
- `uv run lint-imports` (in pre-commit and CI, contracts in `backend/pyproject.toml`) enforces
  the boundaries. Never silence it with `ignore_imports`; fix the structure instead. A new
  domain gets its own contracts and a place in the layers contract.
- Async all the way from endpoint to DB. Never block the event loop.
- **Reuse before you copy.** When the same setup appears a second time (an LLM call, an
  external client, an error-to-status mapping, a pub/sub channel), make it one reusable class
  in `api/platform/` and give each use its own instance or subclass. Don't paste the
  boilerplate again. Keep plain functions for `rules`, `crud` and stateless services: a class
  has to hold configuration or state, or stand behind an interface tests can fake. See
  "Reusable classes" in `.claude/agents/clean-architect.md`.
- ORM models live in `backend/infrastructure/models/`, migrations in `backend/infrastructure/alembic/`.
- Tests: `tests/unit/` for logic (dependencies mocked) and `tests/integration/` for endpoints
  and DB access (real database). Both mirror the source tree (`tests/unit/api/platform/…`,
  `tests/unit/api/domains/<x>/…`) and share fixtures through `conftest.py`.
- LLM calls go through `pydantic-ai` (Anthropic). Embeddings come from Voyage AI. Background
  jobs run on Inngest.

## Frontend conventions

Detailed rules live in `.claude/agents/frontend-engineer.md` and the `react-component` skill.

- Bulletproof React. Imports flow one way: shared (`@/api`, `@/components`, `@/hooks`, `@/lib`, `@/utils`) → `@/features/*`
  → `@/routes`.
- **A feature never imports from another feature**, and shared code (`src/api`, `src/components`,
  `src/hooks`, `src/lib`, `src/utils`) never imports features or routes. ESLint enforces both
  (`import/no-restricted-paths` in `frontend/eslint.config.js`). Never silence it with
  `eslint-disable`. Fix the structure instead:
  - Code several features need moves to the shared layer: a hook goes in `src/hooks` (e.g.
    `@/hooks/useCurrentUser`), an API client goes in `src/api` (e.g. `@/api/users`), and a
    plain util goes in `src/utils` (e.g. `@/utils/authHint`).
  - A component that should render another feature's UI takes a slot prop (`children` or a
    named `ReactNode` prop) and the route fills it (e.g. `routes/__root.tsx` renders
    `<UserMenu menuItems={<AdminMenuItem />} />`).
  - A page that needs several features composes them in its route file under `src/routes/…`
    (e.g. `routes/settings/preferences.tsx`) and tests it with a `-<route>.spec.tsx` beside it.
- Components get one PascalCase folder with `index.tsx` (re-exports only), `Component.tsx`,
  `Component.spec.tsx`, and `useComponent.ts` when there is logic. Use named exports and
  functional components only.
- Server state goes through TanStack Query hooks in the feature's `api/`, built on the generated
  OpenAPI client (`src/api/openapi`, axios). Query keys live in `src/lib/query-keys.ts`.
- Use TanStack Form for forms. No `any`.
- shadcn components live in `src/components/ui`. Don't hand-edit them, and ask before adding new
  ones or new dependencies.
- New user-facing functionality gets unit tests and an e2e spec in `e2e/`.

## Workflow

- Issues are tracked in Linear under the `KER` team.
- Branch names: `kplatis/ker-<n>-<short-slug>`.
- Commits and PR titles: `<type>(<scope>): ker-<n> <description>`, enforced on PR titles by
  `.github/workflows/pr-title-lint.yml`. Types are
  `feat|fix|chore|docs|refactor|test|perf|ci|build|style|revert`. A scope is required and is
  one of `backend|frontend|full-stack|infra|docs`. `feat` bumps the minor version and
  everything else bumps the patch (semantic-version on main).
- PRs are squash-merged into `main`.
- **When opening a PR (you or any subagent), write the description using
  `.github/pull_request_template.md`.** Read the template first, keep its headings in order
  (currently `## Summary` and `## Proposed Changes`), and replace every `<placeholder>`. Keep it
  short and plain: a sentence or two for the summary, then bullets for the changes.
- A push to `main` runs the sharded e2e suite, tags a version and deploys to Railway. Keep e2e
  green: endpoint or UI changes often need matching updates in `e2e/`.

## Keeping docs current

[docs/features.md](docs/features.md) lists every supported feature, one line each. Update it
in the same PR when a change adds, removes or changes something a reader or admin can see or
use, or a pipeline step (ingestion, enrichment, ranking, newsletters). Move removed
features to its "Not supported" section instead of deleting them.

Update `docs/architecture/c4.md` in the same PR when a change:

- adds, removes or renames a container, external service, or background job (Inngest function)
- changes a key flow (ingestion, tagging, grouping, feed scoring, Top stories, newsletters, auth)
- changes how news scoring is calculated
- adds a new backend router area or frontend feature folder

Routine endpoints, UI tweaks and bug fixes don't need a C4 update.
