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
from .inbound_destinations import router as inbound_destinations_router
app.include_router(inbound_destinations_router)
from .dialplans import router as dialplans_router
app.include_router(dialplans_router)
from .devices import router as devices_router
app.include_router(devices_router)
from .emergency_routes import router as emergency_routes_router
app.include_router(emergency_routes_router)
from .schedules import router as schedules_router
app.include_router(schedules_router)
from .voicemails import router as voicemails_router
app.include_router(voicemails_router)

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
from .security_logs import router as security_router
app.include_router(security_router)

from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # Pydantic validation details can include the original password or code.
    if request.url.path.startswith("/api/auth/"):
        return JSONResponse(status_code=422, content={"detail": "Check the sign-in fields"})
    return await request_validation_exception_handler(request, exc)

from .directory import router as directory_router
app.include_router(directory_router)

from .users import router as users_router
app.include_router(users_router)

from .calls import router as call_router
app.include_router(call_router)
from .recordings import router as recordings_router
app.include_router(recordings_router)
from .audit_logs import router as audit_logs_router
app.include_router(audit_logs_router)
from .exports import router as exports_router
app.include_router(exports_router)
from .change_requests import router as change_requests_router
app.include_router(change_requests_router)
from .provisioning import router as provisioning_router
app.include_router(provisioning_router)
