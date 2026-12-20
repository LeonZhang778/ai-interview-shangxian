from typing import Any


RESUME_PARSE_SCHEMA_VERSION = 2

# Model-level contract for resume parsing. Empty strings/lists represent fields
# that are not present in the source resume, so every top-level key is required.
RESUME_PARSE_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "education": {"type": "string"},
        "skills": {
            "type": "array",
            "items": {"type": "string"},
        },
        "experience": {
            "type": "array",
            "items": {"type": "string"},
        },
        "projects": {
            "type": "array",
            "items": {"type": "string"},
        },
        "summary": {"type": "string"},
    },
    "required": [
        "name",
        "education",
        "skills",
        "experience",
        "projects",
        "summary",
    ],
    "additionalProperties": False,
}


def build_resume_parse_response_format(provider_config: dict) -> dict[str, Any]:
    """Return the strict or legacy response format supported by the provider."""
    extra_options = provider_config.get("extra_options") or {}
    if extra_options.get("supports_json_schema") is True:
        return {
            "type": "json_schema",
            "json_schema": {
                "name": "parsed_resume",
                "strict": True,
                "schema": RESUME_PARSE_JSON_SCHEMA,
            },
        }
    return {"type": "json_object"}
