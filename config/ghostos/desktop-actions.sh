#!/usr/bin/env bash
# On-demand controls shared by Waybar and GhostPresence.
set -euo pipefail
case "${1:-}" in
    windows)
        clients=$(hyprctl -j clients)
        rows=$(jq -c '[.[] | select(.mapped == true and (.address | type == "string")) | {address, label: ([("[" + (.workspace.name // "?") + "]"), (.class // ""), (.title // "")] | join(" ") | gsub("[[:cntrl:]]";" ") | .[0:180])}]' <<< "$clients")
        if [[ $(jq length <<< "$rows") == 0 ]]; then
            notify-send "GhostOS" "No open windows" || true
            exit 0
        fi
        choice=$(jq -r '.[].label' <<< "$rows" | env LC_ALL=C.UTF-8 rofi -dmenu -i -no-custom -format i -p "Windows") || exit 0
        [[ "$choice" =~ ^[0-9]{1,6}$ ]] || exit 0
        addr=$(jq -r --argjson i "$choice" '.[$i].address // empty' <<< "$rows")
        [[ "$addr" =~ ^0x[0-9a-fA-F]+$ ]] || exit 0
        hyprctl dispatch focuswindow "address:$addr" >/dev/null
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
        item=$(cliphist list | env LC_ALL=C.UTF-8 rofi -dmenu -i -no-custom) || exit 0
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
