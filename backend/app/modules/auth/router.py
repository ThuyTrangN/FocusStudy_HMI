from fastapi import APIRouter, Depends
from .schemas import Register, User, Login, LoginResult, Token
from . import service
from ...core.dependencies import require_identity
from ...core.errors import STUB_RESPONSES

router = APIRouter(tags=["auth"], responses=STUB_RESPONSES)


@router.post("/auth/register", status_code=201)
def register(body: Register) -> User:
    return service.register(body)


@router.post("/auth/login", status_code=200)
def login(body: Login) -> LoginResult:
    return service.login(body)


@router.post("/auth/logout", status_code=204, dependencies=[Depends(require_identity)])
def logout() -> None:
    return service.logout()


@router.get("/auth/me", status_code=200, dependencies=[Depends(require_identity)])
def profile() -> User:
    return service.profile()


@router.get("/auth/csrf", status_code=200, dependencies=[Depends(require_identity)])
def csrf() -> Token:
    return service.csrf()
