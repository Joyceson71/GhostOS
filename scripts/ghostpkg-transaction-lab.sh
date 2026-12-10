#!/bin/bash
# Disposable signed libalpm transaction integration lab. Never use the host keyring or DB.
set -euo pipefail
umask 077
[[ $# == 0 && $EUID != 0 ]] || { echo "Run as a normal user with no arguments." >&2; exit 2; }
for tool in bwrap pacman gpg gpgconf repo-add bsdtar zstd timeout; do command -v "$tool" >/dev/null; done
lab=$(mktemp -d /tmp/ghostpkg-lab.XXXXXXXX)
cleanup() { gpgconf --homedir "$lab/signer" --kill gpg-agent >/dev/null 2>&1 || true; gpgconf --homedir "$lab/keys" --kill gpg-agent >/dev/null 2>&1 || true; rm -rf -- "$lab"; }
trap cleanup EXIT
mkdir -p "$lab"/{signer,keys,repo,root,db,cache,empty-hooks}
chmod 700 "$lab/signer" "$lab/keys"
export GNUPGHOME="$lab/signer"
export LC_ALL=C
timeout 30s gpg --batch --pinentry-mode loopback --passphrase '' --quick-generate-key 'GhostPkg disposable test only <fixture@example.invalid>' ed25519 sign 1d
key=$(gpg --batch --with-colons --list-keys | awk -F: '$1=="fpr"{print $10;exit}')
[[ "$key" =~ ^[A-F0-9]{40}$ ]]
gpg --batch --export "$key" > "$lab/test-key.gpg"
gpg --homedir "$lab/keys" --no-default-keyring --keyring "$lab/keys/pubring.gpg" --batch --import "$lab/test-key.gpg"
printf '%s:6:\n' "$key" | gpg --homedir "$lab/keys" --batch --import-ownertrust
cat > "$lab/pacman.conf" <<'CONF'
[options]
Architecture = x86_64
SigLevel = Required TrustedOnly
LocalFileSigLevel = Required TrustedOnly
[ghostpkg-fixture]
Server = file:///lab/repo
CONF
fixture() {
    local name="$1" version="$2" dependency="$3" pkg
    pkg="$lab/repo/$name-$version-any.pkg.tar.zst"
    mkdir -p "$lab/payload/usr/share/ghostpkg-fixture"
    printf '%s %s\n' "$name" "$version" > "$lab/payload/usr/share/ghostpkg-fixture/$name"
    printf 'pkgname = %s\npkgbase = %s\npkgver = %s\npkgdesc = Disposable transaction fixture\nbuilddate = 1\npackager = GhostPkg test\nsize = 32\narch = any\n' "$name" "$name" "$version" > "$lab/payload/.PKGINFO"
    if [[ -n "$dependency" ]]; then printf 'depend = %s\n' "$dependency" >> "$lab/payload/.PKGINFO"; fi
    bsdtar --uid 0 --gid 0 --uname root --gname root -C "$lab/payload" -cf - .PKGINFO usr | zstd -q -o "$pkg"
    rm -rf -- "$lab/payload"
    gpg --batch --local-user "$key" --detach-sign "$pkg"
}
sandbox() {
    timeout --kill-after=3s 45s bwrap --unshare-all --uid 0 --gid 0 --cap-drop ALL --die-with-parent \
        --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 \
        --proc /proc --dev /dev --tmpfs /tmp --tmpfs /etc --bind "$lab" /lab \
        --clearenv --setenv PATH /usr/bin --setenv LC_ALL C --setenv HOME /tmp -- \
        /usr/bin/pacman --config /lab/pacman.conf --root /lab/root --dbpath /lab/db \
        --cachedir /lab/cache --gpgdir /lab/keys --hookdir /lab/empty-hooks --logfile /lab/pacman.log "$@"
}
before=$(/usr/bin/pacman -Q | sha256sum)
fixture ghostpkg-fixture-dep 1-1 ""
fixture ghostpkg-fixture-app 1-1 ghostpkg-fixture-dep
repo-add --sign --key "$key" --include-sigs "$lab/repo/ghostpkg-fixture.db.tar.gz" "$lab/repo/"*.pkg.tar.zst
sandbox -Sy --noconfirm
sandbox -S --noconfirm ghostpkg-fixture-app
test "$(sandbox -Q | sort)" = "$(printf 'ghostpkg-fixture-app 1-1\nghostpkg-fixture-dep 1-1')"
test "$(cat "$lab/root/usr/share/ghostpkg-fixture/ghostpkg-fixture-app")" = "ghostpkg-fixture-app 1-1"
echo "PASS signed install with dependency"
if sandbox -R --noconfirm ghostpkg-fixture-dep > "$lab/reject.log" 2>&1; then echo "Unexpected dependency removal" >&2; exit 1; fi
grep -qi 'could not satisfy dependencies' "$lab/reject.log"
sandbox -Q ghostpkg-fixture-dep >/dev/null
echo "PASS dependency removal rejected"
fixture ghostpkg-fixture-app 2-1 ghostpkg-fixture-dep
repo-add --sign --key "$key" --include-sigs "$lab/repo/ghostpkg-fixture.db.tar.gz" "$lab/repo/ghostpkg-fixture-app-2-1-any.pkg.tar.zst"
sandbox -Syyu --noconfirm
test "$(sandbox -Q ghostpkg-fixture-app)" = "ghostpkg-fixture-app 2-1"
test "$(cat "$lab/root/usr/share/ghostpkg-fixture/ghostpkg-fixture-app")" = "ghostpkg-fixture-app 2-1"
echo "PASS signed upgrade"
fixture ghostpkg-fixture-app 3-1 ghostpkg-fixture-dep
printf 'tampered\n' > "$lab/repo/ghostpkg-fixture-app-3-1-any.pkg.tar.zst.sig"
if sandbox -U --noconfirm /lab/repo/ghostpkg-fixture-app-3-1-any.pkg.tar.zst > "$lab/reject.log" 2>&1; then echo "Unexpected bad signature acceptance" >&2; exit 1; fi
grep -Ei 'signature|PGP' "$lab/reject.log"
test "$(sandbox -Q ghostpkg-fixture-app)" = "ghostpkg-fixture-app 2-1"
echo "PASS malformed signature rejected"
rm -- "$lab/repo/ghostpkg-fixture-app-3-1-any.pkg.tar.zst.sig"
if sandbox -U --noconfirm /lab/repo/ghostpkg-fixture-app-3-1-any.pkg.tar.zst > "$lab/reject.log" 2>&1; then echo "Unexpected unsigned package acceptance" >&2; exit 1; fi
grep -Ei 'signature|PGP' "$lab/reject.log"
test "$(sandbox -Q ghostpkg-fixture-app)" = "ghostpkg-fixture-app 2-1"
echo "PASS missing package signature rejected"
# Corrupt only the disposable repository signature, then force a metadata refresh.
cp -- "$lab/repo/ghostpkg-fixture.db.tar.gz.sig" "$lab/valid-db.sig"
printf 'invalid database signature\n' > "$lab/repo/ghostpkg-fixture.db.tar.gz.sig"
if sandbox -Syy --noconfirm > "$lab/reject.log" 2>&1; then echo "Unexpected invalid database acceptance" >&2; exit 1; fi
grep -Ei 'signature|PGP' "$lab/reject.log"
test "$(sandbox -Q ghostpkg-fixture-app)" = "ghostpkg-fixture-app 2-1"
echo "PASS malformed database signature rejected"
cp -- "$lab/valid-db.sig" "$lab/repo/ghostpkg-fixture.db.tar.gz.sig"
sandbox -Syy --noconfirm
echo "PASS restored signed database"
sandbox -R --noconfirm ghostpkg-fixture-app ghostpkg-fixture-dep
test ! -e "$lab/root/usr/share/ghostpkg-fixture/ghostpkg-fixture-app"
test ! -e "$lab/root/usr/share/ghostpkg-fixture/ghostpkg-fixture-dep"
[[ -z "$(sandbox -Q)" ]]
test "$before" = "$(/usr/bin/pacman -Q | sha256sum)"
echo "PASS removal and unchanged host inventory"
echo "Signed disposable transaction lab passed. Test key is not a project key."

