//! Minimal typed GLib/GIO variant helpers for the Rust tray.
use super::*;
#[link(name = "glib-2.0")]
unsafe extern "C" {
    pub fn g_variant_new_string(v: S) -> P;
    pub fn g_variant_new_uint32(v: u32) -> P;
    pub fn g_variant_new_int32(v: i32) -> P;
    pub fn g_variant_new_boolean(v: i32) -> P;
    pub fn g_variant_new_tuple(values: *const P, n: usize) -> P;
    pub fn g_variant_new_strv(values: *const S, n: isize) -> P;
    pub fn g_variant_new_variant(v: P) -> P;
    pub fn g_variant_new_dict_entry(key: P, value: P) -> P;
    pub fn g_variant_new_array(ty: P, values: *const P, n: usize) -> P;
    fn g_variant_get_child_value(v: P, i: usize) -> P;
    fn g_variant_n_children(v: P) -> usize;
    fn g_variant_get_type_string(v: P) -> S;
    fn g_variant_get_string(v: P, n: *mut usize) -> S;
    fn g_variant_get_uint32(v: P) -> u32;
    fn g_variant_get_boolean(v: P) -> i32;
    fn g_variant_lookup_value(v: P, key: S, ty: P) -> P;
    fn g_variant_unref(v: P);
    pub fn g_variant_is_object_path(v: S) -> i32;
}
#[link(name = "gio-2.0")]
unsafe extern "C" {
    pub fn g_dbus_is_name(v: S) -> i32;
    pub fn g_bus_get_sync(kind: i32, cancel: P, error: *mut P) -> P;
    pub fn g_dbus_connection_call_sync(
        bus: P,
        dest: S,
        path: S,
        iface: S,
        method: S,
        args: P,
        reply: P,
        flags: i32,
        timeout: i32,
        cancel: P,
        error: *mut P,
    ) -> P;
    pub fn g_dbus_connection_call(
        bus: P,
        dest: S,
        path: S,
        iface: S,
        method: S,
        args: P,
        reply: P,
        flags: i32,
        timeout: i32,
        cancel: P,
        callback: Option<unsafe extern "C" fn(P, P, P)>,
        data: P,
    );
    pub fn g_dbus_connection_call_finish(bus: P, result: P, error: *mut P) -> P;
}
pub fn text(s: S) -> String {
    if s.is_null() {
        String::new()
    } else {
        unsafe { CStr::from_ptr(s) }.to_string_lossy().into_owned()
    }
}
pub fn tuple(items: &[P]) -> P {
    unsafe { g_variant_new_tuple(items.as_ptr(), items.len()) }
}
pub fn string_variant(v: &str) -> P {
    unsafe { g_variant_new_string(c(v).as_ptr()) }
}
pub struct Variant(P);
impl Variant {
    pub fn new(v: P) -> Option<Self> {
        (!v.is_null()).then_some(Self(v))
    }
    pub fn kind(&self) -> String {
        unsafe { text(g_variant_get_type_string(self.0)) }
    }
    pub fn child(&self, i: usize) -> Option<Self> {
        unsafe {
            if i >= g_variant_n_children(self.0) {
                None
            } else {
                Self::new(g_variant_get_child_value(self.0, i))
            }
        }
    }
    pub fn string(&self) -> Option<String> {
        matches!(self.kind().as_str(), "s" | "o" | "g")
            .then(|| unsafe { text(g_variant_get_string(self.0, ptr::null_mut())) })
    }
    pub fn uint(&self) -> Option<u32> {
        (self.kind() == "u").then(|| unsafe { g_variant_get_uint32(self.0) })
    }
    pub fn boolean(&self) -> Option<bool> {
        (self.kind() == "b").then(|| unsafe { g_variant_get_boolean(self.0) != 0 })
    }
    pub fn lookup(&self, key: &str) -> Option<Self> {
        if self.kind() != "a{sv}" {
            return None;
        }
        unsafe { Self::new(g_variant_lookup_value(self.0, c(key).as_ptr(), NIL)) }
    }
}
impl Drop for Variant {
    fn drop(&mut self) {
        unsafe { g_variant_unref(self.0) }
    }
}
pub fn daemon(bus: P, method: &str, args: P) -> Option<Variant> {
    unsafe {
        Variant::new(g_dbus_connection_call_sync(
            bus,
            c"org.freedesktop.DBus".as_ptr(),
            c"/org/freedesktop/DBus".as_ptr(),
            c"org.freedesktop.DBus".as_ptr(),
            c(method).as_ptr(),
            args,
            NIL,
            0,
            500,
            NIL,
            ptr::null_mut(),
        ))
    }
}
pub fn valid_name(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 255
        && !s.contains('\0')
        && unsafe { g_dbus_is_name(c(s).as_ptr()) != 0 }
}
pub fn valid_path(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 255
        && !s.contains('\0')
        && unsafe { g_variant_is_object_path(c(s).as_ptr()) != 0 }
}
pub fn owner(bus: P, name: &str) -> Option<String> {
    if !valid_name(name) {
        return None;
    }
    if name.starts_with(':') {
        Some(name.into())
    } else {
        daemon(bus, "GetNameOwner", tuple(&[string_variant(name)]))?
            .child(0)?
            .string()
    }
}
pub fn strv(values: &[String]) -> P {
    let storage: Vec<_> = values.iter().map(|v| c(v)).collect();
    let args: Vec<_> = storage.iter().map(|v| v.as_ptr()).collect();
    unsafe { g_variant_new_strv(args.as_ptr(), args.len() as isize) }
}
