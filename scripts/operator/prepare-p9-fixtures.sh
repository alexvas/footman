#!/usr/bin/env bash
# Operator-only preparation. Run in the approved exclusive checkout/base window.
set -euo pipefail

die() { printf '%s\n' "$*" >&2; exit 1; }
[[ $# == 1 && -n $1 && $1 != -* ]] || die "Usage: bash $0 CONTAINER_NAME"
container=$1
root=$(realpath -e -- "$(dirname -- "${BASH_SOURCE[0]}")/../..")
dist=$root/dist
sdist=$dist/footman-0.1.0.tar.gz
wheel=$dist/footman-0.1.0-py3-none-any.whl

[[ $(id -u):$(id -g) == 1000:1000 ]] || die 'Expected host user 1000:1000.'
[[ -d $dist && $(realpath -e -- "$dist") == "$dist" && -w $dist && -x $dist && ! -k $dist ]] ||
    die "Expected a symlink-free, writable and searchable dist without the sticky bit: $dist"

fixture_id() {
    local path=$1
    [[ -f $path && ! -L $path && $(realpath -e -- "$path") == "$path" &&
       $(stat -c '%h' -- "$path") == 1 ]] || die "Not a single-link regular fixture: $path"
    stat -c '%d:%i:%a' -- "$path"
}

sdist_id=$(fixture_id "$sdist")
wheel_id=$(fixture_id "$wheel")
[[ $sdist_id != "$wheel_id" ]] || die 'Fixtures alias each other.'
id
stat -c 'host before: %n uid=%u gid=%g mode=%a dev:ino=%d:%i' -- "$sdist" "$wheel"

docker exec --user root "$container" sh -eu -c '
    map_id() {
        awk -v id=1000 '\''$1 <= id && id < $1 + $3 { print $2 + id - $1; exit }'\'' "$1"
    }
    id
    printf "\nuid_map:\n"; cat /proc/self/uid_map
    printf "\ngid_map:\n"; cat /proc/self/gid_map
    if [ "$(map_id /proc/self/uid_map)" != 100999 ] ||
       [ "$(map_id /proc/self/gid_map)" != 100999 ]; then
        printf "Unexpected mapping for container 1000:1000; no chown performed.\n" >&2
        exit 1
    fi
    check_fixture() {
        [ -f "$1" ] && [ ! -L "$1" ] &&
        [ "$(realpath -e -- "$1")" = "$1" ] &&
        [ "$(stat -c "%h" -- "$1")" = 1 ] &&
        [ "$(stat -c "%d:%i:%a" -- "$1")" = "$2" ] || {
            printf "Fixture identity, path or mode mismatch: %s\n" "$1" >&2
            exit 1
        }
    }
    check_fixture "$1" "$3"
    check_fixture "$2" "$4"
    chown --no-dereference 1000:1000 -- "$1" "$2"
    check_fixture "$1" "$3"
    check_fixture "$2" "$4"
    stat -c "container after: %n uid=%u gid=%g mode=%a dev:ino=%d:%i" -- "$1" "$2"
    [ "$(stat -c "%u:%g" -- "$1")" = 1000:1000 ]
    [ "$(stat -c "%u:%g" -- "$2")" = 1000:1000 ]
' sh "$sdist" "$wheel" "$sdist_id" "$wheel_id"

[[ $(fixture_id "$sdist") == "$sdist_id" && $(fixture_id "$wheel") == "$wheel_id" ]] ||
    die 'Fixture identity or mode changed during preparation.'
for path in "$sdist" "$wheel"; do
    stat -c 'host after: %n uid=%u gid=%g mode=%a dev:ino=%d:%i' -- "$path"
    [[ -r $path && $(stat -c '%u:%g' -- "$path") == 100999:100999 ]] ||
        die "Expected a readable fixture owned by 100999:100999: $path"
done
printf 'Preparation passed: both fixtures are readable on the host and owned by 100999:100999.\n'
