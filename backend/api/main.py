import uvicorn
from fastapi import FastAPI

from api.logger import configure_logging
from api.routers import ingest
from api.routers.auth import api as auth
from api.routers.news import api as news
from api.routers.news_sources import api as news_sources
from api.routers.users_me import api as users_me

configure_logging()

app = FastAPI()

app.include_router(ingest.router, prefix="/ingest", tags=["Ingest"])
app.include_router(news_sources.router, prefix="/news-sources", tags=["News Sources"])
app.include_router(news.router, prefix="/news", tags=["News"])
app.include_router(auth.router)
app.include_router(users_me.router, prefix="/users/me", tags=["Users"])


@app.get("/health")
async def health_check():
    return {"message": "API is healthy"}


def main():
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
