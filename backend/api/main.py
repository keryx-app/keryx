import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from api.platform.errors import DomainError
from api.platform.logger import configure_logging
from api.platform.settings import get_app_settings
from api.routers.admin import api as admin
from api.routers.auth import api as auth
from api.routers.chat import api as chat
from api.routers.entities import api as entities
from api.routers.inngest import mount_inngest
from api.routers.news import api as news
from api.routers.news_feeds import api as news_feeds
from api.routers.newsletter import api as newsletter
from api.routers.share import api as share
from api.routers.stories import api as stories
from api.routers.tags import api as tags
from api.routers.testing import api as testing
from api.routers.top_stories import api as top_stories
from api.routers.users_me import api as users_me
from api.version import get_app_version

configure_logging()


class ForwardedPrefixMiddleware:
    """Sets root_path from X-Forwarded-Prefix so docs/openapi URLs are correct behind
    Traefik's stripprefix."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers = dict(scope["headers"])
            prefix = headers.get(b"x-forwarded-prefix")
            if prefix:
                scope["root_path"] = prefix.decode()
        await self.app(scope, receive, send)


_docs_enabled = get_app_settings().enable_docs

app = FastAPI(
    title="Keryx API",
    version=get_app_version(),
    docs_url="/docs" if _docs_enabled else None,
    redoc_url="/redoc" if _docs_enabled else None,
    openapi_url="/openapi.json" if _docs_enabled else None,
)
app.add_middleware(ForwardedPrefixMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=[])


@app.exception_handler(DomainError)
async def domain_error_handler(_: Request, exc: DomainError) -> JSONResponse:
    """Any domain error a route lets through becomes its base's status code,
    with the same `{"detail": ...}` body an `HTTPException` sends, plus the
    error's own `details()`."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": str(exc), **exc.details()},
    )


app.include_router(admin.router, prefix="/admin")
app.include_router(news_feeds.router, prefix="/news-feeds", tags=["News Feeds"])
app.include_router(news.router, prefix="/news", tags=["News"])
app.include_router(stories.router, prefix="/stories", tags=["Stories"])
app.include_router(chat.router, prefix="/stories", tags=["Chat"])
app.include_router(top_stories.router, prefix="/top-stories", tags=["Top Stories"])
app.include_router(tags.router, prefix="/tags", tags=["Tags"])
app.include_router(entities.router, prefix="/entities", tags=["Entities"])
app.include_router(newsletter.router, prefix="/newsletter", tags=["Newsletter"])
app.include_router(share.router, prefix="/s")
app.include_router(auth.router)
app.include_router(users_me.router, prefix="/users/me", tags=["Users"])
if get_app_settings().enable_test_endpoints:
    app.include_router(testing.router, prefix="/testing", tags=["Testing"])
mount_inngest(app)


@app.get("/health", operation_id="healthCheck")
async def health_check():
    return {"message": "API is healthy", "version": get_app_version()}


def main():
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
