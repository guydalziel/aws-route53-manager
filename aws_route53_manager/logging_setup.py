"""Central loguru configuration for the Route 53 manager CLI."""

import logging as stdlib_logging
import sys
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Final

from loguru import logger

if TYPE_CHECKING:
    from loguru import Record

__all__ = ["DEFAULT_LOG_LEVEL", "SUPPORTED_LOG_LEVELS", "configure_logging", "logger"]

DEFAULT_LOG_LEVEL: Final = "INFO"
SUPPORTED_LOG_LEVELS: Final = ("TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL")
PACKAGE_LOGGER_NAME: Final = "aws_route53_manager"


def _build_console_format(*, include_timestamps: bool, prefix: str | None = None, include_level_name: bool = False) -> str:
    """Build a concise console log format string."""
    parts: list[str] = []

    if include_timestamps:
        parts.append("<dim>{time:HH:mm:ss}</dim>")
    if prefix is not None:
        parts.append(prefix)
    elif include_level_name:
        parts.append("<dim>{level: <8}</dim>")

    parts.append("<level>{message}</level>")
    return " ".join(parts)


def _level_filter(levels: frozenset[str]) -> Callable[[Record], bool]:
    """Build a loguru sink filter for a fixed set of level names."""

    def level_filter(record: Record) -> bool:
        return record["level"].name in levels

    return level_filter


class _InterceptHandler(stdlib_logging.Handler):
    """Route stdlib log records (this package and boto3/botocore) into the loguru sinks."""

    def emit(self, record: stdlib_logging.LogRecord) -> None:
        try:
            level: str | int = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        logger.opt(exception=record.exc_info).log(level, record.getMessage())


def _configure_stdlib_logging(level: str) -> None:
    """Send this package's stdlib records at ``level``, and every other library's warnings, through loguru.

    Loguru-only level names such as TRACE and SUCCESS are unknown to the stdlib, so the numeric
    severity is used when configuring the stdlib logger.
    """
    stdlib_logging.basicConfig(handlers=[_InterceptHandler()], level=stdlib_logging.WARNING, force=True)

    package_logger = stdlib_logging.getLogger(PACKAGE_LOGGER_NAME)
    package_logger.handlers = [_InterceptHandler()]
    package_logger.setLevel(logger.level(level).no)
    package_logger.propagate = False


def configure_logging(level: str = DEFAULT_LOG_LEVEL, *, include_timestamps: bool = False) -> None:
    """Configure the application logger for human-oriented console output.

    Normal output goes to stdout; diagnostics, warnings and errors go to stderr. Tracebacks never
    include local variable values (``diagnose=False``) so AWS credentials cannot leak into logs.
    """
    configured_level = level.upper()
    if configured_level not in SUPPORTED_LOG_LEVELS:
        raise ValueError(f"unsupported log level {level!r}")

    logger.remove()
    sink_options: dict[str, Any] = {"level": configured_level, "backtrace": False, "diagnose": False}

    logger.add(
        sys.stdout,
        filter=_level_filter(frozenset({"INFO", "SUCCESS"})),
        format=_build_console_format(include_timestamps=include_timestamps),
        **sink_options,
    )
    logger.add(
        sys.stderr,
        filter=_level_filter(frozenset({"TRACE", "DEBUG"})),
        format=_build_console_format(include_timestamps=include_timestamps, include_level_name=True),
        **sink_options,
    )
    logger.add(
        sys.stderr,
        filter=_level_filter(frozenset({"WARNING"})),
        format=_build_console_format(include_timestamps=include_timestamps, prefix="<yellow>warning:</yellow>"),
        **sink_options,
    )
    logger.add(
        sys.stderr,
        filter=_level_filter(frozenset({"ERROR", "CRITICAL"})),
        format=_build_console_format(include_timestamps=include_timestamps, prefix="<red>error:</red>"),
        **sink_options,
    )
    _configure_stdlib_logging(configured_level)
