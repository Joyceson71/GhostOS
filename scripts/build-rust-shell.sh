#!/usr/bin/env bash
# Local/offline Rust prototype build. No package installation or host changes.
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"
for cmd in cargo rustc pkg-config; do command -v "$cmd" >/dev/null || { echo "Missing $cmd" >&2; exit 1; }; done
pkg-config --exists gtk+-3.0 gtk-layer-shell-0 json-glib-1.0 || {
    echo "GTK3, GTK layer-shell and JSON-GLib development libraries required." >&2
    exit 1
}
export CARGO_TARGET_DIR="$ROOT/build/rust-shell"
manifest="$ROOT/desktop/rust-shell/Cargo.toml"
cargo fmt --manifest-path "$manifest" -- --check
cargo test --locked --offline --manifest-path "$manifest"
cargo clippy --locked --offline --manifest-path "$manifest" --all-targets -- -D warnings
cargo build --release --locked --offline --manifest-path "$manifest"
"$CARGO_TARGET_DIR/release/ghostshell-rust" --version
sha256sum "$CARGO_TARGET_DIR/release/ghostshell-rust"
