# Default recipe
default:
    just --list

dev:
    just migrate
    just seed
    DEBUG=false docker compose up --build api_app frontend_app traefik inngest

# Run the API with debugpy enabled, waiting for the VSCode debugger to attach on port 5678
debug:
    just migrate
    just seed
    DEBUG=true docker compose up --build api_app frontend_app traefik inngest

# View logs
logs service="":
    docker compose logs -f {{service}}

# Generate a new migration (usage: just makemigrations "my message")
makemigrations message="migration":
    MIGRATION_MESSAGE="{{message}}" docker compose --profile makemigrations run --build --rm makemigrations

# Apply migrations
migrate:
    docker compose --profile migrate run --build --rm migrate

# Seed the database with initial data
seed:
    docker compose --profile seed run --build --rm seed

# Create (if missing) and migrate the kerykes_test_db database used by backend
# integration tests, on the same local postgres instance as dev -- but kept
# separate from the kerykes_db database local dev uses. Run once, and again
# whenever migrations change.
test-db-setup:
    docker compose up -d --wait postgres
    docker exec postgres psql -U ${POSTGRES_USER:-kerykes_user} -d ${POSTGRES_DB:-kerykes_db} -tc \
        "SELECT 1 FROM pg_database WHERE datname = 'kerykes_test_db'" | grep -q 1 || \
        docker exec postgres psql -U ${POSTGRES_USER:-kerykes_user} -d ${POSTGRES_DB:-kerykes_db} -c \
        "CREATE DATABASE kerykes_test_db"
    cd backend && \
        POSTGRES_HOST=localhost POSTGRES_PORT=5433 POSTGRES_DB=kerykes_test_db \
        POSTGRES_USER=${POSTGRES_USER:-kerykes_user} POSTGRES_PASSWORD=${POSTGRES_PASSWORD:-kerykes_pass} \
        uv run alembic upgrade head

# Run backend integration tests against kerykes_test_db (run `just test-db-setup` first)
test-integration:
    cd backend && uv run pytest tests/integration

# Rebuild a specific service (usage: just rebuild api_app)
rebuild service:
    docker compose up --build -d {{service}}

# Open a shell in a running container (usage: just shell api_app)
shell service:
    docker exec -it {{service}} /bin/bash

# Reset (drop + recreate) and migrate+seed kerykes_e2e_db, on the same local
# postgres instance as dev but kept separate from kerykes_db -- so e2e's
# seeded news (see backend/scripts/seed_news.py) stays static across runs
# regardless of anything you've RSS-ingested into kerykes_db via `just dev`.
# Dropped and recreated (not just created once, unlike test-db-setup) so
# every e2e run starts from the same clean state migrate+seed produces.
e2e-db-reset:
    docker compose up -d --wait postgres
    docker exec postgres psql -U ${POSTGRES_USER:-kerykes_user} -d ${POSTGRES_DB:-kerykes_db} -c \
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'kerykes_e2e_db'"
    docker exec postgres psql -U ${POSTGRES_USER:-kerykes_user} -d ${POSTGRES_DB:-kerykes_db} -c \
        "DROP DATABASE IF EXISTS kerykes_e2e_db"
    docker exec postgres psql -U ${POSTGRES_USER:-kerykes_user} -d ${POSTGRES_DB:-kerykes_db} -c \
        "CREATE DATABASE kerykes_e2e_db"
    POSTGRES_DB=kerykes_e2e_db docker compose --profile migrate run --build --rm migrate
    POSTGRES_DB=kerykes_e2e_db docker compose --profile seed run --build --rm seed

# Run Playwright end-to-end tests against the composed stack, using a
# freshly-reset, dedicated e2e database (see e2e-db-reset) instead of the
# kerykes_db `just dev` uses. `shard`, if given, is a Playwright
# `--shard=X/N` value (e.g. "1/4") -- CI runs four instances of this job in
# a matrix, each against its own stack on its own runner, to cut total e2e
# wall-clock time without raising the docker-compose stack's worker cap
# (see playwright.config.ts for why that cap stays fixed: more workers
# sharing one stack's CPU is what caused flaky timeouts in the first
# place, whereas sharding gives each slice of tests its own dedicated
# runner instead). `inngest` is included so any e2e test that depends on a
# real background job completing (e.g. e2e/news-summary.spec.ts's summary
# generation) actually gets one -- api_app's own event sends succeed either
# way, but with no dev server listening, nothing ever runs the function and
# the event's target just sits at whatever status it was created with.
e2e shard="":
    just e2e-db-reset
    COOKIE_SECURE=false POSTGRES_DB=kerykes_e2e_db VITE_E2E=true ENABLE_TEST_ENDPOINTS=true docker compose up --build --force-recreate -d api_app frontend_app traefik inngest
    # POSTGRES_DB=kerykes_e2e_db (and VITE_E2E=true, ENABLE_TEST_ENDPOINTS=true)
    # is required here too, not just on the line above -- playwright
    # depends_on traefik, which
    # depends_on [api_app, frontend_app], so `run playwright` re-resolves
    # api_app's/frontend_app's desired config as part of satisfying that
    # chain. Without this, that resolution falls back to the defaults,
    # which differ from what was just started above, so Compose recreates
    # those services right before the tests run -- confirmed via `docker
    # exec api_app env` showing POSTGRES_DB flip from kerykes_e2e_db to
    # kerykes_db between the previous line and this one.
    # kerykes_db is never migrated as part of e2e, so every request that
    # touches the DB then fails with e.g. `relation "users" does not
    # exist`. --force-recreate above is a second line of defense in case
    # api_app's own config resolution is ever similarly inconsistent.
    COOKIE_SECURE=false POSTGRES_DB=kerykes_e2e_db VITE_E2E=true ENABLE_TEST_ENDPOINTS=true docker compose --profile e2e run --build --rm playwright {{ if shard == "" { "" } else { "npx playwright test --shard=" + shard } }}

# Open the Playwright UI to run and debug e2e tests interactively against the composed stack
e2e-ui:
    just e2e-db-reset
    # --force-recreate: without it, api_app has intermittently come up
    # still pointed at the default kerykes_db instead of kerykes_e2e_db
    # (POSTGRES_DB below), even freshly after `docker compose down -v` --
    # confirmed by directly inspecting `docker exec api_app env`, which
    # showed POSTGRES_DB=kerykes_db on an affected run despite this exact
    # command line specifying kerykes_e2e_db. Since kerykes_db is never
    # migrated as part of e2e, that leaves api_app unable to query any
    # table (e.g. login fails with `relation "users" does not exist`).
    # Forcing recreation removes whatever timing/caching decision was
    # producing that stale value.
    COOKIE_SECURE=false POSTGRES_DB=kerykes_e2e_db VITE_E2E=true ENABLE_TEST_ENDPOINTS=true docker compose up --build --force-recreate -d api_app frontend_app traefik inngest
    BASE_URL=http://localhost npx playwright test --ui

# Stop and remove all containers
down:
    docker compose down
