# GhostPkg v0.3 development preview

GhostOS package management frontend using the existing pacman/libalpm
resolver. The first version deliberately supports only local inspection
and non-executing plans. It is not installed or included in a release package.

From the checkout:

    tools/ghostpkg status
    tools/ghostpkg info bash
    tools/ghostpkg list
    tools/ghostpkg plan-install ripgrep
    tools/ghostpkg plan-remove ripgrep
    tools/ghostpkg plan-upgrade

The install planner requires the configured trusted signature policy and
uses pacman -Sp with cached databases. The removal planner uses -Rp without
recursive or cascade flags, and rejects selected essential package names.
Both refuse arbitrary arguments, paths, and root execution. Output is JSON.
Neither refreshes databases, downloads packages, runs install hooks or
commits transactions. Package metadata may be stale, and automatic default
provider choices may differ from interactive resolution. A plan is not
cryptographic verification, authorization for a partial upgrade, or a full
list of removal/replacement side effects of a real installation.

Future versions need authenticated signed repository testing, package-owned
installation, explicit transaction approval, complete upgrade policy,
logging, recovery, and isolated guest transaction tests. No host package
changes or signing policy changes are made by v0.3.


The full-system preview uses pacman -Sup against existing cached databases
and includes the installed version (or null for a new package). It checks
repository signature policy and compares the installed inventory before
and after planning. It is not a transaction lock or proof of fresh database
metadata, and does not enumerate replacement/removal effects. No updates
are applied. An empty plan only means the cached resolver reports no
planned packages.

## Transaction review and private receipts

    tools/ghostpkg review install ripgrep > review.json
    tools/ghostpkg review remove ripgrep
    tools/ghostpkg review upgrade

The installation review uses the cached full-system upgrade resolver with
the requested packages, rather than preparing a partial-upgrade command.
Read the JSON plan and its SHA-256. To explicitly confirm the same review:

    mkdir -m 700 review-history
    tools/ghostpkg confirm-review review.json SHA256 --receipt-dir review-history

Confirmation recomputes the digest and reruns the read-only plan against
the current installed inventory and configured repository policy. It rejects
changed plans and records an optional private, unique 0600 receipt in an
existing owned 0700 directory. The digest detects changes; it is not a
signature or proof of identity. Receipts are local review history, not an
authenticated log or proof of a package transaction. They do not grant
permission to run pacman. Cached resolver output can omit replacement
effects and does not lock the package databases or authenticate archives.
Actual installation/removal remains disabled until isolated signed
transaction testing and a complete interactive execution policy exist.

## Signed transaction integration lab (2026-12-10)

    bash scripts/ghostpkg-transaction-lab.sh

This standalone native Arch development test creates two synthetic data-only
packages, a short-lived disposable signing key and a signed file repository.
Pacman executes actual transactions inside a bubblewrap user namespace with
namespace UID 0, no network, no capabilities, read-only /usr and a private
root, database, cache, keyring and log. It does not accept external packages,
use the host keyring, require sudo or install anything on the host.

All eight checks passed on the development host: signed dependency install,
dependency removal rejection, signed upgrade, malformed and missing package
signature rejection, malformed database signature rejection, recovery of the
valid signed database, and removal with unchanged host package inventory.
The fixture data and local installed metadata are checked. A forced refresh
is used only inside the lab to avoid same-second local mirror cache ambiguity.
The temporary test key is unrelated to the authorized GhostOS release key.

This validates the underlying transaction engine, not GhostPkg privileged
execution. It does not test real package scripts, hooks, interrupted upgrades,
filesystem rollback, network repository publication, or production signing.
The live GhostPkg CLI remains read-only. No production repository or keyring
was changed. The lab is opt-in and requires native pacman, GnuPG, repo-add,
bsdtar, zstd, bubblewrap and working unprivileged user namespaces.
