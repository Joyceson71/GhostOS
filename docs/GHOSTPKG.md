# GhostPkg v0.1 development preview

GhostOS package management frontend using the existing pacman/libalpm
resolver. The first version deliberately supports only local inspection
and non-executing plans. It is not installed or included in a release package.

From the checkout:

    tools/ghostpkg status
    tools/ghostpkg info bash
    tools/ghostpkg list
    tools/ghostpkg plan-install ripgrep
    tools/ghostpkg plan-remove ripgrep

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
changes or signing policy changes are made by v0.1.
