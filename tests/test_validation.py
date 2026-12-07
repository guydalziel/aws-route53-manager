"""Unit tests for record input validation."""

import unittest

from aws_route53_manager.enums import RecordAction, RecordType
from aws_route53_manager.errors import RecordValidationError
from aws_route53_manager.validation import RecordInputValidator


class EnumCoercionTests(unittest.TestCase):
    """Validate case-insensitive coercion of CLI strings into enums."""

    def test_coerce_accepts_case_insensitive_strings_and_members(self) -> None:
        self.assertIs(RecordAction.coerce(" upsert "), RecordAction.UPSERT)
        self.assertIs(RecordType.coerce(RecordType.CNAME), RecordType.CNAME)

    def test_coerce_rejects_unknown_values_and_non_strings(self) -> None:
        with self.assertRaises(RecordValidationError):
            RecordAction.coerce("REPLACE")
        with self.assertRaises(RecordValidationError):
            RecordType.coerce(42)  # type: ignore[arg-type]


class RecordInputValidatorTests(unittest.TestCase):
    """Validate record parsing and normalisation helpers."""

    def test_validate_record_name_normalises_case_and_trailing_dot(self) -> None:
        self.assertEqual(RecordInputValidator.validate_record_name("App.Example.com."), "app.example.com")

    def test_validate_record_name_allows_wildcard_in_first_label(self) -> None:
        self.assertEqual(RecordInputValidator.validate_record_name("*.example.com"), "*.example.com")

    def test_validate_record_name_allows_underscore_labels(self) -> None:
        self.assertEqual(RecordInputValidator.validate_record_name("_acme-challenge.example.com"), "_acme-challenge.example.com")

    def test_validate_record_name_rejects_bad_names(self) -> None:
        for bad_name in (
            "example",
            "app.example.com..",
            "-app.example.com",
            "app-.example.com",
            "a" * 64 + ".example.com",
            "*.*.example.com",
            "app.exämple.com",
            "203.0.113.10",
        ):
            with self.subTest(bad_name=bad_name), self.assertRaises(RecordValidationError):
                RecordInputValidator.validate_record_name(bad_name)

    def test_validate_record_name_rejects_non_string_values(self) -> None:
        with self.assertRaises(RecordValidationError):
            RecordInputValidator.validate_record_name(123)  # type: ignore[arg-type]

    def test_validate_record_value_validates_ipv4_addresses(self) -> None:
        self.assertEqual(RecordInputValidator.validate_record_value(RecordType.A, " 203.0.113.10 "), "203.0.113.10")

    def test_validate_record_value_rejects_invalid_ipv4_addresses(self) -> None:
        for bad_address in ("203.0.113.010", "203.0.113", "2001:db8::10", "example.com"):
            with self.subTest(bad_address=bad_address), self.assertRaises(RecordValidationError):
                RecordInputValidator.validate_record_value(RecordType.A, bad_address)

    def test_validate_record_value_canonicalises_ipv6_addresses(self) -> None:
        self.assertEqual(RecordInputValidator.validate_record_value(RecordType.AAAA, "2001:0DB8:0000::0010"), "2001:db8::10")

    def test_validate_record_value_rejects_invalid_ipv6_addresses(self) -> None:
        for bad_address in ("not-an-ipv6", "203.0.113.10", "fe80::1%eth0"):
            with self.subTest(bad_address=bad_address), self.assertRaises(RecordValidationError):
                RecordInputValidator.validate_record_value(RecordType.AAAA, bad_address)

    def test_validate_record_value_validates_cname_targets(self) -> None:
        self.assertEqual(RecordInputValidator.validate_record_value(RecordType.CNAME, "Target.Example.com."), "target.example.com")

    def test_validate_record_value_rejects_wildcard_cname_targets(self) -> None:
        with self.assertRaises(RecordValidationError):
            RecordInputValidator.validate_record_value(RecordType.CNAME, "*.example.com")

    def test_validate_record_value_rejects_empty_values(self) -> None:
        with self.assertRaises(RecordValidationError):
            RecordInputValidator.validate_record_value(RecordType.A, "   ")

    def test_validate_ttl_accepts_integers_and_digit_strings(self) -> None:
        self.assertEqual(RecordInputValidator.validate_ttl(0), 0)
        self.assertEqual(RecordInputValidator.validate_ttl(" 300 "), 300)
        self.assertEqual(RecordInputValidator.validate_ttl(RecordInputValidator.MAX_TTL), RecordInputValidator.MAX_TTL)

    def test_validate_ttl_rejects_out_of_range_and_non_integer_values(self) -> None:
        for bad_ttl in (-1, RecordInputValidator.MAX_TTL + 1, True, None, 3.5, "-1", "3.5", "٣٠٠", "abc"):
            with self.subTest(bad_ttl=bad_ttl), self.assertRaises(RecordValidationError):
                RecordInputValidator.validate_ttl(bad_ttl)  # type: ignore[arg-type]

    def test_error_messages_escape_control_characters(self) -> None:
        with self.assertRaises(RecordValidationError) as raised:
            RecordInputValidator.validate_record_name("\x1b[31mapp.example.com")

        self.assertNotIn("\x1b", str(raised.exception))
