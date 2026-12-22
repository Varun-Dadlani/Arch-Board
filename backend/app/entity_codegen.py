import json
import keyword
import re
from typing import Any


FIELD_TYPES = {
    "string": ("str", "String(255)", "String"),
    "text": ("str", "Text", "Text"),
    "integer": ("int", "Integer", "Integer"),
    "number": ("float", "Float", "Float"),
    "boolean": ("bool", "Boolean", "Boolean"),
    "date": ("date", "Date", "Date"),
    "datetime": ("datetime", "DateTime(timezone=True)", "DateTime"),
}
IDENTIFIER = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
RESERVED_FIELDS = {"id", "metadata", "registry", "model_config", "model_fields"}


def normalize_entities(raw_entities: Any) -> list[dict[str, Any]]:
    if raw_entities is None:
        return []
    if not isinstance(raw_entities, list):
        raise ValueError("entities must be a list")
    if len(raw_entities) > 50:
        raise ValueError("at most 50 entities can be generated")

    result: list[dict[str, Any]] = []
    entity_names: set[str] = set()
    class_names: set[str] = set()
    route_names: set[str] = set()
    for index, raw_entity in enumerate(raw_entities):
        if not isinstance(raw_entity, dict):
            raise ValueError(f"entity {index + 1} must be an object")
        name = raw_entity.get("name")
        if not isinstance(name, str) or not IDENTIFIER.fullmatch(name.strip()):
            raise ValueError(f"entity {index + 1} has an invalid name")
        name = name.strip()
        if keyword.iskeyword(name.lower()):
            raise ValueError(f"entity name is reserved: {name}")
        entity_key = name.lower()
        if entity_key in entity_names:
            raise ValueError(f"duplicate entity name: {name}")
        class_key = _class_name(name)
        if class_key == "Base":
            raise ValueError("entity name Base is reserved")
        if class_key in class_names:
            raise ValueError(f"entity names produce the same generated model class: {name}")
        route_key = _route_name(name)
        if route_key in route_names:
            raise ValueError(f"entity names produce duplicate API routes: {name}")
        entity_names.add(entity_key)
        class_names.add(class_key)
        route_names.add(route_key)

        fields = raw_entity.get("fields", [])
        if not isinstance(fields, list) or len(fields) > 100:
            raise ValueError(f"fields for {name} must be a list of at most 100 items")
        normalized_fields: list[dict[str, Any]] = []
        field_names: set[str] = set()
        for field_index, raw_field in enumerate(fields):
            if not isinstance(raw_field, dict):
                raise ValueError(f"field {field_index + 1} for {name} must be an object")
            field_name = raw_field.get("name")
            if not isinstance(field_name, str) or not IDENTIFIER.fullmatch(field_name.strip()):
                raise ValueError(f"field {field_index + 1} for {name} has an invalid name")
            field_name = field_name.strip()
            if field_name.lower() in RESERVED_FIELDS or keyword.iskeyword(field_name):
                raise ValueError(f"field name is reserved: {field_name}")
            field_key = field_name.lower()
            if field_key in field_names:
                raise ValueError(f"duplicate field {field_name} in {name}")
            field_names.add(field_key)

            field_type = raw_field.get("type", "string")
            if not isinstance(field_type, str) or field_type not in FIELD_TYPES:
                raise ValueError(f"unsupported field type for {name}.{field_name}: {field_type}")
            required = raw_field.get("required", True)
            unique = raw_field.get("unique", False)
            if not isinstance(required, bool) or not isinstance(unique, bool):
                raise ValueError(f"required and unique must be booleans for {name}.{field_name}")
            normalized_fields.append({
                "name": field_name,
                "type": field_type,
                "required": required,
                "unique": unique,
            })

        raw_operations = raw_entity.get("operations", {})
        if not isinstance(raw_operations, dict):
            raise ValueError(f"operations for {name} must be an object")
        if any(operation in raw_operations and not isinstance(raw_operations[operation], bool) for operation in ("create", "read", "update", "delete")):
            raise ValueError(f"operation selections for {name} must be booleans")
        operations = {
            operation: raw_operations.get(operation, True) is not False
            for operation in ("create", "read", "update", "delete")
        }
        result.append({"name": name, "fields": normalized_fields, "operations": operations})
    return result


def _class_name(name: str) -> str:
    return "".join(part[:1].upper() + part[1:] for part in name.split("_"))


def _route_name(name: str) -> str:
    value = name.lower()
    if value.endswith("y") and len(value) > 1:
        return value[:-1] + "ies"
    return value + "s"


def _format_fields(fields: list[dict[str, Any]], mode: str) -> str:
    lines = []
    for field in fields:
        python_type, _, _ = FIELD_TYPES[field["type"]]
        if mode == "create":
            optional = not field["required"]
        elif mode == "update":
            optional = True
        else:
            optional = not field["required"]
        annotation = f"{python_type} | None" if optional else python_type
        default = " = None" if optional else ""
        lines.append(f"    {field['name']}: {annotation}{default}")
    return "\n".join(lines) or "    pass"


def _generate_models(entities: list[dict[str, Any]]) -> str:
    imports = {"Integer", "String"}
    for entity in entities:
        for field in entity["fields"]:
            imports.update(FIELD_TYPES[field["type"]][2].split(","))
    import_lines = ", ".join(sorted(imports))
    blocks = [
        "from sqlalchemy import " + import_lines,
        "from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column",
        "",
        "class Base(DeclarativeBase):",
        "    pass",
        "",
    ]
    for entity in entities:
        class_name = _class_name(entity["name"])
        table_name = entity["name"].lower()
        lines = [f"class {class_name}(Base):", f"    __tablename__ = {table_name!r}", "", "    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)"]
        for field in entity["fields"]:
            python_type, sql_type, _ = FIELD_TYPES[field["type"]]
            nullable = not field["required"]
            mapped_type = f"{python_type} | None" if nullable else python_type
            kwargs = [f"nullable={nullable!r}"]
            if field["unique"]:
                kwargs.append("unique=True")
            lines.append(
                f"    {field['name']}: Mapped[{mapped_type}] = mapped_column({sql_type}, {', '.join(kwargs)})"
            )
        blocks.append("\n".join(lines) + "\n")
    return "\n\n".join(blocks).rstrip() + "\n"


def _generate_schemas(entities: list[dict[str, Any]]) -> str:
    has_date = any(field["type"] == "date" for entity in entities for field in entity["fields"])
    has_datetime = any(field["type"] == "datetime" for entity in entities for field in entity["fields"])
    imports = ["from pydantic import BaseModel, ConfigDict"]
    dates = [name for name, used in (("date", has_date), ("datetime", has_datetime)) if used]
    if dates:
        imports.insert(0, f"from datetime import {', '.join(dates)}")
    blocks = imports + [""]
    for entity in entities:
        class_name = _class_name(entity["name"])
        for suffix in ("Create", "Update", "Read"):
            blocks.append(f"class {class_name}{suffix}(BaseModel):")
            if suffix == "Read":
                blocks.append("    model_config = ConfigDict(from_attributes=True)")
                blocks.append("    id: int")
            blocks.extend(_format_fields(entity["fields"], suffix.lower()).splitlines())
            blocks.append("")
    return "\n".join(blocks)


def _generate_routes(entities: list[dict[str, Any]]) -> str:
    blocks = [
        "from fastapi import APIRouter, Depends, HTTPException, Response, status",
        "from sqlalchemy import select",
        "from sqlalchemy.exc import IntegrityError",
        "from sqlalchemy.orm import Session",
        "from app.database import get_db",
        "from app import models, schemas",
        "",
        "router = APIRouter()",
        "",
        "def commit_or_conflict(db: Session) -> None:",
        "    try:",
        "        db.commit()",
        "    except IntegrityError as error:",
        "        db.rollback()",
        "        raise HTTPException(status_code=409, detail='A record with conflicting unique values already exists.') from error",
        "",
    ]
    for entity in entities:
        class_name = _class_name(entity["name"])
        route_name = _route_name(entity["name"])
        variable = entity["name"].lower()
        operations = entity["operations"]
        if operations["read"]:
            blocks.extend([
                f"@router.get('/{route_name}', response_model=list[schemas.{class_name}Read])",
                f"def list_{route_name}(db: Session = Depends(get_db)):",
                f"    return db.scalars(select(models.{class_name}).order_by(models.{class_name}.id)).all()",
                "",
                f"@router.get('/{route_name}/{{item_id}}', response_model=schemas.{class_name}Read)",
                f"def get_{variable}(item_id: int, db: Session = Depends(get_db)):",
                f"    item = db.get(models.{class_name}, item_id)",
                "    if item is None:",
                f"        raise HTTPException(status_code=404, detail='{class_name} not found')",
                "    return item",
                "",
            ])
        if operations["create"]:
            blocks.extend([
                f"@router.post('/{route_name}', response_model=schemas.{class_name}Read, status_code=status.HTTP_201_CREATED)",
                f"def create_{variable}(payload: schemas.{class_name}Create, db: Session = Depends(get_db)):",
                f"    item = models.{class_name}(**payload.model_dump())",
                "    db.add(item)",
                "    commit_or_conflict(db)",
                "    db.refresh(item)",
                "    return item",
                "",
            ])
        if operations["update"]:
            blocks.extend([
                f"@router.patch('/{route_name}/{{item_id}}', response_model=schemas.{class_name}Read)",
                f"def update_{variable}(item_id: int, payload: schemas.{class_name}Update, db: Session = Depends(get_db)):",
                f"    item = db.get(models.{class_name}, item_id)",
                "    if item is None:",
                f"        raise HTTPException(status_code=404, detail='{class_name} not found')",
                "    changes = payload.model_dump(exclude_unset=True)",
                *([f"    if any(changes.get(field) is None for field in {tuple(field['name'] for field in entity['fields'] if field['required'])!r} if field in changes):", "        raise HTTPException(status_code=422, detail='Required fields cannot be null.')"] if any(field["required"] for field in entity["fields"]) else []),
                "    for field, value in changes.items():",
                "        setattr(item, field, value)",
                "    commit_or_conflict(db)",
                "    db.refresh(item)",
                "    return item",
                "",
            ])
        if operations["delete"]:
            blocks.extend([
                f"@router.delete('/{route_name}/{{item_id}}', status_code=status.HTTP_204_NO_CONTENT)",
                f"def delete_{variable}(item_id: int, db: Session = Depends(get_db)):",
                f"    item = db.get(models.{class_name}, item_id)",
                "    if item is None:",
                f"        raise HTTPException(status_code=404, detail='{class_name} not found')",
                "    db.delete(item)",
                "    db.commit()",
                "    return Response(status_code=status.HTTP_204_NO_CONTENT)",
                "",
            ])
    return "\n".join(blocks)


def generate_fastapi_entity_files(files: Any, entities: list[dict[str, Any]], database: str | None) -> None:
    files.write_text("backend/app/models.py", _generate_models(entities))
    files.write_text("backend/app/schemas.py", _generate_schemas(entities))
    files.write_text("backend/app/routes/entities.py", _generate_routes(entities))
    files.write_text(
        "backend/app/database.py",
        '''import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

load_dotenv(os.path.join(os.path.dirname(__file__), "../../.env"))
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./app.db")
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

def get_db():
    with SessionLocal() as db:
        yield db
''',
    )
    files.write_text(
        "backend/app/main.py",
        '''from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.database import engine
from app.models import Base
from app.routes.entities import router as entities_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(title="Generated API", lifespan=lifespan)
app.include_router(entities_router, prefix="/api")

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
''',
    )
    requirements = str(files.get("backend/requirements.txt", ""))
    dependencies = ["SQLAlchemy==2.0.38", "python-dotenv==1.0.1"]
    if database == "postgresql":
        dependencies.append("psycopg[binary]==3.2.4")
    elif database == "mysql":
        dependencies.append("PyMySQL==1.1.1")
    for dependency in dependencies:
        if dependency.split("==", 1)[0] not in requirements:
            requirements += dependency + "\n"
    files.write_text("backend/requirements.txt", requirements)

    default_url = {
        "postgresql": "postgresql+psycopg://app:change-me@localhost:5432/app",
        "mysql": "mysql+pymysql://app:change-me@localhost:3306/app",
    }.get(database, "sqlite:///./app.db")
    env = str(files.get(".env.example", ""))
    env = "\n".join(line for line in env.splitlines() if not line.startswith("DATABASE_URL="))
    files.write_text(".env.example", f"{env.rstrip()}\nDATABASE_URL={default_url}\n")

    entity_clients = []
    for entity in entities:
        route_name = _route_name(entity["name"])
        function_name = _class_name(entity["name"])
        operations = entity["operations"]
        functions = []
        if operations["read"]:
            functions.extend([
                f"export const list{function_name} = () => request('/{route_name}')",
                f"export const get{function_name} = id => request('/{route_name}/' + id)",
            ])
        if operations["create"]:
            functions.append(f"export const create{function_name} = data => request('/{route_name}', {{ method: 'POST', body: JSON.stringify(data) }})")
        if operations["update"]:
            functions.append(f"export const update{function_name} = (id, data) => request('/{route_name}/' + id, {{ method: 'PATCH', body: JSON.stringify(data) }})")
        if operations["delete"]:
            functions.append(f"export const delete{function_name} = id => request('/{route_name}/' + id, {{ method: 'DELETE' }})")
        if functions:
            entity_clients.append("\n".join(functions))
    files.write_text(
        "frontend/src/api/entities.js",
        """const API_BASE_URL = import.meta.env?.VITE_API_URL || 'http://localhost:8000'\n\nasync function request(path, options = {}) {\n  const response = await fetch(`${API_BASE_URL}/api${path}`, {\n    ...options,\n    headers: { 'Content-Type': 'application/json', ...options.headers },\n  })\n  if (!response.ok) throw new Error(`API request failed: ${response.status}`)\n  if (response.status === 204) return null\n  return response.json()\n}\n\n""" + "\n\n".join(entity_clients) + "\n",
    )


def _pascal_case(name: str) -> str:
    return _class_name(name)


def _django_field(field: dict[str, Any]) -> str:
    types = {
        "string": "models.CharField(max_length=255)",
        "text": "models.TextField()",
        "integer": "models.IntegerField()",
        "number": "models.FloatField()",
        "boolean": "models.BooleanField()",
        "date": "models.DateField()",
        "datetime": "models.DateTimeField()",
    }
    options = []
    if not field["required"]:
        options.append("null=True")
        options.append("blank=True")
    if field["unique"]:
        options.append("unique=True")
    base = types[field["type"]]
    return base[:-1] + (", " + ", ".join(options) if options else "") + ")"


def generate_django_entity_files(files: Any, entities: list[dict[str, Any]], database: str | None = None) -> None:
    model_blocks = ["from django.db import models", ""]
    for entity in entities:
        name = _class_name(entity["name"])
        fields = [f"    {field['name']} = {_django_field(field)}" for field in entity["fields"]]
        model_blocks.extend([f"class {name}(models.Model):", *(fields or ["    pass"]), ""])
    files.write_text("backend/app/models.py", "\n".join(model_blocks))
    files.write_text("backend/app/__init__.py", "")

    views = [
        "import json",
        "from datetime import date, datetime",
        "from django.http import JsonResponse, HttpResponse",
        "from django.views.decorators.csrf import csrf_exempt",
        "from . import models",
        "",
        "def _serialize(item):",
        "    data = {key: value for key, value in item.__dict__.items() if not key.startswith('_')}",
        "    return {key: value.isoformat() if isinstance(value, (date, datetime)) else value for key, value in data.items()}",
        "",
    ]
    urlpatterns = ["from django.urls import path", "from . import views", "", "urlpatterns = ["]
    for entity in entities:
        cls, route = _class_name(entity["name"]), _route_name(entity["name"])
        fields = [f["name"] for f in entity["fields"]]
        operations = entity["operations"]
        if operations["read"]:
            views.extend(["@csrf_exempt", f"def {route}(request):", "    if request.method == 'GET':", f"        return JsonResponse([_serialize(item) for item in models.{cls}.objects.all()], safe=False)"])
        if operations["create"]:
            if not operations["read"]:
                views.extend(["@csrf_exempt", f"def {route}(request):"])
            views.extend(["    if request.method == 'POST':", "        try:", "            payload = json.loads(request.body or '{}')", f"            item = models.{cls}.objects.create(**{{key: payload[key] for key in {fields!r} if key in payload}})", "            return JsonResponse(_serialize(item), status=201)", "        except (ValueError, TypeError, KeyError) as error:", "            return JsonResponse({'detail': str(error)}, status=400)"])
        if operations["read"] or operations["create"]:
            views.extend(["    return JsonResponse({'detail': 'Method not allowed'}, status=405)", ""])
        if operations["read"] or operations["create"]:
            urlpatterns.append(f"    path('api/{route}', views.{route}),")
        item_ops = [name for name in ("read", "update", "delete") if operations[name]]
        if item_ops:
            function = f"{route}_detail"
            views.extend(["@csrf_exempt", f"def {function}(request, item_id):", f"    try:\n        item = models.{cls}.objects.get(pk=item_id)\n    except models.{cls}.DoesNotExist:\n        return JsonResponse({{'detail': '{cls} not found'}}, status=404)"])
            if operations["read"]:
                views.extend(["    if request.method == 'GET':", "        return JsonResponse(_serialize(item))"])
            if operations["update"]:
                views.extend(["    if request.method in ('PATCH', 'PUT'):", "        try:", "            payload = json.loads(request.body or '{}')", f"            for key in {fields!r}:\n                if key in payload:\n                    setattr(item, key, payload[key])", "            item.save()", "            return JsonResponse(_serialize(item))", "        except (ValueError, TypeError) as error:", "            return JsonResponse({'detail': str(error)}, status=400)"])
            if operations["delete"]:
                views.extend(["    if request.method == 'DELETE':", "        item.delete()", "        return HttpResponse(status=204)"])
            views.extend(["    return JsonResponse({'detail': 'Method not allowed'}, status=405)", ""])
            urlpatterns.append(f"    path('api/{route}/<int:item_id>', views.{function}),")
    urlpatterns.extend(["]", ""])
    files.write_text("backend/app/views.py", "\n".join(views))
    files.write_text("backend/app/urls.py", "\n".join(urlpatterns))
    settings = str(files.get("backend/config/settings.py", ""))
    settings += "\nfrom pathlib import Path\nBASE_DIR = Path(__file__).resolve().parent.parent\nINSTALLED_APPS = ['django.contrib.contenttypes', 'app']\nMIDDLEWARE = []\n"
    if database == "postgresql":
        settings += "DATABASES = {'default': {'ENGINE': 'django.db.backends.postgresql', 'NAME': getenv('DATABASE_NAME', 'app'), 'USER': getenv('DATABASE_USER', 'app'), 'PASSWORD': getenv('DATABASE_PASSWORD', 'change-me'), 'HOST': getenv('DATABASE_HOST', 'localhost'), 'PORT': getenv('DATABASE_PORT', '5432')}}\n"
    elif database == "mysql":
        settings += "DATABASES = {'default': {'ENGINE': 'django.db.backends.mysql', 'NAME': getenv('DATABASE_NAME', 'app'), 'USER': getenv('DATABASE_USER', 'app'), 'PASSWORD': getenv('DATABASE_PASSWORD', 'change-me'), 'HOST': getenv('DATABASE_HOST', 'localhost'), 'PORT': getenv('DATABASE_PORT', '3306')}}\n"
    else:
        settings += "DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'db.sqlite3'}}\n"
    settings += "DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'\n"
    files.write_text("backend/config/settings.py", settings)
    files.write_text("backend/config/urls.py", "from django.urls import include, path\n\nurlpatterns = [path('', include('app.urls'))]\n")
    requirements = str(files.get("backend/requirements.txt", ""))
    extra = "psycopg[binary]==3.2.4\n" if database == "postgresql" else "mysqlclient==2.2.7\n" if database == "mysql" else ""
    if extra and extra.split("==", 1)[0] not in requirements:
        requirements += extra
    files.write_text("backend/requirements.txt", requirements)


def generate_express_entity_files(files: Any, entities: list[dict[str, Any]], database: str | None) -> None:
    sequelize_types = {"string": "STRING(255)", "text": "TEXT", "integer": "INTEGER", "number": "FLOAT", "boolean": "BOOLEAN", "date": "DATEONLY", "datetime": "DATE"}
    definitions = []
    handlers = []
    for entity in entities:
        cls, route = _class_name(entity["name"]), _route_name(entity["name"])
        columns = [f"    {field['name']}: {{ type: DataTypes.{sequelize_types[field['type']]}, allowNull: {str(not field['required']).lower()}, unique: {str(field['unique']).lower()} }}" for field in entity["fields"]]
        definitions.append(f"const {cls} = sequelize.define('{entity['name'].lower()}', {{\n" + ",\n".join(columns) + "\n})")
        ops = entity["operations"]
        if ops["read"]:
            handlers += [f"app.get('/api/{route}', async (_req, res) => res.json(await {cls}.findAll()))", f"app.get('/api/{route}/:id', async (req, res) => {{ const item = await {cls}.findByPk(req.params.id); item ? res.json(item) : res.status(404).json({{ detail: '{cls} not found' }}) }})"]
        if ops["create"]:
            handlers.append(f"app.post('/api/{route}', async (req, res) => {{ try {{ res.status(201).json(await {cls}.create(req.body)) }} catch (error) {{ res.status(400).json({{ detail: error.message }}) }} }})")
        if ops["update"]:
            handlers.append(f"app.patch('/api/{route}/:id', async (req, res) => {{ const item = await {cls}.findByPk(req.params.id); if (!item) return res.status(404).json({{ detail: '{cls} not found' }}); try {{ res.json(await item.update(req.body)) }} catch (error) {{ res.status(400).json({{ detail: error.message }}) }} }})")
        if ops["delete"]:
            handlers.append(f"app.delete('/api/{route}/:id', async (req, res) => {{ const item = await {cls}.findByPk(req.params.id); if (!item) return res.status(404).end(); await item.destroy(); res.status(204).end() }})")
    dialect = database or "sqlite"
    if dialect == "sqlite":
        config = "{ dialect: 'sqlite', storage: process.env.DATABASE_STORAGE || './app.db' }"
    else:
        default_url = "postgres://app:change-me@localhost:5432/app" if dialect == "postgresql" else "mysql://app:change-me@localhost:3306/app"
        sequelize_dialect = "postgres" if dialect == "postgresql" else dialect
        config = f"process.env.DATABASE_URL || '{default_url}', {{ dialect: '{sequelize_dialect}' }}"
    source = "const express = require('express')\nconst { Sequelize, DataTypes } = require('sequelize')\nconst app = express()\napp.use(express.json())\nconst sequelize = new Sequelize(" + config + ")\n\n" + "\n\n".join(definitions) + "\n\n" + "\n".join(handlers) + "\n\napp.get('/health', (_req, res) => res.json({ status: 'ok' }))\nconst port = process.env.PORT || 3000\nsequelize.sync().then(() => app.listen(port, () => console.log(`API listening on ${port}`))).catch(error => { console.error(error); process.exit(1) })\n"
    files.write_text("backend/server.js", source)
    package = json.loads(str(files.get("backend/package.json", "{}")))
    package.setdefault("dependencies", {}).update({"sequelize": "6.37.5"})
    if dialect == "postgresql":
        package["dependencies"].update({"pg": "8.13.1", "pg-hstore": "2.3.4"})
    elif dialect == "mysql":
        package["dependencies"].update({"mysql2": "3.12.0"})
    files["backend/package.json"] = json.dumps(package, indent=2) + "\n"


def generate_spring_entity_files(files: Any, entities: list[dict[str, Any]], database: str | None) -> None:
    java_types = {"string": "String", "text": "String", "integer": "Integer", "number": "Double", "boolean": "Boolean", "date": "java.time.LocalDate", "datetime": "java.time.LocalDateTime"}
    deps = ["spring-boot-starter-web", "spring-boot-starter-data-jpa", "h2"]
    if database == "postgresql":
        deps.remove("h2"); deps.append("postgresql")
    elif database == "mysql":
        deps.remove("h2"); deps.append("mysql-connector-j")
    dep_xml = "\n".join(f"    <dependency><groupId>{'org.springframework.boot' if dep.startswith('spring-') else ('com.h2database' if dep == 'h2' else ('org.postgresql' if dep == 'postgresql' else 'com.mysql'))}</groupId><artifactId>{dep}</artifactId>" + ("<scope>runtime</scope>" if dep in {"h2", "postgresql", "mysql-connector-j"} else "") + "</dependency>" for dep in deps)
    pom = str(files.get("backend/pom.xml", ""))
    pom = pom.replace("  <dependencies>\n    <dependency>\n      <groupId>org.springframework.boot</groupId>\n      <artifactId>spring-boot-starter-web</artifactId>\n    </dependency>\n  </dependencies>", "  <dependencies>\n" + dep_xml + "\n  </dependencies>")
    files.write_text("backend/pom.xml", pom)
    root = "backend/src/main/java/com/example"
    files.write_text("backend/src/main/resources/application.properties", "spring.jpa.hibernate.ddl-auto=update\n" + ("spring.datasource.url=${DATABASE_URL:jdbc:postgresql://localhost:5432/app}\nspring.datasource.username=${DATABASE_USERNAME:app}\nspring.datasource.password=${DATABASE_PASSWORD:change-me}\n" if database == "postgresql" else "spring.datasource.url=${DATABASE_URL:jdbc:mysql://localhost:3306/app}\nspring.datasource.username=${DATABASE_USERNAME:app}\nspring.datasource.password=${DATABASE_PASSWORD:change-me}\n" if database == "mysql" else "spring.datasource.url=${DATABASE_URL:jdbc:h2:file:./data/app}\nspring.h2.console.enabled=true\n"))
    for entity in entities:
        cls, route = _class_name(entity["name"]), _route_name(entity["name"])
        props = []
        for field in entity["fields"]:
            annotation = "@Column(nullable = " + str(not field["required"]).lower() + (", unique = true" if field["unique"] else "") + ")"
            props.append(f"    {annotation}\n    private {java_types[field['type']]} {field['name']};\n    public {java_types[field['type']]} get{_pascal_case(field['name'])}() {{ return {field['name']}; }}\n    public void set{_pascal_case(field['name'])}({java_types[field['type']]} value) {{ this.{field['name']} = value; }}")
        model = "package com.example;\n\nimport jakarta.persistence.*;\n\n@Entity\npublic class " + cls + " {\n    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)\n    private Long id;\n    public Long getId() { return id; }\n\n" + "\n\n".join(props) + "\n}\n"
        base = f"{root}/{cls}.java"
        files.write_text(base, model)
        files.write_text(f"{root}/{cls}Repository.java", f"package com.example;\nimport org.springframework.data.jpa.repository.JpaRepository;\npublic interface {cls}Repository extends JpaRepository<{cls}, Long> {{}}\n")
        methods = []
        ops = entity["operations"]
        if ops["read"]:
            methods += [f"    @GetMapping public List<{cls}> list() {{ return repository.findAll(); }}", f"    @GetMapping(\"/{{id}}\") public ResponseEntity<{cls}> get(@PathVariable Long id) {{ return repository.findById(id).map(ResponseEntity::ok).orElseGet(() -> ResponseEntity.notFound().build()); }}"]
        if ops["create"]:
            methods.append(f"    @PostMapping public ResponseEntity<{cls}> create(@RequestBody {cls} item) {{ return ResponseEntity.status(201).body(repository.save(item)); }}")
        if ops["update"]:
            methods.append(f"    @PatchMapping(\"/{{id}}\") public ResponseEntity<{cls}> update(@PathVariable Long id, @RequestBody {cls} changes) {{ return repository.findById(id).map(item -> {{\n" + "\n".join(f"        if (changes.get{_pascal_case(field['name'])}() != null) item.set{_pascal_case(field['name'])}(changes.get{_pascal_case(field['name'])}());" for field in entity["fields"]) + f"\n        return ResponseEntity.ok(repository.save(item));\n    }}).orElseGet(() -> ResponseEntity.notFound().build()); }}")
        if ops["delete"]:
            methods.append("    @DeleteMapping(\"/{id}\") public ResponseEntity<Void> delete(@PathVariable Long id) { if (!repository.existsById(id)) return ResponseEntity.notFound().build(); repository.deleteById(id); return ResponseEntity.noContent().build(); }")
        controller = f"package com.example;\nimport java.util.*;\nimport org.springframework.http.ResponseEntity;\nimport org.springframework.web.bind.annotation.*;\n\n@RestController\n@RequestMapping(\"/api/{route}\")\npublic class {cls}Controller {{\n    private final {cls}Repository repository;\n    public {cls}Controller({cls}Repository repository) {{ this.repository = repository; }}\n" + "\n".join(methods) + "\n}\n"
        files.write_text(f"{root}/{cls}Controller.java", controller)


def generate_entity_client(files: Any, entities: list[dict[str, Any]], base_url: str = "http://localhost:8000") -> None:
    functions = []
    for entity in entities:
        name, route, operations = _class_name(entity["name"]), _route_name(entity["name"]), entity["operations"]
        if operations["read"]:
            functions.extend([f"export const list{name} = () => request('/{route}')", f"export const get{name} = id => request('/{route}/' + id)"])
        if operations["create"]:
            functions.append(f"export const create{name} = data => request('/{route}', {{ method: 'POST', body: JSON.stringify(data) }})")
        if operations["update"]:
            functions.append(f"export const update{name} = (id, data) => request('/{route}/' + id, {{ method: 'PATCH', body: JSON.stringify(data) }})")
        if operations["delete"]:
            functions.append(f"export const delete{name} = id => request('/{route}/' + id, {{ method: 'DELETE' }})")
    content = f"const API_BASE_URL = import.meta.env?.VITE_API_URL || '{base_url}'\n\nasync function request(path, options = {{}}) {{\n  const response = await fetch(`${{API_BASE_URL}}/api${{path}}`, {{\n    ...options,\n    headers: {{ 'Content-Type': 'application/json', ...options.headers }},\n  }})\n  if (!response.ok) throw new Error(`API request failed: ${{response.status}}`)\n  if (response.status === 204) return null\n  return response.json()\n}}\n\n" + "\n\n".join(functions) + "\n"
    files.write_text("frontend/src/api/entities.js", content)
