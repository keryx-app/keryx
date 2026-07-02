# Default recipe
default:
    just --list

dev:
    just migrate
    docker compose up --build api_app

# View logs
logs service="":
    docker compose logs -f {{service}}

# Generate a new migration (usage: just makemigrations "my message")
makemigrations message="migration":
    MIGRATION_MESSAGE="{{message}}" docker compose --profile makemigrations run --rm makemigrations

# Apply migrations
migrate:
    docker compose --profile migrate run --rm migrate

# Rebuild a specific service (usage: just rebuild api_app)
rebuild service:
    docker compose up --build -d {{service}}

# Open a shell in a running container (usage: just shell api_app)
shell service:
    docker exec -it {{service}} /bin/bash