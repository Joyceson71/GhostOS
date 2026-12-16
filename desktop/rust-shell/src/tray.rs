//! Basic StatusNotifier watcher/host. Own only an unclaimed name, validate
//! caller ownership, query peer metadata asynchronously, remove disconnected
//! owners. Named titles and activation/context forwarding; DBusMenu and pixmaps
//! are intentionally not implemented in this checkpoint.
use super::*;
use crate::bus::*;
use std::collections::BTreeMap;
const NAME: &str = "org.kde.StatusNotifierWatcher";
const PATH: &str = "/StatusNotifierWatcher";
const ITEM: &str = "org.kde.StatusNotifierItem";
const XML: &str = r#"<node><interface name="org.kde.StatusNotifierWatcher"><method name="RegisterStatusNotifierItem"><arg type="s" direction="in"/></method><method name="RegisterStatusNotifierHost"><arg type="s" direction="in"/></method><property name="RegisteredStatusNotifierItems" type="as" access="read"/><property name="IsStatusNotifierHostRegistered" type="b" access="read"/><property name="ProtocolVersion" type="i" access="read"/><signal name="StatusNotifierItemRegistered"><arg type="s"/></signal><signal name="StatusNotifierItemUnregistered"><arg type="s"/></signal><signal name="StatusNotifierHostRegistered"/></interface></node>"#;
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Item {
    pub key: String,
    pub owner: String,
    pub path: String,
    pub title: String,
    pub passive: bool,
    pub menu_only: bool,
    serial: u64,
}
#[derive(Default)]
struct State {
    owned: bool,
    closed: bool,
    serial: u64,
    items: BTreeMap<String, Item>,
    pending: std::collections::HashSet<String>,
}
type Shared = Arc<Mutex<State>>;
#[repr(C)]
struct Vtable {
    method: unsafe extern "C" fn(P, S, S, S, S, P, P, P),
    property: unsafe extern "C" fn(P, S, S, S, S, *mut P, P) -> P,
    set: P,
    pad: [P; 8],
}
#[link(name = "gio-2.0")]
unsafe extern "C" {
    fn g_dbus_node_info_new_for_xml(xml: S, error: *mut P) -> P;
    fn g_dbus_node_info_lookup_interface(info: P, name: S) -> P;
    fn g_dbus_node_info_unref(info: P);
    fn g_dbus_connection_register_object(
        bus: P,
        path: S,
        iface: P,
        vtable: *const Vtable,
        data: P,
        free: Option<unsafe extern "C" fn(P)>,
        error: *mut P,
    ) -> u32;
    fn g_dbus_connection_unregister_object(bus: P, id: u32) -> i32;
    fn g_dbus_connection_signal_subscribe(
        bus: P,
        sender: S,
        iface: S,
        signal: S,
        path: S,
        arg0: S,
        flags: i32,
        callback: unsafe extern "C" fn(P, S, S, S, S, P, P),
        data: P,
        free: Option<unsafe extern "C" fn(P)>,
    ) -> u32;
    fn g_dbus_connection_signal_unsubscribe(bus: P, id: u32);
    fn g_dbus_connection_emit_signal(
        bus: P,
        dest: S,
        path: S,
        iface: S,
        signal: S,
        args: P,
        error: *mut P,
    ) -> i32;
    fn g_dbus_method_invocation_return_value(inv: P, value: P);
    fn g_dbus_method_invocation_return_dbus_error(inv: P, name: S, message: S);
}
fn target(value: &str, sender: &str) -> Option<(String, String)> {
    if value.len() > 255 || value.is_empty() {
        return None;
    }
    let (service, path) = if value.starts_with('/') {
        (sender.to_owned(), value.to_owned())
    } else if let Some((s, p)) = value.split_once('/') {
        (s.into(), format!("/{p}"))
    } else {
        (value.into(), "/StatusNotifierItem".into())
    };
    (valid_name(&service) && valid_path(&path)).then_some((service, path))
}
unsafe extern "C" fn free_shared(data: P) {
    if !data.is_null() {
        drop(unsafe { Box::from_raw(data.cast::<Shared>()) })
    }
}
fn ctx(state: &Shared) -> P {
    Box::into_raw(Box::new(state.clone())).cast()
}
fn emit(bus: P, name: &str, key: Option<&str>) {
    unsafe {
        g_dbus_connection_emit_signal(
            bus,
            ptr::null(),
            c(PATH).as_ptr(),
            c(NAME).as_ptr(),
            c(name).as_ptr(),
            key.map(|k| tuple(&[string_variant(k)])).unwrap_or(NIL),
            ptr::null_mut(),
        );
    }
}
fn properties_changed(bus: P, state: &Shared) {
    let keys = state
        .lock()
        .map(|s| s.items.keys().cloned().collect::<Vec<_>>())
        .unwrap_or_default();
    unsafe {
        let entry = g_variant_new_dict_entry(
            string_variant("RegisteredStatusNotifierItems"),
            g_variant_new_variant(strv(&keys)),
        );
        let dict = g_variant_new_array(NIL, &entry, 1);
        g_dbus_connection_emit_signal(
            bus,
            ptr::null(),
            c(PATH).as_ptr(),
            c"org.freedesktop.DBus.Properties".as_ptr(),
            c"PropertiesChanged".as_ptr(),
            tuple(&[string_variant(NAME), dict, strv(&[])]),
            ptr::null_mut(),
        );
    }
}
fn reject(inv: P) {
    unsafe {
        g_dbus_method_invocation_return_dbus_error(
            inv,
            c"org.kde.StatusNotifierWatcher.Error.InvalidItem".as_ptr(),
            c"Invalid registration or owner mismatch".as_ptr(),
        )
    }
}
fn input_string(params: P, i: usize) -> Option<String> {
    // GIO owns the borrowed parameters. Obtain an independent reference to the child.
    unsafe {
        #[link(name = "glib-2.0")]
        unsafe extern "C" {
            fn g_variant_ref(v: P) -> P;
        }
        Variant::new(g_variant_ref(params))?.child(i)?.string()
    }
}
unsafe extern "C" fn method(
    bus: P,
    sender: S,
    _path: S,
    _iface: S,
    method: S,
    params: P,
    inv: P,
    data: P,
) {
    let state = unsafe { &*data.cast::<Shared>() };
    let sender = text(sender);
    let method = text(method);
    let Some(value) = input_string(params, 0) else {
        reject(inv);
        return;
    };
    if !state.lock().is_ok_and(|v| v.owned && !v.closed) {
        reject(inv);
        return;
    }
    if method == "RegisterStatusNotifierHost" {
        if owner(bus, &value).as_deref() != Some(sender.as_str()) {
            reject(inv);
            return;
        }
        unsafe { g_dbus_method_invocation_return_value(inv, NIL) };
        return;
    }
    if method != "RegisterStatusNotifierItem" {
        reject(inv);
        return;
    }
    let Some((service, path)) = target(&value, &sender) else {
        reject(inv);
        return;
    };
    if owner(bus, &service).as_deref() != Some(sender.as_str()) {
        reject(inv);
        return;
    }
    let key = service + &path;
    let mut inserted = false;
    if let Ok(mut s) = state.lock() {
        if !s.items.contains_key(&key) {
            if s.items.len() >= 32 {
                reject(inv);
                return;
            }
            s.serial = s.serial.wrapping_add(1);
            let serial = s.serial;
            s.items.insert(
                key.clone(),
                Item {
                    key: key.clone(),
                    owner: sender,
                    path,
                    title: "Tray item".into(),
                    passive: false,
                    menu_only: false,
                    serial,
                },
            );
            inserted = true;
        }
    } else {
        reject(inv);
        return;
    }
    unsafe { g_dbus_method_invocation_return_value(inv, NIL) };
    if inserted {
        emit(bus, "StatusNotifierItemRegistered", Some(&key));
        properties_changed(bus, state);
        fetch(bus, state, &key);
    }
}
unsafe extern "C" fn property(
    _bus: P,
    _sender: S,
    _path: S,
    _iface: S,
    name: S,
    _error: *mut P,
    data: P,
) -> P {
    let shared = unsafe { &*data.cast::<Shared>() };
    let Ok(s) = shared.lock() else { return NIL };
    unsafe {
        match text(name).as_str() {
            "RegisteredStatusNotifierItems" => strv(&s.items.keys().cloned().collect::<Vec<_>>()),
            "IsStatusNotifierHostRegistered" => g_variant_new_boolean(s.owned as i32),
            "ProtocolVersion" => g_variant_new_int32(0),
            _ => NIL,
        }
    }
}
struct Fetch {
    state: Shared,
    key: String,
    serial: u64,
}
fn fetch(bus: P, state: &Shared, key: &str) {
    let item = {
        let Ok(mut s) = state.lock() else { return };
        if s.closed || s.pending.contains(key) {
            return;
        }
        let Some(i) = s.items.get(key).cloned() else {
            return;
        };
        s.pending.insert(key.into());
        i
    };
    let args = tuple(&[string_variant(ITEM)]);
    let req = Box::new(Fetch {
        state: state.clone(),
        key: key.into(),
        serial: item.serial,
    });
    unsafe {
        g_dbus_connection_call(
            bus,
            c(&item.owner).as_ptr(),
            c(&item.path).as_ptr(),
            c"org.freedesktop.DBus.Properties".as_ptr(),
            c"GetAll".as_ptr(),
            args,
            NIL,
            1,
            1000,
            NIL,
            Some(fetched),
            Box::into_raw(req).cast(),
        )
    }
}
unsafe extern "C" fn fetched(bus: P, result: P, data: P) {
    let f = unsafe { Box::from_raw(data.cast::<Fetch>()) };
    let reply =
        Variant::new(unsafe { g_dbus_connection_call_finish(bus, result, ptr::null_mut()) });
    let Ok(mut s) = f.state.lock() else { return };
    s.pending.remove(&f.key);
    if s.closed {
        return;
    }
    let Some(i) = s.items.get_mut(&f.key).filter(|i| i.serial == f.serial) else {
        return;
    };
    let Some(props) = reply.and_then(|v| v.child(0)) else {
        return;
    };
    let title = props
        .lookup("Title")
        .and_then(|v| v.string())
        .filter(|v| !v.trim().is_empty())
        .or_else(|| props.lookup("Id").and_then(|v| v.string()))
        .unwrap_or_else(|| "Tray item".into());
    i.title = title
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .chars()
        .take(60)
        .collect();
    i.passive = props.lookup("Status").and_then(|v| v.string()).as_deref() == Some("Passive");
    i.menu_only = props
        .lookup("ItemIsMenu")
        .and_then(|v| v.boolean())
        .unwrap_or(false);
}
unsafe extern "C" fn changed(bus: P, sender: S, path: S, iface: S, _signal: S, params: P, data: P) {
    let state = unsafe { &*data.cast::<Shared>() };
    let iface = text(iface);
    if iface == "org.freedesktop.DBus" {
        let (Some(name), Some(old), Some(new)) = (
            input_string(params, 0),
            input_string(params, 1),
            input_string(params, 2),
        ) else {
            return;
        };
        if old.is_empty() || old == new {
            return;
        }
        let removed = {
            let Ok(mut s) = state.lock() else { return };
            let keys: Vec<_> = s
                .items
                .iter()
                .filter(|(k, v)| v.owner == name || k.split('/').next() == Some(&name))
                .map(|(k, _)| k.clone())
                .collect();
            for key in &keys {
                s.items.remove(key);
                s.pending.remove(key);
            }
            keys
        };
        if !removed.is_empty() {
            for key in removed {
                emit(bus, "StatusNotifierItemUnregistered", Some(&key));
            }
            properties_changed(bus, state);
        }
    } else if iface == ITEM {
        let (sender, path) = (text(sender), text(path));
        let keys = state
            .lock()
            .map(|s| {
                s.items
                    .iter()
                    .filter(|(_, i)| i.owner == sender && i.path == path)
                    .map(|(k, _)| k.clone())
                    .collect::<Vec<_>>()
            })
            .unwrap_or_default();
        for key in keys {
            fetch(bus, state, &key)
        }
    }
}
pub struct Tray {
    bus: P,
    registration: u32,
    subscriptions: Vec<u32>,
    state: Shared,
    info: P,
    _vtable: Box<Vtable>,
}
impl Tray {
    pub fn new() -> Option<Self> {
        unsafe {
            let bus = g_bus_get_sync(2, NIL, ptr::null_mut());
            if bus.is_null() {
                return None;
            }
            let info = g_dbus_node_info_new_for_xml(c(XML).as_ptr(), ptr::null_mut());
            if info.is_null() {
                g_object_unref(bus);
                return None;
            }
            let state = Arc::new(Mutex::new(State::default()));
            let vtable = Box::new(Vtable {
                method,
                property,
                set: NIL,
                pad: [NIL; 8],
            });
            let registration = g_dbus_connection_register_object(
                bus,
                c(PATH).as_ptr(),
                g_dbus_node_info_lookup_interface(info, c(NAME).as_ptr()),
                &*vtable,
                ctx(&state),
                Some(free_shared),
                ptr::null_mut(),
            );
            if registration == 0 {
                g_dbus_node_info_unref(info);
                g_object_unref(bus);
                return None;
            }
            let mut tray = Self {
                bus,
                registration,
                subscriptions: vec![],
                state,
                info,
                _vtable: vtable,
            };
            let reply = daemon(
                bus,
                "RequestName",
                tuple(&[string_variant(NAME), g_variant_new_uint32(4)]),
            );
            let owned = reply.and_then(|v| v.child(0)).and_then(|v| v.uint()) == Some(1);
            if !owned {
                return None;
            }
            if let Ok(mut s) = tray.state.lock() {
                s.owned = true
            }
            tray.subscriptions.push(g_dbus_connection_signal_subscribe(
                bus,
                c"org.freedesktop.DBus".as_ptr(),
                c"org.freedesktop.DBus".as_ptr(),
                c"NameOwnerChanged".as_ptr(),
                c"/org/freedesktop/DBus".as_ptr(),
                ptr::null(),
                0,
                changed,
                ctx(&tray.state),
                Some(free_shared),
            ));
            tray.subscriptions.push(g_dbus_connection_signal_subscribe(
                bus,
                ptr::null(),
                c(ITEM).as_ptr(),
                ptr::null(),
                ptr::null(),
                ptr::null(),
                0,
                changed,
                ctx(&tray.state),
                Some(free_shared),
            ));
            emit(bus, "StatusNotifierHostRegistered", None);
            Some(tray)
        }
    }
    pub fn items(&self) -> Vec<Item> {
        self.state
            .lock()
            .map(|s| s.items.values().filter(|i| !i.passive).cloned().collect())
            .unwrap_or_default()
    }
}
impl Drop for Tray {
    fn drop(&mut self) {
        unsafe {
            let owned = self
                .state
                .lock()
                .map(|mut s| {
                    s.closed = true;
                    s.owned
                })
                .unwrap_or(false);
            for id in self.subscriptions.drain(..) {
                g_dbus_connection_signal_unsubscribe(self.bus, id)
            }
            g_dbus_connection_unregister_object(self.bus, self.registration);
            if owned {
                let _ = daemon(self.bus, "ReleaseName", tuple(&[string_variant(NAME)]));
            }
            g_dbus_node_info_unref(self.info);
            g_object_unref(self.bus);
        }
    }
}
pub fn activate(item: &Item, context: bool) {
    unsafe {
        if !valid_name(&item.owner) || !item.owner.starts_with(':') || !valid_path(&item.path) {
            return;
        }
        let bus = g_bus_get_sync(2, NIL, ptr::null_mut());
        if bus.is_null() {
            return;
        }
        g_dbus_connection_call(
            bus,
            c(&item.owner).as_ptr(),
            c(&item.path).as_ptr(),
            c(ITEM).as_ptr(),
            c(if context || item.menu_only {
                "ContextMenu"
            } else {
                "Activate"
            })
            .as_ptr(),
            tuple(&[g_variant_new_int32(0), g_variant_new_int32(0)]),
            NIL,
            1,
            1000,
            NIL,
            None,
            NIL,
        );
        g_object_unref(bus)
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn targets() {
        assert_eq!(
            target("/Item", ":1.4"),
            Some((":1.4".into(), "/Item".into()))
        );
        assert_eq!(
            target("org.test.App", ":1.4"),
            Some(("org.test.App".into(), "/StatusNotifierItem".into()))
        );
        assert!(target("bad name", ":1.4").is_none());
        assert!(target("/bad-path", ":1.4").is_none());
    }
}
