#!/usr/bin/env bash
# A cheap, bounded status query. Do not read notification contents.
set -eu
paused=$(timeout 2 dunstctl is-paused 2>/dev/null) || paused=unavailable
case "$paused" in
    true) icon='󰂛'; state=paused; tip='Do not disturb enabled' ;;
    false) icon='󰂚'; state=ready; tip='Notifications enabled' ;;
    *) icon='󰂚'; state=unavailable; tip='Notification service unavailable' ;;
esac
jq -cn --arg text "$icon" --arg class "$state" \
    --arg tooltip "$tip · Left: notification center | Right: toggle DND" \
    '{text:$text,class:$class,tooltip:$tooltip}'
