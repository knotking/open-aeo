"""Loads and validates the audit framework's category/check/mode JSON definitions.

This is the data-driven core the rest of the framework depends on: the scoring engine,
orchestrator, and recommendation generator never hardcode a category or check — they
all read from what this module loads. Adding a new category is authoring one new JSON
file under config/categories/; nothing here needs to change.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

AUDIT_ROOT = Path(__file__).resolve().parent
SCHEMA_DIR = AUDIT_ROOT / "schema"
CATEGORIES_DIR = AUDIT_ROOT / "config" / "categories"
MODES_DIR = AUDIT_ROOT / "config" / "modes"


class AuditConfigError(Exception):
    """Raised when a category/check/mode JSON file fails schema validation, or the
    config as a whole is internally inconsistent (duplicate ids, dangling deps)."""


@dataclass(frozen=True)
class AuditConfig:
    categories: list[dict[str, Any]]
    modes: dict[str, dict[str, Any]]
    checks_by_id: dict[str, dict[str, Any]]
    category_by_check_id: dict[str, str]

    def checks_for_mode(self, mode_id: str) -> list[dict[str, Any]]:
        """All checks that belong in a given mode, per that check's own `modes` list
        (already the intersection of tier + severity the mode allows — see each
        category JSON's `modes` field on every check)."""
        return [c for c in self.checks_by_id.values() if mode_id in c.get("modes", [])]


def _build_registry() -> Registry:
    check_schema = json.loads((SCHEMA_DIR / "audit-check.schema.json").read_text())
    category_schema = json.loads((SCHEMA_DIR / "audit-category.schema.json").read_text())
    mode_schema = json.loads((SCHEMA_DIR / "audit-mode.schema.json").read_text())
    return Registry().with_resources(
        [
            (check_schema["$id"], Resource.from_contents(check_schema)),
            (category_schema["$id"], Resource.from_contents(category_schema)),
            (mode_schema["$id"], Resource.from_contents(mode_schema)),
        ]
    )


def load_audit_config(
    categories_dir: Path = CATEGORIES_DIR, modes_dir: Path = MODES_DIR
) -> AuditConfig:
    registry = _build_registry()
    category_schema = json.loads((SCHEMA_DIR / "audit-category.schema.json").read_text())
    mode_schema = json.loads((SCHEMA_DIR / "audit-mode.schema.json").read_text())
    category_validator = Draft202012Validator(category_schema, registry=registry)
    mode_validator = Draft202012Validator(mode_schema, registry=registry)

    categories: list[dict[str, Any]] = []
    checks_by_id: dict[str, dict[str, Any]] = {}
    category_by_check_id: dict[str, str] = {}

    for path in sorted(categories_dir.glob("*.json")):
        data = json.loads(path.read_text())
        errors = list(category_validator.iter_errors(data))
        if errors:
            raise AuditConfigError(
                f"{path.name} failed schema validation: "
                + "; ".join(f"{list(e.path)}: {e.message}" for e in errors)
            )
        categories.append(data)
        for check in data["checks"]:
            if check["id"] in checks_by_id:
                raise AuditConfigError(
                    f"Duplicate check id {check['id']!r}: defined in both "
                    f"{category_by_check_id[check['id']]!r} and {data['id']!r}"
                )
            checks_by_id[check["id"]] = check
            category_by_check_id[check["id"]] = data["id"]

    # depends_on must reference a real check id — a dangling dependency is a config
    # bug, not something the orchestrator should silently ignore at run time.
    for check in checks_by_id.values():
        for dep in check.get("depends_on", []):
            if dep not in checks_by_id:
                raise AuditConfigError(
                    f"Check {check['id']!r} depends_on unknown check id {dep!r}"
                )

    modes: dict[str, dict[str, Any]] = {}
    for path in sorted(modes_dir.glob("*.json")):
        data = json.loads(path.read_text())
        errors = list(mode_validator.iter_errors(data))
        if errors:
            raise AuditConfigError(
                f"{path.name} failed schema validation: "
                + "; ".join(f"{list(e.path)}: {e.message}" for e in errors)
            )
        modes[data["id"]] = data

    return AuditConfig(
        categories=categories,
        modes=modes,
        checks_by_id=checks_by_id,
        category_by_check_id=category_by_check_id,
    )


def apply_category_weight_overrides(cfg: AuditConfig, overrides: dict[str, float]) -> AuditConfig:
    """Returns a new AuditConfig with each category's `weight` replaced where an
    override is given — everything else (checks, modes) is shared, not copied.
    Unknown category ids are a caller error; validated at the API boundary
    (open_aeo/api/properties.py's settings endpoint) before this ever runs, so
    unrecognized keys here are just ignored rather than re-validated twice."""
    categories = [{**c, "weight": overrides[c["id"]]} if c["id"] in overrides else c for c in cfg.categories]
    return AuditConfig(
        categories=categories,
        modes=cfg.modes,
        checks_by_id=cfg.checks_by_id,
        category_by_check_id=cfg.category_by_check_id,
    )
