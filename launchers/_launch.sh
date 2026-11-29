# shellcheck shell=sh
# Sourced by the nn and ned wrappers; not meant to be run on its own.
# $0 is still the wrapper's path when launch runs, so the container is found from it.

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
    trap - INT
    exit "$status"
}
