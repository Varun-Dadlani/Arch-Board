import re
from dataclasses import dataclass
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


SUPPORTED_TECHNOLOGIES = frozenset({
    "react",
    "angular",
    "vue",
    "fastapi",
    "django",
    "spring-boot",
    "express",
    "postgresql",
    "mysql",
    "mongodb",
    "redis",
    "rabbitmq",
    "object-storage",
})


class ComponentKind(str, Enum):
    FRONTEND = "frontend"
    BACKEND = "backend"
    DATABASE = "database"
    SUPPORTING = "supporting"
    OTHER = "other"


class Protocol(str, Enum):
    HTTP = "http"
    WEBSOCKET = "websocket"
    DATABASE = "database"
    MESSAGE = "message"
    UNSPECIFIED = "unspecified"


class ArchitectureNode(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(min_length=1, max_length=200)
    data: dict[str, Any] = Field(default_factory=dict)

    @field_validator("id")
    @classmethod
    def validate_id(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("node id cannot be blank")
        return value


class ArchitectureEdge(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str | None = None
    source: str = Field(min_length=1, max_length=200)
    target: str = Field(min_length=1, max_length=200)
    data: dict[str, Any] = Field(default_factory=dict)


class ArchitectureDocument(BaseModel):
    model_config = ConfigDict(extra="allow")

    schema_version: str | None = Field(default=None, alias="schemaVersion")
    nodes: list[ArchitectureNode] = Field(default_factory=list)
    edges: list[ArchitectureEdge] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_unique_nodes_and_connections(self) -> "ArchitectureDocument":
        node_ids = [node.id for node in self.nodes]
        duplicates = sorted({node_id for node_id in node_ids if node_ids.count(node_id) > 1})
        if duplicates:
            raise ValueError(f"duplicate node ids: {', '.join(duplicates)}")

        known_ids = set(node_ids)
        for edge in self.edges:
            if edge.source not in known_ids:
                raise ValueError(f"edge source points to unknown node: {edge.source}")
            if edge.target not in known_ids:
                raise ValueError(f"edge target points to unknown node: {edge.target}")
        return self


@dataclass(frozen=True)
class Component:
    id: str
    name: str
    technology: str | None
    kind: ComponentKind


@dataclass(frozen=True)
class Connection:
    source_id: str
    target_id: str
    protocol: Protocol


@dataclass(frozen=True)
class ArchitectureModel:
    schema_version: str | None
    components: tuple[Component, ...]
    connections: tuple[Connection, ...]
    technologies: frozenset[str]


def normalize_project_name(name: str | None) -> str:
    value = (name or "").strip()
    value = re.sub(r"[^a-zA-Z0-9._-]+", "-", value)
    value = value.strip(".-_")
    return (value[:100] or "architecture-starter")


def _component_kind(value: Any) -> ComponentKind:
    try:
        return ComponentKind(str(value or "other").lower())
    except ValueError:
        return ComponentKind.OTHER


def _connection_protocol(value: Any) -> Protocol:
    try:
        return Protocol(str(value or "unspecified").lower())
    except ValueError:
        return Protocol.UNSPECIFIED


def normalize_architecture(document: dict[str, Any] | None) -> ArchitectureModel:
    parsed = ArchitectureDocument.model_validate(document or {})
    components: list[Component] = []
    technologies: set[str] = set()

    for node in parsed.nodes:
        data = node.data
        technology_value = data.get("technology")
        technology = str(technology_value).strip().lower() if technology_value else None
        if technology and technology in SUPPORTED_TECHNOLOGIES:
            technologies.add(technology)

        kind_value = data.get("kind")
        if not kind_value and technology:
            if technology in {"react", "angular", "vue"}:
                kind_value = "frontend"
            elif technology in {"fastapi", "django", "spring-boot", "express"}:
                kind_value = "backend"
            elif technology in {"postgresql", "mysql", "mongodb"}:
                kind_value = "database"
            elif technology in {"redis", "rabbitmq", "object-storage"}:
                kind_value = "supporting"

        components.append(Component(
            id=node.id,
            name=str(data.get("label") or technology or node.id),
            technology=technology,
            kind=_component_kind(kind_value),
        ))

    technology_by_node = {
        node.id: str(node.data.get("technology", "")).strip().lower()
        for node in parsed.nodes
    }
    connections: list[Connection] = []
    for edge in parsed.edges:
        explicit_protocol = edge.data.get("protocol")
        target_technology = technology_by_node.get(edge.target, "")
        source_technology = technology_by_node.get(edge.source, "")
        if not explicit_protocol:
            if target_technology in {"postgresql", "mysql", "mongodb"}:
                explicit_protocol = "database"
            elif target_technology == "rabbitmq":
                explicit_protocol = "message"
            elif source_technology in {"react", "angular", "vue"} and target_technology in {
                "fastapi", "django", "spring-boot", "express",
            }:
                explicit_protocol = "http"
        connections.append(Connection(
            source_id=edge.source,
            target_id=edge.target,
            protocol=_connection_protocol(explicit_protocol),
        ))
    return ArchitectureModel(
        schema_version=parsed.schema_version,
        components=tuple(components),
        connections=tuple(connections),
        technologies=frozenset(technologies),
    )
