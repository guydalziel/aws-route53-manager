"""Enum types used by Route 53 record management models."""

from enum import StrEnum
from typing import Self

from .errors import RecordValidationError


class _CoercibleStrEnum(StrEnum):
    """String enum that can be built from case-insensitive user input."""

    @classmethod
    def describe(cls) -> str:
        """Return the human-readable noun used in validation errors."""
        return "value"

    @classmethod
    def values(cls) -> tuple[str, ...]:
        """Return the string values accepted by the enum."""
        return tuple(member.value for member in cls)

    @classmethod
    def coerce(cls, value: Self | str) -> Self:
        """Convert a string or enum value into a member, raising RecordValidationError otherwise."""
        if isinstance(value, cls):
            return value

        if isinstance(value, str):
            try:
                return cls(value.strip().upper())
            except ValueError as exc:
                raise RecordValidationError(f"unsupported {cls.describe()} {value!r}") from exc

        raise RecordValidationError(f"unsupported {cls.describe()} {value!r}")


class RecordAction(_CoercibleStrEnum):
    """Supported Route 53 change actions."""

    CREATE = "CREATE"
    DELETE = "DELETE"
    UPSERT = "UPSERT"

    @classmethod
    def describe(cls) -> str:
        return "action"


class RecordType(_CoercibleStrEnum):
    """Supported single-value Route 53 record types."""

    # TO-DO: Support multi-value records and more complex record types.

    A = "A"
    AAAA = "AAAA"
    CNAME = "CNAME"

    @classmethod
    def describe(cls) -> str:
        return "record type"
