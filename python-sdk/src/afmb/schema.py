from __future__ import annotations

from typing import Any, TypeVar

from pydantic import BaseModel, TypeAdapter

T = TypeVar("T")


def schema_to_json_schema(schema: type[BaseModel] | dict[str, Any]) -> dict[str, Any]:
    """Convert a Pydantic model class or JSON Schema dict into JSON Schema."""
    if isinstance(schema, dict):
        return schema
    if isinstance(schema, type) and issubclass(schema, BaseModel):
        return schema.model_json_schema()
    raise TypeError("schema must be a Pydantic BaseModel class or JSON Schema dict")


def parse_structured_output(
    data: dict[str, Any],
    schema: type[BaseModel] | dict[str, Any],
) -> Any:
    """Validate structured output against a Pydantic model when provided."""
    if isinstance(schema, dict):
        return data
    adapter = TypeAdapter(schema)
    return adapter.validate_python(data)
