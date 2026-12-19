"""Authentication request contracts."""
from typing import Annotated
from pydantic import Field
from .preprocessing import Input

Email = Annotated[str, Field(min_length=3, max_length=254)]
Password = Annotated[str, Field(min_length=1, max_length=256)]


class Register(Input):
    email: Email
    password: Password
    display_name: Annotated[str, Field(min_length=1, max_length=100)]


class Login(Input):
    email: Email
    password: Password


class ChangePassword(Input):
    current_password: Password
    new_password: Password
