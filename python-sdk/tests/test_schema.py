from pydantic import BaseModel

from afmb.schema import parse_structured_output, schema_to_json_schema


class Invoice(BaseModel):
    vendor: str
    total: float


def test_pydantic_schema_conversion() -> None:
    schema = schema_to_json_schema(Invoice)
    assert schema["type"] == "object"
    assert "properties" in schema


def test_pydantic_parse_structured_output() -> None:
    parsed = parse_structured_output({"vendor": "Coffee", "total": 12.5}, Invoice)
    assert isinstance(parsed, Invoice)
    assert parsed.vendor == "Coffee"
