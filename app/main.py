import os
import socket
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Response
from app.database import DatabaseProbe
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

app = FastAPI(title="CloudPulse", version="1.0.0")
templates = Jinja2Templates(directory="app/templates")
database_probe = DatabaseProbe()


@app.get("/health")
def health() -> dict:
    return {"status": "healthy", "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/api/instance")
def instance() -> dict:
    return {
        "hostname": socket.gethostname(),
        "environment": os.getenv("ENVIRONMENT", "local"),
        "region": os.getenv("AWS_REGION", "local"),
        "version": os.getenv("APP_VERSION", "dev"),
    }


@app.get("/api/database")
def database(request: Request, response: Response) -> dict:
    if request.client is None or request.client.host not in {
        "127.0.0.1", "::1"
    }:
        raise HTTPException(status_code=403, detail="Forbidden")

    response.headers["Cache-Control"] = "no-store"
    secret_arn = os.getenv("DATABASE_SECRET_ARN")

    if not secret_arn:
        return {"configured": False, "reachable": False}

    reachable = database_probe.check(
        secret_arn, os.getenv("AWS_REGION")
    )

    if not reachable:
        response.status_code = 503

    return {"configured": True, "reachable": reachable}


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"environment": os.getenv("ENVIRONMENT", "local")},
    )
