import uvicorn
from fastapi import FastAPI
from starlette.types import ASGIApp, Receive, Scope, Send

from api.logger import configure_logging
from api.routers.admin import api as admin
from api.routers.auth import api as auth
from api.routers.news import api as news
from api.routers.news_sources import api as news_sources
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


app = FastAPI(title="Keryx API", version=get_app_version())
app.add_middleware(ForwardedPrefixMiddleware)

app.include_router(admin.router, prefix="/admin")
app.include_router(news_sources.router, prefix="/news-sources", tags=["News Sources"])
app.include_router(news.router, prefix="/news", tags=["News"])
app.include_router(auth.router)
app.include_router(users_me.router, prefix="/users/me", tags=["Users"])


@app.get("/health", operation_id="healthCheck")
async def health_check():
    return {"message": "API is healthy", "version": get_app_version()}


def main():
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
