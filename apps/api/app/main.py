"""FastAPI application entrypoint for Insyte API."""

from fastapi import FastAPI

app = FastAPI(
    title="Insyte API",
    version="0.1.0",
    description="Authoritative backend API for Insyte Level 1 Chart Foundations MVP.",
)


@app.get("/api/v1/health/live", tags=["health"])
def health_live() -> dict[str, str]:
    """Liveness probe returning service status without exposing internals."""
    return {"status": "ok"}
