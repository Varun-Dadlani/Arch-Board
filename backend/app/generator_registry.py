import json
from dataclasses import dataclass, field
from typing import Protocol

from app.architecture import ArchitectureModel
from app.generation import TemplateEngine, VirtualFileSystem


TEMPLATES = TemplateEngine()


@dataclass
class GenerationContext:
    project_name: str
    architecture: ArchitectureModel
    files: VirtualFileSystem = field(default_factory=VirtualFileSystem)


class TechnologyGenerator(Protocol):
    technology: str

    def generate(self, context: GenerationContext) -> None: ...


@dataclass(frozen=True)
class ReactGenerator:
    technology: str = "react"

    def generate(self, context: GenerationContext) -> None:
        context.files.write_text(
            "frontend/src/App.jsx",
            TEMPLATES.render("react/App.jsx.jinja2", project_name=context.project_name),
        )
        _merge_package_json(context.files, {
            "private": True,
            "scripts": {"dev": "vite"},
            "dependencies": {"react": "18.3.1", "react-dom": "18.3.1"},
            "devDependencies": {"vite": "5.4.14", "@vitejs/plugin-react": "4.3.4"},
        })


@dataclass(frozen=True)
class AngularGenerator:
    technology: str = "angular"

    def generate(self, context: GenerationContext) -> None:
        context.files.write_text(
            "frontend/src/app/app.component.ts",
            TEMPLATES.render("angular/app.component.ts.jinja2", project_name=context.project_name),
        )
        _merge_package_json(context.files, {
            "private": True,
            "scripts": {"start": "ng serve"},
            "dependencies": {"@angular/core": "19.1.0", "@angular/platform-browser": "19.1.0"},
            "devDependencies": {"@angular/cli": "19.1.0", "typescript": "5.7.2"},
        })


@dataclass(frozen=True)
class VueGenerator:
    technology: str = "vue"

    def generate(self, context: GenerationContext) -> None:
        context.files.write_text(
            "frontend/src/App.vue",
            TEMPLATES.render("vue/App.vue.jinja2", project_name=context.project_name),
        )
        _merge_package_json(context.files, {
            "private": True,
            "scripts": {"dev": "vite"},
            "dependencies": {"vue": "3.5.13"},
            "devDependencies": {"vite": "5.4.14", "@vitejs/plugin-vue": "5.2.1"},
        })


@dataclass(frozen=True)
class FastAPIGenerator:
    technology: str = "fastapi"

    def generate(self, context: GenerationContext) -> None:
        context.files.write_text(
            "backend/app/main.py",
            TEMPLATES.render("fastapi/main.py.jinja2", project_name=context.project_name),
        )
        context.files["backend/requirements.txt"] = "fastapi==0.115.8\nuvicorn[standard]==0.34.0\n"


@dataclass(frozen=True)
class DjangoGenerator:
    technology: str = "django"

    def generate(self, context: GenerationContext) -> None:
        context.files.write_text(
            "backend/manage.py",
            TEMPLATES.render("django/manage.py.jinja2"),
        )
        context.files["backend/requirements.txt"] = "Django==5.1.5\ndjango-cors-headers==4.6.0\n"
        context.files.write_text(
            "backend/config/settings.py",
            TEMPLATES.render("django/settings.py.jinja2"),
        )


@dataclass(frozen=True)
class SpringBootGenerator:
    technology: str = "spring-boot"

    def generate(self, context: GenerationContext) -> None:
        context.files.write_text(
            "backend/src/main/java/com/example/Application.java",
            TEMPLATES.render("spring/Application.java.jinja2"),
        )
        context.files.write_text(
            "backend/pom.xml",
            TEMPLATES.render(
                "spring/pom.xml.jinja2",
                artifact_id=context.project_name.lower().replace("-", ""),
            ),
        )


@dataclass(frozen=True)
class ExpressGenerator:
    technology: str = "express"

    def generate(self, context: GenerationContext) -> None:
        context.files.write_text(
            "backend/server.js",
            TEMPLATES.render("express/server.js.jinja2"),
        )
        context.files["backend/package.json"] = json.dumps({
            "private": True,
            "scripts": {"start": "node server.js"},
            "dependencies": {"express": "4.21.2"},
        }, indent=2) + "\n"


@dataclass(frozen=True)
class DatabaseGenerator:
    technology: str
    image: str
    port: str

    def generate(self, context: GenerationContext) -> None:
        context.files[".env.example"] = context.files.get(".env.example", "") + f"DATABASE_URL=<{self.technology}-connection-string>\n"
        compose = str(context.files.get("docker-compose.yml", "services:\n")).rstrip() + "\n"
        compose += TEMPLATES.render(
            "compose/database.yml.jinja2",
            service_name=self.technology,
            image=self.image,
            port=self.port,
        )
        context.files["docker-compose.yml"] = compose


@dataclass(frozen=True)
class DocumentationGenerator:
    technology: str
    title: str
    description: str

    def generate(self, context: GenerationContext) -> None:
        path = f"infra/{self.technology}.md"
        template_name = {
            "redis": "redis.md.jinja2",
            "object-storage": "object-storage.md.jinja2",
        }[self.technology]
        context.files.write_text(path, TEMPLATES.render(template_name))


class GeneratorRegistry:
    def __init__(self, generators: list[TechnologyGenerator] | tuple[TechnologyGenerator, ...] = ()) -> None:
        self._generators = {generator.technology: generator for generator in generators}

    def generate(self, context: GenerationContext) -> None:
        for technology in sorted(set(context.architecture.technologies)):
            generator = self._generators.get(technology)
            if generator is not None:
                generator.generate(context)

    def register(self, generator: TechnologyGenerator) -> "GeneratorRegistry":
        self._generators[generator.technology] = generator
        return self


def _merge_package_json(files: dict[str, object], package: dict[str, object]) -> None:
    current = files.get("frontend/package.json")
    merged = json.loads(str(current)) if current else {}
    for key, value in package.items():
        if key in {"dependencies", "devDependencies", "scripts"}:
            merged.setdefault(key, {}).update(value)
        else:
            merged.setdefault(key, value)
    files["frontend/package.json"] = json.dumps(merged, indent=2) + "\n"


def build_default_registry() -> GeneratorRegistry:
    registry = GeneratorRegistry()
    for generator in (
        ReactGenerator(),
        AngularGenerator(),
        VueGenerator(),
        FastAPIGenerator(),
        DjangoGenerator(),
        SpringBootGenerator(),
        ExpressGenerator(),
        DatabaseGenerator("postgresql", "postgres:16", "5432"),
        DatabaseGenerator("mysql", "mysql:8", "3306"),
        DatabaseGenerator("mongodb", "mongo:7", "27017"),
        DocumentationGenerator("redis", "Redis", "Use Redis for caching, sessions, or realtime fan-out."),
        DocumentationGenerator("object-storage", "Object Storage", "Configure a bucket and credentials through environment variables."),
    ):
        registry.register(generator)

    rabbitmq = RabbitMQGenerator()
    registry.register(rabbitmq)
    return registry


@dataclass(frozen=True)
class RabbitMQGenerator:
    technology: str = "rabbitmq"

    def generate(self, context: GenerationContext) -> None:
        context.files.write_text(
            "infra/rabbitmq.md",
            TEMPLATES.render("rabbitmq.md.jinja2"),
        )
        context.files.write_text(
            "docker-compose.rabbitmq.yml",
            TEMPLATES.render("compose/rabbitmq.yml.jinja2"),
        )
