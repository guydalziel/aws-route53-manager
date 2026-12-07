"""Validation helpers for Route 53 record changes.

Every value that reaches the AWS API passes through this module first. Error messages use ``repr`` for
user-supplied text so that control characters in arguments cannot be replayed to the terminal.
"""

import ipaddress
from typing import Final, assert_never

from .enums import RecordType
from .errors import RecordValidationError

type RecordTypeInput = RecordType | str


class RecordInputValidator:
    """Validate and normalise CLI input for Route 53 record changes."""

    MAX_FQDN_LENGTH: Final = 253
    MAX_LABEL_LENGTH: Final = 63
    # Route 53 stores TTL as a signed 32-bit integer.
    MAX_TTL: Final = 2_147_483_647
    LABEL_PUNCTUATION: Final = frozenset("-_")

    @classmethod
    def validate_ttl(cls, value: int | str) -> int:
        """Validate that a TTL is an integer within the range Route 53 accepts."""
        match value:
            case bool():
                raise RecordValidationError(f"invalid TTL {value!r}")
            case int():
                ttl = value
            case str() if (digits := value.strip()).isascii() and digits.isdigit():
                ttl = int(digits)
            case _:
                raise RecordValidationError(f"invalid TTL {value!r}")

        if not 0 <= ttl <= cls.MAX_TTL:
            raise RecordValidationError(f"invalid TTL {value!r}: must be between 0 and {cls.MAX_TTL} seconds")

        return ttl

    @classmethod
    def validate_record_name(cls, record_name: str) -> str:
        """Validate a record name and allow a wildcard only in the first label."""
        return cls.validate_dns_name(record_name, allow_wildcard=True)

    @classmethod
    def validate_record_value(cls, record_type: RecordTypeInput, record_value: str) -> str:
        """Validate and normalise a record value for the requested record type."""
        if not isinstance(record_value, str):
            raise RecordValidationError("record value must be a string")

        normalised_record_type = RecordType.coerce(record_type)
        cleaned_value = record_value.strip()
        if not cleaned_value:
            raise RecordValidationError("record value cannot be empty")

        match normalised_record_type:
            case RecordType.A:
                return cls.validate_ipv4_address(cleaned_value)
            case RecordType.AAAA:
                return cls.validate_ipv6_address(cleaned_value)
            case RecordType.CNAME:
                return cls.validate_cname_target(cleaned_value)
            case _:
                assert_never(normalised_record_type)

    @classmethod
    def validate_cname_target(cls, record_value: str) -> str:
        """Validate a CNAME target as a non-wildcard fully-qualified DNS name."""
        return cls.validate_dns_name(record_value, allow_wildcard=False)

    @classmethod
    def validate_dns_name(cls, value: str, *, allow_wildcard: bool) -> str:
        """Validate and normalise a DNS name."""
        normalised_name = cls.normalise_dns_name(value)

        if not normalised_name or len(normalised_name) > cls.MAX_FQDN_LENGTH:
            raise RecordValidationError(f"invalid FQDN {value!r}")

        labels = normalised_name.split(".")
        if len(labels) < 2:
            raise RecordValidationError(f"invalid FQDN {value!r}")

        if labels[-1].isdigit():
            raise RecordValidationError(f"invalid FQDN {value!r}: the top-level label cannot be numeric")

        for index, label in enumerate(labels):
            if allow_wildcard and index == 0 and label == "*":
                continue

            if not cls.is_valid_dns_label(label):
                raise RecordValidationError(f"invalid FQDN {value!r}")

        return normalised_name

    @classmethod
    def validate_ipv4_address(cls, value: str) -> str:
        """Validate an IPv4 address and return its canonical dotted-decimal form."""
        if not isinstance(value, str):
            raise RecordValidationError("IPv4 addresses must be strings")

        try:
            return str(ipaddress.IPv4Address(value))
        except ipaddress.AddressValueError as exc:
            raise RecordValidationError(f"invalid IPv4 address {value!r}") from exc

    @classmethod
    def validate_ipv6_address(cls, value: str) -> str:
        """Validate an IPv6 address and return its canonical representation."""
        if not isinstance(value, str):
            raise RecordValidationError("IPv6 addresses must be strings")

        try:
            address = ipaddress.IPv6Address(value)
        except ipaddress.AddressValueError as exc:
            raise RecordValidationError(f"invalid IPv6 address {value!r}") from exc

        if address.scope_id is not None:
            raise RecordValidationError(f"invalid IPv6 address {value!r}: scope identifiers are not valid in DNS records")

        return str(address)

    @classmethod
    def normalise_dns_name(cls, value: str) -> str:
        """Normalise a DNS name for comparisons and AWS API payloads."""
        if not isinstance(value, str):
            raise RecordValidationError("DNS names must be strings")

        return value.strip().removesuffix(".").lower()

    @classmethod
    def is_valid_dns_label(cls, label: str) -> bool:
        """Return True when label is a valid DNS label for this utility."""
        if not label or len(label) > cls.MAX_LABEL_LENGTH:
            return False

        if label.startswith("-") or label.endswith("-"):
            return False

        return all(character in cls.LABEL_PUNCTUATION or (character.isascii() and character.isalnum()) for character in label)
