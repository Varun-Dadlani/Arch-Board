from collections.abc import Iterator, MutableMapping
from pathlib import Path, PurePosixPath
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateError


class VirtualFileSystem(MutableMapping[str, object]):
    """Stores generated project files safely before preview or ZIP packaging."""

    def __init__(self) -> None:
        self._files: dict[str, object] = {}

    def __setitem__(self, path: str, content: object) -> None:
        normalized = self.normalize_path(path)
        self._files[normalized] = content

    def __getitem__(self, path: str) -> object:
        return self._files[self.normalize_path(path)]

    def __delitem__(self, path: str) -> None:
        del self._files[self.normalize_path(path)]

    def __iter__(self) -> Iterator[str]:
        return iter(self._files)

    def __len__(self) -> int:
        return len(self._files)

    def normalize_path(self, path: str) -> str:
        normalized = path.replace("\\", "/").strip()
        candidate = PurePosixPath(normalized)
        if not normalized or candidate.is_absolute() or ".." in candidate.parts:
            raise ValueError(f"unsafe generated file path: {path}")
        if candidate.anchor:
            raise ValueError(f"unsafe generated file path: {path}")
        return candidate.as_posix()

    def write_text(self, path: str, content: str) -> None:
        self[path] = content

    def append_text(self, path: str, content: str) -> None:
        existing = self.get(path, "")
        self[path] = str(existing) + content

    def merge_json(self, path: str, value: dict[str, Any]) -> None:
        import json

        existing = self.get(path)
        merged = json.loads(str(existing)) if existing else {}
        for key, item in value.items():
            if key in {"dependencies", "devDependencies", "scripts"}:
                merged.setdefault(key, {}).update(item)
            else:
                merged.setdefault(key, item)
        self[path] = json.dumps(merged, indent=2) + "\n"

    def to_dict(self) -> dict[str, object]:
        return dict(self._files)


class TemplateEngine:
    def __init__(self, template_directory: str | Path | None = None) -> None:
        root = Path(template_directory) if template_directory else Path(__file__).parent / "templates"
        self.environment = Environment(
            loader=FileSystemLoader(str(root)),
            undefined=StrictUndefined,
            autoescape=False,
            keep_trailing_newline=True,
        )

    def render(self, template_name: str, **variables: Any) -> str:
        try:
            return self.environment.get_template(template_name).render(**variables)
        except TemplateError as error:
            raise ValueError(f"failed to render template {template_name}: {error}") from error
