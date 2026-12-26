"""A small, strict JSON-Schema subset validator for capability payloads.

Only the keywords used by the capability catalog are implemented, and unknown
value shapes fail closed.  This keeps the core dependency-free and makes
validation behaviour easy to test.
"""

from __future__ import annotations

import re
from typing import Any

from .errors import ConnectorInputError

_TYPE_CHECKS = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}


def _expected(schema: dict[str, Any], path: str, reason: str) -> ConnectorInputError:
    return ConnectorInputError(f"{path}: {reason}")


def _validate(schema: dict[str, Any], value: Any, path: str) -> None:
    expected_type = schema.get("type")
    if expected_type is not None:
        types = expected_type if isinstance(expected_type, list) else [expected_type]
        for type_name in types:
            if type_name not in _TYPE_CHECKS:
                raise ConnectorInputError(f"{path}: unsupported JSON Schema type {type_name!r}")
        if not any(_TYPE_CHECKS[t](value) for t in types):
            raise _expected(schema, path, f"expected {' or '.join(types)}, got {type(value).__name__}")
    enum = schema.get("enum")
    if enum is not None and value not in enum:
        raise _expected(schema, path, f"must be one of {enum!r}")
    if isinstance(value, dict):
        properties = schema.get("properties") or {}
        for name in schema.get("required") or []:
            if name not in value:
                raise ConnectorInputError(f"{path}: missing required field {name!r}")
        if schema.get("additionalProperties") is False:
            unknown = sorted(set(value) - set(properties))
            if unknown:
                raise ConnectorInputError(f"{path}: unknown field(s): {', '.join(unknown)}")
        for key, item in value.items():
            if key in properties:
                _validate(properties[key], item, f"{path}.{key}")
            elif isinstance(schema.get("additionalProperties"), dict):
                _validate(schema["additionalProperties"], item, f"{path}.{key}")
    elif isinstance(value, list):
        minimum = schema.get("minItems")
        maximum = schema.get("maxItems")
        if minimum is not None and len(value) < minimum:
            raise ConnectorInputError(f"{path}: must contain at least {minimum} item(s)")
        if maximum is not None and len(value) > maximum:
            raise ConnectorInputError(f"{path}: must contain at most {maximum} item(s)")
        if schema.get("uniqueItems") and len({repr(item) for item in value}) != len(value):
            raise ConnectorInputError(f"{path}: items must be unique")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(value):
                _validate(item_schema, item, f"{path}[{index}]")
    elif isinstance(value, str):
        minimum = schema.get("minLength")
        maximum = schema.get("maxLength")
        if minimum is not None and len(value) < minimum:
            raise ConnectorInputError(f"{path}: must have at least {minimum} character(s)")
        if maximum is not None and len(value) > maximum:
            raise ConnectorInputError(f"{path}: must have at most {maximum} character(s)")
        pattern = schema.get("pattern")
        if pattern is not None and re.fullmatch(pattern, value) is None:
            raise ConnectorInputError(f"{path}: does not match pattern {pattern!r}")
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        minimum = schema.get("minimum")
        maximum = schema.get("maximum")
        if minimum is not None and value < minimum:
            raise ConnectorInputError(f"{path}: must be >= {minimum}")
        if maximum is not None and value > maximum:
            raise ConnectorInputError(f"{path}: must be <= {maximum}")


def validate_payload(schema: dict[str, Any], payload: Any) -> None:
    """Validate a capability payload object; raise ConnectorInputError on failure."""
    if not isinstance(payload, dict):
        raise ConnectorInputError("payload must be a JSON object")
    _validate(schema, payload, "$")
