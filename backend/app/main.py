"""FastAPI application factory and route registration."""

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from .database import initialize_schema
from .config import settings
from .routers import admin, auth, staff, student


def create_app() -> FastAPI:
    """Create the API app and register the role-separated route groups."""
    initialize_schema()
    application = FastAPI(title="Privacy Preserving University Analysis", version="1.0.0")

    @application.get("/")
    def health() -> dict[str, str]:
        """Provide a simple API root endpoint for server and deployment checks."""
        return {"status": "ok", "service": "Privacy Preserving University Analysis"}

    @application.exception_handler(RequestValidationError)
    async def validation_error_without_inputs(request: Request, error: RequestValidationError) -> JSONResponse:
        """Keep submitted values, including passwords, out of validation responses."""
        safe_errors = [{key: value for key, value in item.items() if key != "input"}
                       for item in error.errors()]
        return JSONResponse(status_code=422, content={"detail": jsonable_encoder(safe_errors)})

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["X-Total-Count"],
    )
    for route_group in (auth.router, admin.router, staff.router, student.router):
        application.include_router(route_group, prefix="/api")
    return application


app = create_app()
