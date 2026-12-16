# Shared user-session process lookup. Never signal another Wayland session.
ghost_session_pids() {
    local name="$1" pid
    [[ -n "${WAYLAND_DISPLAY:-}" && -n "${XDG_RUNTIME_DIR:-}" ]] || return 0
    while IFS= read -r pid; do
        [[ "$pid" =~ ^[0-9]+$ && -O "/proc/$pid" ]] || continue
        grep -zFxq "XDG_RUNTIME_DIR=$XDG_RUNTIME_DIR" "/proc/$pid/environ" 2>/dev/null || continue
        grep -zFxq "WAYLAND_DISPLAY=$WAYLAND_DISPLAY" "/proc/$pid/environ" 2>/dev/null || continue
        printf '%s\n' "$pid"
    done < <(pgrep -x -u "$(id -u)" "$name" || true)
}
ghost_session_has() {
    [[ -n "$(ghost_session_pids "$1")" ]]
}
ghost_session_signal() {
    local name="$1" sig="$2" pid
    # Use pidfds when available so a recycled PID cannot receive the signal.
    # The helper only receives session-matching, exact-name process candidates.
    while IFS= read -r pid; do
        [[ -n "$pid" ]] || continue
        python - "$pid" "$name" "$sig" <<'PYSESSION' || true
import os,signal,sys
from pathlib import Path
pid,name,sig=int(sys.argv[1]),sys.argv[2],sys.argv[3]
try:
    fd=os.pidfd_open(pid)
    try:
        path=Path("/proc")/str(pid)
        if path.stat().st_uid!=os.getuid() or (path/"comm").read_text().strip()!=name:
            raise SystemExit(0)
        entries=(path/"environ").read_bytes().split(b"\0")
        if all((k+"="+os.environ[k]).encode() in entries for k in ("XDG_RUNTIME_DIR","WAYLAND_DISPLAY")):
            signal.pidfd_send_signal(fd,getattr(signal,"SIG"+sig))
    finally:os.close(fd)
except (OSError,KeyError,AttributeError):pass
PYSESSION
    done < <(ghost_session_pids "$name")
}
