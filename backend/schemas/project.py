from typing import Annotated
from pydantic import Field, StrictBool
from .preprocessing import Input


class ProjectBody(Input):
    name: Annotated[str, Field(min_length=1,max_length=120)]
    description: Annotated[str, Field(max_length=1000)] = ""


class DeleteProject(Input):
    confirmed: StrictBool
