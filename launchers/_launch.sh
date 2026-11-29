# shellcheck shell=sh
# Sourced by the nn and ned wrappers; not meant to be run on its own.
# $0 is still the wrapper's path when launch runs, so the container is found from it.

# Prints one hint line on stderr when .venv no longer matches uv.lock. Asks uv itself (check mode, no
# changes, no network); only exit status 1 means "outdated". Any other status, or no uv, prints nothing.
stale_hint() {
    name=$1
    container=$2
    command -v uv >/dev/null 2>&1 || return 0
    env -u VIRTUAL_ENV uv sync --check --frozen --project "$container" -q >/dev/null 2>&1
    probe=$?
    if [ "$probe" -eq 1 ]; then
        printf '%s: uv.lock is newer than .venv; run '"'"'uv sync'"'"' in %s\n' "$name" "$container" >&2
    fi
    return 0
}

launch() {
    name=$1
    shift
    here=$(dirname "$(readlink -f "$0")")
    container=$(cd "$here/.." && pwd -P)
    venv_bin="$container/.venv/bin/$name"
    if [ ! -x "$venv_bin" ]; then
        printf '%s: %s not found; run '"'"'uv sync'"'"' in %s\n' "$name" "$venv_bin" "$container" >&2
        exit 127
    fi
    trap : INT          # wrapper survives Ctrl-C until the child has ended; a handler (not "ignore") is reset to default in the child
    "$venv_bin" "$@"
    status=$?
    stale_hint "$name" "$container"
    trap - INT
    exit "$status"
}
