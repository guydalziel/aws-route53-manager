"""Package version, read from the installed distribution metadata that hatch-vcs generates from Git tags."""

from importlib.metadata import version

__version__ = version("aws-route53-manager")
