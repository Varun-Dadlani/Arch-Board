import io
import json
import zipfile
from typing import Any

from app.architecture import normalize_architecture, normalize_project_name
from app.generation import TemplateEngine, VirtualFileSystem
from app.generator_registry import GenerationContext, build_default_registry
from app.planning import create_generation_plan
from app.validation import validate_generated_project


TEMPLATES = TemplateEngine()


def _technologies(document: dict[str, Any]) -> set[str]:
    return set(normalize_architecture(document).technologies)


def generate_boilerplate(name: str, document: dict[str, Any]) -> dict[str, Any]:
    project_name = normalize_project_name(name)
    architecture = normalize_architecture(document)
    plan = create_generation_plan(architecture)
    blocking_errors = [
        diagnostic for diagnostic in plan.diagnostics
        if diagnostic.severity == "error"
    ]
    if blocking_errors:
        details = "; ".join(
            f"{diagnostic.code}: {diagnostic.message}"
            for diagnostic in blocking_errors
        )
        raise ValueError(details)
    technologies = set(architecture.technologies)
    files = VirtualFileSystem()
    files.update({
        "README.md": TEMPLATES.render(
            "README.md.jinja2",
            project_name=project_name,
            technologies=sorted(technologies),
        ),
        ".gitignore": "__pycache__/\n.env\nnode_modules/\n",
    })
    context = GenerationContext(project_name=project_name, architecture=architecture, files=files)
    build_default_registry().generate(context)

    component_by_id = {
        component.id: component
        for component in architecture.components
    }
    connection_details = [
        {
            "source_id": connection.source_id,
            "source_name": component_by_id[connection.source_id].name,
            "target_id": connection.target_id,
            "target_name": component_by_id[connection.target_id].name,
            "protocol": connection.protocol.value,
        }
        for connection in architecture.connections
    ]

    if connection_details:
        files["architecture-connections.json"] = {
            "connections": connection_details,
        }
        files.write_text(
            "architecture/connections.md",
            TEMPLATES.render(
                "connections.md.jinja2",
                connections=connection_details,
            ),
        )

    frontend_technologies = {
        component.technology
        for component in architecture.components
        if component.kind.value == "frontend"
    }
    backend_ids = {
        component.id
        for component in architecture.components
        if component.kind.value == "backend"
    }
    frontend_connected_to_backend = any(
        component_by_id[connection.source_id].kind.value == "frontend"
        and connection.target_id in backend_ids
        for connection in architecture.connections
        if connection.source_id in component_by_id
    )
    if frontend_technologies and frontend_connected_to_backend:
        files.write_text(
            "frontend/src/api.js",
            TEMPLATES.render("frontend-api.js.jinja2"),
        )

    databases = sorted(
        technology
        for technology in technologies
        if technology in {"postgresql", "mysql", "mongodb"}
    )
    context.files.write_text(
        ".env.example",
        TEMPLATES.render(
            "env.example.jinja2",
            has_database=bool(databases),
            database=databases[0] if databases else "",
            has_object_storage="object-storage" in technologies,
            project_name=project_name,
        ),
    )
    if frontend_technologies and frontend_connected_to_backend:
        context.files.append_text(".env.example", "VITE_API_URL=http://localhost:8000\n")

    backend_integrations = []
    for connection in architecture.connections:
        source = component_by_id.get(connection.source_id)
        target = component_by_id.get(connection.target_id)
        if source and target and source.kind.value == "backend":
            integration_defaults = {
                "postgresql": ("POSTGRESQL_DATABASE_URL", "postgresql://localhost:5432/app"),
                "mysql": ("MYSQL_DATABASE_URL", "mysql://localhost:3306/app"),
                "mongodb": ("MONGODB_DATABASE_URL", "mongodb://localhost:27017/app"),
                "redis": ("REDIS_URL", "redis://localhost:6379"),
                "rabbitmq": ("RABBITMQ_URL", "amqp://localhost:5672"),
                "object-storage": ("OBJECT_STORAGE_BUCKET", "architecture-starter"),
            }
            integration = integration_defaults.get(target.technology or "")
            if integration:
                variable, default = integration
                if not any(item["variable"] == variable for item in backend_integrations):
                    backend_integrations.append({"variable": variable, "default": default})

    if backend_integrations:
        context.files.write_text(
            "backend/app/integrations.py",
            TEMPLATES.render(
                "backend-integrations.py.jinja2",
                integrations=backend_integrations,
            ),
        )
        for integration in backend_integrations:
            context.files.append_text(
                ".env.example",
                f'{integration["variable"]}={integration["default"]}\n',
            )

    files["architecture.json"] = document
    validation = validate_generated_project(files, technologies)
    return {
        "project_name": project_name,
        "technologies": sorted(technologies),
        "files": files.to_dict(),
        "plan": plan.to_dict(),
        "diagnostics": [diagnostic.to_dict() for diagnostic in plan.diagnostics],
        "generation_version": "2",
        "validation": {
            "file_count": validation.file_count,
            "total_bytes": validation.total_bytes,
            "files": list(validation.files),
        },
    }


def create_boilerplate_zip(name: str, document: dict[str, Any]) -> tuple[str, io.BytesIO]:
    bundle = generate_boilerplate(name, document)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as output:
        for path, content in bundle["files"].items():
            if isinstance(content, (dict, list)):
                content = json.dumps(content, indent=2) + "\n"
            entry_name = f"{bundle['project_name']}/{path}"
            info = zipfile.ZipInfo(entry_name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            output.writestr(info, content)
    archive.seek(0)
    return bundle["project_name"], archive
