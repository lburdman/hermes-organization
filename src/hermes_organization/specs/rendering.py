from __future__ import annotations

from pathlib import Path


class TemplateRenderer:
    def __init__(self, template_dir: Path):
        self.template_dir = template_dir

    def render(self, template_name: str, **context: object) -> str:
        template = (self.template_dir / template_name).read_text(encoding="utf-8")
        return template.format_map({key: str(value) for key, value in context.items()})
