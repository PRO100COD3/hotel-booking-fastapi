from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# PostgreSQL не принимает нулевой символ в текстовых столбцах.
DatabaseText = Annotated[str, StringConstraints(pattern=r"^[^\x00]*$")]
Name = Annotated[
    DatabaseText, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]
Login = Annotated[
    str, StringConstraints(to_lower=True, pattern=r"^[a-zA-Z0-9_.-]{3,80}$")
]
Password = Annotated[str, Field(min_length=8, max_length=128)]


class Credentials(Input):
    login: Login
    password: Password


class Register(Credentials):
    first_name: Name
    last_name: Name


class UserInfo(Output):
    id: int
    first_name: str
    last_name: str
    login: str
    role: str


class Tokens(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class Refresh(Input):
    refresh_token: Annotated[str, Field(min_length=1, max_length=256)]


class ChangePassword(Input):
    old_password: Password
    new_password: Password
