"""Strict Responses outputs without importing the unrelated Agents runtime.

The pinned Responses SDK converter matches all eleven installed output schemas.
Dependency updates must retain the schema and strict-validation parity tests.
"""

from openai.lib._pydantic import to_strict_json_schema
from pydantic import BaseModel, TypeAdapter, ValidationError


class StructuredOutputError(ValueError):
    """Sanitized invalid model output; provider text is never an error message."""


class StrictOutputSchema:
    def __init__(self, model):
        if not isinstance(model, type) or not issubclass(model, BaseModel):
            raise TypeError('Installed BaseModel output required')
        self.model = model

    def json_schema(self):
        return to_strict_json_schema(self.model)

    def validate_json(self, value):
        try:
            return TypeAdapter(self.model).validate_json(value, strict=True)
        except ValidationError:
            pass
        # Raise outside the validation handler so no raw provider data is chained.
        raise StructuredOutputError('Invalid structured model output')
