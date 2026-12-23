"""FastAPI application entrypoint."""

from fastapi import FastAPI

from app.routers import reviews

app = FastAPI(
    title="CanvasOTT — Reviews API",
    description="Reviews with edit history, category trends, and async access logging.",
    version="1.0.0",
)

app.include_router(reviews.router)


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok"}
