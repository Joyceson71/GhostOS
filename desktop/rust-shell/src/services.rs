//! Rust-only telemetry, bounded control requests, and incremental capture graph.
use super::*;
use std::{
    collections::HashMap,
    os::fd::AsRawFd,
    sync::{Arc, Mutex},
};

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Metrics {
    pub cpu: String,
    pub memory: String,
    pub temperature: String,
}
fn cpu_sample(s: &str) -> Option<[u64; 8]> {
    let mut f = s.lines().next()?.split_whitespace();
    if f.next()? != "cpu" {
        return None;
    }
    let mut a = [0; 8];
    for v in &mut a {
        *v = f.next()?.parse().ok()?;
    }
    Some(a)
}
fn usage(a: [u64; 8], b: [u64; 8]) -> Option<u64> {
    let mut d = [0; 8];
    for i in 0..8 {
        d[i] = b[i].checked_sub(a[i])?
    }
    let total = d.iter().try_fold(0u64, |a, b| a.checked_add(*b))?;
    if total == 0 {
        return None;
    }
    Some(((total - d[3] - d[4]) as f64 * 100.0 / total as f64).round() as u64)
}
fn mem(s: &str) -> Option<u64> {
    let mut total: u64 = 0;
    let mut avail = None;
    for line in s.lines() {
        let mut f = line.split_whitespace();
        match f.next() {
            Some("MemTotal:") => total = f.next()?.parse().ok()?,
            Some("MemAvailable:") => avail = Some(f.next()?.parse::<u64>().ok()?),
            _ => {}
        }
    }
    let used = total.checked_sub(avail?)?;
    if total == 0 {
        return None;
    }
    Some((used as f64 * 100.0 / total as f64).round() as u64)
}
fn temperature(root: &Path) -> String {
    let mut maximum = None;
    if let Ok(rows) = fs::read_dir(root) {
        for row in rows.flatten() {
            let path = row.path();
            if !matches!(
                read(path.join("name")).as_str(),
                "k10temp" | "coretemp" | "zenpower" | "cpu_thermal"
            ) {
                continue;
            }
            if let Ok(files) = fs::read_dir(path) {
                for file in files.flatten() {
                    let name = file.file_name();
                    let name = name.to_string_lossy();
                    if name.starts_with("temp")
                        && name.ends_with("_input")
                        && let Ok(v) = read(file.path()).parse::<i32>()
                        && (-20000..=150000).contains(&v)
                    {
                        maximum = Some(maximum.map_or(v, |m: i32| m.max(v)));
                    }
                }
            }
        }
    }
    maximum
        .map(|v| format!("{:.1} °C", v as f64 / 1000.0))
        .unwrap_or_else(|| "Unavailable".into())
}
pub struct Sampler {
    previous: Option<[u64; 8]>,
}
impl Sampler {
    pub fn new() -> Self {
        Self { previous: None }
    }
    pub fn sample(&mut self) -> Metrics {
        let now = cpu_sample(&read("/proc/stat"));
        let cpu = self.previous.zip(now).and_then(|(a, b)| usage(a, b));
        self.previous = now;
        let percent = |p: Option<u64>| {
            p.map(|v| format!("{v}%"))
                .unwrap_or_else(|| "Unavailable".into())
        };
        Metrics {
            cpu: percent(cpu),
            memory: percent(mem(&read("/proc/meminfo"))),
            temperature: temperature(Path::new("/sys/class/hwmon")),
        }
    }
}
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Privacy {
    #[default]
    Unavailable,
    Idle,
    Audio,
    Video,
    Both,
    PartialAudio,
    PartialVideo,
    PartialBoth,
}
impl Privacy {
    pub fn label(self) -> &'static str {
        match self {
            Self::Unavailable => "Capture ?",
            Self::Idle => "Capture idle",
            Self::Audio => "Mic active",
            Self::Video => "Video active",
            Self::Both => "Mic + video",
            Self::PartialAudio => "Mic (partial)",
            Self::PartialVideo => "Video (partial)",
            Self::PartialBoth => "AV (partial)",
        }
    }
}
#[derive(Clone, Debug, PartialEq, Eq)]
enum Object {
    Node(String, String),
    Port(bool),
    Link(Option<i64>, Option<i64>, Option<i64>, bool),
}
#[derive(Default)]
pub struct Graph {
    objects: HashMap<i64, Object>,
}
fn truth(n: P, key: &str) -> bool {
    unsafe {
        let v = member(n, key);
        if v.is_null() || json_node_get_node_type(v) != 2 {
            return false;
        }
        match json_node_get_value_type(v) {
            20 => json_node_get_boolean(v) != 0,
            64 => string(n, key).as_deref() == Some("true"),
            _ => false,
        }
    }
}
#[link(name = "json-glib-1.0")]
unsafe extern "C" {
    fn json_node_get_boolean(n: P) -> c_int;
}
impl Graph {
    pub fn apply(&mut self, frame: &str) -> Result<(), ()> {
        let j = Json::parse(frame).ok_or(())?;
        let root = j.root();
        unsafe {
            if root.is_null()
                || json_node_get_node_type(root) != 1
                || json_array_get_length(json_node_get_array(root)) > 8192
            {
                return Err(());
            }
        }
        let array = unsafe { json_node_get_array(root) };
        for i in 0..unsafe { json_array_get_length(array) } {
            let r = unsafe { json_array_get_element(array, i) };
            let id = number(r, "id").ok_or(())?;
            let info = member(r, "info");
            if info.is_null() || unsafe { json_node_get_node_type(info) } == 3 {
                self.objects.remove(&id);
                continue;
            }
            if unsafe { json_node_get_node_type(info) } != 0 {
                return Err(());
            }
            let props = member(info, "props");
            let state = string(info, "state").unwrap_or_default();
            let object = match string(r, "type").as_deref() {
                Some("PipeWire:Interface:Node") => {
                    Object::Node(state, string(props, "media.class").unwrap_or_default())
                }
                Some("PipeWire:Interface:Port") => Object::Port(truth(props, "port.monitor")),
                Some("PipeWire:Interface:Link") => Object::Link(
                    number(info, "output-node-id"),
                    number(info, "input-node-id"),
                    number(info, "output-port-id"),
                    state == "active",
                ),
                _ => continue,
            };
            self.objects.insert(id, object);
            if self.objects.len() > 8192 {
                return Err(());
            }
        }
        Ok(())
    }
    pub fn state(&self) -> Privacy {
        if !self.objects.values().any(|v| matches!(v, Object::Node(..))) {
            return Privacy::Unavailable;
        }
        let (mut audio, mut video, mut incomplete) = (false, false, false);
        for obj in self.objects.values() {
            if let Object::Link(src, dst, port, true) = obj {
                let source = src.and_then(|id| self.objects.get(&id));
                let target = dst.and_then(|id| self.objects.get(&id));
                let port = port.and_then(|id| self.objects.get(&id));
                match (source, target, port) {
                    (
                        Some(Object::Node(s, a)),
                        Some(Object::Node(t, b)),
                        Some(Object::Port(false)),
                    ) if s == "running" && t == "running" => {
                        audio |= a == "Audio/Source" && b == "Stream/Input/Audio";
                        video |= a == "Video/Source" && b == "Stream/Input/Video";
                    }
                    (Some(Object::Node(..)), Some(Object::Node(..)), Some(Object::Port(_))) => {}
                    _ => incomplete = true,
                }
            }
        }
        match (audio, video, incomplete) {
            (false, false, true) => Privacy::Unavailable,
            (false, false, false) => Privacy::Idle,
            (true, false, false) => Privacy::Audio,
            (false, true, false) => Privacy::Video,
            (true, true, false) => Privacy::Both,
            (true, false, true) => Privacy::PartialAudio,
            (false, true, true) => Privacy::PartialVideo,
            (true, true, true) => Privacy::PartialBoth,
        }
    }
}
/// Extract complete JSON arrays from fragmented stream. Bound untrusted data.
#[derive(Default)]
struct Frames {
    buf: Vec<u8>,
    depth: usize,
    quoted: bool,
    escaped: bool,
}
impl Frames {
    fn push(&mut self, chunk: &[u8], graph: &mut Graph) -> Result<bool, ()> {
        let mut changed = false;
        for &b in chunk {
            if self.buf.is_empty() && b.is_ascii_whitespace() {
                continue;
            }
            if self.buf.is_empty() && b != b'[' {
                return Err(());
            }
            self.buf.push(b);
            if self.buf.len() > 4 * 1024 * 1024 {
                return Err(());
            }
            if self.quoted {
                if self.escaped {
                    self.escaped = false
                } else if b == b'\\' {
                    self.escaped = true
                } else if b == b'"' {
                    self.quoted = false
                }
            } else {
                match b {
                    b'"' => self.quoted = true,
                    b'[' | b'{' => self.depth += 1,
                    b']' | b'}' => {
                        self.depth = self.depth.checked_sub(1).ok_or(())?;
                    }
                    _ => {}
                }
            }
            if self.depth == 0 && !self.quoted {
                graph.apply(std::str::from_utf8(&self.buf).map_err(|_| ())?)?;
                self.buf.clear();
                changed = true
            }
        }
        Ok(changed)
    }
}
#[repr(C)]
struct PollFd {
    fd: c_int,
    events: i16,
    revents: i16,
}
unsafe extern "C" {
    fn poll(fds: *mut PollFd, n: usize, timeout: c_int) -> c_int;
}
pub fn capture_worker(shared: Arc<Mutex<Privacy>>) {
    while !STOP.load(Ordering::Relaxed) {
        let child = Command::new("pw-dump")
            .args(["-m", "-N"])
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .spawn();
        if let Ok(mut child) = child {
            if let Some(mut pipe) = child.stdout.take() {
                let mut frames = Frames::default();
                let mut graph = Graph::default();
                let mut buf = [0u8; 32768];
                let start = Instant::now();
                let mut received = false;
                while !STOP.load(Ordering::Relaxed) {
                    let mut fd = PollFd {
                        fd: pipe.as_raw_fd(),
                        events: 1,
                        revents: 0,
                    };
                    let ready = unsafe { poll(&mut fd, 1, 250) };
                    if ready < 0 {
                        break;
                    }
                    if ready == 0 {
                        if !received && start.elapsed() > Duration::from_secs(4) {
                            break;
                        }
                        continue;
                    }
                    match pipe.read(&mut buf) {
                        Ok(0) | Err(_) => break,
                        Ok(n) => match frames.push(&buf[..n], &mut graph) {
                            Ok(true) => {
                                received = true;
                                if let Ok(mut state) = shared.lock() {
                                    *state = graph.state()
                                }
                            }
                            Ok(false) => {}
                            Err(_) => break,
                        },
                    }
                }
            }
            let _ = child.kill();
            let _ = child.wait();
        }
        if let Ok(mut state) = shared.lock() {
            *state = Privacy::Unavailable
        }
        for _ in 0..120 {
            if STOP.load(Ordering::Relaxed) {
                return;
            }
            thread::sleep(Duration::from_millis(250));
        }
    }
}
pub fn inspect() -> Privacy {
    let mut g = Graph::default();
    if g.apply(&command(&["pw-dump"])).is_ok() {
        g.state()
    } else {
        Privacy::Unavailable
    }
}
#[derive(Clone, Copy, Debug)]
pub enum Control {
    Volume(u8),
    Brightness(u8),
    Mute,
    MicMute,
    Media(&'static str),
    Profile(&'static str),
    Dnd(bool),
    Notice(u32),
}
pub fn control_argv(a: Control) -> Option<Vec<String>> {
    let words: Vec<&str> = match a {
        Control::Volume(v) if v <= 100 => {
            return Some(vec![
                "wpctl".into(),
                "set-volume".into(),
                "@DEFAULT_AUDIO_SINK@".into(),
                format!("{v}%"),
            ]);
        }
        Control::Brightness(v) if (5..=100).contains(&v) => {
            return Some(vec![
                "brightnessctl".into(),
                "-c".into(),
                "backlight".into(),
                "set".into(),
                format!("{v}%"),
            ]);
        }
        Control::Mute => vec!["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"],
        Control::MicMute => vec!["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle"],
        Control::Media(s) if matches!(s, "play-pause" | "next" | "previous") => {
            vec!["playerctl", s]
        }
        Control::Profile(s) if matches!(s, "balanced" | "power-saver" | "performance") => {
            vec!["powerprofilesctl", "set", s]
        }
        Control::Notice(id) if (1..=i32::MAX as u32).contains(&id) => {
            return Some(vec![
                "dunstctl".into(),
                "history-pop".into(),
                id.to_string(),
            ]);
        }
        Control::Dnd(v) => vec!["dunstctl", "set-paused", if v { "true" } else { "false" }],
        _ => return None,
    };
    Some(words.into_iter().map(str::to_owned).collect())
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn metrics() {
        assert_eq!(
            usage(
                cpu_sample("cpu 10 0 10 80 0 0 0 0").unwrap(),
                cpu_sample("cpu 20 0 20 160 0 0 0 0").unwrap()
            ),
            Some(20)
        );
        assert_eq!(usage([2; 8], [1; 8]), None);
        assert_eq!(mem("MemTotal: 100 kB\nMemAvailable: 25 kB"), Some(75));
        assert_eq!(mem("MemTotal: 0 kB\nMemAvailable: 1 kB"), None);
    }
    #[test]
    fn capture() {
        let mut g = Graph::default();
        let mut f = Frames::default();
        let graph = r#"[{"id":1,"type":"PipeWire:Interface:Node","info":{"state":"running","props":{"media.class":"Audio/Source"}}},{"id":2,"type":"PipeWire:Interface:Node","info":{"state":"running","props":{"media.class":"Stream/Input/Audio"}}},{"id":3,"type":"PipeWire:Interface:Port","info":{"props":{"port.monitor":false}}},{"id":4,"type":"PipeWire:Interface:Link","info":{"state":"active","output-node-id":1,"input-node-id":2,"output-port-id":3}}]"#;
        assert!(!f.push(&graph.as_bytes()[..13], &mut g).unwrap());
        assert!(f.push(&graph.as_bytes()[13..], &mut g).unwrap());
        assert_eq!(g.state(), Privacy::Audio);
        g.apply(r#"[{"id":3,"info":null}]"#).unwrap();
        assert_eq!(g.state(), Privacy::Unavailable);
        g.apply(r#"[{"id":4,"info":null}]"#).unwrap();
        assert_eq!(g.state(), Privacy::Idle);
        assert!(f.push(b"{}", &mut g).is_err());
    }
    #[test]
    fn controls() {
        assert!(control_argv(Control::Brightness(0)).is_none());
        assert!(control_argv(Control::Volume(101)).is_none());
        assert!(control_argv(Control::Profile("other")).is_none());
        assert!(control_argv(Control::Media("bad")).is_none());
        assert_eq!(control_argv(Control::Volume(50)).unwrap()[3], "50%");
    }
}

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Details {
    pub audio: String,
    pub microphone: String,
    pub brightness: String,
    pub player: String,
    pub profile: String,
    pub profiles: Vec<String>,
    pub dnd: String,
    pub notices: Option<Vec<notices::Notice>>,
}
fn clean(s: &str) -> String {
    s.split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .chars()
        .take(100)
        .collect()
}
fn volume(s: &str) -> String {
    let Some(v) = s.strip_prefix("Volume: ") else {
        return "Unavailable".into();
    };
    let mut fields = v.split_whitespace();
    let Some(value) = fields
        .next()
        .and_then(|v| v.parse::<f64>().ok())
        .filter(|v| v.is_finite() && (0.0..=10.0).contains(v))
    else {
        return "Unavailable".into();
    };
    format!(
        "{:.0}%{}",
        value * 100.0,
        if fields.next() == Some("[MUTED]") {
            " (muted)"
        } else {
            ""
        }
    )
}
impl Details {
    pub fn sample() -> Self {
        let brightness = command(&["brightnessctl", "-m", "-c", "backlight"]);
        let brightness = brightness
            .split(',')
            .find_map(|v| {
                v.trim()
                    .strip_suffix('%')
                    .and_then(|v| v.parse::<u8>().ok())
                    .filter(|v| *v <= 100)
            })
            .map(|v| format!("{v}%"))
            .unwrap_or_else(|| "Unavailable".into());
        let status = command(&["playerctl", "status"]);
        let player = if matches!(status.trim(), "Playing" | "Paused" | "Stopped") {
            format!(
                "{} · {}",
                status.trim(),
                clean(&command(&[
                    "playerctl",
                    "metadata",
                    "--format",
                    "{{title}}"
                ]))
            )
        } else {
            "Unavailable".into()
        };
        let profile = command(&["powerprofilesctl", "get"]);
        let available = command(&["powerprofilesctl", "list"]);
        let profiles = ["power-saver", "balanced", "performance"]
            .into_iter()
            .filter(|p| {
                available.lines().any(|line| {
                    line.trim().trim_start_matches('*').trim().strip_suffix(':') == Some(*p)
                })
            })
            .map(str::to_owned)
            .collect();
        let dnd = match command(&["dunstctl", "is-paused"]).trim() {
            "true" => "On",
            "false" => "Off",
            _ => "Unavailable",
        }
        .into();
        Self {
            audio: volume(&command(&["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])),
            microphone: volume(&command(&["wpctl", "get-volume", "@DEFAULT_AUDIO_SOURCE@"])),
            brightness,
            player,
            profile: if matches!(profile.trim(), "balanced" | "power-saver" | "performance") {
                profile.trim().into()
            } else {
                "Unavailable".into()
            },
            profiles,
            dnd,
            notices: notices::parse(&command(&["dunstctl", "history"])),
        }
    }
    pub fn summary(&self) -> String {
        let available = |s: &str| {
            if s.is_empty() {
                "Unavailable".to_owned()
            } else {
                s.to_owned()
            }
        };
        format!(
            "Volume {} · Mic {}\nBrightness {}\nMedia {}\nPower {} · DND {}",
            available(&self.audio),
            available(&self.microphone),
            available(&self.brightness),
            available(&self.player),
            available(&self.profile),
            available(&self.dnd)
        )
    }
    pub fn supports(&self, c: Control) -> bool {
        let ok = |s: &str| !s.is_empty() && s != "Unavailable";
        match c {
            Control::Volume(_) | Control::Mute => ok(&self.audio),
            Control::MicMute => ok(&self.microphone),
            Control::Brightness(_) => ok(&self.brightness),
            Control::Media(_) => ok(&self.player),
            Control::Profile(p) => self.profiles.iter().any(|v| v == p),
            Control::Dnd(_) => ok(&self.dnd),
            Control::Notice(id) => self
                .notices
                .as_ref()
                .is_some_and(|v| v.iter().any(|n| n.id == id)),
        }
    }
}
// Closed menus do not require a repeating provider-worker timer. The UI
// sends a coalesced notification when visibility or action generation changes.
fn wait_details_event(wake: &mpsc::Receiver<()>, visible: bool) -> bool {
    if visible {
        !matches!(
            wake.recv_timeout(Duration::from_secs(4)),
            Err(mpsc::RecvTimeoutError::Disconnected)
        )
    } else {
        wake.recv().is_ok()
    }
}
pub fn details_worker(
    open: Arc<AtomicBool>,
    shared: Arc<Mutex<Details>>,
    wake: mpsc::Receiver<()>,
) {
    let mut visible = false;
    while !STOP.load(Ordering::Relaxed) && wait_details_event(&wake, visible) {
        visible = open.load(Ordering::Acquire);
        if STOP.load(Ordering::Relaxed) {
            break;
        }
        if visible {
            let data = Details::sample();
            if let Ok(mut current) = shared.lock() {
                *current = data
            }
        }
    }
}
#[cfg(test)]
mod details_wake_tests {
    use super::*;
    #[test]
    fn closed_menu_wait_and_disconnect() {
        let (send, recv) = mpsc::sync_channel(1);
        send.try_send(()).unwrap();
        assert!(matches!(
            send.try_send(()),
            Err(mpsc::TrySendError::Full(()))
        ));
        assert!(wait_details_event(&recv, false));
        drop(send);
        assert!(!wait_details_event(&recv, false));
        assert!(!wait_details_event(&recv, true));
    }
}
