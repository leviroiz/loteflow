"""HTTP entry point for the LoteFlow public demo."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import __version__
from app.auth import (
    AuthenticatedUser,
    AuthService,
    public_demo_accounts,
)
from app.dependencies import (
    current_user,
    get_auth_service,
    get_consignment_service,
    get_settings,
    optional_current_user,
    require_admin,
    resolve_seller_code,
)
from app.services.consignments import (
    ConsignmentService,
    DemoScenario,
    DemoScenarioError,
    SellerNotFoundError,
)


APP_DIR = Path(__file__).resolve().parent
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Creates a fresh ignored SQLite database and seeds only public demo users.
    get_auth_service()
    yield


app = FastAPI(
    title="LoteFlow",
    description="Demonstração offline de acompanhamento de lotes consignados.",
    version=__version__,
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.mount(
    "/static",
    StaticFiles(directory=str(APP_DIR / "static"), check_dir=False),
    name="static",
)
templates = Jinja2Templates(directory=str(APP_DIR / "templates"))


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


def _error_response(
    status_code: int,
    code: str,
    message: str,
    *,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
        headers=headers,
    )


def _apply_response_guards(response: Response, path: str) -> Response:
    if path in {"/", "/login"} or path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "img-src 'self'; object-src 'none'; base-uri 'none'; "
        "frame-ancestors 'none'"
    )
    return response


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(
    request: Request, exception: StarletteHTTPException
) -> JSONResponse | PlainTextResponse:
    if not request.url.path.startswith("/api/"):
        message = (
            exception.detail
            if isinstance(exception.detail, str)
            else "Não foi possível abrir esta página."
        )
        return PlainTextResponse(str(message), status_code=exception.status_code)

    if isinstance(exception.detail, dict):
        code = str(exception.detail.get("code") or "request_failed")
        message = str(
            exception.detail.get("message") or "Não foi possível concluir a solicitação."
        )
    else:
        default_codes = {
            401: "authentication_required",
            403: "forbidden",
            404: "not_found",
            422: "invalid_request",
        }
        code = default_codes.get(exception.status_code, "request_failed")
        message = "Não foi possível concluir a solicitação."
    return _error_response(
        exception.status_code,
        code,
        message,
        headers=exception.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, _: RequestValidationError
) -> JSONResponse | PlainTextResponse:
    if request.url.path.startswith("/api/"):
        return _error_response(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "invalid_request",
            "Revise os campos informados e tente novamente.",
        )
    return PlainTextResponse(
        "Solicitação inválida.", status_code=status.HTTP_422_UNPROCESSABLE_ENTITY
    )


@app.exception_handler(DemoScenarioError)
async def demo_scenario_exception_handler(
    _: Request, __: DemoScenarioError
) -> JSONResponse:
    return _error_response(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "demo_unavailable",
        "Falha simulada: tente carregar os dados novamente.",
    )


@app.exception_handler(SellerNotFoundError)
async def seller_not_found_exception_handler(
    _: Request, __: SellerNotFoundError
) -> JSONResponse:
    return _error_response(
        status.HTTP_404_NOT_FOUND,
        "seller_not_found",
        "Vendedor de demonstração não encontrado.",
    )


@app.exception_handler(Exception)
async def unexpected_exception_handler(
    request: Request, exception: Exception
) -> JSONResponse | PlainTextResponse:
    logger.error(
        "Unhandled application error",
        exc_info=(type(exception), exception, exception.__traceback__),
    )
    if request.url.path.startswith("/api/"):
        return _apply_response_guards(
            _error_response(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "internal_error",
                "Ocorreu um erro inesperado. Tente novamente.",
            ),
            request.url.path,
        )
    return _apply_response_guards(
        PlainTextResponse(
            "Não foi possível abrir esta página.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ),
        request.url.path,
    )


@app.middleware("http")
async def add_response_guards(request: Request, call_next):
    response = await call_next(request)
    return _apply_response_guards(response, request.url.path)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def home(
    request: Request,
    user: AuthenticatedUser | None = Depends(optional_current_user),
):
    if user is None:
        return RedirectResponse(
            url="/login", status_code=status.HTTP_303_SEE_OTHER
        )
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"user": user.public_dict()},
    )


@app.get("/login", response_class=HTMLResponse, include_in_schema=False)
async def login_page(
    request: Request,
    user: AuthenticatedUser | None = Depends(optional_current_user),
):
    if user is not None:
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    settings = get_settings()
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={
            "demo_accounts": (
                public_demo_accounts() if settings.demo_seed_users else []
            )
        },
    )


@app.get("/health", tags=["status"])
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/status", tags=["status"])
async def api_status() -> dict[str, str]:
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": __version__,
        "mode": "demo",
        "data_source": "synthetic",
    }


@app.get("/api/auth/demo-accounts", tags=["authentication"])
async def demo_accounts() -> dict[str, Any]:
    settings = get_settings()
    enabled = settings.demo_seed_users
    return {
        "mode": "demo",
        "notice": (
            "Credenciais públicas válidas somente para dados sintéticos."
            if enabled
            else "Personas de demonstração desativadas neste ambiente."
        ),
        "accounts": public_demo_accounts() if enabled else [],
    }


@app.post("/api/auth/login", tags=["authentication"])
def login(
    credentials: LoginRequest,
    service: AuthService = Depends(get_auth_service),
):
    authenticated = service.login(credentials.username, credentials.password)
    if authenticated is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "invalid_credentials",
                "message": "Usuário ou senha inválidos.",
            },
        )

    user, token = authenticated
    response = JSONResponse({"user": user.public_dict()})
    response.set_cookie(
        key=service.cookie_name,
        value=token,
        max_age=service.session_ttl_seconds,
        path="/",
        secure=service.cookie_secure,
        httponly=True,
        samesite="strict",
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/auth/me", tags=["authentication"])
async def authenticated_user(
    user: AuthenticatedUser = Depends(current_user),
) -> dict[str, dict[str, str | int | None]]:
    return {"user": user.public_dict()}


@app.post("/api/auth/logout", tags=["authentication"])
async def logout(
    request: Request,
    service: AuthService = Depends(get_auth_service),
):
    service.logout(request.cookies.get(service.cookie_name))
    response = JSONResponse({"ok": True})
    response.delete_cookie(
        key=service.cookie_name,
        path="/",
        secure=service.cookie_secure,
        httponly=True,
        samesite="strict",
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/sellers", tags=["consignments"])
async def sellers(
    user: AuthenticatedUser = Depends(current_user),
    service: ConsignmentService = Depends(get_consignment_service),
) -> list[dict[str, str | int]]:
    available_sellers = service.sellers()
    if user.role == "admin":
        return available_sellers
    return [
        seller
        for seller in available_sellers
        if seller["code"] == user.seller_code
    ]


@app.get("/api/consignments", tags=["consignments"])
async def consignments(
    seller_code: int = Depends(resolve_seller_code),
    scenario: DemoScenario = Query(default=DemoScenario.DATA),
    delay_ms: int | None = Query(default=None, ge=0, le=5_000),
    service: ConsignmentService = Depends(get_consignment_service),
) -> dict[str, Any]:
    return await service.seller_dashboard(
        seller_code,
        scenario=scenario,
        delay_ms=delay_ms,
    )


@app.get("/api/admin/consignments", tags=["consignments"])
async def admin_consignments(
    _: AuthenticatedUser = Depends(require_admin),
    scenario: DemoScenario = Query(default=DemoScenario.DATA),
    delay_ms: int | None = Query(default=None, ge=0, le=5_000),
    service: ConsignmentService = Depends(get_consignment_service),
) -> dict[str, Any]:
    return await service.admin_dashboard(
        scenario=scenario,
        delay_ms=delay_ms,
    )
