# Default recipe
default:
    just --list

dev:
    just migrate
    just seed
    DEBUG=false docker compose up --build api_app frontend_app traefik

# Run the API with debugpy enabled, waiting for the VSCode debugger to attach on port 5678
debug:
    just migrate
    just seed
    DEBUG=true docker compose up --build api_app frontend_app traefik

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

# Rebuild a specific service (usage: just rebuild api_app)
rebuild service:
    docker compose up --build -d {{service}}

# Open a shell in a running container (usage: just shell api_app)
shell service:
    docker exec -it {{service}} /bin/bash

# Run Playwright end-to-end tests against the composed stack
e2e:
    export COOKIE_SECURE=false
    just migrate
    just seed
    docker compose up --build -d api_app frontend_app traefik
    docker compose --profile e2e run --build --rm playwright

# Open the Playwright UI to run and debug e2e tests interactively against the composed stack
e2e-ui:
    export COOKIE_SECURE=false
    just migrate
    just seed
    docker compose up --build -d api_app frontend_app traefik
    BASE_URL=http://localhost npx playwright test --ui

# Stop and remove all containers
down:
    docker compose down
