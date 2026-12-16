from __future__ import annotations

import sys

from nova_navigator import debug_analytics
from nova_navigator.nova_navigator import NovaNavigator
from nova_navigator.profiling import profile_session, profiling_enabled
from nova_navigator.runtime_patches import apply_runtime_patches


def main() -> None:
    """Entry point for the Nova Navigator application."""
    apply_runtime_patches()
    with profile_session(enabled=profiling_enabled()) as report:
        NovaNavigator(tune_gc=True).run()
    if report.path is not None:
        print(f"Profile report: {report.path}", file=sys.stderr)
    debug_analytics.cleanup()


if __name__ == "__main__":
    main()
