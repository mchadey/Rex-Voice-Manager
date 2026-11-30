from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from .db import engine

app = FastAPI(title="Rex Voice Manager", version="0.1.0-alpha", docs_url=None, redoc_url=None, openapi_url=None)

@app.get("/api/health/live")
def live():
    return {"status": "ok"}

@app.get("/api/health/ready")
def ready():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM rex_settings LIMIT 1"))
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {"status": "ready", "database": "connected"}

@app.get("/api/info")
def info():
    return {"name": "Rex Voice Manager", "version": "0.1.0-alpha", "phase": "1A", "pbx_integration": "disabled"}
