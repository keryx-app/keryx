import uvicorn
from fastapi import FastAPI

from api.logger import configure_logging
from api.routers import ingest
from api.routers.auth import api as auth
from api.routers.news_sources import api as news_sources

configure_logging()

app = FastAPI()

app.include_router(ingest.router, prefix="/ingest", tags=["Ingest"])
app.include_router(news_sources.router, prefix="/news-sources", tags=["News Sources"])
app.include_router(auth.router)


@app.get("/health")
async def health_check():
    return {"message": "API is healthy"}


def main():
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
