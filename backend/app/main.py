from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.api.v1.router import api_router
from app.core.exceptions import AppException, app_exception_handler
from app.core.middleware import request_id_middleware
from app.core.config import settings

app = FastAPI(
    title="IntelliCareX API",
    description="Intelligent Hospital Management and Decision Support Platform",
    version="0.1.0",
)

# ---------------------------------------------------------
# Middleware
# ---------------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in settings.cors_origins.split(",")
        if origin.strip()
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.middleware("http")(request_id_middleware)

# ---------------------------------------------------------
# Exception handling
# ---------------------------------------------------------

app.add_exception_handler(
    AppException,
    app_exception_handler,
)

# ---------------------------------------------------------
# Routers
# ---------------------------------------------------------

app.include_router(health_router)

app.include_router(
    api_router,
    prefix="/api/v1",
)

# ---------------------------------------------------------
# Root endpoint
# ---------------------------------------------------------


@app.get("/")
def root():
    return {
        "name": "IntelliCareX API",
        "version": "0.1.0",
        "status": "operational",
    }
