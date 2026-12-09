#!/usr/bin/env bash
# Offline fixtures: no sudo, network or package operations.
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
source "$ROOT/tools/ghost-update"
reject() { if "$@"; then echo "Unexpected acceptance: $*" >&2; exit 1; fi; }
good=$'PackageRequired\nPackageTrustedOnly\nDatabaseOptional\nDatabaseTrustedOnly'
strict=$'PackageRequired\nPackageTrustedOnly\nDatabaseRequired\nDatabaseTrustedOnly'
policy_ok core "$good"
policy_ok ghostos "$strict"
reject policy_ok ghostos "$good"
reject policy_ok core PackageOptional
reject policy_ok core $'PackageRequired\nPackageTrustAll'
reject policy_ok core "$good"$'\nPackageNever'
reject policy_ok core ""
fixture_repos=core
override=""
query_policy() {
    case "$1" in
        --repo-list) printf '%s\n' "$fixture_repos";;
        SigLevel) printf '%s\n' "$good";;
        --repo) printf '%s\n' "$override";;
        *) return 1;;
    esac
}
trust_check
fixture_repos=ghostos
reject trust_check
override="$strict"
trust_check
override=PackageRequired
reject trust_check
fixture_repos=""
reject trust_check
query_policy() { return 1; }
reject trust_check
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
private_logdir "$tmp/logs"
test "$(stat -c %a "$tmp/logs")" = 700
chmod 755 "$tmp/logs"
reject private_logdir "$tmp/logs"
mkdir -m700 "$tmp/other"
ln -s "$tmp/other" "$tmp/link"
reject private_logdir "$tmp/link"
echo "GhostUpdate policy and private log directory fixtures passed."
