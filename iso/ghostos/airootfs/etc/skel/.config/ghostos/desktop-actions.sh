#!/usr/bin/env bash
# On-demand controls shared by Waybar and GhostPresence.
set -euo pipefail
case "${1:-}" in
    windows)
        # One native switcher for keyboard, panel and legacy shell entry points.
        # This also restores windows in the dedicated minimized workspace.
        exec ghost-command --windows
        ;;
    capture-save)
        region=$(slurp) || exit 0
        [[ -n "$region" ]] || exit 0
        pictures=$(xdg-user-dir PICTURES)
        [[ "$pictures" == /* ]] || pictures="$HOME/Pictures"
        dir="$pictures/Screenshots"
        mkdir -p -- "$dir"
        umask 077
        out=$(mktemp --suffix=.png "$dir/GhostOS-$(date +%Y%m%d-%H%M%S)-XXXXXX")
        if ! grim -g "$region" "$out"; then
            rm -f -- "$out"
            exit 1
        fi
        notify-send "Screenshot saved" "$out" || true
        ;;
    clipboard)
        item=$(cliphist list | env LC_ALL=C.UTF-8 rofi -dmenu -i -no-custom -no-show-icons -theme "${XDG_CONFIG_HOME:-$HOME/.config}/rofi/ghost-clipboard.rasi" -p "Clipboard") || exit 0
        [[ -n "$item" ]] || exit 0
        printf '%s\n' "$item" | cliphist decode | wl-copy
        ;;
    mic-toggle)
        wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle
        ;;
    *)
        echo "Usage: desktop-actions.sh windows|capture-save|clipboard|mic-toggle" >&2
        exit 2
        ;;
esac
