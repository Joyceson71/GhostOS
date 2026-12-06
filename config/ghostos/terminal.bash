# GhostOS interactive Bash appearance. No external prompt framework.
[[ $- == *i* ]] || return 0

if [[ -x "$HOME/.local/bin/ghost-fetch" ]] && ! command -v ghost-fetch >/dev/null 2>&1; then
    case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) export PATH="$HOME/.local/bin:$PATH";; esac
fi
if command -v ghost-fetch >/dev/null 2>&1; then
    fastfetch() { ghost-fetch "$@"; }
fi

# Only fixed ANSI sequences are interpreted; branch text remains data.
# Bounded Git queries avoid scanning untracked files or holding up a prompt.
__ghost_prompt() {
    local code=$? branch='' changes=''
    __ghost_git=''
    __ghost_exit=''
    if command -v git >/dev/null 2>&1 && command -v timeout >/dev/null 2>&1; then
        if branch=$(timeout .15s git --no-optional-locks symbolic-ref --quiet --short HEAD 2>/dev/null) ||
           branch=$(timeout .15s git --no-optional-locks rev-parse --short HEAD 2>/dev/null); then
            branch=${branch//[[:cntrl:]]/?}
            branch=${branch:0:72}
            if changes=$(timeout .15s git --no-optional-locks status --porcelain -uno 2>/dev/null); then
                if [[ -n $changes ]]; then __ghost_git="  git:$branch *"; else __ghost_git="  git:$branch"; fi
            else
                __ghost_git="  git:$branch"
            fi
        fi
    fi
    if ((code)); then __ghost_exit="  exit:$code"; fi
    return "$code"
}

# Preserve existing Bash prompt hooks, including Kitty shell integration.
if [[ "$(declare -p PROMPT_COMMAND 2>/dev/null)" == 'declare -a '* ]]; then
    case " ${PROMPT_COMMAND[*]} " in *" __ghost_prompt "*) ;; *) PROMPT_COMMAND=(__ghost_prompt "${PROMPT_COMMAND[@]}");; esac
else
    if [[ ${PROMPT_COMMAND:-} != __ghost_prompt ]]; then
        if [[ -n ${PROMPT_COMMAND:-} ]]; then
            PROMPT_COMMAND=(__ghost_prompt "$PROMPT_COMMAND")
        else
            PROMPT_COMMAND=(__ghost_prompt)
        fi
    fi
fi
PS1='\[\e[95m\]╭─ 󰊠  GHOST\[\e[0m\] \[\e[2m\]\u@\h\[\e[0m\]  \[\e[1;37m\]\w\[\e[0m\]\[\e[96m\]${__ghost_git}\[\e[0m\]\[\e[91m\]${__ghost_exit}\[\e[0m\]\n\[\e[95m\]╰─❯\[\e[0m\] '

# Compact by default. Full themed artwork is available on demand with fastfetch.
if [[ -n ${KITTY_WINDOW_ID:-} && -t 1 && -z ${GHOST_FETCH_SHOWN:-} ]]; then
    export GHOST_FETCH_SHOWN=1
    if [[ ${GHOST_TERMINAL_FETCH:-0} == 1 ]] && declare -F fastfetch >/dev/null; then
        fastfetch
    else
        printf '\e[95m󰊠  GhostOS\e[0m  \e[2m/  spectral console · fastfetch for system info\e[0m\n\n'
    fi
fi
