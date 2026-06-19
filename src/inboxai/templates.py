"""
Template store + variable rendering.

Subjects and bodies support ``{{variable}}`` placeholders (e.g. ``{{company}}``,
``{{role}}``, ``{{my_name}}``, ``{{hook}}``). Built-in templates ship with the
package; custom templates persist to ``data/templates.json``.
"""

import json
import os
import re
from typing import Dict, List, Optional, Tuple

from .config import get_settings
from .models import TemplateRenderResult

_PLACEHOLDER_RE = re.compile(r"\{\{\s*(\w+)\s*\}\}")

# Built-in templates. Bodies intentionally omit the signature — it is appended
# by the sending layer so it stays consistent across templated and ad-hoc mail.
DEFAULT_TEMPLATES: Dict[str, Dict[str, str]] = {
    "application": {
        "subject": "Application - {{role}} at {{company}}",
        "body": (
            "Hi {{company}} team,\n\n"
            "I'm {{my_name}}, and I'd love to apply for the {{role}} role. "
            "{{hook}}\n\n"
            "I've attached my resume. I'd welcome the chance to discuss how I "
            "can contribute to your team.\n\n"
            "Thank you for your time and consideration."
        ),
    },
    "application_short": {
        "subject": "Application - {{role}}",
        "body": (
            "Hi,\n\n"
            "I'm applying for the {{role}} position at {{company}}. {{hook}} "
            "My resume is attached.\n\n"
            "Thanks for considering my application."
        ),
    },
    "followup": {
        "subject": "Following up - {{role}} at {{company}}",
        "body": (
            "Hi {{company}} team,\n\n"
            "I wanted to gently follow up on my application for the {{role}} "
            "role sent on {{sent_date}}. I remain very interested and would be "
            "happy to share anything further that would help.\n\n"
            "Thank you again for your time."
        ),
    },
}


def render_string(text: str, variables: Dict[str, str]) -> Tuple[str, List[str]]:
    """Replace ``{{var}}`` placeholders; return (rendered, missing_var_names)."""
    missing: List[str] = []

    def _sub(match: "re.Match[str]") -> str:
        key = match.group(1)
        if key in variables and variables[key] != "":
            return str(variables[key])
        if key not in missing:
            missing.append(key)
        return match.group(0)  # leave the placeholder visible if unfilled

    rendered = _PLACEHOLDER_RE.sub(_sub, text)
    return rendered, missing


class TemplateStore:
    """Built-in templates merged with user templates persisted to disk."""

    def __init__(self, path: Optional[str] = None):
        self.path = path
        self._custom: Dict[str, Dict[str, str]] = {}
        if path and os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    self._custom = json.load(fh)
            except (OSError, ValueError):
                self._custom = {}

    def _all(self) -> Dict[str, Dict[str, str]]:
        merged = dict(DEFAULT_TEMPLATES)
        merged.update(self._custom)
        return merged

    def list_ids(self) -> List[str]:
        return sorted(self._all().keys())

    def get(self, template_id: str) -> Optional[Dict[str, str]]:
        return self._all().get(template_id)

    def add(self, template_id: str, subject: str, body: str) -> None:
        self._custom[template_id] = {"subject": subject, "body": body}
        if self.path:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as fh:
                json.dump(self._custom, fh, indent=2)

    def render(self, template_id: str, variables: Dict[str, str]) -> TemplateRenderResult:
        tpl = self.get(template_id)
        if tpl is None:
            raise KeyError(f"Unknown template '{template_id}'. Known: {self.list_ids()}")
        subject, miss_s = render_string(tpl.get("subject", ""), variables)
        body, miss_b = render_string(tpl.get("body", ""), variables)
        missing = list(dict.fromkeys(miss_s + miss_b))
        return TemplateRenderResult(
            template_id=template_id,
            subject=subject,
            body_text=body,
            missing_vars=missing,
        )


_store: Optional[TemplateStore] = None


def get_template_store() -> TemplateStore:
    """Process-wide template store backed by ``data/templates.json``."""
    global _store
    if _store is None:
        settings = get_settings()
        _store = TemplateStore(os.path.join(settings.data_dir, "templates.json"))
    return _store


def set_template_store(store: Optional[TemplateStore]) -> None:
    """Override the process-wide template store (primarily for tests)."""
    global _store
    _store = store


def render_template(template_id: str, variables: Dict[str, str]) -> TemplateRenderResult:
    """Render a template by id using the process-wide store."""
    return get_template_store().render(template_id, variables)
