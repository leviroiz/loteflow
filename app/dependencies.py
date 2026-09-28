"""FastAPI dependency providers and authorization boundaries."""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends, HTTPException, Query, Request, status

from app.auth import AuthenticatedUser, AuthService, AuthStore
from app.config import Settings
from app.services.consignments import ConsignmentService


def _http_error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message},
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings.from_env()


@lru_cache(maxsize=1)
def get_auth_service() -> AuthService:
    settings = get_settings()
    store = AuthStore(settings.auth_db_path)
    if settings.demo_seed_users:
        store.seed_demo_accounts()
    return AuthService(
        store,
        session_ttl_seconds=settings.auth_session_ttl_seconds,
        cookie_name=settings.auth_cookie_name,
        cookie_secure=settings.auth_cookie_secure,
    )


@lru_cache(maxsize=1)
def get_consignment_service() -> ConsignmentService:
    return ConsignmentService(get_settings())


def current_user(
    request: Request,
    service: AuthService = Depends(get_auth_service),
) -> AuthenticatedUser:
    user = service.current_user(request.cookies.get(service.cookie_name))
    if user is None:
        raise _http_error(
            status.HTTP_401_UNAUTHORIZED,
            "authentication_required",
            "Faça login para continuar.",
        )
    return user


def optional_current_user(
    request: Request,
    service: AuthService = Depends(get_auth_service),
) -> AuthenticatedUser | None:
    return service.current_user(request.cookies.get(service.cookie_name))


def require_admin(
    user: AuthenticatedUser = Depends(current_user),
) -> AuthenticatedUser:
    if user.role != "admin":
        raise _http_error(
            status.HTTP_403_FORBIDDEN,
            "admin_required",
            "Esta visualização exige o perfil administrativo.",
        )
    return user


def resolve_seller_code(
    seller: int | None = Query(default=None, gt=0),
    user: AuthenticatedUser = Depends(current_user),
) -> int:
    if user.role == "seller":
        if seller is not None and seller != user.seller_code:
            raise _http_error(
                status.HTTP_403_FORBIDDEN,
                "seller_scope_denied",
                "Esta carteira não está disponível para o usuário atual.",
            )
        return int(user.seller_code)

    if seller is None:
        raise _http_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "seller_required",
            "Informe o vendedor que deseja consultar.",
        )
    return seller

