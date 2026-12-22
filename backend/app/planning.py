from dataclasses import dataclass
from typing import Literal

from app.architecture import ArchitectureModel, ComponentKind


DiagnosticSeverity = Literal["info", "warning", "error"]


@dataclass(frozen=True)
class Diagnostic:
    severity: DiagnosticSeverity
    code: str
    message: str
    node_ids: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "node_ids": list(self.node_ids),
        }


@dataclass(frozen=True)
class GenerationOperation:
    action: str
    technology: str
    node_ids: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "action": self.action,
            "technology": self.technology,
            "node_ids": list(self.node_ids),
        }


@dataclass(frozen=True)
class GenerationPlan:
    operations: tuple[GenerationOperation, ...]
    diagnostics: tuple[Diagnostic, ...]

    @property
    def has_errors(self) -> bool:
        return any(diagnostic.severity == "error" for diagnostic in self.diagnostics)

    def to_dict(self) -> dict[str, object]:
        return {
            "operations": [operation.to_dict() for operation in self.operations],
            "diagnostics": [diagnostic.to_dict() for diagnostic in self.diagnostics],
        }


FRONTENDS = frozenset({"react", "angular", "vue"})
BACKENDS = frozenset({"fastapi", "django", "spring-boot", "express"})
DATABASES = frozenset({"postgresql", "mysql", "mongodb"})
SUPPORTING = frozenset({"redis", "rabbitmq", "object-storage"})


def create_generation_plan(architecture: ArchitectureModel) -> GenerationPlan:
    diagnostics: list[Diagnostic] = []
    operations: list[GenerationOperation] = []

    if not architecture.components:
        diagnostics.append(Diagnostic(
            severity="error",
            code="EMPTY_ARCHITECTURE",
            message="The architecture must contain at least one component.",
        ))

    for kind, technologies, action in (
        (ComponentKind.FRONTEND, FRONTENDS, "create_frontend"),
        (ComponentKind.BACKEND, BACKENDS, "create_backend"),
        (ComponentKind.DATABASE, DATABASES, "create_database"),
        (ComponentKind.SUPPORTING, SUPPORTING, "create_supporting_service"),
    ):
        matching = [
            component for component in architecture.components
            if component.kind == kind and component.technology in technologies
        ]
        grouped: dict[str, list[str]] = {}
        for component in matching:
            grouped.setdefault(component.technology or "", []).append(component.id)

        for technology, node_ids in sorted(grouped.items()):
            operations.append(GenerationOperation(
                action=action,
                technology=technology,
                node_ids=tuple(node_ids),
            ))

    frontend_selections = [
        operation for operation in operations
        if operation.action == "create_frontend"
    ]
    if len(frontend_selections) > 1:
        diagnostics.append(Diagnostic(
            severity="error",
            code="MULTIPLE_FRONTEND_FRAMEWORKS",
            message="Choose one frontend framework for a single generated frontend.",
            node_ids=tuple(
                node_id
                for operation in frontend_selections
                for node_id in operation.node_ids
            ),
        ))

    backend_selections = [
        operation for operation in operations
        if operation.action == "create_backend"
    ]
    if len(backend_selections) > 1:
        diagnostics.append(Diagnostic(
            severity="warning",
            code="MULTIPLE_BACKEND_FRAMEWORKS",
            message="Multiple backend frameworks were found; they will be generated as independent artifacts.",
            node_ids=tuple(
                node_id
                for operation in backend_selections
                for node_id in operation.node_ids
            ),
        ))

    database_selections = [
        operation for operation in operations
        if operation.action == "create_database"
    ]
    if len(database_selections) > 1:
        diagnostics.append(Diagnostic(
            severity="warning",
            code="MULTIPLE_DATABASES",
            message="Multiple database technologies will generate separate database services.",
            node_ids=tuple(
                node_id
                for operation in database_selections
                for node_id in operation.node_ids
            ),
        ))

    supported_technologies = FRONTENDS | BACKENDS | DATABASES | SUPPORTING
    unsupported = sorted({
        component.technology
        for component in architecture.components
        if component.technology and component.technology not in supported_technologies
    })
    if unsupported:
        diagnostics.append(Diagnostic(
            severity="warning",
            code="UNSUPPORTED_TECHNOLOGIES",
            message=f"No generator is registered for: {', '.join(unsupported)}.",
        ))

    component_by_id = {component.id: component for component in architecture.components}
    connected_ids = {
        node_id
        for connection in architecture.connections
        for node_id in (connection.source_id, connection.target_id)
    }
    isolated = [
        component.id for component in architecture.components
        if component.id not in connected_ids
    ]
    if isolated and len(architecture.components) > 1:
        diagnostics.append(Diagnostic(
            severity="info",
            code="ISOLATED_COMPONENTS",
            message="Some components have no diagram connections and may need manual configuration.",
            node_ids=tuple(isolated),
        ))

    return GenerationPlan(tuple(operations), tuple(diagnostics))
