from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def strip_labels(cls, value, info: ValidationInfo):
        # Preserve password bytes exactly; normalize only human-readable fields.
        if isinstance(value, str) and "password" not in info.field_name:
            return (
                value.strip().lower()
                if info.field_name == "username"
                else value.strip()
            )
        return value


class Login(Input):
    username: str = Field(min_length=3, max_length=60, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=1, max_length=128)


class PasswordChange(Input):
    old_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class RoleInput(Input):
    name: str = Field(min_length=2, max_length=60)
    code: str = Field(min_length=2, max_length=60, pattern=r"^[a-z][a-z0-9_]*$")
    description: str = Field(default="", max_length=240)
    data_scope: Literal["ALL", "DEPT", "DEPT_TREE", "SELF", "CUSTOM"]
    custom_dept_ids: list[int] = Field(default_factory=list, max_length=100)
    permission_ids: list[int] = Field(default_factory=list, max_length=100)


class RoleUpdate(RoleInput):
    revision: int = Field(ge=1)


class UserCreate(Input):
    username: str = Field(min_length=3, max_length=60, pattern=r"^[a-zA-Z0-9_.-]+$")
    name: str = Field(min_length=2, max_length=60)
    password: str = Field(min_length=10, max_length=128)
    department_id: int = Field(gt=0)
    role_ids: list[int] = Field(min_length=1, max_length=20)


class UserUpdate(Input):
    revision: int = Field(ge=1)
    name: str = Field(min_length=2, max_length=60)
    department_id: int = Field(gt=0)
    role_ids: list[int] = Field(min_length=1, max_length=20)
    enabled: bool


class DepartmentInput(Input):
    name: str = Field(min_length=2, max_length=80)
    parent_id: int | None = Field(default=None, gt=0)


class CustomerInput(Input):
    name: str = Field(min_length=2, max_length=100)
    industry: str = Field(min_length=2, max_length=60)
    contact: str = Field(default="", max_length=60)
    status: Literal["active", "prospect", "archived"] = "active"
    department_id: int = Field(gt=0)
    owner_id: int = Field(gt=0)


class CustomerUpdate(CustomerInput):
    revision: int = Field(ge=1)


class CheckInput(Input):
    permission_code: str = Field(max_length=80)
    resource_id: int | None = Field(default=None, gt=0)
