#!/bin/bash
# Prepare/build a separate unsigned experimental Arch kernel. No root operations.
set -euo pipefail
(( EUID != 0 )) || { echo "Run as a normal build user." >&2; exit 1; }
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"
url=https://gitlab.archlinux.org/archlinux/packaging/packages/linux.git
tag=7.3.7.arch1-1
commit=6e2a8d17ec6ea57eee1e0e8b239b9a49d5d0da38
deps=(base-devel bc binutils cpio gettext glibc libelf libgcc openssl pahole perl python rust rust-bindgen rust-src tar xxhash xz zlib zstd)
preflight() {
    local failed=0
    for tool in git makepkg python gcc make gpg; do
        command -v "$tool" >/dev/null || { echo "Missing command: $tool"; failed=1; }
    done
    local missing
    if ! missing=$(pacman -T "${deps[@]}"); then
        printf 'Missing build packages:\n%s\n' "$missing"
        failed=1
    fi
    df -h "$ROOT"
    free -h
    if ! command -v qemu-system-x86_64 >/dev/null; then
        echo "QEMU unavailable; boot testing requires a separate test host."
    fi
    return "$failed"
}
check_stage() {
    stage=$(realpath -- "${1:?Specify prepared staging directory}")
    [[ ( "$stage" == "$ROOT"/work/ghostkernel/prepare.* || "$stage" == "$ROOT"/work/ghostkernel/prepare-patched.* || "$stage" == "$ROOT"/work/ghostkernel/prepare-headers.* ) && -f "$stage/SOURCE-COMMIT" ]] || exit 1
    [[ "$(cat "$stage/SOURCE-COMMIT")" == "$(git rev-parse HEAD)" && -z "$(git status --porcelain)" ]] || {
        echo "Source checkout differs from prepared stage" >&2; exit 1;
    }
    python scripts/ghostkernel-profile.py verify-tag "$stage/fetch"
    cmp scripts/ghostkernel-profile.py "$stage/ghostkernel-profile.py"
    if [[ "$stage" == "$ROOT"/work/ghostkernel/prepare-headers.* ]]; then
        cmp "$ROOT/kernel/patches/0001-ghostos-expose-configured-tick-hz.patch" "$stage/0001-ghostos-expose-configured-tick-hz.patch"
        python scripts/ghostkernel-profile.py check "$stage" --headers
    elif [[ "$stage" == "$ROOT"/work/ghostkernel/prepare-patched.* ]]; then
        cmp "$ROOT/kernel/patches/0001-ghostos-expose-configured-tick-hz.patch" "$stage/0001-ghostos-expose-configured-tick-hz.patch"
        python scripts/ghostkernel-profile.py check "$stage" --patched
    else
        python scripts/ghostkernel-profile.py check "$stage"
    fi
}
with_source_keys() (
    cd "$stage"
    umask 077
    export GNUPGHOME
    GNUPGHOME=$(mktemp -d)
    trap 'gpgconf --homedir "$GNUPGHOME" --kill all 2>/dev/null || true; rm -rf -- "$GNUPGHOME"' EXIT
    local name f actual
    for name in ABAF11C65A2970B130ABE3C479BE3E4300411886 647F28654894E3BD457199BE38DBBDC86092693E 83BC8889351B5DEBBB68416EB8AC08600F108CDF; do
        f="keys/pgp/$name.asc"
        [[ -f "$f" && ! -L "$f" ]]
        git -C fetch show "$commit:$f" > "$GNUPGHOME/pinned.asc"
        cmp "$f" "$GNUPGHOME/pinned.asc"
        actual=$(gpg --batch --with-colons --show-keys "$f" | awk -F: '$1=="pub"{n++} $1=="fpr"&&!seen++{print $10} END{if(n!=1)exit 1}')
        [[ "$actual" == "$name" ]]
        gpg --batch --import "$f"
    done
    export SRCDEST="$stage/sources"
    mkdir -p "$SRCDEST"
    [[ -d "$SRCDEST" && ! -L "$SRCDEST" ]]
    "$@"
)
case "${1:-preflight}" in
    preflight) preflight ;;
    prepare)
        [[ -z "$(git status --porcelain)" ]] || { echo "Commit reviewed changes before preparation." >&2; exit 1; }
        mkdir -p work/ghostkernel
        stage=$(mktemp -d "$ROOT/work/ghostkernel/prepare.XXXXXXXX")
        mkdir "$stage/upstream" "$stage/fetch"
        git -C "$stage/fetch" init -q
        git -C "$stage/fetch" fetch --depth=1 --no-tags "$url" "refs/tags/$tag"
        [[ "$(git -C "$stage/fetch" rev-parse 'FETCH_HEAD^{commit}')" == "$commit" ]] || { echo "Upstream commit mismatch" >&2; exit 1; }
        python scripts/ghostkernel-profile.py verify-tag "$stage/fetch"
        for name in PKGBUILD config.x86_64; do
            git -C "$stage/fetch" show "$commit:$name" > "$stage/upstream/$name"
        done
        git -C "$stage/fetch" archive "$commit" keys | tar -x -C "$stage"
        cp scripts/ghostkernel-profile.py "$stage/ghostkernel-profile.py"
        printf '%s\n' "$(git rev-parse HEAD)" > "$stage/SOURCE-COMMIT"
        python scripts/ghostkernel-profile.py stage "$stage"
        (
            cd "$stage"
            bash -n PKGBUILD
            makepkg --printsrcinfo > .SRCINFO
        )
        grep -Fxq 'pkgbase = linux-ghostos' "$stage/.SRCINFO"
        grep -Fxq 'pkgname = linux-ghostos' "$stage/.SRCINFO"
        printf 'Prepared experimental recipe: %s\n' "$stage"
        echo "Review PKGBUILD diff and upstream PGP fingerprints before building."
        ;;
    prepare-patched|prepare-headers)
        variant=patched
        rel=1.2
        if [[ "$1" == prepare-headers ]]; then variant=headers; rel=1.3; fi
        [[ -z "$(git status --porcelain)" ]] || { echo "Commit reviewed changes before preparation." >&2; exit 1; }
        old=$(realpath -- "${2:?Specify authenticated original stage}")
        [[ "$old" == "$ROOT"/work/ghostkernel/prepare.* && -d "$old/fetch" ]] || exit 1
        python scripts/ghostkernel-profile.py verify-tag "$old/fetch"
        stage=$(mktemp -d "$ROOT/work/ghostkernel/prepare-$variant.XXXXXXXX")
        mkdir "$stage/upstream" "$stage/sources"
        cp -a -- "$old/fetch" "$stage/fetch"
        python scripts/ghostkernel-profile.py verify-tag "$stage/fetch"
        for name in PKGBUILD config.x86_64; do
            git -C "$stage/fetch" show "$commit:$name" > "$stage/upstream/$name"
        done
        git -C "$stage/fetch" archive "$commit" keys | tar -x -C "$stage"
        for name in linux-7.3.7.tar.xz linux-7.3.7.tar.sign linux-v7.3.7-arch1.patch.zst linux-v7.3.7-arch1.patch.zst.sig; do
            [[ -f "$old/sources/$name" && ! -L "$old/sources/$name" ]] || exit 1
            cp --reflink=auto -- "$old/sources/$name" "$stage/sources/$name"
        done
        cp -- scripts/ghostkernel-profile.py "$stage/ghostkernel-profile.py"
        cp -- kernel/patches/0001-ghostos-expose-configured-tick-hz.patch "$stage/"
        printf '%s\n' "$(git rev-parse HEAD)" > "$stage/SOURCE-COMMIT"
        python scripts/ghostkernel-profile.py stage "$stage" "--$variant"
        (cd "$stage"; bash -n PKGBUILD; makepkg --printsrcinfo > .SRCINFO)
        grep -Fxq "$(printf '\tpkgrel = %s' "$rel")" "$stage/.SRCINFO"
        grep -Fxq 'pkgbase = linux-ghostos' "$stage/.SRCINFO"
        grep -Fxq 'pkgname = linux-ghostos' "$stage/.SRCINFO"
        if [[ "$variant" == headers ]]; then
            grep -Fxq 'pkgname = linux-ghostos-headers' "$stage/.SRCINFO"
            grep -Fxq "$(printf '\tdepends = linux-ghostos=7.3.7.arch1-%s' "$rel")" "$stage/.SRCINFO"
        fi
        printf 'Prepared separate %s recipe: %s\n' "$variant" "$stage"
        ;;
    verify-source)
        check_stage "${2:-}"
        with_source_keys makepkg --verifysource --noconfirm
        echo "Kernel source and Arch patch authenticated; no compilation."
        ;;
    build)
        if pgrep -x makepkg >/dev/null; then echo "Another makepkg build is active; refusing concurrent build." >&2; exit 1; fi
        check_stage "${2:-}"
        preflight
        # Never skip source signatures or checksums or install packages.
        mkdir -p "$stage/packages"
        export PKGDEST="$stage/packages"
        with_source_keys nice -n 10 makepkg --nosign --clean --noconfirm
        echo "Unsigned experimental package built; verify contents and boot in a disposable VM."
        ;;
    resume-headers)
        # Reuse only the interrupted, reviewed 1.3 development tree.
        # Never treat an incremental build as a clean-build attestation.
        if pgrep -x makepkg >/dev/null; then echo "Another makepkg build is active." >&2; exit 1; fi
        [[ -n "${2:-}" && ! -L "$2" && -d "$2" ]] || exit 1
        stage=$(realpath -- "$2")
        [[ "$stage" == "$ROOT"/work/ghostkernel/prepare-headers.* && -z "$(git status --porcelain)" ]] || exit 1
        [[ -f "$stage/SOURCE-COMMIT" && ! -L "$stage/SOURCE-COMMIT" ]]
        prepared=$(cat "$stage/SOURCE-COMMIT")
        [[ "$prepared" == 1e3d6b44234a221ea2437587419ec207987f67a8 ]]
        git merge-base --is-ancestor "$prepared" HEAD
        git diff --quiet "$prepared" HEAD -- scripts/ghostkernel-profile.py kernel/patches
        [[ -d "$stage/packages" && ! -L "$stage/packages" && -z "$(find "$stage/packages" -mindepth 1 -print -quit)" ]]
        tree="$stage/src/linux-7.3.7"
        [[ -d "$tree" && ! -L "$tree" && ! -L "$stage/src" && -f "$tree/.config" && ! -L "$tree/.config" ]]
        [[ "$(cat "$tree/version")" == 7.3.7-arch1-1.3-ghostos ]]
        printf '%s  %s\n' 929fe7f6edf916f00b55f8cbe1fafc4ce1c9820919162b48308ee99e4f955035 "$tree/.config" | sha256sum -c -
        printf '%s  %s\n' e9a6923bb95ea604f6fe4915feb2aff8a6912072643e6756a2a40498c7336fad "$stage/PKGBUILD" | sha256sum -c -
        python scripts/ghostkernel-profile.py verify-tag "$stage/fetch"
        cmp scripts/ghostkernel-profile.py "$stage/ghostkernel-profile.py"
        cmp kernel/patches/0001-ghostos-expose-configured-tick-hz.patch "$stage/0001-ghostos-expose-configured-tick-hz.patch"
        python scripts/ghostkernel-profile.py check "$stage" --headers
        (cd "$tree"; patch --dry-run --batch --reverse --fuzz=0 -p1 < "$stage/0001-ghostos-expose-configured-tick-hz.patch")
        preflight
        export PKGDEST="$stage/packages"
        # --noextract skips integrity checks; explicitly authenticate archives first.
        with_source_keys makepkg --verifysource --noconfirm
        if pgrep -x makepkg >/dev/null; then echo "Another makepkg build is active." >&2; exit 1; fi
        echo "Resuming reviewed 1.3 development tree; clean-build provenance not established."
        with_source_keys nice -n 10 makepkg --noextract --nosign --clean --noconfirm
        echo "Resumed development build completed; paired acceptance required."
        ;;
    *) echo "Usage: ghostkernel.sh preflight|prepare|prepare-patched OLD_STAGE|prepare-headers OLD_STAGE|verify-source STAGE|build STAGE|resume-headers STAGE"; exit 2 ;;
esac
