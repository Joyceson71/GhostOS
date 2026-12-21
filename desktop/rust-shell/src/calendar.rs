//! Lazy native GTK calendar, owned by the monitor panel.
use super::*;
#[link(name = "gtk-3")]
unsafe extern "C" {
    fn gtk_calendar_new() -> P;
}
pub struct Calendar {
    pub button: P,
    state: Box<State>,
    handler: usize,
}
struct State {
    popup: P,
    trace: bool,
}
unsafe extern "C" fn open(button: P, data: P) {
    unsafe {
        let s = &mut *data.cast::<State>();
        if s.popup.is_null() {
            s.popup = gtk_popover_new(button);
            gtk_widget_set_name(s.popup, c"ghost-rust-popover".as_ptr());
            g_object_ref(s.popup);
            let calendar = gtk_calendar_new();
            atk_object_set_name(gtk_widget_get_accessible(calendar), c"Calendar".as_ptr());
            gtk_container_add(s.popup, calendar);
            gtk_widget_show_all(calendar);
            if s.trace {
                println!("RUST_CALENDAR_CREATED");
            }
        }
        gtk_popover_popup(s.popup);
        if s.trace {
            println!("RUST_CALENDAR_OPEN");
        }
    }
}
impl Calendar {
    pub fn new(trace: bool) -> Self {
        unsafe {
            let button = gtk_button_new_with_label(c"--:--".as_ptr());
            g_object_ref(button);
            atk_object_set_name(
                gtk_widget_get_accessible(button),
                c"Clock and calendar".as_ptr(),
            );
            gtk_widget_set_tooltip_text(button, c"Open calendar".as_ptr());
            let mut state = Box::new(State { popup: NIL, trace });
            let cb =
                std::mem::transmute::<unsafe extern "C" fn(P, P), unsafe extern "C" fn()>(open);
            let handler = g_signal_connect_data(
                button,
                c"clicked".as_ptr(),
                cb,
                (&mut *state as *mut State).cast(),
                None,
                0,
            );
            Self {
                button,
                state,
                handler,
            }
        }
    }
    pub fn set_time(&self, time: &str) {
        unsafe { gtk_button_set_label(self.button, c(time).as_ptr()) }
    }
}
impl Drop for Calendar {
    fn drop(&mut self) {
        unsafe {
            if g_signal_handler_is_connected(self.button, self.handler) != 0 {
                g_signal_handler_disconnect(self.button, self.handler)
            }
            if !self.state.popup.is_null() {
                gtk_widget_destroy(self.state.popup);
                g_object_unref(self.state.popup)
            }
            g_object_unref(self.button)
        }
    }
}
