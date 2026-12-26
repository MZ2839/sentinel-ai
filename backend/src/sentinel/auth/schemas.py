"""Request and response shapes for login."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from sentinel.auth.permissions import Role


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(pattern=r"^[^@\s\x00]+@[^@\s\x00]+$", max_length=254)
    password: SecretStr = Field(max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    name: str
    role: Role
