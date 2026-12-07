"""Unit tests for the command-line interface."""

import argparse
import contextlib
import io
import unittest
from unittest.mock import MagicMock, patch

from aws_route53_manager import __version__
from aws_route53_manager.cli import (
    EXIT_FAILURE,
    EXIT_INTERRUPTED,
    EXIT_SUCCESS,
    PROGRAM_NAME,
    build_change_request,
    build_parser,
    main,
    parse_arguments,
)
from aws_route53_manager.enums import RecordAction, RecordType
from aws_route53_manager.errors import Route53ManagerError
from aws_route53_manager.models import RecordChangeResult

SUCCESS_RESULT = RecordChangeResult(change_id="C123", status="PENDING", hosted_zone_id="Z123", hosted_zone_name="example.com")


class CliTests(unittest.TestCase):
    """Validate CLI parsing and exit behaviour."""

    def test_build_parser_uses_stable_program_name(self) -> None:
        parser = build_parser()

        self.assertEqual(parser.prog, PROGRAM_NAME)

    def test_version_flag_prints_version_and_exits_zero(self) -> None:
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), self.assertRaises(SystemExit) as raised:
            parse_arguments(["--version"])

        self.assertEqual(raised.exception.code, 0)
        self.assertEqual(stdout.getvalue().strip(), f"{PROGRAM_NAME} {__version__}")

    def test_build_change_request_constructs_validated_model(self) -> None:
        parsed_args = argparse.Namespace(
            action="UPSERT",
            record_name="App.Example.com.",
            record_value="203.0.113.10",
            ttl=300,
            record_type="A",
        )

        request = build_change_request(parsed_args)

        self.assertEqual(request.action, RecordAction.UPSERT)
        self.assertEqual(request.record_name, "app.example.com")
        self.assertEqual(request.record_type, RecordType.A)

    def test_parse_arguments_applies_defaults(self) -> None:
        parsed_args, request = parse_arguments(["app.example.com", "203.0.113.10"])

        self.assertEqual(request.action, RecordAction.CREATE)
        self.assertEqual(request.record_type, RecordType.A)
        self.assertEqual(request.ttl, 300)
        self.assertEqual(parsed_args.log_level, "INFO")

    def test_parse_arguments_exits_on_invalid_input(self) -> None:
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as raised:
            parse_arguments(["app.example.com", "not-an-ip"])

        self.assertEqual(raised.exception.code, 2)
        self.assertIn("invalid IPv4 address", stderr.getvalue())

    def test_parse_arguments_escapes_control_characters_in_errors(self) -> None:
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit):
            parse_arguments(["\x1b[31mapp.example.com", "203.0.113.10"])

        self.assertNotIn("\x1b", stderr.getvalue())
        self.assertIn("\\x1b", stderr.getvalue())

    def test_parse_arguments_rejects_ttl_above_route53_maximum(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            parse_arguments(["app.example.com", "203.0.113.10", "--ttl", "2147483648"])

        self.assertEqual(raised.exception.code, 2)

    @patch("aws_route53_manager.cli.logger")
    @patch("aws_route53_manager.cli.Route53Manager")
    @patch("aws_route53_manager.cli.configure_logging")
    def test_main_returns_zero_on_success(
        self,
        configure_logging_mock: MagicMock,
        route53_manager_class_mock: MagicMock,
        logger_mock: MagicMock,
    ) -> None:
        route53_manager_class_mock.return_value.submit_record_change.return_value = SUCCESS_RESULT

        exit_code = main(["app.example.com", "203.0.113.10"])

        self.assertEqual(exit_code, EXIT_SUCCESS)
        configure_logging_mock.assert_called_once_with("INFO", include_timestamps=False)
        logger_mock.success.assert_called_once()

    @patch("aws_route53_manager.cli.logger")
    @patch("aws_route53_manager.cli.Route53Manager")
    @patch("aws_route53_manager.cli.configure_logging")
    def test_main_returns_one_on_route53_errors(
        self,
        configure_logging_mock: MagicMock,
        route53_manager_class_mock: MagicMock,
        logger_mock: MagicMock,
    ) -> None:
        route53_manager_class_mock.return_value.submit_record_change.side_effect = Route53ManagerError("boom")

        exit_code = main(["app.example.com", "203.0.113.10"])

        self.assertEqual(exit_code, EXIT_FAILURE)
        configure_logging_mock.assert_called_once()
        logger_mock.error.assert_called_once()

    @patch("aws_route53_manager.cli.logger")
    @patch("aws_route53_manager.cli.Route53Manager")
    @patch("aws_route53_manager.cli.configure_logging")
    def test_main_returns_one_when_client_cannot_be_created(
        self,
        configure_logging_mock: MagicMock,
        route53_manager_class_mock: MagicMock,
        logger_mock: MagicMock,
    ) -> None:
        route53_manager_class_mock.side_effect = Route53ManagerError("Could not create the Route 53 client")

        exit_code = main(["app.example.com", "203.0.113.10"])

        self.assertEqual(exit_code, EXIT_FAILURE)
        logger_mock.error.assert_called_once()

    @patch("aws_route53_manager.cli.logger")
    @patch("aws_route53_manager.cli.Route53Manager")
    @patch("aws_route53_manager.cli.configure_logging")
    def test_main_returns_130_on_keyboard_interrupt(
        self,
        configure_logging_mock: MagicMock,
        route53_manager_class_mock: MagicMock,
        logger_mock: MagicMock,
    ) -> None:
        route53_manager_class_mock.return_value.submit_record_change.side_effect = KeyboardInterrupt

        exit_code = main(["app.example.com", "203.0.113.10"])

        self.assertEqual(exit_code, EXIT_INTERRUPTED)
        logger_mock.warning.assert_called_once()
