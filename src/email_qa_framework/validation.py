from __future__ import annotations

import json
from importlib.resources import files
from typing import Any

from jsonschema import Draft202012Validator


SCHEMA_NAMES = {
    "campaign": "campaign.schema.json",
    "approval_snapshot": "approval-snapshot.schema.json",
    "audience_snapshot": "audience-snapshot.schema.json",
    "deployment_snapshot": "deployment-snapshot.schema.json",
    "metric_snapshot": "metric-snapshot.schema.json",
    "finding": "finding.schema.json",
    "qa_run": "qa-run.schema.json",
    "policy_pack": "policy-pack.schema.json",
}


class SchemaValidationError(ValueError):
    pass


def load_schema(name: str) -> dict[str, Any]:
    try:
        filename = SCHEMA_NAMES[name]
    except KeyError as exc:
        raise KeyError(f"Unknown schema: {name}") from exc
    resource = files("email_qa_framework").joinpath("schemas", filename)
    return json.loads(resource.read_text(encoding="utf-8"))


def validate(instance: Any, schema_name: str) -> None:
    validator = Draft202012Validator(load_schema(schema_name))
    errors = sorted(validator.iter_errors(instance), key=lambda error: list(error.path))
    if not errors:
        return
    details = []
    for error in errors[:5]:
        location = ".".join(str(value) for value in error.absolute_path) or "$"
        details.append(f"{location}: {error.message}")
    raise SchemaValidationError(f"Invalid {schema_name}: " + "; ".join(details))
