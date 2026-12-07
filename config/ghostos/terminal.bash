# GhostOS interactive Bash appearance. No external prompt framework.
[[ $- == *i* ]] || return 0

if [[ -x "$HOME/.local/bin/ghost-fetch" ]] && ! command -v ghost-fetch >/dev/null 2>&1; then
    case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) export PATH="$HOME/.local/bin:$PATH";; esac
fi
if command -v ghost-fetch >/dev/null 2>&1; then
    fastfetch() { ghost-fetch "$@"; }
fi

# HyDE-inspired, compact Bash prompt. Dynamic values are expanded as data,
# never inserted into the PS1 source. All Git queries are time-bounded.
__ghost_prompt() {
    local code=$? branch='' status='' header='' line='' changes=0 sync='' venv=''
    __ghost_git=''
    __ghost_exit=''
    __ghost_env=''
    if command -v git >/dev/null 2>&1 && command -v timeout >/dev/null 2>&1; then
        if status=$(LC_ALL=C timeout .15s git --no-optional-locks status --porcelain=v1 --branch -uno 2>/dev/null); then
            header=${status%%$'\n'*}
            branch=${header#\#\# }
            case "$branch" in
                'No commits yet on '*) branch=${branch#No commits yet on };;
                'Initial commit on '*) branch=${branch#Initial commit on };;
                'HEAD (no branch)') branch=$(timeout .15s git --no-optional-locks rev-parse --short HEAD 2>/dev/null) || branch=detached;;
            esac
            if [[ $branch =~ ahead\ ([0-9]+) ]]; then sync=" ↑${BASH_REMATCH[1]}"; fi
            if [[ $branch =~ behind\ ([0-9]+) ]]; then sync+=" ↓${BASH_REMATCH[1]}"; fi
            branch=${branch%%...*}
            branch=${branch//[[:cntrl:]]/?}
            branch=${branch:0:48}
            if [[ $status == *$'\n'* ]]; then
                while IFS= read -r line; do
                    if [[ -n $line ]]; then ((changes+=1)); fi
                done <<< "${status#*$'\n'}"
            fi
            if [[ -n $branch ]]; then
                __ghost_git="  $branch$sync"
                if ((changes)); then __ghost_git+=" ~${changes}"; fi
                __ghost_git+=" "
            fi
        fi
    fi
    if [[ -n ${VIRTUAL_ENV:-} ]]; then
        venv=${VIRTUAL_ENV%/}; venv=${venv##*/}
        venv=${venv//[[:cntrl:]]/?}
        __ghost_env="  py:${venv:0:24}"
    elif [[ -f package.json ]]; then __ghost_env="  node"
    elif [[ -f Cargo.toml ]]; then __ghost_env="  rust"
    elif [[ -f go.mod ]]; then __ghost_env="  go"
    elif [[ -f pyproject.toml ]]; then __ghost_env="  python"
    fi
    if ((code)); then __ghost_exit="  exit:$code"; fi
    PS1='\[\e[95m\]󰊠 \[\e[0m\]\[\e[1;96m\]\w\[\e[0m\]'
    if [[ -n $__ghost_git ]]; then
        PS1+=' \[\e[105;30m\]${__ghost_git}\[\e[0m\]'
    fi
    PS1+='\[\e[93m\]${__ghost_env}\[\e[0m\]\[\e[91m\]${__ghost_exit}\[\e[0m\]'
    if [[ ${COLUMNS:-0} =~ ^[0-9]+$ ]] && (( ${COLUMNS:-0} == 0 || ${COLUMNS:-0} >= 70 )); then
        PS1+='  \[\e[2;37m\]\A\[\e[0m\]'
    fi
    if ((code)); then
        PS1+=' \[\e[91m\]❯\[\e[0m\] '
    else
        PS1+=' \[\e[95m\]❯\[\e[0m\] '
    fi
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
PS1='\[\e[95m\]󰊠 \[\e[0m\]\w ❯ '
PS2='\[\e[95m\]› \[\e[0m\]'

# Display themed Fastfetch once per new local interactive Kitty shell.
# A shell-local PID guard prevents duplicate output when re-sourcing bashrc,
# but permits new windows and tabs even if they inherit the parent's environment.
if [[ -n ${KITTY_WINDOW_ID:-} && ${TERM:-} == xterm-kitty && -t 1 &&
      -z ${SSH_CONNECTION:-} && ${GHOST_TERMINAL_FETCH:-1} != 0 &&
      ${__ghost_fetch_shell_pid:-} != "$BASHPID" ]]; then
    __ghost_fetch_shell_pid=$BASHPID
    if command -v fastfetch >/dev/null 2>&1; then
        GHOST_FETCH_STARTUP=1 fastfetch || command fastfetch --logo-type none || true
    fi
fi
