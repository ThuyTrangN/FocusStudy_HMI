from .schemas import Register, User, Login, LoginResult, Token
from ...core.errors import unavailable


def register(body: Register) -> User:
    raise unavailable("auth.register")


def login(body: Login) -> LoginResult:
    raise unavailable("auth.login")


def logout() -> None:
    raise unavailable("auth.logout")


def profile() -> User:
    raise unavailable("auth.profile")


def csrf() -> Token:
    raise unavailable("auth.csrf")
