from uuid import UUID
from typing import Literal
from pydantic import SecretStr
from ...core.contracts import Model, UTC

Role = Literal["user", "admin"]

class Login(Model):
    email: str
    password: SecretStr

class Register(Login):
    name: str

class UpdateProfile(Model):
    name: str

class ChangePassword(Model):
    current_password: SecretStr
    new_password: SecretStr
    confirm_password: SecretStr

class AvatarResult(Model):
    avatar_url: str
    updated_at: UTC

class User(Model):
    id: UUID
    email: str
    name: str
    role: Role
    avatar_url: str | None = None

class Token(Model):
    csrf_token: str

class LoginResult(Token):
    user: User
