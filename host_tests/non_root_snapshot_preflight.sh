#!/usr/bin/env bash
# Operator-only disposable image gate; never run against a Footman container.
set -euo pipefail
image=$1
user=$2
expected_uid=$3
expected_gid=$4
[[ $image =~ ^sha256:[0-9a-f]{64}$ && $expected_uid =~ ^[1-9][0-9]*$ && $expected_gid =~ ^(0|[1-9][0-9]*)$ ]]
d=(docker --context rootless)
cid=$("${d[@]}" run --detach=true --pull=never -- "$image" sleep infinity)
[[ $cid =~ ^[0-9a-f]{64}$ ]]
printf 'probe container: %s\n' "$cid"
cleanup() {
  local rc=$? remaining
  if "${d[@]}" rm -f "$cid" >/dev/null &&
     remaining=$("${d[@]}" ps -a --no-trunc --filter "id=$cid" --format '{{.ID}}') && [[ -z $remaining ]]; then
    printf 'confirmed absent: %s\n' "$cid"
  else
    printf 'cleanup not confirmed: %s\n' "$cid" >&2
    (( rc != 0 )) || rc=1
  fi
  exit "$rc"
}
trap cleanup EXIT
uid=$("${d[@]}" exec -u "$user" "$cid" id -u)
gid=$("${d[@]}" exec -u "$user" "$cid" id -g)
printf 'effective uid=%s gid=%s\n' "$uid" "$gid"
[[ $uid == "$expected_uid" && $gid == "$expected_gid" ]]
"${d[@]}" exec -u root "$cid" sh -eu -c '
  base=$(mktemp -d)
  mkdir -m 0700 "$base/tree" "$base/outside"
  touch "$base/outside/sentinel"
  ln -s ../outside "$base/tree/link"
  before=$(stat -c "%u:%g" "$base/outside" "$base/outside/sentinel")
  test "$(stat -c "%u:%g" "$base/tree")" != "$1:$2"
  test "$(stat -c "%u:%g" "$base/tree/link")" != "$1:$2"
  test "$(stat -c "%u:%g" "$base/outside")" != "$1:$2"
  test "$(stat -c "%u:%g" "$base/outside/sentinel")" != "$1:$2"
  chown -h -R -P -- "+$1:+$2" "$base/tree"
  test "$(stat -c "%u:%g" "$base/tree")" = "$1:$2"
  test "$(stat -c "%u:%g" "$base/tree/link")" = "$1:$2"
  test "$(readlink "$base/tree/link")" = ../outside
  test "$(stat -c "%u:%g" "$base/outside" "$base/outside/sentinel")" = "$before"
  printf "OK: tree and link ownership changed; external target unchanged\n"
' sh "$uid" "$gid"
