"""A small JSON Schema checker for the telemetry schema, so the engine needs no third party package.

It understands the keywords tests/e2e/fixtures/ship_v1.schema.json uses: $ref into $defs, type (one or
several), const, enum, required, properties, additionalProperties (as a schema), items, minItems, maxItems,
minimum and oneOf.
"""

from __future__ import annotations

import json
from pathlib import Path

from e2e.result import REPO

SHIP_SCHEMA = REPO / "tests" / "e2e" / "fixtures" / "ship_v1.schema.json"
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def load_schema(path: Path = SHIP_SCHEMA) -> dict:
    return json.loads(path.read_text("utf-8"))


def is_type(value, name: str) -> bool:
    if name == "number":
        return isinstance(value, int | float) and not isinstance(value, bool)
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, TYPES[name])


def validate(instance, schema: dict, root: dict | None = None, path: str = "$") -> list[str]:
    """Every way instance breaks schema, as readable lines; empty when it conforms."""
    root = root or schema
    if "$ref" in schema:
        node = root
        for part in schema["$ref"].removeprefix("#/").split("/"):
            node = node[part]
        return validate(instance, node, root, path)
    errors: list[str] = []
    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected {schema['const']!r}, got {instance!r}")
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: {instance!r} is not one of {schema['enum']}")
    if "type" in schema:
        names = [schema["type"]] if isinstance(schema["type"], str) else schema["type"]
        if not any(is_type(instance, name) for name in names):
            return [*errors, f"{path}: expected {' or '.join(names)}, got {type(instance).__name__}"]
    if "oneOf" in schema:
        results = [validate(instance, option, root, path) for option in schema["oneOf"]]
        matching = sum(not result for result in results)
        if matching != 1:
            errors.append(f"{path}: matches {matching} of the alternatives, needs exactly 1")
        if matching == 0:
            errors.extend(min(results, key=len))
    if "minimum" in schema and is_type(instance, "number") and instance < schema["minimum"]:
        errors.append(f"{path}: {instance} is below {schema['minimum']}")
    if isinstance(instance, dict):
        errors.extend(f"{path}: missing {key!r}" for key in schema.get("required", []) if key not in instance)
        properties = schema.get("properties", {})
        for key, sub in properties.items():
            if key in instance:
                errors.extend(validate(instance[key], sub, root, f"{path}.{key}"))
        if isinstance(extra := schema.get("additionalProperties"), dict):
            for key in instance.keys() - properties.keys():
                errors.extend(validate(instance[key], extra, root, f"{path}.{key}"))
    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: {len(instance)} items, needs at least {schema['minItems']}")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append(f"{path}: {len(instance)} items, allows at most {schema['maxItems']}")
        if "items" in schema:
            for i, item in enumerate(instance):
                errors.extend(validate(item, schema["items"], root, f"{path}[{i}]"))
    return errors
