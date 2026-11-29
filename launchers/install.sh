#!/bin/sh
# Links the nn and ned launchers of this checkout into a bin directory (default: $HOME/.local/bin).
# Writes exactly those two names; never clobbers a file that is not a symlink.
set -eu

bin_dir=$HOME/.local/bin
while [ $# -gt 0 ]; do
    case $1 in
        --bin-dir)
            if [ $# -lt 2 ]; then
                printf 'install.sh: --bin-dir needs a directory\n' >&2
                exit 2
            fi
            if [ -z "$2" ]; then
                printf 'install.sh: --bin-dir needs a non-empty directory\n' >&2
                exit 2
            fi
            bin_dir=$2
            shift 2
            ;;
        *)
            printf 'usage: install.sh [--bin-dir DIR]\n' >&2
            exit 2
            ;;
    esac
done

launchers_dir=$(dirname "$(readlink -f "$0")")
names="nn ned"

for name in $names; do
    path=$bin_dir/$name
    if [ -e "$path" ] && [ ! -L "$path" ]; then
        printf 'install.sh: %s exists and is not a symlink; not replaced\n' "$path" >&2
        exit 1
    fi
done

mkdir -p -- "$bin_dir"
for name in $names; do
    ln -sfn -- "$launchers_dir/$name" "$bin_dir/$name"
    printf 'linked %s/%s -> %s/%s\n' "$bin_dir" "$name" "$launchers_dir" "$name"
done

case ":$PATH:" in
    *":$bin_dir:"*) ;;
    *) printf 'install.sh: warning: %s is not in PATH\n' "$bin_dir" >&2 ;;
esac
