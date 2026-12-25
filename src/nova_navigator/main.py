from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from nova_navigator import debug_analytics
from nova_navigator.config import app_config_dir
from nova_navigator.nova_navigator import NovaNavigator
from nova_navigator.profiling import profile_session, profiling_enabled
from nova_navigator.runtime_patches import apply_runtime_patches
from nova_navigator.themes.contrast import run_check_themes


def main(argv: Sequence[str] | None = None) -> int | None:
    """Entry point for the Nova Navigator application, or the theme check with ``--check-themes``.

    Args:
        argv: Command-line arguments without the program name; ``None`` reads ``sys.argv``.

    Returns:
        The exit status of ``--check-themes`` (the console script passes it to ``sys.exit``); ``None`` after the app ran.
    """
    parser = argparse.ArgumentParser(prog="nn", description="Nova Navigator - a Textual-based file manager.")
    parser.add_argument(
        "--check-themes",
        nargs="*",
        metavar="NAME|PATH",
        default=None,
        help="check theme contrast (REQ-21) for the named themes, theme files, or every theme when none is given; then exit",
    )
    args = parser.parse_args(argv)
    if args.check_themes is not None:
        return run_check_themes(args.check_themes, app_config_dir() / "themes", sys.stdout, sys.stderr)
    apply_runtime_patches()
    with profile_session(enabled=profiling_enabled()) as report:
        NovaNavigator(tune_gc=True).run()
    if report.problem is not None:
        print(report.problem, file=sys.stderr)
    if report.path is not None:
        print(f"Profile report: {report.path}", file=sys.stderr)
    debug_analytics.cleanup()
    return None


if __name__ == "__main__":
    sys.exit(main())
