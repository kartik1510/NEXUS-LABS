"""FastAPI dependencies: the app-wide objects live on ``app.state`` (set by ``create_app``)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from app.core.errors import AppError
from app.ml.catalog import Catalog
from app.services.analysis_service import AnalysisService
from app.services.auth_service import AuthService, UserRecord


def get_catalog(request: Request) -> Catalog:
    catalog: Catalog | None = request.app.state.catalog
    if catalog is None:
        raise AppError("not_ready")
    return catalog


def get_service(request: Request) -> AnalysisService:
    service: AnalysisService | None = request.app.state.service
    if service is None:
        raise AppError("not_ready")
    return service


def get_auth(request: Request) -> AuthService | None:
    """The account service, or None when accounts are off."""
    auth: AuthService | None = request.app.state.auth
    return auth


def bearer_token(request: Request) -> str | None:
    """The token from an ``Authorization: Bearer`` header, if there is one."""
    header = request.headers.get("authorization", "")
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer":
        return None
    token = value.strip()
    return token or None


def current_user(request: Request) -> UserRecord | None:
    """The signed-in user.

    None when accounts are off: the app then behaves as it did before accounts existed. When
    accounts are on, a missing or dead session is an ``unauthorized`` error.
    """
    auth = get_auth(request)
    if auth is None:
        return None
    token = bearer_token(request)
    if token is None:
        raise AppError("unauthorized")
    user = auth.authenticate(token)
    if user is None:
        raise AppError("unauthorized")
    return user


CatalogDep = Annotated[Catalog, Depends(get_catalog)]
ServiceDep = Annotated[AnalysisService, Depends(get_service)]
UserDep = Annotated[UserRecord | None, Depends(current_user)]
AuthDep = Annotated[AuthService | None, Depends(get_auth)]
