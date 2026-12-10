#!/bin/bash
# Sign only the exact validated development candidate on the authorized signer.
set -euo pipefail
umask 077
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
KEY=EC8BD28334A48E3115C43FF2925C7CC07B4B013E
DIGEST=86258e4680666bd06c4a5d9554f660ce16047b48e3225fb21a3e57e31047cac8
NAME=linux-ghostos-7.3.7.arch1-1.1-x86_64.pkg.tar.zst
if [[ ${1:-} == --patched ]]; then
    shift
    DIGEST=a192526ddfd7d26a203b535185a68adf300ab8123a14088ca7dd9477c840a83f
    NAME=linux-ghostos-7.3.7.arch1-1.2-x86_64.pkg.tar.zst
fi
[[ $# == 2 && "$2" == "$KEY" && $EUID != 0 ]] || {
    echo "Usage (authorized normal user): $0 [--patched] /path/to/$NAME $KEY" >&2; exit 2;
}
[[ -f "$1" && ! -L "$1" ]] || exit 1
package=$(realpath -- "$1")
[[ "${package##*/}" == "$NAME" ]] || exit 1
[[ ! -e "$package.sig" && ! -L "$package.sig" ]] || {
    echo "Refusing to overwrite an existing signature" >&2; exit 1;
}
printf '%s  %s\n' "$DIGEST" "$package" | sha256sum -c -
if ! /usr/bin/gpg --batch --list-secret-keys "$KEY" >/dev/null 2>&1; then
    echo "[BLOCKED] Authorized GhostOS secret signing key unavailable." >&2
    exit 1
fi
d=$(mktemp -d "$(dirname -- "$package")/.ghostkernel-sign.XXXXXXXX")
trap 'rm -rf -- "$d"' EXIT
/usr/bin/gpg --batch --dearmor --output "$d/public.gpg" "$ROOT/keys/ghostos-release-v2.asc"
/usr/bin/gpg --local-user "$KEY" --detach-sign --output "$d/candidate.sig" "$package"
/usr/bin/gpgv --keyring "$d/public.gpg" --status-fd 1 "$d/candidate.sig" "$package" > "$d/status"
awk -v key="$KEY" '
$2=="VALIDSIG" && $NF==key {valid=1}
$2~/^(REVKEYSIG|EXPKEYSIG|EXPSIG|KEYREVOKED|KEYEXPIRED|SIGEXPIRED)$/ {invalid=1}
END {exit !(valid && !invalid)}
' "$d/status"
printf '%s  %s\n' "$DIGEST" "$package" | sha256sum -c -
# Hard-link publication refuses overwrites, including concurrent creation.
ln -- "$d/candidate.sig" "$package.sig"
echo "Authorized detached signature created: $package.sig"
echo "Return the package and signature to the test host; full guest verification is still required."
