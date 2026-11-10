from uuid import UUID
from pydantic import SecretStr
from ...core.contracts import Model

class Login(Model):
    email: str
    password: SecretStr

class Register(Login):
    name: str

class User(Model):
    id: UUID
    email: str
    name: str

class Token(Model):
    csrf_token: str

class LoginResult(Token):
    user: User
