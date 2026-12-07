# Luna: local-first development assistant

## Audit and design

The existing GTK Luna panel is implemented inside tools/ghost-command.
It uses loopback Ollama and transient conversation history. The desktop
launcher is already registered. GhostOS uses Python, GTK3, Hyprland,
a synchronized Archiso overlay and a staged desktop update package.
Reuse these conventions rather than installing another desktop stack.

Phase 1 adds a modular standard-library core under lib/ghostos/luna_core:
memory.py (versioned private SQLite), provider.py (bounded local
streaming), cli.py (explicit commands), and tools/luna (entry point).
Ollama and models are optional external dependencies. No daemon is
started, no cloud backend is selected, and no models are downloaded.

## Usage

Start your existing user Ollama server in another terminal if necessary:

    OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 ollama serve

    luna status
    luna models
    luna model qwen3:1.7b
    luna chat "Explain a Python virtual environment"
    luna chat --remember "Help plan my project"
    luna history
    luna show SESSION_ID
    luna chat --session SESSION_ID "Continue that discussion"
    luna forget SESSION_ID --yes
    luna ui

Chat is streamed; Ctrl+C closes the request. Model unloading is requested
after each response. Context defaults to 2048, output to 256 tokens,
and requests to 120 seconds; flags allow bounded adjustments.
Only eligible installed local models up to 4 GiB on disk are listed;
this is a conservative filter, not a guarantee of available RAM.

Memory resides in `$XDG_DATA_HOME/ghostos/luna/memory.sqlite3` (default
`~/.local/share/ghostos/luna/memory.sqlite3`), in a private 0700 directory
with 0600 database. Chat contents are retained only with --remember
or --session. Recognizable secret patterns prevent saving a turn;
this is not comprehensive secret detection, so do not submit secrets.
History deletion removes selected database records, not external backups.
Audit records store operation outcomes without prompt text.
The legacy graphical chat does not yet use this persistent core.

## Install on existing GhostOS without reboot

From the trusted repository checkout:

    install -d ~/.local/bin ~/.local/lib/ghostos/luna_core
    install -m 644 lib/ghostos/luna_core/*.py ~/.local/lib/ghostos/luna_core/
    install -m 755 tools/luna ~/.local/bin/luna

Ensure ~/.local/bin is on PATH. The ISO overlay and desktop package
also carry the CLI and library. To uninstall a user installation,
remove only those installed program files; retain memory unless you
explicitly want to delete it.

## Verification

    python scripts/check-luna.py
    bash scripts/validate-release.sh --source-only

Initial installed-system integration: Qwen3 1.7B (1.27 GiB on disk)
returned a short greeting via streaming in 3.52 seconds, with isolated
database readback from a new process. This is not a throughput benchmark.

## Remaining phases

Controlled filesystem/Git actions and approvals; native workspace
integration and user service; optional offline voice. No model output is
executed in Phase 1.


## Phase 2: project awareness

Register a trusted local Git repository at its root. This does not
grant the model access to it.

    luna register GhostOS ~/GhostOS
    luna projects
    luna task GhostOS "Review release validation"
    luna tasks GhostOS
    luna task-state TASK_ID in_progress
    luna continue GhostOS
    luna chat --project GhostOS --remember "Plan the next safe change"

Task states are explicit user records (pending, in_progress, blocked,
completed, failed, cancelled), not proof that an action occurred.
The continuation report includes the latest linked saved chat, unfinished
tasks, current and previous branch/HEAD, dirty-file and conflict counts,
and hashes of status and tracked diffs. It suggests a next step without
executing it. Untracked file contents and external work are not inspected;
changes to those contents alone are not detected. Git inspection is
bounded by an eight-second deadline and a 4 MiB output limit per call.
Register only repositories whose local Git configuration you trust;
this is not a sandbox for hostile repositories.
An interrupted in-progress task remains unfinished, never automatically
replayed or marked successful. The database migrates from schema 1 to 2
without removing existing conversation records.

The CLI can run project inspection even when Ollama is unavailable.
No file edits, arbitrary command execution, commits, pushes, voice,
or automated service startup are available through Luna yet.
