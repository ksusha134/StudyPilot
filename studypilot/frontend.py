"""Serve the self-contained StudyPilot browser interface."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

WEB_DIRECTORY = Path(__file__).resolve().parent / "web"


def mount_frontend(app: FastAPI) -> None:
    """Expose local UI assets without changing the existing REST API."""
    app.mount("/assets", StaticFiles(directory=WEB_DIRECTORY), name="assets")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(WEB_DIRECTORY / "index.html", media_type="text/html")
