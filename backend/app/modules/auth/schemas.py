from uuid import UUID
from typing import Literal
from pydantic import SecretStr
from ...core.contracts import Model

Role = Literal["user", "admin"]

class Login(Model):
    email: str
    password: SecretStr

class Register(Login):
    name: str

class UpdateProfile(Model):
    name: str

class User(Model):
    id: UUID
    email: str
    name: str
    role: Role

class Token(Model):
    csrf_token: str

class LoginResult(Token):
    user: User
