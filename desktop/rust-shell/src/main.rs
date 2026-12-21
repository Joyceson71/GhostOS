//! Experimental compiled GhostShell core. GTK/GLib C ABI calls are confined to
//! the UI thread, except independent JSON-GLib parsers. No Python runtime or
//! external Cargo crates are loaded by the panel. This is NOT full Python parity.
mod actions;
mod bus;
mod calendar;
mod notices;
mod services;
mod tray;
use services::{Control, Details, Metrics, Privacy};
use std::os::unix::net::UnixStream;
use std::sync::{Arc, Mutex};
use std::{
    ffi::{CStr, CString, c_char, c_int, c_uint, c_void},
    fs,
    io::Read,
    path::{Path, PathBuf},
    process::{Command, Stdio},
    ptr,
    sync::{
        atomic::{AtomicBool, Ordering},
        mpsc,
    },
    thread,
    time::{Duration, Instant},
};
type P = *mut c_void;
type S = *const c_char;
const NIL: P = ptr::null_mut();
#[repr(C)]
#[derive(Default, Copy, Clone, Debug, PartialEq, Eq)]
struct Rect {
    x: i32,
    y: i32,
    width: i32,
    height: i32,
}
#[link(name = "gtk-3")]
unsafe extern "C" {
    fn gtk_settings_get_default() -> P;
    fn gtk_init_check(argc: *mut c_int, argv: *mut *mut *mut c_char) -> c_int;
    fn gtk_main();
    fn gtk_main_quit();
    fn gtk_window_new(kind: c_int) -> P;
    fn gtk_window_set_decorated(w: P, v: c_int);
    fn gtk_window_set_resizable(w: P, v: c_int);
    fn gtk_window_set_accept_focus(w: P, v: c_int);
    fn gtk_widget_set_name(w: P, name: S);
    fn gtk_widget_set_tooltip_text(w: P, text: S);
    fn gtk_widget_get_accessible(w: P) -> P;
    fn gtk_box_new(orientation: c_int, spacing: c_int) -> P;
    fn gtk_box_pack_start(b: P, w: P, expand: c_int, fill: c_int, padding: c_uint);
    fn gtk_box_pack_end(b: P, w: P, expand: c_int, fill: c_int, padding: c_uint);
    fn gtk_box_set_center_widget(b: P, w: P);
    fn gtk_container_add(c: P, w: P);
    fn gtk_container_set_border_width(c: P, w: c_uint);
    fn gtk_button_new_with_label(text: S) -> P;
    fn gtk_button_set_label(w: P, text: S);
    fn gtk_label_new(text: S) -> P;
    fn gtk_label_set_text(w: P, text: S);
    fn gtk_widget_show_all(w: P);
    fn gtk_popover_new(relative_to: P) -> P;
    fn gtk_popover_popup(popover: P);
    fn gtk_widget_get_mapped(w: P) -> c_int;
    fn gtk_widget_set_sensitive(w: P, sensitive: c_int);
    fn gtk_widget_get_sensitive(w: P) -> c_int;
    fn gtk_notebook_new() -> P;
    fn gtk_notebook_append_page(n: P, child: P, label: P) -> c_int;
    fn gtk_scrolled_window_new(h: P, v: P) -> P;
    fn gtk_scrolled_window_set_policy(w: P, h: c_int, v: c_int);
    fn gtk_scrolled_window_set_max_content_height(w: P, h: c_int);
    fn gtk_scrolled_window_set_propagate_natural_height(w: P, v: c_int);
    fn gtk_container_get_children(w: P) -> P;

    fn gtk_widget_translate_coordinates(
        w: P,
        dest: P,
        x: c_int,
        y: c_int,
        dx: *mut c_int,
        dy: *mut c_int,
    ) -> c_int;
    fn gtk_widget_get_allocated_width(w: P) -> c_int;
    fn gtk_widget_get_allocated_height(w: P) -> c_int;
    fn gtk_label_set_line_wrap(w: P, wrap: c_int);
    fn gtk_label_set_max_width_chars(w: P, width: c_int);

    fn gtk_widget_destroy(w: P);
    fn gtk_widget_get_style_context(w: P) -> P;
    fn gtk_style_context_add_class(c: P, name: S);
    fn gtk_style_context_remove_class(c: P, name: S);
    fn gtk_css_provider_new() -> P;
    fn gtk_css_provider_load_from_data(p: P, data: S, len: isize, error: *mut P) -> c_int;
    fn gtk_style_context_add_provider_for_screen(screen: P, p: P, priority: c_uint);
    fn gtk_style_context_remove_provider_for_screen(screen: P, p: P);
}
#[link(name = "gdk-3")]
unsafe extern "C" {
    fn gdk_display_get_default() -> P;
    fn gdk_screen_get_default() -> P;
    fn gdk_display_get_n_monitors(d: P) -> c_int;
    fn gdk_display_get_monitor(d: P, n: c_int) -> P;
    fn gdk_monitor_get_geometry(m: P, r: *mut Rect);
}
#[link(name = "gtk-layer-shell")]
unsafe extern "C" {
    fn gtk_layer_is_supported() -> c_int;
    fn gtk_layer_init_for_window(w: P);
    fn gtk_layer_set_namespace(w: P, n: S);
    fn gtk_layer_set_monitor(w: P, m: P);
    fn gtk_layer_set_layer(w: P, l: c_int);
    fn gtk_layer_set_anchor(w: P, e: c_int, v: c_int);
    fn gtk_layer_set_margin(w: P, e: c_int, m: c_int);
    fn gtk_layer_set_exclusive_zone(w: P, z: c_int);
    fn gtk_layer_auto_exclusive_zone_enable(w: P);
    fn gtk_layer_set_keyboard_mode(w: P, m: c_int);
}
#[link(name = "gobject-2.0")]
unsafe extern "C" {
    fn g_object_set(object: P, first_property_name: S, ...);
    fn g_object_get(object: P, first_property_name: S, ...);
    fn g_object_ref(p: P) -> P;
    fn g_object_unref(p: P);
    fn g_signal_handler_is_connected(obj: P, handler: usize) -> c_int;
    fn g_signal_handler_disconnect(obj: P, handler: usize);
    fn g_signal_connect_data(
        obj: P,
        signal: S,
        callback: unsafe extern "C" fn(),
        data: P,
        destroy: Option<unsafe extern "C" fn(P, P)>,
        flags: c_uint,
    ) -> usize;
}
#[link(name = "glib-2.0")]
unsafe extern "C" {
    fn g_timeout_add(interval: c_uint, func: unsafe extern "C" fn(P) -> c_int, data: P) -> c_uint;
    fn g_unix_signal_add(sig: c_int, func: unsafe extern "C" fn(P) -> c_int, data: P) -> c_uint;
    fn g_source_remove(id: c_uint) -> c_int;
    fn g_date_time_new_now_local() -> P;
    fn g_date_time_format(dt: P, format: S) -> *mut c_char;
    fn g_date_time_unref(dt: P);
    fn g_free(p: P);
    fn g_list_free(p: P);
}
#[link(name = "atk-1.0")]
unsafe extern "C" {
    fn atk_object_set_name(obj: P, name: S);
}
#[link(name = "json-glib-1.0")]
unsafe extern "C" {
    fn json_parser_new() -> P;
    fn json_parser_load_from_data(parser: P, data: S, len: isize, error: *mut P) -> c_int;
    fn json_parser_get_root(parser: P) -> P;
    fn json_node_get_node_type(n: P) -> c_int;
    fn json_node_get_object(n: P) -> P;
    fn json_node_get_array(n: P) -> P;
    fn json_object_get_member(o: P, name: S) -> P;
    fn json_node_get_int(n: P) -> i64;
    fn json_node_get_double(n: P) -> f64;
    fn json_node_get_string(n: P) -> S;
    fn json_array_get_length(a: P) -> c_uint;
    fn json_array_get_element(a: P, n: c_uint) -> P;
    fn json_node_get_value_type(n: P) -> usize;
}
fn c(s: &str) -> CString {
    CString::new(s.replace('\0', "")).unwrap_or_default()
}
fn read(p: impl AsRef<Path>) -> String {
    fs::read_to_string(p).unwrap_or_default().trim().to_owned()
}
fn command(args: &[&str]) -> String {
    let Ok(o) = Command::new("timeout")
        .args(["--kill-after=1s", "2s"])
        .args(args)
        .stderr(Stdio::null())
        .output()
    else {
        return String::new();
    };
    if o.status.success() && o.stdout.len() <= 2 * 1024 * 1024 {
        String::from_utf8(o.stdout).unwrap_or_default()
    } else {
        String::new()
    }
}
// JSON node types (object=0, array=1, value=2); fundamental GTypes
// string=64, int64=40, double=60. Keep all borrowed nodes within parser lifetime.
struct Json(P);
impl Json {
    fn parse(text: &str) -> Option<Self> {
        unsafe {
            let p = json_parser_new();
            if p.is_null() {
                return None;
            }
            if json_parser_load_from_data(
                p,
                text.as_ptr().cast(),
                text.len() as isize,
                ptr::null_mut(),
            ) == 0
            {
                g_object_unref(p);
                return None;
            }
            Some(Self(p))
        }
    }
    fn root(&self) -> P {
        unsafe { json_parser_get_root(self.0) }
    }
}
impl Drop for Json {
    fn drop(&mut self) {
        unsafe { g_object_unref(self.0) }
    }
}
fn member(n: P, key: &str) -> P {
    unsafe {
        if n.is_null() || json_node_get_node_type(n) != 0 {
            return NIL;
        }
        json_object_get_member(json_node_get_object(n), c(key).as_ptr())
    }
}
fn number(n: P, key: &str) -> Option<i64> {
    unsafe {
        let v = member(n, key);
        if v.is_null() || json_node_get_node_type(v) != 2 {
            return None;
        }
        if json_node_get_value_type(v) != 40 {
            return None;
        }
        Some(json_node_get_int(v))
    }
}
fn decimal(n: P, key: &str) -> Option<f64> {
    unsafe {
        let v = member(n, key);
        if v.is_null() || json_node_get_node_type(v) != 2 {
            return None;
        }
        match json_node_get_value_type(v) {
            40 => Some(json_node_get_int(v) as f64),
            60 => Some(json_node_get_double(v)),
            _ => None,
        }
    }
}
fn string(n: P, key: &str) -> Option<String> {
    unsafe {
        let v = member(n, key);
        if v.is_null() || json_node_get_node_type(v) != 2 || json_node_get_value_type(v) != 64 {
            return None;
        }
        let s = json_node_get_string(v);
        if s.is_null() {
            None
        } else {
            Some(CStr::from_ptr(s).to_string_lossy().into_owned())
        }
    }
}
fn rows(n: P) -> Vec<P> {
    unsafe {
        if n.is_null() || json_node_get_node_type(n) != 1 {
            return Vec::new();
        }
        let a = json_node_get_array(n);
        (0..json_array_get_length(a).min(2048))
            .map(|i| json_array_get_element(a, i))
            .collect()
    }
}
#[derive(Clone, Debug, PartialEq, Eq)]
struct Output {
    name: String,
    geometry: Rect,
    active: i64,
    windows: i64,
    occupied: Vec<i64>,
}
fn outputs(monitors: &str, workspaces: &str) -> Option<Vec<Output>> {
    let m = Json::parse(monitors)?;
    let w = Json::parse(workspaces)?;
    // An invalid response is not an empty desktop.
    if unsafe {
        m.root().is_null()
            || w.root().is_null()
            || json_node_get_node_type(m.root()) != 1
            || json_node_get_node_type(w.root()) != 1
    } {
        return None;
    }
    let monitors = rows(m.root());
    let workspaces = rows(w.root());
    let count = monitors.len();
    let parsed: Vec<_> = monitors
        .into_iter()
        .filter_map(|v| {
            let name = string(v, "name")?;
            let x = i32::try_from(number(v, "x")?).ok()?;
            let y = i32::try_from(number(v, "y")?).ok()?;
            let mut width = number(v, "width")?;
            let mut height = number(v, "height")?;
            let scale = decimal(v, "scale")?;
            let transform = number(v, "transform")?;
            if !scale.is_finite()
                || scale <= 0.0
                || scale > 8.0
                || width <= 0
                || height <= 0
                || width > 32768
                || height > 32768
                || !(0..8).contains(&transform)
            {
                return None;
            }
            if transform % 2 != 0 {
                std::mem::swap(&mut width, &mut height)
            }
            let mut windows = 0i64;
            let mut occupied = vec![];
            for &r in &workspaces {
                if string(r, "monitor").as_deref() == Some(&name) {
                    let count = number(r, "windows").unwrap_or(0).clamp(0, 2048);
                    windows += count;
                    if count > 0
                        && let Some(id) = number(r, "id")
                    {
                        occupied.push(id)
                    }
                }
            }
            Some(Output {
                name,
                geometry: Rect {
                    x,
                    y,
                    width: (width as f64 / scale).round() as i32,
                    height: (height as f64 / scale).round() as i32,
                },
                active: number(member(v, "activeWorkspace"), "id").unwrap_or(0),
                windows,
                occupied,
            })
        })
        .collect();
    (parsed.len() == count).then_some(parsed)
}
fn battery(root: &Path) -> String {
    let mut values = vec![];
    if let Ok(entries) = fs::read_dir(root) {
        for entry in entries.flatten() {
            let p = entry.path();
            if read(p.join("type")) == "Battery"
                && let Ok(n) = read(p.join("capacity")).parse::<u8>()
                && n <= 100
            {
                values.push(n)
            }
        }
    }
    match values.as_slice() {
        [n] => format!("{n}%"),
        [] => "Power".into(),
        _ => "Battery".into(),
    }
}
fn config() -> PathBuf {
    std::env::var_os("XDG_CONFIG_HOME")
        .map(PathBuf::from)
        .or_else(|| std::env::var_os("HOME").map(|v| PathBuf::from(v).join(".config")))
        .unwrap_or_default()
        .join("ghostos")
}
// Match the shared Luna OS motion policy. Keep the normal CSS transition
// short and let GTK handle popover transitions without a custom frame timer.
fn motion_duration(mode: &str, effective: &str, preference: &str) -> u32 {
    let lightweight = if mode == "auto" { effective } else { mode } == "lightweight";
    if preference == "off" || (preference != "on" && lightweight) {
        return 0;
    }
    if lightweight { 108 } else { 150 }
}
fn read_motion() -> u32 {
    let dir = config();
    motion_duration(
        &read(dir.join("performance-mode")),
        &read(dir.join("performance-effective")),
        &read(dir.join("phantom-motion")),
    )
}
fn css(text: &str, motion_ms: u32) -> String {
    let parsed = Json::parse(text);
    let color = |key: &str, default: &str| {
        parsed
            .as_ref()
            .and_then(|j| string(j.root(), key))
            .filter(|s| {
                s.len() == 7 && s.starts_with('#') && s[1..].bytes().all(|v| v.is_ascii_hexdigit())
            })
            .unwrap_or_else(|| default.into())
    };
    let bg = color("background", "#080910");
    let fg = color("foreground", "#E9E8F6");
    let accent = color("accent", "#C5B6ED");
    let surface = color("surface", "#131522");
    format!(
        "#ghost-rust {{background:{bg};border:1px solid {accent};border-radius:12px;color:{fg};transition:background-color {motion_ms}ms ease-out,border-color {motion_ms}ms ease-out,color {motion_ms}ms ease-out;}} #ghost-rust button {{background:{surface};color:{fg};border:1px solid alpha({accent},.25);border-radius:8px;padding:4px 5px;min-height:22px;min-width:14px;box-shadow:none;transition:background-color {motion_ms}ms ease-out,border-color {motion_ms}ms ease-out,color {motion_ms}ms ease-out;}} #ghost-rust button:hover:not(:disabled) {{background:alpha({accent},.14);border-color:alpha({accent},.65);}} #ghost-rust button.active {{background:alpha({accent},.22);border-color:{accent};}} #ghost-rust button.occupied {{border-bottom-color:{accent};}} #ghost-rust button:focus {{border-color:{accent};}} #ghost-rust label {{color:{fg};transition:color {motion_ms}ms ease-out;}} #ghost-rust-popover button {{transition:background-color {motion_ms}ms ease-out,border-color {motion_ms}ms ease-out,color {motion_ms}ms ease-out;}} #ghost-rust-popover button:hover:not(:disabled) {{background:alpha({accent},.14);border-color:alpha({accent},.65);}}"
    )
}
#[derive(Clone, Debug, PartialEq, Eq)]
struct Snapshot {
    outputs: Vec<Output>,
    battery: String,
    style: String,
    motion_ms: u32,
    metrics: Metrics,
}
static STOP: AtomicBool = AtomicBool::new(false);
fn event_socket() -> Option<PathBuf> {
    let sig = std::env::var("HYPRLAND_INSTANCE_SIGNATURE").ok()?;
    if sig.is_empty() || !sig.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_') {
        return None;
    }
    Some(
        PathBuf::from(std::env::var_os("XDG_RUNTIME_DIR")?)
            .join("hypr")
            .join(sig)
            .join(".socket2.sock"),
    )
}
// Bound query pairs during event bursts and back off after a failure.
fn refresh_due(pending: bool, since_query: Duration, previous_ok: bool) -> bool {
    let minimum = if previous_ok {
        Duration::from_millis(250)
    } else {
        Duration::from_secs(2)
    };
    (pending && since_query >= minimum) || since_query >= Duration::from_secs(30)
}
fn worker(tx: mpsc::SyncSender<Snapshot>) {
    let mut sock = None;
    let mut last: Option<Snapshot> = None;
    let mut last_query = Instant::now() - Duration::from_secs(60);
    let mut pending = true;
    let mut previous_ok = true;
    let mut event_buf = Vec::new();
    let mut last_meta = Instant::now() - Duration::from_secs(60);
    let mut state = Snapshot {
        outputs: vec![],
        battery: String::new(),
        style: String::new(),
        motion_ms: read_motion(),
        metrics: Metrics::default(),
    };
    let mut sampler = services::Sampler::new();
    let path = event_socket();
    while !STOP.load(Ordering::Relaxed) {
        if sock.is_none()
            && let Some(p) = &path
            && let Ok(s) = UnixStream::connect(p)
        {
            let _ = s.set_read_timeout(Some(Duration::from_secs(1)));
            sock = Some(s);
            event_buf.clear();
            pending = true
        }
        if refresh_due(pending, last_query.elapsed(), previous_ok) {
            let m = command(&["hyprctl", "-j", "monitors"]);
            let w = command(&["hyprctl", "-j", "workspaces"]);
            let snapshot = outputs(&m, &w);
            previous_ok = snapshot.is_some();
            if let Some(snapshot) = snapshot {
                state.outputs = snapshot;
            }
            last_query = Instant::now();
            pending = !previous_ok;
        }
        if last_meta.elapsed() >= Duration::from_secs(5) {
            state.metrics = sampler.sample();
            state.battery = battery(Path::new("/sys/class/power_supply"));
            state.motion_ms = read_motion();
            state.style = css(
                &read(config().join("active-appearance.json")),
                state.motion_ms,
            );
            last_meta = Instant::now();
        }
        if last.as_ref() != Some(&state) {
            match tx.try_send(state.clone()) {
                Ok(()) => last = Some(state.clone()),
                Err(mpsc::TrySendError::Full(_)) => {}
                Err(_) => break,
            }
        }
        if let Some(s) = sock.as_mut() {
            let mut buf = [0; 8192];
            match s.read(&mut buf) {
                Ok(0) => {
                    sock = None;
                    event_buf.clear();
                }
                Ok(n) => {
                    event_buf.extend_from_slice(&buf[..n]);
                    if event_buf.len() > 65536 {
                        event_buf.clear();
                        pending = true
                    }
                    while let Some(end) = event_buf.iter().position(|b| *b == b'\n') {
                        let line: Vec<u8> = event_buf.drain(..=end).collect();
                        let name = line.split(|b| *b == b'>').next().unwrap_or_default();
                        if matches!(
                            name,
                            b"workspace"
                                | b"workspacev2"
                                | b"openwindow"
                                | b"closewindow"
                                | b"movewindow"
                                | b"movewindowv2"
                                | b"focusedmon"
                                | b"focusedmonv2"
                                | b"monitoradded"
                                | b"monitoraddedv2"
                                | b"monitorremoved"
                                | b"moveworkspace"
                                | b"moveworkspacev2"
                                | b"createworkspace"
                                | b"destroyworkspace"
                                | b"configreloaded"
                        ) {
                            pending = true
                        }
                    }
                    if pending {
                        thread::sleep(Duration::from_millis(100));
                    }
                }
                Err(e)
                    if matches!(
                        e.kind(),
                        std::io::ErrorKind::WouldBlock | std::io::ErrorKind::TimedOut
                    ) => {}
                Err(_) => {
                    sock = None;
                    event_buf.clear();
                }
            }
        } else {
            thread::sleep(Duration::from_secs(1))
        }
    }
}
#[derive(Clone)]
enum Action {
    Command(&'static [&'static str]),
    Workspace(u8),
    Control(Control),
    Tray(tray::Item, bool),
}
fn launch(a: &Action) {
    if let Action::Tray(item, context) = a {
        tray::activate(item, *context);
        return;
    }
    let argv: Vec<String> = match a {
        Action::Control(a) => match services::control_argv(*a) {
            Some(v) => v,
            None => return,
        },
        Action::Command(v) => v.iter().map(|v| v.to_string()).collect(),
        Action::Workspace(n) if (1..=10).contains(n) => vec![
            "hyprctl".into(),
            "dispatch".into(),
            format!("hl.dsp.focus({{ workspace = \"{n}\" }})"),
        ],
        _ => return,
    };
    if matches!(a, Action::Control(_)) {
        actions::submit(argv);
        return;
    }
    let _ = thread::Builder::new().spawn(move || {
        if let Some((exe, args)) = argv.split_first()
            && let Ok(mut p) = Command::new(exe)
                .args(args)
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .spawn()
        {
            let _ = p.wait();
        }
    });
}
unsafe extern "C" fn clicked(_: P, data: P) {
    if !data.is_null() {
        launch(unsafe { &*data.cast::<Action>() })
    }
}
unsafe extern "C" fn free_action(data: P, _: P) {
    if !data.is_null() {
        drop(unsafe { Box::from_raw(data.cast::<Action>()) })
    }
}
fn button(label: &str, name: &str, action: Action) -> P {
    unsafe {
        let b = gtk_button_new_with_label(c(label).as_ptr());
        gtk_widget_set_tooltip_text(b, c(name).as_ptr());
        atk_object_set_name(gtk_widget_get_accessible(b), c(name).as_ptr());
        let cb = std::mem::transmute::<unsafe extern "C" fn(P, P), unsafe extern "C" fn()>(clicked);
        g_signal_connect_data(
            b,
            c"clicked".as_ptr(),
            cb,
            Box::into_raw(Box::new(action)).cast(),
            Some(free_action),
            0,
        );
        b
    }
}
unsafe extern "C" fn destroyed(_: P, data: P) {
    if !data.is_null() {
        unsafe { *data.cast::<bool>() = true }
    }
}
// Popover state stays on GTK's thread. The signal closure owns its box.
struct Quick {
    controls: Vec<(P, Control)>,
    details: Details,
    history: P,
    tray_box: P,
    tray_items: Option<Vec<tray::Item>>,
    shown_notices: Option<Vec<notices::Notice>>,
    popover: P,
    summary: P,
    last: String,
    trace: bool,
}
#[repr(C)]
struct ListNode {
    data: P,
    next: *mut ListNode,
    prev: *mut ListNode,
}
impl Quick {
    fn render_tray(&mut self) {
        unsafe {
            if self.tray_box.is_null() {
                return;
            }
            let list = gtk_container_get_children(self.tray_box).cast::<ListNode>();
            let mut node = list;
            while !node.is_null() {
                gtk_widget_destroy((*node).data);
                node = (*node).next;
            }
            g_list_free(list.cast());
            let title = match &self.tray_items {
                Some(v) => format!("Tray ({})", v.len()),
                None => "Tray unavailable".into(),
            };
            gtk_box_pack_start(self.tray_box, gtk_label_new(c(&title).as_ptr()), 0, 0, 0);
            if let Some(items) = &self.tray_items {
                for item in items {
                    let row = gtk_box_new(0, 3);
                    gtk_box_pack_start(self.tray_box, row, 0, 0, 0);
                    gtk_box_pack_start(
                        row,
                        button(&item.title, &item.title, Action::Tray(item.clone(), false)),
                        1,
                        1,
                        0,
                    );
                    gtk_box_pack_start(
                        row,
                        button(
                            "Menu",
                            "Application context menu",
                            Action::Tray(item.clone(), true),
                        ),
                        0,
                        0,
                        0,
                    );
                }
            }
            gtk_widget_show_all(self.tray_box);
        }
    }

    fn render_history(&mut self) {
        unsafe {
            if self.history.is_null() {
                return;
            }
            let list = gtk_container_get_children(self.history).cast::<ListNode>();
            let mut node = list;
            while !node.is_null() {
                gtk_widget_destroy((*node).data);
                node = (*node).next;
            }
            g_list_free(list.cast());
            let title = gtk_label_new(c"Notification history".as_ptr());
            gtk_box_pack_start(self.history, title, 0, 0, 0);
            match self.details.notices.as_ref() {
                Some(rows) if !rows.is_empty() => {
                    for row in rows {
                        let label = format!("{}: {}", row.app, row.summary);
                        let b = button(&label, &label, Action::Control(Control::Notice(row.id)));
                        gtk_box_pack_start(self.history, b, 0, 0, 0);
                    }
                }
                _ => {
                    let text = if self.details.notices.is_some() {
                        "No notifications"
                    } else {
                        "History unavailable"
                    };
                    gtk_box_pack_start(self.history, gtk_label_new(c(text).as_ptr()), 0, 0, 0);
                }
            }
            self.shown_notices = self.details.notices.clone();
            gtk_widget_show_all(self.history);
            if self.trace {
                println!(
                    "RUST_NOTICES {}",
                    self.details.notices.as_ref().map_or(-1, |v| v.len() as i32)
                )
            }
        }
    }
}
unsafe extern "C" fn open_quick(button: P, data: P) {
    unsafe {
        let q = &mut *data.cast::<Quick>();
        if q.popover.is_null() {
            q.popover = gtk_popover_new(button);
            gtk_widget_set_name(q.popover, c"ghost-rust-popover".as_ptr());
            g_object_ref(q.popover);
            let column = gtk_box_new(1, 4);
            gtk_container_set_border_width(column, 8);
            let notebook = gtk_notebook_new();
            gtk_container_add(q.popover, notebook);
            gtk_notebook_append_page(notebook, column, gtk_label_new(c"Controls".as_ptr()));
            q.summary = gtk_label_new(c(&q.last).as_ptr());
            gtk_label_set_line_wrap(q.summary, 1);
            gtk_label_set_max_width_chars(q.summary, 32);
            gtk_box_pack_start(column, q.summary, 0, 0, 0);
            q.history = gtk_box_new(1, 3);
            q.tray_box = gtk_box_new(1, 3);

            for (label, actions) in [
                (
                    "Volume",
                    vec![
                        ("25%", Control::Volume(25)),
                        ("50%", Control::Volume(50)),
                        ("75%", Control::Volume(75)),
                        ("Mute", Control::Mute),
                    ],
                ),
                (
                    "Brightness",
                    vec![
                        ("25%", Control::Brightness(25)),
                        ("50%", Control::Brightness(50)),
                        ("100%", Control::Brightness(100)),
                    ],
                ),
                (
                    "Media",
                    vec![
                        ("Prev", Control::Media("previous")),
                        ("Play/pause", Control::Media("play-pause")),
                        ("Next", Control::Media("next")),
                    ],
                ),
                (
                    "Power",
                    vec![
                        ("Saver", Control::Profile("power-saver")),
                        ("Balanced", Control::Profile("balanced")),
                        ("Fast", Control::Profile("performance")),
                    ],
                ),
                (
                    "Privacy & alerts",
                    vec![
                        ("Mic mute", Control::MicMute),
                        ("DND on", Control::Dnd(true)),
                        ("DND off", Control::Dnd(false)),
                    ],
                ),
            ] {
                let title = gtk_label_new(c(label).as_ptr());
                gtk_box_pack_start(column, title, 0, 0, 0);
                let row = gtk_box_new(0, 3);
                gtk_box_pack_start(column, row, 0, 0, 0);
                for (name, action) in actions {
                    let b = super_button(name, label, Action::Control(action));
                    gtk_widget_set_sensitive(b, q.details.supports(action) as i32);
                    q.controls.push((b, action));
                    gtk_box_pack_start(row, b, 1, 1, 0);
                }
            }
            for (name, args) in [
                ("Notifications", &["ghost-command", "--notifications"][..]),
                ("Settings", &["ghost-command", "--center"][..]),
                ("Network", &["ghost-command", "--network"][..]),
            ] {
                gtk_box_pack_start(
                    column,
                    super_button(name, name, Action::Command(args)),
                    0,
                    0,
                    0,
                );
            }
            for (child, label) in [(q.history, "History"), (q.tray_box, "Tray")] {
                let scroll = gtk_scrolled_window_new(NIL, NIL);
                gtk_scrolled_window_set_policy(scroll, 2, 1);
                gtk_scrolled_window_set_max_content_height(scroll, 360);
                gtk_scrolled_window_set_propagate_natural_height(scroll, 1);
                gtk_container_add(scroll, child);
                gtk_notebook_append_page(notebook, scroll, gtk_label_new(c(label).as_ptr()));
            }
            q.render_history();
            q.render_tray();
            // Show the contents, not the popover itself; popup() owns the
            // animated opening and respects GtkSettings.
            gtk_widget_show_all(notebook);
            if q.trace {
                println!("RUST_QUICK_CREATED")
            }
        }
        gtk_popover_popup(q.popover);
        if q.trace {
            println!("RUST_QUICK_OPEN")
        }
    }
}
fn super_button(label: &str, name: &str, action: Action) -> P {
    button(label, name, action)
}
struct Panel {
    destroyed: Box<bool>,
    destroy_handler: usize,
    monitor: P,
    win: P,
    apps: P,
    clock: calendar::Calendar,
    power: P,
    spaces: Vec<P>,
    last: Option<Output>,
    battery: String,
    time: String,
    menu: P,
    quick: Box<Quick>,
    quick_handler: usize,
    privacy: P,
    privacy_state: Privacy,
}
impl Panel {
    fn new(m: P, native: bool, trace: bool) -> Self {
        unsafe {
            g_object_ref(m);
            let win = gtk_window_new(0);
            g_object_ref(win);
            let mut closed = Box::new(false);
            let cb = std::mem::transmute::<unsafe extern "C" fn(P, P), unsafe extern "C" fn()>(
                destroyed,
            );
            let destroy_handler = g_signal_connect_data(
                win,
                c"destroy".as_ptr(),
                cb,
                (&mut *closed as *mut bool).cast(),
                None,
                0,
            );
            gtk_widget_set_name(win, c"ghost-rust".as_ptr());
            gtk_window_set_decorated(win, 0);
            gtk_window_set_resizable(win, 0);
            gtk_window_set_accept_focus(win, native as i32);
            gtk_layer_init_for_window(win);
            gtk_layer_set_namespace(
                win,
                if native {
                    c"ghost-rust-native".as_ptr()
                } else {
                    c"ghost-rust-preview".as_ptr()
                },
            );
            gtk_layer_set_monitor(win, m);
            gtk_layer_set_layer(win, if native { 2 } else { 3 });
            for e in [0, 1, 3] {
                gtk_layer_set_anchor(win, e, 1);
                gtk_layer_set_margin(win, e, if e == 3 { 8 } else { 12 })
            }
            if native {
                gtk_layer_auto_exclusive_zone_enable(win);
                gtk_layer_set_keyboard_mode(win, 2)
            } else {
                gtk_layer_set_exclusive_zone(win, 0);
                gtk_layer_set_keyboard_mode(win, 0)
            }
            let root = gtk_box_new(0, 4);
            gtk_container_set_border_width(root, 4);
            gtk_container_add(win, root);
            let left = gtk_box_new(0, 3);
            let right = gtk_box_new(0, 3);
            gtk_box_pack_start(root, left, 0, 0, 0);
            gtk_box_pack_end(root, right, 0, 0, 0);
            let b = button(
                "Apps",
                "Application launcher",
                Action::Command(&["ghost-command", "--overview"]),
            );
            gtk_box_pack_start(left, b, 0, 0, 0);
            let apps = button(
                "Win",
                "Open windows",
                Action::Command(&["ghost-command", "--windows"]),
            );
            gtk_box_pack_start(left, apps, 0, 0, 0);
            let spaces = (1..=5)
                .map(|n| {
                    let b = button(
                        &n.to_string(),
                        &format!("Workspace {n}"),
                        Action::Workspace(n),
                    );
                    gtk_box_pack_start(left, b, 0, 0, 0);
                    b
                })
                .collect();
            let clock = calendar::Calendar::new(trace);
            gtk_box_set_center_widget(root, clock.button);
            let power = button(
                "Power",
                "Battery and charging",
                Action::Command(&["ghost-command", "--battery"]),
            );
            gtk_box_pack_start(right, power, 0, 0, 0);
            let privacy = gtk_label_new(c"Capture ?".as_ptr());
            gtk_box_pack_start(right, privacy, 0, 0, 0);
            let menu = gtk_button_new_with_label(c"Menu".as_ptr());
            g_object_ref(menu);
            atk_object_set_name(gtk_widget_get_accessible(menu), c"Quick settings".as_ptr());
            let mut quick = Box::new(Quick {
                controls: Vec::new(),
                details: Details::default(),
                history: NIL,
                tray_box: NIL,
                tray_items: None,
                shown_notices: None,
                popover: NIL,
                summary: NIL,
                last: "Waiting for telemetry".into(),
                trace,
            });
            let cb = std::mem::transmute::<unsafe extern "C" fn(P, P), unsafe extern "C" fn()>(
                open_quick,
            );
            let quick_handler = g_signal_connect_data(
                menu,
                c"clicked".as_ptr(),
                cb,
                (&mut *quick as *mut Quick).cast(),
                None,
                0,
            );
            gtk_box_pack_start(right, menu, 0, 0, 0);
            gtk_widget_show_all(win);
            Self {
                destroyed: closed,
                destroy_handler,
                monitor: m,
                win,
                apps,
                clock,
                power,
                spaces,
                last: None,
                battery: String::new(),
                time: String::new(),
                menu,
                quick,
                quick_handler,
                privacy,
                privacy_state: Privacy::Unavailable,
            }
        }
    }
    fn refresh(
        &mut self,
        state: &Snapshot,
        clock: &str,
        trace: bool,
        privacy: Privacy,
        details: &Details,
        tray_items: &Option<Vec<tray::Item>>,
    ) {
        unsafe {
            let mut g = Rect::default();
            gdk_monitor_get_geometry(self.monitor, &mut g);
            let mut matches = state.outputs.iter().filter(|o| o.geometry == g);
            let a = matches.next();
            let selected = if matches.next().is_none() {
                a.cloned()
            } else {
                None
            };
            if self.last != selected {
                for (i, b) in self.spaces.iter().enumerate() {
                    let ctx = gtk_widget_get_style_context(*b);
                    let n = (i + 1) as i64;
                    for (class, on) in [
                        (c"active", selected.as_ref().is_some_and(|o| o.active == n)),
                        (
                            c"occupied",
                            selected.as_ref().is_some_and(|o| o.occupied.contains(&n)),
                        ),
                    ] {
                        if on {
                            gtk_style_context_add_class(ctx, class.as_ptr())
                        } else {
                            gtk_style_context_remove_class(ctx, class.as_ptr())
                        }
                    }
                }
                let label = selected
                    .as_ref()
                    .filter(|o| o.windows > 0)
                    .map(|o| format!("Win {}", o.windows))
                    .unwrap_or_else(|| "Win".into());
                gtk_button_set_label(self.apps, c(&label).as_ptr());
                if trace && let Some(o) = &selected {
                    println!("RUST_WORKSPACE {} {} {}", o.name, o.active, o.windows)
                }
                self.last = selected;
            }
            if self.battery != state.battery {
                gtk_button_set_label(self.power, c(&state.battery).as_ptr());
                self.battery = state.battery.clone()
            }
            if self.quick.tray_items != *tray_items {
                self.quick.tray_items = tray_items.clone();
                self.quick.render_tray();
                if trace {
                    println!(
                        "RUST_TRAY {}",
                        tray_items.as_ref().map_or(-1, |v| v.len() as i32)
                    )
                }
            }
            if self.quick.details != *details {
                self.quick.details = details.clone();
                if self.quick.shown_notices != details.notices {
                    self.quick.render_history();
                }

                for (b, a) in &self.quick.controls {
                    gtk_widget_set_sensitive(*b, details.supports(*a) as i32);
                }
                if trace {
                    println!("RUST_DETAILS {}", details.summary().replace('\n', "|"));
                }
            }
            for (b, a) in &self.quick.controls {
                let enabled = (!actions::busy() && details.supports(*a)) as i32;
                if gtk_widget_get_sensitive(*b) != enabled {
                    gtk_widget_set_sensitive(*b, enabled)
                }
            }
            let summary = format!(
                "CPU {} · RAM {}\nCPU temperature {}\n{}\n{}\n{}",
                state.metrics.cpu,
                state.metrics.memory,
                state.metrics.temperature,
                privacy.label(),
                details.summary(),
                actions::result()
            );
            if self.quick.last != summary {
                self.quick.last = summary;
                if !self.quick.summary.is_null() {
                    gtk_label_set_text(self.quick.summary, c(&self.quick.last).as_ptr())
                }
                if trace {
                    println!(
                        "RUST_METRICS {}|{}|{}|{}",
                        state.metrics.cpu,
                        state.metrics.memory,
                        state.metrics.temperature,
                        privacy.label()
                    );
                }
            }
            if self.privacy_state != privacy {
                self.privacy_state = privacy;
                gtk_label_set_text(
                    self.privacy,
                    c(match privacy {
                        Privacy::Unavailable => "?",
                        Privacy::Idle => "Idle",
                        Privacy::Audio | Privacy::PartialAudio => "Mic",
                        Privacy::Video | Privacy::PartialVideo => "Vid",
                        _ => "AV",
                    })
                    .as_ptr(),
                );
                gtk_widget_set_tooltip_text(self.privacy, c(privacy.label()).as_ptr());
            }
            if trace
                && !self.quick.popover.is_null()
                && gtk_widget_get_mapped(self.quick.popover) != 0
            {
                for (b, a) in &self.quick.controls {
                    if matches!(a, Control::Media("play-pause")) {
                        let (mut x, mut y) = (0, 0);
                        if gtk_widget_translate_coordinates(*b, self.win, 0, 0, &mut x, &mut y) != 0
                        {
                            println!(
                                "RUST_MEDIA_RECT {} {} {} {}",
                                x,
                                y,
                                gtk_widget_get_allocated_width(*b),
                                gtk_widget_get_allocated_height(*b)
                            );
                        }
                    }
                }
            }
            if trace {
                let (mut x, mut y) = (0, 0);
                if gtk_widget_get_mapped(self.clock.button) != 0
                    && gtk_widget_translate_coordinates(
                        self.clock.button,
                        self.win,
                        0,
                        0,
                        &mut x,
                        &mut y,
                    ) != 0
                {
                    println!(
                        "RUST_CALENDAR_RECT {} {} {} {}",
                        x,
                        y,
                        gtk_widget_get_allocated_width(self.clock.button),
                        gtk_widget_get_allocated_height(self.clock.button)
                    );
                }
                let (mut x, mut y) = (0, 0);
                if gtk_widget_get_mapped(self.menu) != 0
                    && gtk_widget_translate_coordinates(self.menu, self.win, 0, 0, &mut x, &mut y)
                        != 0
                {
                    println!(
                        "RUST_MENU_RECT {} {} {} {}",
                        x,
                        y,
                        gtk_widget_get_allocated_width(self.menu),
                        gtk_widget_get_allocated_height(self.menu)
                    );
                }
            }
            if self.time != clock {
                self.clock.set_time(clock);
                self.time = clock.into()
            }
        }
    }
}
impl Drop for Panel {
    fn drop(&mut self) {
        unsafe {
            if g_signal_handler_is_connected(self.win, self.destroy_handler) != 0 {
                g_signal_handler_disconnect(self.win, self.destroy_handler)
            }
            if g_signal_handler_is_connected(self.menu, self.quick_handler) != 0 {
                g_signal_handler_disconnect(self.menu, self.quick_handler);
            }
            g_object_unref(self.menu);
            if !self.quick.popover.is_null() {
                gtk_widget_destroy(self.quick.popover);
                g_object_unref(self.quick.popover);
            }
            gtk_widget_destroy(self.win);
            g_object_unref(self.win);
            g_object_unref(self.monitor)
        }
    }
}
struct Ui {
    panels: Vec<Panel>,
    rx: mpsc::Receiver<Snapshot>,
    state: Snapshot,
    provider: P,
    style: String,
    applied_motion: Option<u32>,
    native: bool,
    trace: bool,
    privacy: Arc<Mutex<Privacy>>,
    details: Arc<Mutex<Details>>,
    menu_open: Arc<AtomicBool>,
    details_wake: mpsc::SyncSender<()>,
    details_generation: u64,
    tray: Option<tray::Tray>,
}
impl Ui {
    fn tick(&mut self) {
        unsafe {
            while let Ok(s) = self.rx.try_recv() {
                self.state = s
            }
            let display = gdk_display_get_default();
            if display.is_null() {
                gtk_main_quit();
                return;
            }
            if self.applied_motion != Some(self.state.motion_ms) {
                let settings = gtk_settings_get_default();
                if !settings.is_null() {
                    let enabled = (self.state.motion_ms != 0) as c_int;
                    g_object_set(
                        settings,
                        c"gtk-enable-animations".as_ptr(),
                        enabled,
                        ptr::null::<c_char>(),
                    );
                    let mut actual: c_int = 0;
                    g_object_get(
                        settings,
                        c"gtk-enable-animations".as_ptr(),
                        &mut actual as *mut c_int,
                        ptr::null::<c_char>(),
                    );
                    if self.trace {
                        println!("RUST_MOTION {} {}", self.state.motion_ms, actual);
                    }
                }
                self.applied_motion = Some(self.state.motion_ms);
            }
            let monitors: Vec<P> = (0..gdk_display_get_n_monitors(display))
                .map(|i| gdk_display_get_monitor(display, i))
                .filter(|m| !m.is_null())
                .collect();
            self.panels.retain(|p| monitors.contains(&p.monitor));
            if self.panels.iter().any(|p| *p.destroyed) {
                gtk_main_quit();
                return;
            }
            for m in monitors {
                if !self.panels.iter().any(|p| p.monitor == m) {
                    self.panels.push(Panel::new(m, self.native, self.trace));
                }
            }
            if self.style != self.state.style {
                let loaded = gtk_css_provider_load_from_data(
                    self.provider,
                    self.state.style.as_ptr().cast(),
                    self.state.style.len() as isize,
                    ptr::null_mut(),
                );
                if loaded == 0 {
                    eprintln!("RUST_STYLE_ERROR");
                }
                self.style = self.state.style.clone();
                if self.trace {
                    let accent = self
                        .style
                        .split("border:1px solid ")
                        .nth(1)
                        .and_then(|s| s.split(';').next())
                        .unwrap_or("");
                    println!("RUST_STYLE {}", accent);
                }
            }
            let dt = g_date_time_new_now_local();
            let mut time = "--:--".to_owned();
            if !dt.is_null() {
                let p = g_date_time_format(dt, c"%H:%M".as_ptr());
                if !p.is_null() {
                    time = CStr::from_ptr(p).to_string_lossy().into_owned();
                    g_free(p.cast())
                }
                g_date_time_unref(dt)
            }
            let privacy = self.privacy.lock().map(|v| *v).unwrap_or_default();
            let visible = self
                .panels
                .iter()
                .any(|p| !p.quick.popover.is_null() && gtk_widget_get_mapped(p.quick.popover) != 0);
            let changed = self.menu_open.swap(visible, Ordering::AcqRel) != visible;
            let generation = actions::generation();
            if changed || (visible && self.details_generation != generation) {
                // Coalesce extra events while a provider query is in flight.
                let _ = self.details_wake.try_send(());
            }
            self.details_generation = generation;
            let details = self.details.lock().map(|v| v.clone()).unwrap_or_default();
            let tray_items = self.tray.as_ref().map(|v| v.items());
            for p in &mut self.panels {
                p.refresh(
                    &self.state,
                    &time,
                    self.trace,
                    privacy,
                    &details,
                    &tray_items,
                )
            }
        }
    }
}
unsafe extern "C" fn tick(data: P) -> c_int {
    unsafe { (&mut *data.cast::<Ui>()).tick() }
    1
}
unsafe extern "C" fn quit(_: P) -> c_int {
    unsafe { gtk_main_quit() }
    1
}
fn run(native: bool) -> i32 {
    unsafe {
        if gtk_init_check(ptr::null_mut(), ptr::null_mut()) == 0 || gtk_layer_is_supported() == 0 {
            return 2;
        }
        let screen = gdk_screen_get_default();
        if screen.is_null() {
            return 2;
        }
        let provider = gtk_css_provider_new();
        gtk_style_context_add_provider_for_screen(screen, provider, 600);
        let (tx, rx) = mpsc::sync_channel(2);
        let worker = thread::spawn(move || worker(tx));
        let privacy = Arc::new(Mutex::new(Privacy::Unavailable));
        let capture = privacy.clone();
        let capture_worker = thread::spawn(move || services::capture_worker(capture));
        let details = Arc::new(Mutex::new(Details::default()));
        let menu_open = Arc::new(AtomicBool::new(false));
        let (data, opened) = (details.clone(), menu_open.clone());
        let (details_wake, wake_rx) = mpsc::sync_channel(1);
        let detail_worker = thread::spawn(move || services::details_worker(opened, data, wake_rx));
        let motion_ms = read_motion();
        let mut ui = Box::new(Ui {
            panels: vec![],
            rx,
            state: Snapshot {
                outputs: vec![],
                battery: "Power".into(),
                style: css(&read(config().join("active-appearance.json")), motion_ms),
                motion_ms,
                metrics: Metrics::default(),
            },
            provider,
            privacy,
            details,
            menu_open,
            details_wake,
            details_generation: actions::generation(),
            tray: if native { tray::Tray::new() } else { None },
            style: String::new(),
            applied_motion: None,
            native,
            trace: std::env::var("GHOST_RUST_TRACE").as_deref() == Ok("1"),
        });
        ui.tick();
        let timer = g_timeout_add(250, tick, (&mut *ui as *mut Ui).cast());
        let term = g_unix_signal_add(15, quit, NIL);
        let int = g_unix_signal_add(2, quit, NIL);
        gtk_main();
        g_source_remove(timer);
        g_source_remove(term);
        g_source_remove(int);
        STOP.store(true, Ordering::Relaxed);
        ui.panels.clear();
        gtk_style_context_remove_provider_for_screen(screen, provider);
        g_object_unref(provider);
        drop(ui);
        let _ = worker.join();
        let _ = capture_worker.join();
        let _ = detail_worker.join();
        0
    }
}
fn main() {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args == ["--privacy-check"] {
        println!("{}", services::inspect().label());
        return;
    }
    if args == ["--version"] {
        println!("ghostshell-rust 0.1.0 (experimental core)");
        return;
    }
    if !args.is_empty() && args != ["--native"] {
        eprintln!("Usage: ghostshell-rust [--native|--version|--privacy-check]");
        std::process::exit(2)
    }
    let native = args == ["--native"];
    if native {
        let runtime = std::env::var_os("XDG_RUNTIME_DIR").map(PathBuf::from);
        let isolated = runtime.as_ref().is_some_and(|p| {
            p.file_name().is_some_and(|n| n == "rt")
                && p.parent()
                    .and_then(Path::file_name)
                    .is_some_and(|n| n.to_string_lossy().starts_with("gos-"))
        });
        if !isolated || std::env::var("GHOST_RUST_TEST").as_deref() != Ok("1") {
            eprintln!(
                "Exclusive Rust mode is restricted to the disposable test harness. Run without arguments for preview."
            );
            std::process::exit(2);
        }
    }
    std::process::exit(run(native))
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn monitor_geometry_and_counts() {
        let m = r#"[{"name":"A","x":0,"y":0,"width":1920,"height":1080,"scale":2.0,"transform":0,"activeWorkspace":{"id":2}}]"#;
        let w = r#"[{"monitor":"A","id":2,"windows":3},{"monitor":"B","id":4,"windows":7}]"#;
        let o = outputs(m, w).unwrap();
        assert_eq!(o.len(), 1);
        assert_eq!(o[0].geometry.width, 960);
        assert_eq!(o[0].active, 2);
        assert_eq!(o[0].windows, 3);
        assert_eq!(o[0].occupied, vec![2]);
        assert!(outputs("bad", w).is_none());
        assert!(outputs(m, "").is_none());
        assert!(outputs(m, "{}").is_none());
        assert!(outputs("[{}]", w).is_none());
        assert_eq!(outputs("[]", "[]"), Some(vec![]));
    }
    #[test]
    fn compositor_refresh_limits() {
        assert!(!refresh_due(true, Duration::from_millis(249), true));
        assert!(refresh_due(true, Duration::from_millis(250), true));
        assert!(!refresh_due(true, Duration::from_millis(1999), false));
        assert!(refresh_due(true, Duration::from_secs(2), false));
        assert!(!refresh_due(false, Duration::from_secs(29), true));
        assert!(refresh_due(false, Duration::from_secs(30), true));
    }
    #[test]
    fn invalid_theme() {
        assert!(!css(r#"{"accent":"bad; injection"}"#, 150).contains("injection"));
        assert!(css(r##"{"accent":"#123456"}"##, 150).contains("#123456"))
    }
    #[test]
    fn shared_motion_policy() {
        assert_eq!(motion_duration("balanced", "", "auto"), 150);
        assert_eq!(motion_duration("lightweight", "", "auto"), 0);
        assert_eq!(motion_duration("auto", "lightweight", "auto"), 0);
        assert_eq!(motion_duration("auto", "balanced", "off"), 0);
        assert_eq!(motion_duration("auto", "lightweight", "on"), 108);
        assert_eq!(motion_duration("", "", ""), 150);
        assert!(css("", 0).contains("background-color 0ms"));
        assert!(css("", 108).contains("background-color 108ms"));
    }
}
