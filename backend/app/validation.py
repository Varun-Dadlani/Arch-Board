import json
from dataclasses import dataclass
from typing import Iterable, Mapping

from app.generation import VirtualFileSystem


MAX_GENERATED_FILES = 500
MAX_GENERATED_BYTES = 10 * 1024 * 1024

REQUIRED_FILES = {
    "react": ("frontend/src/App.jsx",),
    "angular": ("frontend/src/app/app.component.ts",),
    "vue": ("frontend/src/App.vue",),
    "fastapi": ("backend/app/main.py",),
    "django": ("backend/manage.py", "backend/config/settings.py"),
    "express": ("backend/server.js", "backend/package.json"),
    "spring-boot": ("backend/pom.xml", "backend/src/main/java/com/example/Application.java"),
    "postgresql": ("docker-compose.yml",),
    "mysql": ("docker-compose.yml",),
    "mongodb": ("docker-compose.yml",),
    "rabbitmq": ("docker-compose.rabbitmq.yml",),
}


@dataclass(frozen=True)
class ValidationResult:
    file_count: int
    total_bytes: int
    files: tuple[str, ...]


def _serialize(content: object) -> str | bytes:
    if isinstance(content, (dict, list)):
        return json.dumps(content, indent=2) + "\n"
    if isinstance(content, str):
        return content
    if isinstance(content, bytes):
        return content
    raise ValueError(f"unsupported generated content type: {type(content).__name__}")


def validate_generated_project(
    files: VirtualFileSystem | Mapping[str, object],
    technologies: Iterable[str],
) -> ValidationResult:
    file_count = len(files)
    if file_count == 0:
        raise ValueError("generated project contains no files")
    if file_count > MAX_GENERATED_FILES:
        raise ValueError(
            f"generated project exceeds the {MAX_GENERATED_FILES}-file limit"
        )

    normalized_paths: list[str] = []
    total_bytes = 0
    for path in sorted(files):
        normalized = files.normalize_path(path) if isinstance(files, VirtualFileSystem) else path
        normalized_paths.append(normalized)

        content = _serialize(files[path])
        if isinstance(content, str):
            total_bytes += len(content.encode("utf-8"))
        else:
            total_bytes += len(content)

    if total_bytes > MAX_GENERATED_BYTES:
        raise ValueError(
            f"generated project exceeds the {MAX_GENERATED_BYTES}-byte limit"
        )

    missing: list[str] = []
    technology_set = set(technologies)
    for technology in sorted(technology_set):
        for required_path in REQUIRED_FILES.get(technology, ()):
            if required_path not in normalized_paths:
                missing.append(required_path)
    if missing:
        raise ValueError(
            "generated project is missing required files: " + ", ".join(sorted(set(missing)))
        )

    reserved_names = {"CON", "PRN", "AUX", "NUL"}
    for path in normalized_paths:
        parts = path.split("/")
        if any(part.lower().rstrip(".") in {name.lower() for name in reserved_names} for part in parts):
            raise ValueError(f"generated project contains reserved path component: {path}")
        if any(part.startswith(".") and part in {"..", "."} for part in parts):
            raise ValueError(f"unsafe generated file path: {path}")

    return ValidationResult(
        file_count=file_count,
        total_bytes=total_bytes,
        files=tuple(normalized_paths),
    )
