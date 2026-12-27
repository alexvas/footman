"""Operator entry point for the Streamable HTTP MCP service."""

import argparse
import json
import sys
import traceback
from collections.abc import Sequence

from footman._build_record import read_installed_record
from footman.configuration import ConfigurationError, ConfiguredApplication
from footman.server import diagnostic


def main(argv: Sequence[str] | None = None) -> int:
    """Report installed provenance or start the configured foreground service."""
    parser = DiagnosticParser(
        prog="footman",
        description="Staged-snapshot privileged command dispatcher over Streamable HTTP MCP.",
        allow_abbrev=False,
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--config", metavar="CONFIG.TOML")
    mode.add_argument(
        "--build-info",
        action="store_true",
        help="print the installed build record as JSON",
    )
    args = parser.parse_args(argv)
    if args.build_info:
        return _report_build_info()
    try:
        application = ConfiguredApplication.from_path(args.config)
    except ConfigurationError as error:
        print(diagnostic(str(error)), file=sys.stderr)
        return 1
    try:
        return serve(application, application.config.port)
    except Exception as error:  # noqa: BLE001 - CLI boundary reports ordinary failures without corrupting stdout
        print(
            diagnostic("".join(traceback.format_exception(error)).rstrip("\n")),
            file=sys.stderr,
        )
        return 1


def _report_build_info() -> int:
    try:
        record = read_installed_record()
    except (OSError, ValueError) as error:
        print(
            diagnostic(f"cannot read installed build provenance: {error}"),
            file=sys.stderr,
        )
        return 1
    print(json.dumps(record, sort_keys=True))
    return 0


class DiagnosticParser(argparse.ArgumentParser):
    def _print_message(self, message: str | None, file=None) -> None:
        if message:
            target = file or sys.stderr
            target.write(diagnostic(message) if target is sys.stderr else message)


def serve(application: ConfiguredApplication, port: int) -> int:
    """Serve MCP only; there is no direct-dispatch CLI."""
    from footman.server import serve_http

    return serve_http(application, port)
