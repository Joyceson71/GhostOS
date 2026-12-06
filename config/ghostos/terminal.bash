# GhostOS interactive Bash appearance (source from ~/.bashrc).
[[ $- == *i* ]] || return 0
# Keep explicit user arguments available via the original fastfetch executable.
if [[ -x "$HOME/.local/bin/ghost-fetch" ]] && ! command -v ghost-fetch >/dev/null 2>&1; then
    case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) export PATH="$HOME/.local/bin:$PATH";; esac
fi
if command -v ghost-fetch >/dev/null 2>&1; then
    fastfetch() { ghost-fetch "$@"; }
fi
# A readable two-line prompt with the active terminal palette.
PS1='\[\e[38;5;141m\]╭─ 󰊠  \u@\h\[\e[0m\]  \[\e[38;5;252m\]\w\[\e[0m\]\n\[\e[38;5;141m\]╰─❯\[\e[0m\] '
if [[ -n "${KITTY_WINDOW_ID:-}" && -t 1 && -z "${GHOST_FETCH_SHOWN:-}" ]] && declare -F fastfetch >/dev/null; then
    export GHOST_FETCH_SHOWN=1
    fastfetch
fi
