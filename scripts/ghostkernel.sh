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
    build)
        stage=$(realpath -- "${2:?Specify prepared staging directory}")
        [[ "$stage" == "$ROOT"/work/ghostkernel/prepare.* && -f "$stage/SOURCE-COMMIT" ]] || exit 1
        [[ "$(cat "$stage/SOURCE-COMMIT")" == "$(git rev-parse HEAD)" && -z "$(git status --porcelain)" ]] || { echo "Source checkout differs from prepared stage" >&2; exit 1; }
        preflight
        python scripts/ghostkernel-profile.py verify-tag "$stage/fetch"
        cmp scripts/ghostkernel-profile.py "$stage/ghostkernel-profile.py"
        python scripts/ghostkernel-profile.py check "$stage"
        # No --skippgpcheck, --skipchecksums, --install or dependency auto-install.
        # makepkg validates upstream kernel and Arch patch signatures; configure
        # trusted public keys independently before invoking this command.
        mkdir -p "$stage/packages"
        (
            cd "$stage"
            PKGDEST="$stage/packages" nice -n 10 makepkg --nosign --clean --noconfirm
        )
        echo "Unsigned experimental package built; verify contents and boot in a disposable VM."
        ;;
    *) echo "Usage: ghostkernel.sh preflight|prepare|build STAGE"; exit 2 ;;
esac
