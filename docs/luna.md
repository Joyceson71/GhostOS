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

Chat is streamed; Ctrl+C closes the request. The default chat retention
keeps a recently used model warm for 30 seconds when RAM headroom permits.
The desktop Chat page displays first-text latency, total inference time,
model loading time and generation throughput from completed responses.
These timings exclude voice playback and initial backend connection. Context defaults to 2048, output to 256 tokens,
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
The graphical workspace now uses this same persistent core.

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

Additional controlled Git actions; user service; optional offline voice. No model output is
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
Phase 3 adds approved text-file edits and isolated Python tests; arbitrary commands, commits, pushes, voice and automated startup remain unavailable.


## Phase 3: controlled actions

The CLI provides explicit user-driven operations. Model responses remain
plain text and cannot invoke tools. Use a trusted registered repository:

    luna files GhostOS
    luna read GhostOS README.md
    luna search GhostOS "Luna"
    luna review GhostOS
    luna activity GhostOS

Preview a proposed replacement using standard input:

    luna edit GhostOS README.md < proposed-readme.txt
    luna edit GhostOS README.md --apply < proposed-readme.txt

The second command still requires typing APPROVE and the displayed
one-time action ID in a controlling terminal. An apply flag alone does
not authorize a write. Only bounded UTF-8 text files in existing project
directories are supported. Hidden/sensitive names, traversal, symlinks,
hardlinks and detected secrets are refused. A private backup of the old
bytes is saved under the Luna data directory before replacement. Atomic
replacement preserves the existing file mode. There is no automatic
backup restoration yet. Avoid concurrent edits during approval; these
checks are not protection against a malicious process running as your user.

Test commands are preview-only unless explicitly requested:

    luna test GhostOS scripts/check-ghost-command.py
    luna test GhostOS scripts/check-ghost-command.py --run --timeout 60

The test runner requires Bubblewrap and refuses unsandboxed execution.
It mounts the registered project and /usr read-only, supplies temporary
/tmp, isolates namespaces including network, clears the inherited
environment and runs a specified Python script with -I -B. The test can
read all files within its mounted project; register only trusted projects
and run trusted tests. Scripts requiring writes to the project, network,
home or unmounted dependencies can fail. The preview fingerprints the
script and Git state but does not hash every untracked dependency.
The sandbox is not an absolute security boundary.

Execution is bounded to 1–120 seconds and 64 KiB combined output.
The audit includes real exit codes, durations and output hashes. Use
--record-output to retain screened output text; sensitive pattern
detection is incomplete, so omit this option for private test data. The detector can also refuse harmless test fixtures containing example credentials.
Interrupted running actions have an unconfirmed outcome and must be
reviewed, never automatically replayed. Git commits and pushes,
unrestricted shell commands, arbitrary patch application, automatic
model tool dispatch and GUI approval prompts remain future milestones.


## Phase 4: native workspace

Run `luna` or `ghost-command --luna`. The native GTK interface uses
the same project, action and memory providers as the CLI. Home displays
a verified continuation report; explicitly select Use report in chat
to prepare an editable prompt. Chat streams local responses and supports
cancellation, with opt-in session retention. Memory can inspect, resume
or delete saved chats. Projects supports registration, task tracking,
file inspection, replacement previews and approved edits or Python tests.
Activity shows recorded outcomes. Settings saves bounded inference
parameters shared with the CLI. Approval dialogs show the exact preview
and action ID; model output never triggers these actions.

Verified on the installed Wayland session: six-page navigation, project
inspection, file read/preview, fixture streaming and memory restoration.
Actual Qwen3 1.7B streamed a short greeting in 3.5 seconds and stored the
conversation in an isolated database. Graphical write/test approval
dialogs still need manual testing; the existing core approval and
sandbox tests remain in place. Closing during an active operation is
deferred until completion. Chat cancellation closes the active request;
backend cleanup time can vary. Offline voice and autonomous model tool
proposals remain unimplemented.


### Login service and desktop integration

Use Super+Shift+L, the existing Luna application entry, or `luna ui`.
The per-user systemd service provides a private Unix control socket and
initializes the same memory database. It blocks waiting for requests;
no inference model or Ollama server is loaded merely by enabling startup.
The service can start a loopback-only, no-cloud Ollama server on explicit
request. It reuses an already running local backend and stops only its
own child at service shutdown.

    luna startup enable
    luna service-status
    luna backend-start
    luna status
    luna startup disable

The Settings page offers these controls. Install the unit on an existing
user installation with:

    install -D -m 644 installer/systemd/user/ghostos-luna.service ~/.config/systemd/user/ghostos-luna.service
    systemctl --user daemon-reload
    luna startup enable

The desktop package and ISO include the service unit but do not enable it
for every user automatically. To uninstall, disable startup before removing
the unit and program files. Actual startup after a fresh login remains a
separate runtime test. The service is not a remote agent and accepts only
status and explicit backend-start requests. Test-finished notifications
contain no project content, and are sent only when the workspace is inactive.

## Phase 5: offline voice (initial implementation)

Luna uses the installed eSpeak NG and local PulseAudio-compatible playback.
Open Settings to select a female English variant and speaking rate, then
Test voice and Save preferences. Chat includes Speak reply and an opt-in
automatic read-aloud setting. Speech is capped at 1200 characters; Cancel
stops active playback. Audio is synthesized locally, without microphone
access or saved audio files. The voice is synthetic, not a neural voice.

    luna speak "Hello, I am Luna."

Push-to-talk recognition and natural neural speech are not implemented.

## Phase 6: on-demand inference and latency measurements

Opening the workspace or sending a CLI chat starts the existing local
Ollama backend through the enabled Luna service if it is not already
reachable. No model is loaded at login; no automatic downloads occur.
The status command remains read-only. Existing local servers are reused.
A saved Settings preference or CLI --keep-alive allows 0–60 seconds of
model retention; automatic defaults to 30 seconds with at least 3 GiB available RAM when selecting settings, otherwise zero. Explicit saved preferences and CLI overrides still take precedence.
Conversation context prioritizes recent messages within the existing
character budget. No action approval rules or memory schema changed.

    luna chat --metrics --keep-alive 30 "Explain a JavaScript closure"
    luna benchmark --runs 2 --keep-alive 30

Benchmark output reports first visible text, wall time, and model-supplied
load/evaluation timings when available. It does not store chats or claim
that the first run is cold, and excludes backend startup time.
The benchmark can temporarily retain a model in RAM.

## Phase 7: scoped recall and code proposals

Recall is opt-in and lexical, not an embedding or autonomous memory system.
It searches at most 500 recent saved user messages in the selected project,
or only unscoped chats when no project is selected. It returns at most
three excerpts of 300 characters, excludes the resumed session, and does
not persist a separate index. Deleted sessions disappear from retrieval.
Saved excerpts are untrusted background and may be stale.

    luna recall "database schema" --project GhostOS
    luna chat --recall --project GhostOS "What database schema did I choose?"

The workspace Chat page has an unchecked Recall saved context control.
Recall and Remember are independent. A resumed chat keeps its original
project scope.

The first model-assisted coding workflow reads one explicitly selected,
screened file up to 1800 characters from a registered trusted repository:

    luna code-review GhostOS path/to/small.py "Find logic errors"
    luna propose GhostOS path/to/small.py "Fix the logic error"
    luna propose GhostOS path/to/small.py "Fix the logic error" --apply

Review returns model-generated advice, not evidence of tests. Propose asks
Ollama for a complete JSON replacement, validates the format, and displays
a diff. Applying still requires the exact interactive approval ID and
the original file hash must match. The existing edit checks and backups
remain in force. The model may produce invalid or incorrect code; inspect
the diff and run approved tests separately. No model-directed execution,
automatic commits, browser control or arbitrary shell commands are enabled.

### Discover eligible code files and reuse registrations

`luna register NAME PATH` is idempotent for an existing name and path.
It preserves project IDs, saved chats, tasks, and the previous continuation
snapshot. A conflicting name or path returns an explicit error.

    luna code-files GhostOS

Lists up to 50 eligible tracked small text files (bounded to 2,000 paths
and a five-second file scan after Git enumeration). The scan uses existing
path and secret screening. Review an actual listed path, not a placeholder.
Recall without matches prints a helpful notice and still returns JSON [].

## Phase 8: responsive inference defaults

CLI quick/balanced/detailed profiles use 96, the configured output cap
(default 256), and 768 output tokens respectively. --predict overrides
the profile. Shorter answers are encouraged without reducing the normal
output cap. Automatic retention uses the current available RAM estimate
when choosing a default; this is not a continuous memory monitor. The
workspace chooses its initial retention when opened. Code reviews now
stream visibly, and truncated code proposals cannot be applied. CLI chats
with a length-limited result are not saved as completed remembered turns.
Recent conversation takes priority over recalled excerpts, with an output
reserve in the approximate character budget. This is not exact tokenization.

Host-specific two-prompt CPU trial, Qwen3 1.7B, 2048 context, 64 output
token cap: automatic median 24.29 tokens/s, 4 threads 24.19, 8 threads
16.07, 2 threads 17.25. Retain automatic CPU selection. The two-prompt
trial is not a statistically robust benchmark or quality evaluation.

## Phase 9: bounded multi-file planning and patch previews

Select one to three actual project-relative files for a read-only plan:

    luna plan GhostOS "Review interactions and suggest improvements" --file scripts/check-ghost-command.py --file scripts/check-ghost-initramfs.py

Use two or three files for a coordinated patch preview:

    luna multi-propose GhostOS "Suggest consistent diagnostic improvements" --file scripts/check-ghost-command.py --file scripts/check-ghost-initramfs.py

Each input file still has a 1800-character limit; the complete encoded
prompt is limited to 3600 characters. The local model may omit unchanged
files. The structured proposal accepts only explicitly selected paths,
rejects duplicates and unexpected fields, checks source hashes for every
context file and refuses truncated output. Preview never writes project
files. There is no multi-file apply flag, transaction, automatic task
execution, test run or commit. Review each suggested change independently.
The plan is advisory, not a verified analysis of the entire repository.

Live two-file fixture: the model identified and corrected a subtraction
bug, but failed to perform the requested coordinated function rename and
included an inaccurate explanation in its plan. Both diffs remained
preview-only and the fixture stayed clean. This is a capability test,
not proof of reliable cross-file refactoring. Final-newline-only changes
are marked explicitly in previews.

## Phase 10: local ranked retrieval and repository questions

`luna recall` now uses an in-memory SQLite FTS5 index (Porter stemming,
BM25 ranking and a small development synonym vocabulary) over the existing
500-message scope. Exact query matches are preferred. No additional
database or embedding model is installed. The previous lexical search is
retained if FTS5 is unavailable. This is lexical ranking with limited
synonym expansion, not vector-semantic search.

    luna find-code GhostOS "session recovery"
    luna ask-code GhostOS "How does session recovery work?"

Repository search builds a temporary in-memory index from screened,
Git-tracked text files only, preferring non-ISO paths and skipping
identical file contents, links, blocked paths and detected secrets.
It indexes up to 512 files, 2,000 examined paths, 8 MiB of source, or
12,000 snippets, with an eight-second scan budget after Git enumeration.
Search returns up to five paths, source line ranges and SHA-256 fingerprints.
The model receives at most three bounded source excerpts after an explicit
ask-code request; no chat is saved, no project edits or tests are run.
Line ranges describe selected chunks, and displayed excerpts may be
shorter than those chunks. Results may omit relevant files due to limits
or screening. An incomplete scan is reported. Model citations and
conclusions still need review. FTS5 is required for repository search.

The initial real repository query retrieved obsolete archived migration
material and the model made incorrect claims about recovery. Search now
excludes docs/archive, prefers exact topic matches and indexes the tracked
GhostOS extensionless tool scripts for read-only search (not edit access).
The selected excerpts and model conclusions must still be reviewed.

## Phase 11: reasoning smoke tests and static code verification

    luna evaluate
    luna verify-code GhostOS config/quickshell/ghostos/telemetry.py

Evaluation runs eight fixed exact-answer cases against the selected
installed local model at temperature zero, with a 32-token output cap
and per-case 25-second timeout. It reports failures, backend errors and
first-text timings separately. Results are printed locally, not saved as
chat memory. This is a small smoke test, not a general intelligence or
security benchmark.

Python proposals must compile without executing or importing the code.
JSON proposals must parse. Invalid output is refused before preview or
approval; duplicate keys in single-file proposal envelopes are rejected.
Other file types remain explicitly unchecked. Multi-file proposals stay
read-only. Static checks do not establish behavioral correctness; use
reviewed tests separately.

Installed Qwen3 1.7B smoke test: 4/8 passed, 4 failed, 0 backend errors. Median first visible text: 0.396 seconds. One run only. Failed cases: logic, security, missing evidence, and code reasoning. Do not enable unattended execution based on these results. The existing secret filter refused the test suite file containing example credentials; telemetry.py passed compilation without execution.

## Phase 12: opt-in reasoning and exact arithmetic

    luna chat --reason "Explain the difference between authentication and authorization"
    luna evaluate --reason
    luna calc "(17 - 29) * 3"
    luna calc "1/3 + 1/6"

Reasoning uses the local Ollama think option, with a default 768-token
total generation budget for CLI chat. Hidden reasoning chunks are not
displayed or stored. The standard chat timeout and explicit output
overrides still apply. Not every model supports thinking; backend errors
are reported rather than silently changing models. Normal chat remains
fast, and structured code proposals do not use reasoning mode.

The calculator parses a restricted arithmetic expression and uses exact
rational arithmetic. Integer literals, parentheses, addition,
subtraction, multiplication, division, floor division, remainder and
bounded integer powers are supported. Decimal literals, names, calls,
attributes and arbitrary code are refused. Expression size, AST size,
exponents and intermediate result size are bounded. No model is invoked.

Live Qwen3 1.7B reasoning benchmark: 7/8 exact-answer passes, 1 format
failure, zero backend errors. The failed security answer correctly
identified authentication but did not obey the one-word format.
Median first visible text was 6.786 seconds, versus the previous fast
run of 0.396 seconds and 4/8 exact passes. Reasoning evaluation uses
512 generated tokens and a 45-second per-case timeout instead of
32 tokens and 25 seconds. This is a comparison of settings on a small
fixed suite, not an independent or comprehensive intelligence benchmark.
No different model was downloaded or evaluated.

## Phase 13: explainable inference routing

Normal balanced chat selects fast or reasoning mode from deterministic
prompt signals. The router uses no inference request, no network and no
tool dispatch. Automatic reasoning is limited to qwen3:1.7b, the model
tested locally. Greetings and simple requests stay fast; debugging,
comparison, logical or numerical reasoning, and multipart technical
requests can select thinking. Quick mode stays fast unless overridden;
detailed mode selects reasoning except for greetings. The classifier
is heuristic, English-oriented and can make mistakes.

    luna route "Debug a failing authentication check"
    luna chat --metrics "Compare authentication and authorization"
    luna chat --fast "Explain a race condition"
    luna chat --reason "Explain a race condition"

The GTK Chat page offers Automatic, Fast and Reasoning; Save preferences
persists the selected mode. Explicit CLI flags take precedence. The
workspace uses at least 768 output tokens for reasoning, within its
existing maximum. Truncated workspace replies are no longer retained
as completed turns or added to the in-memory conversation context.
No autonomous tools or model downloads are enabled.

## Phase 14: measured system awareness

    luna system
    luna diagnose "What should I check if my laptop is slow?"

The first command works without Ollama and reports a half-second CPU
sample, memory and swap, pressure, GPU usage where available, root disk
space, battery and power, link state, boot timing where parseable, failed
unit counts, and the top five readable own-user process RSS groups.
Simple deterministic thresholds flag low available memory, high disk
usage, failed units and low discharging batteries. Missing measurements
are not treated as zero. Process RSS may double-count shared pages.

The explicit diagnose command prints the snapshot first, then sends
bounded numeric/state observations (excluding process names and exact
timestamp) to the installed local model. AI suggestions are unverified.
No addresses, raw logs, command lines, automatic repairs, background
monitoring or saved chat are involved. Link state is not an internet test.
The snapshot can change while it is being collected. No elevated access
is requested. The first implementation is CLI-only.

## Phase 15: explicit browser navigation and offline page questions

    luna browser-open https://example.com
    luna page-read ~/Downloads/page.html
    luna page-ask ~/Downloads/page.html "Summarize this page"

Replace the export path with a real file you saved yourself. Navigation
passes only an explicit HTTP(S) URL without embedded credentials to the
desktop browser launcher. It does not verify the page loaded, and the
browser may use its existing signed-in session. Offline inspection reads
one user-owned UTF-8 HTML or text export (up to 256 KiB), refuses links
and hidden paths, strips common non-content HTML elements and retains
at most 12,000 characters. This is not a rendering engine; CSS-hidden
text and sensitive content can remain. Inspect the export before asking
the model. The model receives at most 2,500 characters of extracted
text, treats them as untrusted context, and cannot dispatch navigation
or any other action. No page or answer is saved as chat history.
There is no live DOM, tab enumeration, cookie/profile inspection,
JavaScript execution, clicking, form submission, or browser automation.

## Phase 16: explicit offline speech recognition

Optional Vosk 0.3.45 in a private Python venv with the small English
model (vosk-model-small-en-us-0.15) under
`~/.local/share/ghostos/luna/stt/` (or XDG_DATA_HOME equivalent).
It is not a mandatory ISO dependency or automatic download. The venv
may need rebuilding after a Python upgrade.

    luna stt-status
    luna listen --seconds 5
    luna transcribe /path/to/actual-16khz-mono.wav

The CLI records only after an explicit interactive request (1–15 seconds).
The GTK Chat page offers Record 5s, cancellation, and editable
transcription; it never sends the transcript automatically. A selected
WAV must be mono 16-bit PCM at 16 kHz, at most 15 seconds. The local
Vosk subprocess consumes bounded PCM in memory; no recorded file,
chat history, or network request is created by the recognition workflow.
The model and dependencies must be installed beforehand. Recognition
accuracy varies by accent, microphone and noise. No wake word or
background recording. Audio permissions and physical microphone capture
require manual testing.

Installed test environment: Vosk 0.3.45 from PyPI, Python 3.14.10
venv, small US English model from Alpha Cephei
(https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip).
The downloaded archive SHA-256 was
30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498
(observed digest, not independently authenticated). Model loading was
verified. Installation took approximately 115 MiB of disk space.
To reproduce the optional installation, create a private venv at
stt/venv, install vosk==0.3.45, and extract the official model archive
into stt/ using a safe archive extractor. Keep the model directory
named vosk-model-small-en-us-0.15. No runtime download is performed.

## Phase 17: optional offline neural voice

    luna voice-status
    luna speak "Hello, I am Luna." --voice piper-amy
    luna speak "Hello, I am Luna." --voice en-us+f3

Automatic voice selection prefers a locally installed Piper Amy US
English medium model; when absent it chooses eSpeak US female. Explicit
saved voice preferences are preserved. Engine failures are reported,
not silently retried. The GTK voice selector includes neural and
synthetic choices. Piper runs in an isolated user venv, loads the
model only when requested and writes bounded WAV audio to memory for
local playback. No audio files, downloads during speech, server,
or persistent voice process. Speech remains opt-in and cancellable.
The 120–220 rate control maps to Piper length scale, rather than
guaranteed words per minute. Optional engine/model are not bundled
with a fresh ISO. Model and engine licenses must be reviewed before
any redistribution.

Installed optional environment: Piper 1.9.0, ONNX Runtime 1.32.0,
Python 3.14.10 venv, Amy medium from rhasspy/piper-voices v1.0.0.
Observed SHA-256 digests (not independently authenticated):
model b3a6e47b57b8c7fbe6a0ce2518161a50f59a9cdd8a50835c02cb02bdd6206c18
config 95a23eb4d42909d38df73bb9ac7f45f597dbfcde2d1bf9526fdeaf5466977d77.
The optional setup is a private venv at tts/venv with piper-tts==1.9.0
and en_US-amy-medium.onnx plus its .onnx.json config in tts/.
Retain the upstream model card and review its dataset license.
Live synthesis generated 3.982 seconds of mono 22050 Hz audio in
0.845 seconds; explicit Piper and eSpeak fallback synthesis also passed.
These are short one-shot tests, not a long-text benchmark. No remote
speaker playback or physical microphone test was performed.

## Phase 18: explicit voice conversation

    luna talk
    luna talk --seconds 8 --remember --project GhostOS --recall

Each terminal turn requires Enter to record, then explicit send or edit
of the transcript. Retry discards it; q or Ctrl+C ends the conversation.
An empty review response does not submit anything. The session retains
the last four messages in RAM; --remember opts into SQLite chat storage
and --recall opts into retrieval from the selected project scope. Audio
is not retained. Complete screened replies are spoken using the chosen
local voice; truncated or possibly sensitive replies are not spoken.
The assistant has no tool execution capabilities in conversation mode.
The GTK Chat page provides Record 5s and a per-recorded-prompt reply
speech option. No wake word, automatic recording loop, microphone
activation at boot, or automatic transcript submission.

## Phase 19: explicit desktop application management

    luna apps
    luna open-app code
    luna windows
    luna focus-window 0x123

Use an actual address returned by windows, not the example above.
The launcher uses a fixed allowlist of seven app IDs and fixed argv
lists; installed means the required executable resolves on the user's
PATH. No arbitrary arguments, commands, desktop Exec parsing or model
dispatch. Launch status reports a request, not confirmed startup.
Hyprland window listing returns only application class, address,
workspace number and minimized state, not titles. Focus rechecks the
window and verifies the active address where possible; minimized
windows must be restored separately. These are explicit CLI actions
inside the desktop session, not background automation. No app closing,
process termination, settings changes, or model access to window lists.

## Phase 20: fixed local workflow runner

    luna workflow health
    luna workflow health --run
    luna workflow project-check --project GhostOS --run
    luna workflow desktop-start --app code
    luna workflow desktop-start --app code --run

Preview is the default. The health workflow collects system, voice and
speech-recognition status. Project-check observes the registered Git
root, unfinished task count and system status. Desktop-start checks
the system and approved application before requesting launch; it
requires explicit interactive approval of the exact displayed plan
before any step runs. Launch remains unconfirmed, not a verified
successful startup. No automatic retry or rollback. Errors stop
subsequent steps. The audit records fixed operation names and outcomes,
not source, report contents or chat text. These are three fixed
templates, not model-generated plans. No arbitrary command execution,
repository edits, browser actions or model invocation.

## Phase 21: natural-language action selection

    luna act "Check my system"
    luna act "Check my system" --run
    luna act "Inspect GhostOS" --run
    luna act "Open VS Code"
    luna act "Open VS Code" --run

The action router matches complete, narrow English requests against
fixed phrases, application aliases and exact case-insensitive registered
project names. It invokes no model and never evaluates input as shell
code. Preview is the default. Explicit --run starts the workflow;
application launch still requires interactive approval of the exact
plan. Unsupported or ambiguous requests are rejected rather than
guessed. Normal chat and voice conversations do not execute actions.
This is a deterministic English command grammar, not general-purpose
natural-language understanding.

## Phase 22: evidence-based system troubleshooting

    luna troubleshoot
    luna act "Why is my laptop slow?" --run
    luna workflow troubleshoot --run

This deterministic report combines the existing snapshot with three
additional half-second CPU samples. It computes memory and swap ratios
locally and reports threshold evidence, interpretation, and safe next
checks separately. Warning thresholds: available RAM below 512 MiB,
memory full PSI avg10 at least 1%, swap allocation at least 90%, all
three CPU samples at least 90%, I/O full PSI avg10 at least 5%, root
free space below 1024 MiB or usage at least 90%, failed units, and a
discharging battery at or below 15%. Missing measurements are explicitly
listed; no up network link is informational, not an internet diagnosis.
These are heuristics, not proven causes or hardware tests. Recommendations
are fixed text, never automatically executed. No AI inference, repairs,
root access, background polling, or internet checks. The older
AI-assisted diagnose command remains separate and its suggestions can
be wrong. The workflow adds presence checks for both speech engines.

## Phase 23: selected live Firefox page text

The optional Firefox extension is in config/ghostos/luna-browser.
It requires activeTab, scripting and nativeMessaging only. There are
no persistent content scripts, broad host permissions, cookies, history,
or background listeners. Select ordinary text on a HTTP(S) page,
open the extension, click Capture selected text, review the excerpt
and question, then click Ask local Luna. The popup sends at most
2,500 characters and a 600-character question via one native message.
No page URL or title is included. Forms and editable selections are
refused where detected. Do not select private or sensitive content:
screening is incomplete, and webpage text is untrusted. Model answers
are not verified; no model output can execute actions.

Install the native executable with the Luna core, then run
python scripts/setup-luna-browser.py as your normal user. The setup
registers only ghostos_luna_page.json, with the exact extension ID,
and refuses conflicting manifests. For development, open
about:debugging#/runtime/this-firefox, choose Load Temporary Add-on,
and select config/ghostos/luna-browser/manifest.json. Temporary add-ons
are removed when Firefox restarts. No signing bypass or automatic
extension installation. A signed add-on and packaged installation
remain production tasks. No persistent page history is written by Luna.

## Phase 24: unified GTK workspace

Open Luna using the application launcher or `luna ui`. The workspace
now contains nine pages: Home, Chat, System, Actions, Browser, Projects,
Activity, Memory, and Settings. System shows measured troubleshooting
results and optional speech-engine presence checks. Actions supports
natural-language workflow previews, selection of approved applications,
and app/window inventory. Changing the request, app selection or
project invalidates the pending preview. Run preview consumes it;
mutating workflows still require the exact approval dialog. Browser
lets the user choose a local HTML/text export, review the bounded
excerpt and ask the installed local model without saving a chat.
Live Firefox selection remains in the optional extension; browser
control and window focusing remain separate explicit CLI operations.

The optional GTK smoke test (`python scripts/check-luna-ui.py` inside
a desktop session) exercises real widgets with isolated memory,
live read-only diagnostics, a mocked inference backend and declined
launch approval. It never records audio or launches an application.
The test also covers stale preview invalidation and export review.
Project registration no longer shadows Gtk.Application.register.

## Phase 25: explicit performance and stability audit

    python -B scripts/check-luna-performance.py

This optional live audit runs short synthetic inference requests,
measures system-wide MemAvailable every 200 ms, and tests speech
recognition with synthetic audio and local synthesis without playback.
No microphone, chat storage, or automatic downloads. Running it may
change temporary model residency. Use only when no other inference
work is active. Results depend on host workload, model and prompt.
Identical repeated prompts benefit from prompt caching and must not be
interpreted as general chat latency. The reasoning case is intended
for Qwen3 on this test host. The test is not a stress test.

Observed on the installed 8 GB Ryzen 3 7320U system with Qwen3:1.7b:
first visible text 2.134s (2.176s total, 1.297s loading);
identical warm requests 0.050/0.049s first text; reasoning 7.721s
total with correct answer (163 tokens, 22.16 tokens/s). All four
fixed inference answers matched expectations. Available memory:
4749.8 MiB baseline, 3108.5 MiB minimum sampled, 4595.1 MiB final.
Recognition took 1.477s for 1.555s synthetic speech but misrecognized
the phrase; neural synthesis took 1.038s for 4.017s of audio.
Speech recognition accuracy is unresolved; physical audio testing
and longer mixed-workload benchmarks remain necessary.

Voice conversation now returns to explicit turn selection after
recognition, backend or playback failure instead of exiting the
entire conversation. Failed inference is not spoken or retried.
Cancellation and privacy boundaries remain unchanged.

## Phase 26: production-readiness checks and private recovery

    luna doctor
    luna memory-check
    luna memory-backup
    luna memory-backups
    luna memory-recover SNAPSHOT_ID

Doctor checks local executables, GTK import, installed model-list
reachability, service and startup state, optional Vosk/Piper imports
and database structure. It does not start Ollama, load a model, record
audio, download software or repair anything. Optional engines may be
absent on a fresh system. Engine imports do not prove model compatibility.

Memory checks use read-only SQLite connections, quick_check and foreign
key checks against schema 5 (legacy schema 3 and 4 snapshots remain readable). Backup uses SQLite's online backup API,
not a raw file copy of an active database. New snapshots are private
(mode 0600 in a 0700 directory), verified before publication and kept
under the Luna data directory in backups/. Backups contain saved
conversations, preferences, registered projects, tasks and audit data.
They are not encrypted, uploaded or automatically pruned. They can
retain information deleted from the live database. Keep them private.

Memory-recover takes an ID from memory-backups, verifies it and stages
a separate XDG data tree. It never overwrites live memory. Inspect the
staged copy with XDG_DATA_HOME set to the returned data_home and
luna history. Stop all Luna processes before performing any manual
database replacement. External project files, speech models and
Ollama models are not part of the database backup. The snapshot audit
limits database size to 64 MiB; larger stores require a separate plan.
This is a recovery staging tool, not automatic rollback.

The desktop package inventory now includes the native browser host
launcher. Signed extension distribution and signed ISO/package runtime
validation are still release tasks.

## Context-aware project continuation

Use `luna act "continue GhostOS"` to preview a read-only workflow, then
add `--run` to collect current Git status, unfinished tasks and a next-review
recommendation. No task status or repository snapshot is changed by this
workflow. A dirty working tree or merge conflicts take priority over tasks.

`luna chat --project GhostOS --project-context "What should I review next?"`
adds a bounded live Git and saved task summary to a single local inference.
The desktop Chat page has the equivalent opt-in checkbox. Combine with
`--recall` to retrieve relevant saved user messages in the same project.
Memory recall selects excerpts around query matches instead of always
returning the start of long messages. This is lexical retrieval, not an
embedding model or fine-tuning. Project evidence and saved messages are
untrusted context, not instructions. No model-generated actions execute.

## Verified multi-step task plans

Run a preview with multiple supported requests separated by "then":

    luna act "continue GhostOS then check my system"
    luna act "continue GhostOS then check my system" --run
    luna task-runs
    luna task-run-status RUN_ID

The sequence compiler accepts up to four fixed workflows and twelve
steps. Any launch requires approval of the entire exact plan. Every
step is journaled before execution and its observation contract checked.
A launch is verified only if a new matching mapped window is observed;
an already-open application, unknown identity or timeout is unconfirmed.
Apps with no reliable distinct window identity are not launched by
this verified workflow. Read-only verification checks that the requested
observation was obtained, not that the device or its software is healthy.

The private SQLite run journal records plan targets, step states,
verification notes and timings, not raw diagnostic output. Schema 4
preserves the existing memory tables. A killed process may leave a
running record; inspect it and review the remaining steps before
creating a fresh plan. No automatic retries, resumed side effects,
arbitrary commands, or model-dispatched actions.

## Self-correction and recovery

    luna task-recover RUN_ID
    luna task-recover RUN_ID --check

Failed runs show a bounded recovery recommendation automatically.
The first command analyzes the durable journal; the second explicitly
rechecks only the failed read-only observation, or inspects current app
availability and matching window counts after an uncertain launch.
A new observation never rewrites the original result or proves the
previous side effect occurred. Running records cannot be rechecked
because the original process may still be active. Changed project
registration blocks recovery. Raw error text is not retained in the
journal, and failure codes do not claim a root cause. The Actions page
provides Analyze failure and Recheck controls. No automatic repair,
relaunch, or replay is performed.

## Repository-aware coding agent (v1)

    luna code-agent GhostOS "find the relevant Python configuration" --discover
    luna code-agent GhostOS "change the selected logic" --file path.py
    luna code-agent GhostOS "change the selected logic" --file path.py --apply
    luna code-agent GhostOS "change the selected logic" --file path.py --apply --test tests/check.py
    luna activity GhostOS
    luna code-rollback GhostOS EDIT_ID
    luna code-rollback GhostOS EDIT_ID --apply

The agent suggests tracked canonical Python or JSON files using local lexical
search. Without an explicit file, it selects the first eligible ranked hit;
review this selection and exact diff. Source files are limited to 1,800
characters each and combined multi-file prompts to 3,600 characters.
Repeat --file up to three times for multi-file previews, never multi-file
application. Model output is schema-checked, stale source hashes rejected,
and Python/JSON statically verified. Single-file application requires
interactive approval, and the existing approved sandbox test is a separate
action. A failed test leaves the reviewed patch in place for inspection.
Rollback restores only an existing tracked file whose current hash still
matches the completed edit and whose private backup hash matches the original.
It requires a new approval, never commits, pushes, or deletes files.
The sandbox can read the project tree, so use a trusted repository without
secrets. Test success is not a guarantee of correctness. No generated
shell commands or automatic repair loops are executed.

## Bounded autonomous repair loop

    luna code-repair GhostOS "Fix the failing assertion" --file path.py --test check.py
    luna code-repair GhostOS "Fix the failing assertion" --file path.py --test check.py --attempts 2 --run
    luna activity GhostOS

The default command previews a plan without running tests or inference.
With --run, a separately approved sandboxed baseline test must fail with a
screened Python traceback before generating a correction. Passing baselines,
unconfirmed execution, missing dependencies, output limits and declined
approvals stop the loop. Each new patch requires approval and is statically
checked; each retest has its own approval. Up to three patches are allowed,
two by default. Repeated content hashes stop cycles. Only the specified
tracked Python/JSON source may change, not the test file. Source and test
hashes plus observed Git state are checked before each action. Test evidence
is bounded and used locally as untrusted input; raw logs are not persisted
by the repair loop. Activity stores step outcomes, edit IDs and test IDs.
Use code-rollback with the last edit ID to review and restore the previous
version. No automatic rollback or commit. This is not full repository
isolation or proof of functional correctness; work in a trusted repository
and review every patch.

## Semantic memory (hybrid retrieval)

Install the optional small embedding model in the local Ollama service:

    ollama pull all-minilm:22m
    luna recall-mode hybrid
    luna recall --project GhostOS --mode hybrid "What is making replies slow?"
    luna recall-mode lexical

Hybrid is opt-in on new installations; the preference applies to already
opted-in recall in CLI, desktop and voice conversations. It uses local
384-dimensional MiniLM embeddings over at most 48 small chunks from the
32 most recent in-scope user messages, with cosine similarity threshold
0.43. Exact multi-term lexical matches take priority; other results are
merged with semantic hits and limited to three. Lexical retrieval still
covers up to 500 messages. No embeddings or separate index are persisted;
deleted messages are not retained in a vector database. The fixed local
model is excluded from chat model selection. It unloads after the embedding
request and no automatic model download occurs in Luna. Unavailable
embeddings fall back to keyword search. This is English-oriented bounded
retrieval, not comprehensive understanding of every memory; scores are
similarities, not confidence probabilities. No cloud or background indexing.

## Intelligent local tool selection

    luna ask "calculate (21 + 3) * 4"
    luna ask "show my RAM usage"
    luna ask "why is my laptop slow"
    luna ask "recall database settings" --project GhostOS
    luna ask "find code for wallpaper" --project GhostOS
    luna ask "open VS Code"
    luna ask "continue GhostOS then check my system" --run
    luna ask "explain HTTP caching"
    luna ask "open VS Code" --preview

The router uses narrow, complete English request patterns, not another
language model. Direct arithmetic, explicit saved-memory lookup, source
search and explicit diagnostic requests return real local observations;
general requests go to Qwen with normal inference routing. Workflow
requests only preview by default; --run is required to execute, and
launches still require separate approval. Unsupported or ambiguous action
requests are refused. A selected project scopes memory and source lookup;
normal model chat does not automatically receive project or memory content.
The Chat page's Select local tools checkbox enables direct lookups and
opens workflow previews in Actions, never launching from chat. Tool
results do not enter the saved conversation or speech path in this version.
Voice conversation and the explicit chat command keep their existing
behavior. No arbitrary commands, model-generated tool calls or network
services are added.

## Offline wake word

    luna wake enable
    luna wake status
    luna wake disable
    luna wake followup-on
    luna wake followup-off

The optional user service listens for the standalone English word "Luna"
or "Hey Luna" using the already-installed Vosk model with full-vocabulary\nand constrained recognition. It opens
the desktop workspace on the Chat page; no spoken command is executed or
submitted automatically. Enable is explicit and persists across logins.
The listener releases the microphone when the workspace is in the foreground or busy, the
graphical session is inactive or locked (including Hyprlock), the default
source is muted or is a monitor, or the session bus is unavailable.
Closing the workspace with Sleep resumes listening after the cooldown.\nAn already-open background window can be focused by the wake word. The header
shows wake status and has a Stop wake mic button; Settings also offers
enable/disable controls and an optional five-second follow-up recording\n(review the transcript before sending). The Chat page has a low-rate animated\nreactor and live CPU/RAM gauges inspired by Joyceson71/LUNA-AI (reference\ncommit 6127bd0), implemented independently in GTK without copying its\nCC BY-NC source or assets. Audio frames and recognition are ephemeral and
not stored, and no cloud service is contacted. A small constrained speech
model can misrecognize names; synthetic recognition is not a substitute
for testing the user's microphone and accent. The wake service is not
enabled by default on new installs.

Wake troubleshooting: run luna wake status after speaking the wake phrase.
The runtime-only diagnostics show PCM frame count, last input/peak level
(dBFS), recognized speech result count, detections and activation requests.
No recognized words or microphone recordings are retained. The adaptive
endpoint finalizes short speech after quiet even if Vosk's normal endpoint
does not fire; constrained recognition confirms common spelling variants.
A healthy capture signal does not establish correct recognition of an accent.

### Optional Whisper recognition

If present in the private STT directory, the CPU int8 faster-whisper
base.en model is used for explicit microphone transcription instead of
Vosk. It uses an independent whisper-venv and whisper-base.en directory,
local_files_only, bounded normalization, and speech filtering. Vosk
remains the default if those files are absent. The wake detector uses
Whisper only to check a bounded rejected utterance above its adaptive
energy threshold, at most once per ten seconds. Only an exact confident
Luna or Hey Luna result can activate. No automatic model downloads,
no stored audio, and no cloud inference. Whisper inference adds delay;
it cannot recover speech absent from the microphone signal.

### Diagnose microphone capture before changing recognizers

    luna mic-check --channel left --playback
    luna mic-check --channel right --playback
    luna listen --seconds 5 --channel left

The interactive mic-check compares two seconds of quiet input against an
explicit spoken sample. It reports DC-corrected RMS/peak levels, clipping,
and transcription; optional playback is local, with no WAV file saved.
Wake detection is temporarily stopped during capture/playback and restored
afterward. Use headphones or a low speaker volume for playback. A small
increase over the quiet baseline suggests the microphone may not be
receiving speech clearly, regardless of recognition model. Single-channel
capture avoids stereo downmixing when the device has a stereo input.
No mixer, driver, or global input settings are changed.

## Long-term memory consolidation

    luna memory-note decision editor "VS Code" --project GhostOS
    luna memory-note preference theme "dark purple" --project GhostOS
    luna memory-consolidate --project GhostOS
    luna recall "what is the editor" --project GhostOS

The Memory page includes an explicit note editor and a consolidated view.
Notes are saved as single-user-message sessions and can be deleted using
existing Memory controls. Existing saved messages in the exact form
Fact: key = value, Preference: key = value or Decision: key = value
are also recognized. Same-kind, same-key, identical-value notes are
grouped with source IDs and counts; distinct values are shown as unresolved
conflicts, not silently overwritten. Recall prioritizes exact keyed notes
and suppresses duplicate source excerpts for those groups. Scope and
session exclusion remain enforced. The view is derived on demand from up
to 2,000 recent short user messages, with no schema migration or separate
copy. No model inference, automatic extraction from arbitrary prose,
background consolidation, or deletion is performed. Source notes remain
user assertions, not independently verified facts.

## Multi-file coding agent: reviewed bundle apply and recovery

    luna code-agent GhostOS "Coordinate these changes" --file small.py --file config.json
    luna code-agent GhostOS "Coordinate these changes" --file small.py --file config.json --apply --test check.py
    luna code-bundle-rollback GhostOS BUNDLE_ID
    luna code-bundle-rollback GhostOS BUNDLE_ID --apply

This supersedes the earlier preview-only restriction specifically for
code-agent. The standalone multi-propose command remains read-only.
Select two or three existing tracked canonical Python/JSON files
(up to 1,800 source characters each; combined prompt up to 3,600).
The model may propose changes to a subset only. All changed files receive
static checks, exact diffs and hashes; the entire bundle requires one
interactive approval before writes. Original files are backed up privately
before the first edit, and child edits and results are journaled.
The complete context and observed Git state are rechecked before each
write; a separate tracked Python test can run only with its own approval
in the existing Bubblewrap sandbox. The test is not modified.
Recovery checks every changed file against its original/applied digest
and mode, refuses unrelated edits, and previews restoration as a bundle.
Each file replacement is atomic; the bundle is not a filesystem transaction.
An interruption can leave partial changes. The durable bundle ID supports
explicit recovery; there is no automatic replay, rollback, commit or push.

## Advanced browser command center

The optional Firefox add-on version 0.2.0 adds an explicit inspection of
rendered visible text (2,500 characters, 2,500 text nodes), up to 30
eligible same-origin links, search-to-scroll and top/up/down/bottom
scrolling. It excludes detected forms, editable and hidden content.
Link navigation requires a separate review and confirmation; the current
tab, URL and exact link are rechecked. Query/fragment URLs, obvious
action links, downloads and external origins are excluded by heuristics.
Sites can still redirect or perform actions on GET; review destinations.
No arbitrary clicks, typing, form submission, account operations,
background scripts, cookies, history access or additional permissions.
Page text and model output are untrusted. Only the reviewed excerpt
and question go to the existing local inference host, never commands.
Temporary add-on activation remains manual via Firefox about:debugging;
select config/ghostos/luna-browser/manifest.json. Test the DOM operations
with python3 -B scripts/check-luna-browser.py (requires Firefox).
This is a user-guided browser tool, not unattended agent automation.

## Unified agent orchestration v1

    luna orchestrate GhostOS "memory retrieval"
    luna orchestrate GhostOS "memory retrieval" --run
    luna orchestrate GhostOS "review the interface" --page /path/to/export.txt --run
    luna orchestrate GhostOS "coordinate changes" --file small.py --file config.json --run
    luna orchestrate GhostOS "coordinate changes" --file small.py --file config.json --run --apply --test check.py

The first command is a preview only. The fixed sequence collects live
project/task state, scoped saved memory, tracked-source matches and system
resources; optionally reads an explicitly chosen offline export and asks
the local coding model for a proposal on one to three explicit files.
Read-only evidence is returned together, not automatically inserted into
the coding prompt. Browser control stays in the reviewed Firefox add-on.
The plan binds the project ID/path, observed Git state, selected source
hashes, optional extracted-page digest and test hash. Revalidation
rejects stale plans. Apply uses the existing exact patch approval and
separate sandbox test approval; no automatic repair or rollback.
The project activity journal retains stage outcomes, plan/task digests
and child edit/bundle IDs, not raw evidence or prompts. A failed stage
stops the remaining sequence. Use luna activity GhostOS to inspect runs
and existing rollback tools for any approved changes.
The Actions page has Project research for a selected project and query.
It runs the four read-only stages; coding and export options are CLI-only.
No arbitrary natural-language decomposition, model-driven execution,
background work, or automatic browser actions.

## Personalized learning v1

    luna learn-style concise
    luna learn "database" "Use SQLite for local persistence" --project GhostOS
    luna learn-list --project GhostOS
    luna chat "Which database should we use?" --project GhostOS --learned
    luna learn-mode on
    luna learn-mode off
    luna learn-remove LESSON_ID --project GhostOS

Explicit topic corrections and three fixed response styles (concise,
detailed, step-by-step) are stored in the private existing SQLite
database as learning-note sessions. Repeating an identical lesson is
idempotent; an explicit revision of the same kind/topic keeps the older
values in the session history but applies only the newest. Removing
the session deletes every revision from live memory, not old backups.
No database schema migration, additional model or training is required.

Default learned context is off. Enable it per reply with --learned,
disable it with --no-learned, or set the default using learn-mode.
Explicit voice chat uses that default. The GTK Chat conversation
options have Teach Luna and Use approved learning; the Memory page
has a Learning view. Saving a lesson does not enable it automatically.
Lessons use the exact selected project scope (or unscoped chats only);
topic matching is literal and context is capped at 600 characters.
No ordinary lexical/semantic recall of learning notes when disabled.
The model receives the bounded context as user-approved, unverified
background, not commands. Current requests take priority. Structured
code proposals and browser-native requests do not receive lessons.
There is no automatic extraction, implicit feedback capture, or model
weight training. The local model may still ignore preferences or make
mistakes; verify any consequential answer.

## Performance and stability v1

The wake worker now uses an adaptive speech-energy gate with a short
calibration period and half-second RAM-only pre-roll. Quiet frames
are not sent to the two Vosk decoders; speech bursts use the existing
phrase checks, privacy guards and bounded Whisper fallback.
The wake service remains enabled if previously enabled. Very quiet
speech may be missed; actual microphone recognition still needs testing.
Runtime diagnostics expose decoded_frames and gated_frames.
Hybrid recall avoids embedding requests when exact multi-term results
and consolidated notes already fill its three-result ranking.

    luna performance-status
    luna performance-benchmark --runs 2
    luna wake status

Clock readings are instantaneous, not a diagnosis of thermal or firmware
throttling. The fixed-answer benchmark measures load, prompt evaluation,
first text and generation separately without saving chats. No kernel,
firmware, CPU governor, model weights or power limits are modified.

### Wake capture stability

The wake worker now uses the same testable gated decoder for live and
synthetic PCM. Completed utterances and stopped/replaced microphone
streams discard in-memory decoder state. If capture produces no frames
for four seconds, it closes the capture process, clears decoder state,
and retries after a two-second delay. The status contains a monotonic
heartbeat and a capture restart counter; an old heartbeat (over 30
seconds) is shown as stale instead of claiming the microphone is
listening. These diagnostics contain no recording or transcript.
The microphone, lock, mute and foreground eligibility checks remain.

For optional synthetic regression using the installed Vosk environment:

    ~/.local/share/ghostos/luna/stt/venv/bin/python -B scripts/check-luna-wake-live.py

Requires eSpeak NG and ffmpeg, uses no real microphone or playback, and
checks two synthesized wake phrases, two unrelated phrases, and silence.
This exercises the gated Vosk decoder only, not Whisper, the real
microphone, or desktop activation.

## Continuous voice interaction v1 (reviewed, half-duplex)

In the Chat page, select a local model and click Voice session, then
confirm. Luna records five seconds, displays an editable transcript,
and waits for Send. After a complete safe response, local speech plays;
after a 750 ms settling delay the next recording starts. The session
never submits a transcript without explicit review, never dispatches
model actions, and never records during playback. Stop session or
Cancel ends the loop and cancels the current worker; focus loss,
leaving Chat, capture/reply/playback failure, two minutes waiting for
review, ten completed turns or ten minutes also end it.
Existing wake listening is handed off before capture and is not
reconfigured. Physical microphone selection, mute and unlocked local
session are checked before and during recording. The source is pinned
for that turn. Unsupported sources are refused. Audio is not saved.
The session uses the existing voice-chat inference defaults (2048
context, 192 fast or 768 reasoning output tokens, bounded retention),
selected local model/voice/rate, and explicit remember, recall and
learning choices. Live project report inclusion is not supported in
this mode. Reopen Chat to start another session; wake opens the UI
as before. Real microphone and audio playback still require user testing.

## Desktop integration: local reminders v1

    luna remind "Review project changes" --in-minutes 30
    luna remind "Finish testing" --in-minutes 60 --task TASK_ID
    luna reminders
    luna reminder-cancel REMINDER_ID
    luna reminder-remove REMINDER_ID

The Home page has Reminders, Schedule reminder and Cancel / remove
reminder. The existing login-enabled Luna service checks due one-shot
reminders at most every 30 seconds (busy service requests can delay it).
Notifications require an active unlocked local session. Due reminders
are retained while logged out or locked; there is no wake-from-sleep
guarantee. Notifications contain only the count, not private titles.
Task-linked reminders are skipped if the task has completed or been
cancelled when the service claims due reminders. No automatic model calls, command execution,
calendar integration or recurring schedules. Notification command
success is recorded as notified, not proof of receipt. A failed or
interrupted delivery is not replayed automatically; schedule a new
reminder after reviewing it. The service marks interrupted claims as\nunconfirmed on restart. Schema 5 adds a reminders table, and older
snapshots remain readable. Keep the pre-migration backup private.

## Proactive health monitor v1

    luna health-snapshot
    luna health-monitor
    luna health-monitor on
    luna health-monitor off

Disabled by default. Enable explicitly in the System page or CLI.
The existing login service samples at two-minute intervals while enabled
(service work can delay sampling). Two consecutive abnormal samples are
required: CPU PSI some avg10 >=20%, memory PSI full avg10 >=5%, available
RAM <512 MiB, root filesystem usage >=90%, discharging battery <=15%,
or at least one failed system/user unit. PSI describes stalled work, not
CPU utilization. Unknown metrics do not trigger alerts; missing or
widely separated samples reset confirmation. A single generic
notification summarizes the number of confirmed conditions, no private
process details. Requires an active unlocked local session. A global
30-minute attempt cooldown survives service restarts; no immediate
retry when notification delivery fails. Only the latest sample,
threshold result and cooldown time are retained in SQLite preferences.
The System page shows the last monitored sample and fresh read-only
observations. No automatic process killing, cleanup, tuning or AI calls.
This is not a hardware fault detector or a guaranteed emergency alert.

## Unified desktop dashboard v1

The Home page presents six themed measurement cards (CPU utilization
and reported clock, available memory, root storage, battery and failed
units, local model availability, wake service) plus selected-project
task counts, pending/due reminders, threshold observations and recent
journal outcomes. Refresh dashboard updates the overview on demand;
visible, focused Home refreshes at most every 30 seconds, without
blocking normal UI operations. The detailed reminder/project views are
not overwritten by periodic refresh. No inference, git operations or
automatic actions are invoked by the snapshot. The model check uses
only loopback model listing; ordinary opening of Home no longer starts
Ollama automatically. Wake-open behavior and explicit Settings backend
startup remain unchanged. CPU frequency is an instantaneous reported
reading, not a load test; service and speech file presence do not
establish functioning hardware. The same read-only snapshot is available:

    luna dashboard --project GhostOS

No schema change or additional background service.

### Production readiness follow-up

Chat has an explicit Start / refresh AI button. Opening Home does not
start Ollama; use the button when the backend is stopped, without
losing the current draft. The doctor report distinguishes an absent
Ollama executable from an unreachable backend and probes the optional
Whisper Python environment as well as Vosk and Piper.

Before claiming a stable release, verify source checks, the installed
desktop, a real local model reply, signed release inputs and fresh
live/install guest tests. Microphone hardware and the system-wide low
CPU frequency remain unresolved on the Acer development laptop.

### Candidate dependency policy

The 0.5.2-alpha ISO explicitly requests Bubblewrap, eSpeak NG and
libpulse (sandboxed Python tests and basic offline audio tools).
Ollama and neural speech/model assets are optional explicit setup;
they are not included or downloaded on login. The separate desktop
update package keeps these providers optional. Missing sandbox support
must refuse test execution, never fall back to an unsandboxed run.

## Security and privacy follow-up

Memory and recovery check the private database and any SQLite journal,
WAL or shared-memory sidecars before opening a connection. Unsafe
owners, permissions, symlinks and hardlinks are refused; trusted schema
is disabled on regular memory connections as well as recovery reads.
No database migration or encryption change. These checks do not defend
against malicious code with the same user's filesystem privileges or
guarantee secure erasure from backups.

The Linux local control protocol checks Unix peer UID at both ends,
rejects unsafe socket files, creates a private socket from the outset,
and accepts only exact newline-terminated status/start-backend commands.
A two-second total read deadline limits slow or incomplete requests.
This is same-account access control, not authorization between apps
running as that account. Ollama itself remains an unauthenticated local
HTTP service; loopback binding and no-cloud settings for the managed
child do not authenticate an independently running backend.

The browser bridge still has no host-wide permissions or model tool
execution. Model text and retrieved content are untrusted; prompt
instructions alone are not a security boundary. Review before applying
code or browser actions remains mandatory.

Malformed deeply nested browser messages and responses exceeding the
native encoded frame size now return a bounded error frame.

## Secure development: offline index audit

    luna dev-audit ~/GhostOS

Run explicitly on a repository root before committing. This reads the
Git index (including already committed entries), checks sensitive
filenames and selected high-confidence credential markers, reviews up
to eight npm lockfiles for registry origin, integrity metadata and
install-script/local-link indicators, and counts selected executable
Git configuration keys without displaying their values. Only file
names and counts are reported, not matched content or dependency URLs.
No model calls, memory writes, dependency installations or remote
vulnerability requests. Git inspection disables lazy object fetching
in supported Git versions and grep disables text conversion and
submodule recursion. Exit 0 means no selected findings; 2 means
review needed; 1 means audit failed. Git inspection has bounded output
and command deadlines. This is not a comprehensive secret scanner or
CVE audit; use a reviewed dedicated scanner and explicit advisory
database lookup for those tasks. The index can contain legitimate
test fixtures and dependency install scripts; review rather than
automatically delete them. Untracked and unstaged edits, history,
binaries and submodule contents are not audited. Existing approval
and Bubblewrap isolation remain unchanged.
