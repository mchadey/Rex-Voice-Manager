from fastapi import FastAPI, HTTPException, Depends, Request
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from .db import engine
from .auth import router, current

app = FastAPI(title="Rex Voice Manager", version="0.1.0-alpha", docs_url=None, redoc_url=None, openapi_url=None)

app.include_router(router)
from .pbx import router as pbx_router
app.include_router(pbx_router)
from .pbx_registry import router as registry_router
app.include_router(registry_router)
from .customers import router as customers_router
app.include_router(customers_router)
from .extensions import router as extensions_router
app.include_router(extensions_router)
from .ring_groups import router as ring_groups_router
app.include_router(ring_groups_router)
from .ivrs import router as ivrs_router
app.include_router(ivrs_router)
from .gateways import router as gateways_router
app.include_router(gateways_router)

@app.middleware("http")
async def no_cache(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response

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
def info(user=Depends(current)):
    return {"name": "Rex Voice Manager", "version": "0.1.0-alpha", "phase": "2E.3", "pbx_integration": "registry"}
