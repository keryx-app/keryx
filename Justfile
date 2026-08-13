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
# kerykes_db `just dev` uses.
e2e:
    just e2e-db-reset
    COOKIE_SECURE=false POSTGRES_DB=kerykes_e2e_db docker compose up --build -d api_app frontend_app traefik
    COOKIE_SECURE=false docker compose --profile e2e run --build --rm playwright

# Open the Playwright UI to run and debug e2e tests interactively against the composed stack
e2e-ui:
    just e2e-db-reset
    COOKIE_SECURE=false POSTGRES_DB=kerykes_e2e_db docker compose up --build -d api_app frontend_app traefik
    BASE_URL=http://localhost npx playwright test --ui

# Stop and remove all containers
down:
    docker compose down
