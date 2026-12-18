"""Versioned workflow definitions and execution requests."""
from typing import Annotated, Literal

from pydantic import Field, StrictBool

from .feature_engineering import RunId
from .preprocessing import Input

NodeId = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,48}$")]
Stage = Literal["source", "profile", "clean", "explore", "prepare", "engineer",
                "compare", "optimize", "model", "evaluate", "explain", "predict", "export"]


class Node(Input):
    id: NodeId
    stage: Stage
    config: dict = Field(default_factory=dict)
    artifact_id: RunId | None = None
    skip: StrictBool = False
    x: float = Field(0, ge=-20000, le=20000)
    y: float = Field(0, ge=-20000, le=20000)


class Edge(Input):
    source: NodeId
    target: NodeId


class Definition(Input):
    name: str = Field(min_length=1, max_length=120)
    sheet: str | None = Field(None, max_length=31)
    version_id: str = Field(pattern=r"^(original-[0-9a-f]{24}|[0-9a-f]{32})$")
    nodes: list[Node] = Field(min_length=1, max_length=24)
    edges: list[Edge] = Field(default_factory=list, max_length=48)


class Update(Definition):
    revision: int = Field(ge=1, strict=True)


class PreviewRequest(Input):
    revision: int = Field(ge=1, strict=True)
    targets: list[NodeId] = Field(default_factory=list, max_length=24)


class Start(PreviewRequest):
    preview_identity: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    authorize_fitting: StrictBool = False
    request_id: RunId


class Step(Input):
    node: NodeId
    attempt_id: RunId
    retry: StrictBool = False
