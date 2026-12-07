"""Unit tests for package-level exports."""

import unittest

import aws_route53_manager


class PackageTests(unittest.TestCase):
    """Validate package metadata exposed at import time."""

    def test_package_exposes_string_version(self) -> None:
        self.assertIsInstance(aws_route53_manager.__version__, str)
        self.assertTrue(aws_route53_manager.__version__)

    def test_public_api_is_importable(self) -> None:
        for name in aws_route53_manager.__all__:
            with self.subTest(name=name):
                self.assertTrue(hasattr(aws_route53_manager, name))
