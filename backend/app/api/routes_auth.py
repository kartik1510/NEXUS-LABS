"""Accounts: register, sign in, sign out, and who am I.

These endpoints only do anything when ``ENABLE_AUTH`` is true. ``GET /auth/status`` is always
there, so the web app can find out whether accounts are on before it shows anything about them.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from app.api.deps import AuthDep, UserDep, bearer_token
from app.core.errors import AppError
from app.schemas.error import ErrorOut

router = APIRouter(prefix="/auth", tags=["auth"])


class CredentialsIn(BaseModel):
    username: Annotated[str, Field(min_length=1, max_length=64)]
    password: Annotated[str, Field(min_length=1, max_length=256)]


class SessionOut(BaseModel):
    """The signed-in user and the token that keeps them signed in."""

    username: str
    token: str


class UserOut(BaseModel):
    username: str


class AuthStatusOut(BaseModel):
    """Whether this app has accounts at all."""

    enabled: bool


@router.get("/status", response_model=AuthStatusOut)
def auth_status(auth: AuthDep) -> AuthStatusOut:
    """Whether accounts are on. Always available, so the UI can ask before it shows anything."""
    return AuthStatusOut(enabled=auth is not None)


@router.post(
    "/register",
    response_model=SessionOut,
    status_code=201,
    responses={
        404: {"model": ErrorOut},
        409: {"model": ErrorOut},
        422: {"model": ErrorOut},
        429: {"model": ErrorOut},
    },
)
def register(credentials: CredentialsIn, auth: AuthDep) -> SessionOut:
    """Make an account and sign it in."""
    if auth is None:
        raise AppError("not_found")
    user, token = auth.register(credentials.username, credentials.password)
    return SessionOut(username=user.username, token=token)


@router.post(
    "/login",
    response_model=SessionOut,
    responses={
        401: {"model": ErrorOut},
        404: {"model": ErrorOut},
        422: {"model": ErrorOut},
        429: {"model": ErrorOut},
    },
)
def login(credentials: CredentialsIn, auth: AuthDep) -> SessionOut:
    """Sign in."""
    if auth is None:
        raise AppError("not_found")
    user, token = auth.login(credentials.username, credentials.password)
    return SessionOut(username=user.username, token=token)


@router.post(
    "/logout",
    status_code=204,
    responses={401: {"model": ErrorOut}, 404: {"model": ErrorOut}},
)
def logout(request: Request, auth: AuthDep) -> Response:
    """Sign out. The token is no longer accepted afterwards.

    The token comes in the ``Authorization`` header, like everywhere else: a token in a URL
    would end up in server logs and browser history.
    """
    if auth is None:
        raise AppError("not_found")
    token = bearer_token(request)
    if token is None:
        raise AppError("unauthorized")
    auth.logout(token)
    return Response(status_code=204)


@router.get("/me", response_model=UserOut, responses={401: {"model": ErrorOut}})
def me(user: UserDep) -> UserOut:
    """Who the caller is."""
    if user is None:
        raise AppError("unauthorized")
    return UserOut(username=user.username)
