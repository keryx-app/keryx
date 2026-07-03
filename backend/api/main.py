from fastapi import FastAPI
import uvicorn

from api.logger import configure_logging
from api.routers import ingest

configure_logging()

app = FastAPI()

app.include_router(ingest.router, prefix="/ingest", tags=["Ingest"])


@app.get("/health")
async def health_check():
    return {"message": "API is healthy"}


def main():
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
