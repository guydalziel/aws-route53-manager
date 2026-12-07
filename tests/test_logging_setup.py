"""Unit tests for loguru console configuration."""

import logging
import unittest
from unittest.mock import patch

from aws_route53_manager.logging_setup import SUPPORTED_LOG_LEVELS, configure_logging, logger


class ConfigureLoggingTests(unittest.TestCase):
    """Validate sink wiring and the stdlib bridge."""

    def tearDown(self) -> None:
        logger.remove()

    def test_configure_logging_rejects_unknown_levels(self) -> None:
        with self.assertRaises(ValueError):
            configure_logging("LOUD")

    def test_configure_logging_accepts_every_supported_level(self) -> None:
        for level in SUPPORTED_LOG_LEVELS:
            with self.subTest(level=level):
                configure_logging(level.lower())

    def test_sinks_never_expose_local_variables(self) -> None:
        with patch.object(logger, "add") as add_mock:
            configure_logging("DEBUG")

        self.assertEqual(add_mock.call_count, 4)
        for call in add_mock.call_args_list:
            self.assertFalse(call.kwargs["diagnose"])
            self.assertFalse(call.kwargs["backtrace"])

    def test_stdlib_package_records_are_bridged_to_loguru(self) -> None:
        configure_logging("DEBUG")
        logger.remove()
        captured: list[str] = []
        logger.add(captured.append, level="DEBUG", format="{level}:{message}")

        logging.getLogger("aws_route53_manager.manager").debug("bridged %s", "message")
        logging.getLogger("botocore.credentials").warning("library warning")
        logging.getLogger("botocore.credentials").debug("library noise")

        self.assertEqual([line.strip() for line in captured], ["DEBUG:bridged message", "WARNING:library warning"])
