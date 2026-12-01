import io
import json
import zipfile
from typing import Any

from app.architecture import normalize_architecture, normalize_project_name
from app.entity_codegen import (
    generate_django_entity_files,
    generate_express_entity_files,
    generate_fastapi_entity_files,
    generate_entity_client,
    generate_spring_entity_files,
    normalize_entities,
)
from app.generation import TemplateEngine, VirtualFileSystem
from app.generator_registry import GenerationContext, build_default_registry
from app.planning import Diagnostic, GenerationOperation, GenerationPlan, create_generation_plan
from app.validation import validate_generated_project


TEMPLATES = TemplateEngine()


def _technologies(document: dict[str, Any]) -> set[str]:
    return set(normalize_architecture(document).technologies)


def generate_boilerplate(name: str, document: dict[str, Any]) -> dict[str, Any]:
    project_name = normalize_project_name(name)
    architecture = normalize_architecture(document)
    entities = normalize_entities(document.get("entities", []))
    base_plan = create_generation_plan(architecture)
    operations = list(base_plan.operations)
    diagnostics = list(base_plan.diagnostics)
    backend_technologies = architecture.technologies & {"fastapi", "django", "express", "spring-boot"}
    if entities:
        if backend_technologies:
            backend = next((technology for technology in ("fastapi", "django", "express", "spring-boot") if technology in backend_technologies), "fastapi")
            operations.append(GenerationOperation(
                action="generate_entity_crud",
                technology=backend,
                node_ids=(),
            ))
            if "mongodb" in architecture.technologies and not ({"postgresql", "mysql"} & architecture.technologies):
                diagnostics.append(Diagnostic(
                    severity="error",
                    code="UNSUPPORTED_ENTITY_DATABASE",
                    message="Generated entity CRUD supports SQLite by default, PostgreSQL, or MySQL; MongoDB entity persistence is not supported yet.",
                ))
        elif any(component.kind.value == "backend" for component in architecture.components):
            diagnostics.append(Diagnostic(
                severity="warning",
                code="ENTITY_CRUD_UNSUPPORTED_BACKEND",
                message="The entity schema will be included, but generated CRUD code requires FastAPI, Django, Express, or Spring Boot.",
            ))
        else:
            diagnostics.append(Diagnostic(
                severity="warning",
                code="ENTITY_CRUD_REQUIRES_BACKEND",
                message="The entity schema will be included, but add a FastAPI, Django, Express, or Spring Boot backend to generate CRUD code.",
            ))
    plan = GenerationPlan(tuple(operations), tuple(diagnostics))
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
        ".gitignore": "__pycache__/\n.env\nnode_modules/\n.venv/\n*.db\n",
    })
    context = GenerationContext(project_name=project_name, architecture=architecture, files=files)
    build_default_registry().generate(context)

    if entities:
        files["data-model.json"] = {"entities": entities}
        files.write_text(
            "DATA_MODEL.md",
            "# Application data model\n\n" + "\n".join(
                f"## {entity['name']}\n\n" +
                "| Field | Type | Required | Unique |\n|---|---|---:|---:|\n" +
                "\n".join(
                    f"| `{field['name']}` | {field['type']} | {'Yes' if field['required'] else 'No'} | {'Yes' if field['unique'] else 'No'} |"
                    for field in entity["fields"]
                ) + "\n\n**Operations:** " + ", ".join(
                    operation.upper() for operation, enabled in entity["operations"].items() if enabled
                ) + "."
                for entity in entities
            ) + "\n",
        )
        if backend_technologies:
            selected_backend = next(technology for technology in ("fastapi", "django", "express", "spring-boot") if technology in backend_technologies)
            selected_database = next(
                (technology for technology in ("postgresql", "mysql") if technology in architecture.technologies),
                None,
            )
            if selected_backend == "fastapi":
                generate_fastapi_entity_files(files, entities, selected_database)
            elif selected_backend == "django":
                generate_django_entity_files(files, entities, selected_database)
            elif selected_backend == "express":
                generate_express_entity_files(files, entities, selected_database)
            else:
                generate_spring_entity_files(files, entities, selected_database)
            generate_entity_client(files, entities, base_url="http://localhost:3000" if selected_backend == "express" else "http://localhost:8080" if selected_backend == "spring-boot" else "http://localhost:8000")
            files.append_text(
                "README.md",
                "\n## Generated entity API\n\n"
                "Entity CRUD routes are served under `/api`. "
                "Each entity gets an integer `id`; configured fields become database columns and request/response fields. "
                "Only the selected operations are generated; updates use PATCH.\n\n"
                + ("FastAPI provides interactive API documentation at `/docs`. From the project root, copy `.env.example` to `.env`, install dependencies with `pip install -r backend/requirements.txt`, and run `uvicorn app.main:app --reload` from `backend`.\n\n" if selected_backend == "fastapi" else
                   "Django serves the generated endpoints from `backend`; run `python manage.py makemigrations app`, `python manage.py migrate`, and `python manage.py runserver` there.\n\n" if selected_backend == "django" else
                   "Express uses Sequelize. Run `npm install` and `npm start` from `backend`; SQLite is used by default, or configure `DATABASE_URL` for PostgreSQL or MySQL.\n\n" if selected_backend == "express" else
                   "Spring Boot uses Spring Data JPA. Run `mvn spring-boot:run` from `backend`; H2 is used by default, or configure `DATABASE_URL`, `DATABASE_USERNAME`, and `DATABASE_PASSWORD` for PostgreSQL or MySQL.\n\n")
                + ("SQLite is used by default. PostgreSQL and MySQL URLs are configured when those database components are on the board.\n\n" if selected_backend == "fastapi" else "")
                + ("Django tables are initialized through migrations. " if selected_backend == "django" else "Generated models create tables on startup. ")
                + "Review schema changes before applying them to a database with existing data. "
                "Generated CRUD routes are public and do not include authentication yet. Add access control before using them with real users or production data.\n",
            )
            if selected_database and selected_backend in {"fastapi", "spring-boot"}:
                files.append_text(
                    "README.md",
                    "For the generated database service, run `docker compose up -d` from the project root before starting the API.\n",
                )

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
        frontend_backend = next((technology for technology in ("fastapi", "django", "express", "spring-boot") if technology in technologies), "fastapi")
        api_port = "3000" if frontend_backend == "express" else "8080" if frontend_backend == "spring-boot" else "8000"
        context.files.append_text(".env.example", f"VITE_API_URL=http://localhost:{api_port}\n")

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
        "entities": entities,
        "files": files.to_dict(),
        "plan": plan.to_dict(),
        "diagnostics": [diagnostic.to_dict() for diagnostic in plan.diagnostics],
        "generation_version": "3",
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
