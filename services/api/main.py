from pathlib import Path
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse
from sqlmodel import SQLModel

from services.api.database import engine
from services.api.incidents import (
    CsvInputError,
    analyze,
    load_records_from_text,
    results_csv_bytes,
    summary_for_api,
)
from services.api.models import CsvAnalysisResponse
from services.api.routes.suppliers import router as suppliers_router
from services.api.routes.auth import router as auth_router
from services.api.routes.incidents import router as incidents_router
from services.api.routes.knowledge import router as knowledge_router
from services.api.routes.agent import router as agent_router, chat_ws_router
from services.api.routes.profiles import router as profiles_router
from services.api.routes.users import router as users_router
from services.api.routes.telemetry import router as telemetry_router
from services.api.routes.tasks import router as tasks_router
from services.api.routes.memory import router as memory_router
from services.api.routes.rfp import router as rfp_router
from services.reporting.router import router as reporting_router
from services.api.routers.inventory import router as inventory_router
from services.api.security import CurrentUser


@asynccontextmanager
async def lifespan(app: FastAPI):
    SQLModel.metadata.create_all(engine)
    yield


app = FastAPI(title="Nexova Incidents API", version="1.0.0", lifespan=lifespan)
app.include_router(suppliers_router)
app.include_router(auth_router)
app.include_router(profiles_router)
app.include_router(users_router)
app.include_router(incidents_router)
app.include_router(knowledge_router)
app.include_router(agent_router)
app.include_router(chat_ws_router)
app.include_router(inventory_router)
app.include_router(telemetry_router)
app.include_router(reporting_router)
app.include_router(tasks_router)
app.include_router(memory_router)
app.include_router(rfp_router)
latest_report_csv = None
logger = logging.getLogger(__name__)
timing_logger = logging.getLogger("api.timing")


@app.middleware("http")
async def timing_middleware(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - start) * 1000
    timing_logger.info(
        "%s %s → %s | %.1fms",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response

VALIDATION_FIELDS = {
    "email", "password", "new_password", "current_password", "name", "phone",
    "address", "role", "is_active", "title", "description", "category",
    "status", "origin", "branch", "monthly_rate", "currency", "country",
    "categories", "contract_renewal_date", "contact_email", "notes", "file",
    "sku", "office", "asset_id", "quantity", "supplier", "supplier_id", "unit_cost",
    "product_category", "programme_id", "exit_type", "assigned_to", "week_start",
}

HTTP_ERROR_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    409: "conflict",
    415: "unsupported_media_type",
    422: "validation_error",
}


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(
    request: Request, error: RequestValidationError
):
    errors = []
    for item in error.errors():
        location = item.get("loc", ())
        candidate = str(location[-1]) if location else "request"
        field = candidate if candidate in VALIDATION_FIELDS else "request"
        errors.append(
            {
                "field": field,
                "message": "El valor es obligatorio o no tiene un formato permitido.",
            }
        )
    if not request.url.path.startswith("/api/incidents"):
        return JSONResponse(
            status_code=422,
            content={"detail": errors, "code": "validation_error", "status_code": 422},
        )
    return JSONResponse(
        status_code=400,
        content={
            "message": "La solicitud contiene datos no válidos.",
            "errors": errors,
            "code": "validation_error",
            "status_code": 400,
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, error: Exception):
    logger.error("Unhandled API error (type=%s)", type(error).__name__)
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Error interno del servidor.",
            "code": "internal_server_error",
            "status_code": 500,
        },
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, error: StarletteHTTPException):
    return JSONResponse(
        status_code=error.status_code,
        content={
            "detail": error.detail,
            "code": HTTP_ERROR_CODES.get(error.status_code, "http_error"),
            "status_code": error.status_code,
        },
        headers=error.headers,
    )


@app.post("/api/incidents/analyze", response_model=CsvAnalysisResponse)
async def analyze_incidents(
    current_user: CurrentUser,
    file: UploadFile = File(...),
):
    global latest_report_csv

    try:
        filename = Path(file.filename or "").name
        if not filename or Path(filename).suffix.lower() != ".csv":
            raise HTTPException(status_code=415, detail="Selecciona un archivo con extensión .csv.")

        try:
            contents = await file.read()
        except (OSError, RuntimeError) as error:
            raise HTTPException(status_code=500, detail="No se pudo leer el archivo cargado.") from error
        if not contents:
            raise HTTPException(status_code=400, detail="El archivo CSV está vacío.")
        try:
            rows = load_records_from_text(contents)
        except CsvInputError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
    finally:
        await file.close()

    results = analyze(rows)
    summary = summary_for_api(results, "Archivo CSV")
    latest_report_csv = results_csv_bytes(results)
    return summary


@app.get("/api/incidents/results/report", response_model=None)
async def download_latest_report(current_user: CurrentUser):
    if latest_report_csv is None:
        raise HTTPException(
            status_code=404,
            detail="Todavía no hay un análisis disponible para descargar.",
        )
    return Response(
        content=latest_report_csv,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="results.csv"'},
    )


frontend_path = Path(__file__).resolve().parents[2] / "uis" / "backoffice"
app.mount("/", StaticFiles(directory=frontend_path, html=True), name="backoffice")