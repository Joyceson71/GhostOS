"""An explicit, session-scoped logind idle inhibitor. No sleep/shutdown blocking."""
import os
from gi.repository import Gio,GLib

class IdleLease:
    def __init__(self,bus,changed):
        self.bus=bus;self.changed=changed;self.fd=None;self.pending=False;self.closed=False
        self.error=False
    def toggle(self):
        if self.closed or self.pending:return
        if self.fd is not None:
            self.release();return
        self.pending=True;self.error=False;self.changed()
        self.bus.call_with_unix_fd_list("org.freedesktop.login1","/org/freedesktop/login1",
            "org.freedesktop.login1.Manager","Inhibit",
            GLib.Variant("(ssss)",("idle","GhostShell","User requested idle prevention","block")),
            GLib.VariantType.new("(h)"),Gio.DBusCallFlags.NO_AUTO_START,3000,None,None,self.done)
    def done(self,bus,result,*_):
        self.pending=False
        try:
            reply,fdlist=bus.call_with_unix_fd_list_finish(result)
            fd=fdlist.get(reply.unpack()[0])
            os.set_inheritable(fd,False)
            if self.closed:os.close(fd);return
            self.fd=fd
        except (OSError,GLib.Error,TypeError,AttributeError):self.error=True
        if not self.closed:self.changed()
    def release(self):
        if self.fd is not None:os.close(self.fd);self.fd=None
        self.error=False
        if not self.closed:self.changed()
    def close(self):
        self.closed=True;self.release()
