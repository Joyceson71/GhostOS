"""Minimal KDE StatusNotifier watcher and host, using only the session bus.

Named icons, bounded ARGB pixmaps, item titles, activation and owner cleanup.
DBusMenu rendering uses the optional GTK libdbusmenu binding. No arbitrary icon paths.
"""
import re
from gi.repository import Gio, GLib

NAME="org.kde.StatusNotifierWatcher"
PATH="/StatusNotifierWatcher"
ITEM="org.kde.StatusNotifierItem"
XML="""<node><interface name="org.kde.StatusNotifierWatcher">
<method name="RegisterStatusNotifierItem"><arg type="s" direction="in"/></method>
<method name="RegisterStatusNotifierHost"><arg type="s" direction="in"/></method>
<property name="RegisteredStatusNotifierItems" type="as" access="read"/>
<property name="IsStatusNotifierHostRegistered" type="b" access="read"/>
<property name="ProtocolVersion" type="i" access="read"/>
<signal name="StatusNotifierItemRegistered"><arg type="s"/></signal>
<signal name="StatusNotifierItemUnregistered"><arg type="s"/></signal>
<signal name="StatusNotifierHostRegistered"/>
<signal name="StatusNotifierHostUnregistered"/>
</interface></node>"""

def item_target(value,sender):
    if not isinstance(value,str) or not 0<len(value)<=255:raise ValueError("Invalid item address")
    if value.startswith("/"):service,path=sender,value
    else:
        service,sep,tail=value.partition("/")
        path="/"+tail if sep else "/StatusNotifierItem"
    if not Gio.dbus_is_name(service) or not GLib.Variant.is_object_path(path):
        raise ValueError("Invalid item address")
    return service,path

def icon_pixmap(rows):
    """Select a small, valid SNI ARGB network-byte-order pixmap, convert to RGBA."""
    candidates=[]
    if not isinstance(rows,(list,tuple)):return None
    for row in rows[:16]:
        if not isinstance(row,(list,tuple)) or len(row)!=3:continue
        width,height,data=row
        if type(width) is not int or type(height) is not int or not 1<=width<=128 or not 1<=height<=128:continue
        if not isinstance(data,(bytes,list,tuple)) or len(data)!=width*height*4:continue
        try:raw=bytes(data)
        except (ValueError,TypeError):continue
        candidates.append((width,height,raw))
    if not candidates:return None
    w,h,argb=min(candidates,key=lambda p:abs(max(p[:2])-24))
    rgba=bytearray(len(argb))
    rgba[0::4]=argb[1::4];rgba[1::4]=argb[2::4];rgba[2::4]=argb[3::4];rgba[3::4]=argb[0::4]
    return w,h,bytes(rgba)

class Tray:
    def __init__(self,changed):
        self.changed=changed;self.items={};self.pending=set();self.hosts={};self.owned=False;self.closed=False
        self.bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
        self.reg=self.bus.register_object(PATH,Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0],self.method,self.prop,None)
        self.sub=self.bus.signal_subscribe("org.freedesktop.DBus","org.freedesktop.DBus","NameOwnerChanged",
            "/org/freedesktop/DBus",None,Gio.DBusSignalFlags.NONE,self.owner_changed)
        self.signal_sub=self.bus.signal_subscribe(None,ITEM,None,None,None,Gio.DBusSignalFlags.NONE,self.item_changed)
        try:
            reply=self.bus.call_sync("org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus","RequestName",
                GLib.Variant("(su)",(NAME,4)),GLib.VariantType.new("(u)"),Gio.DBusCallFlags.NONE,500,None)
            self.owned=reply.unpack()[0] in (1,4)
        except GLib.Error:pass
        self.timer=GLib.timeout_add_seconds(5,self.refresh)
        if self.owned:self.emit("StatusNotifierHostRegistered")
    def prop(self,connection,sender,path,interface,name):
        if name=="RegisteredStatusNotifierItems":return GLib.Variant("as",sorted(self.items))
        if name=="IsStatusNotifierHostRegistered":return GLib.Variant("b",self.owned)
        if name=="ProtocolVersion":return GLib.Variant("i",0)
    def emit(self,signal,key=None):
        self.bus.emit_signal(None,PATH,NAME,signal,GLib.Variant("(s)",(key,)) if key is not None else None)
    def properties(self):
        self.bus.emit_signal(None,PATH,"org.freedesktop.DBus.Properties","PropertiesChanged",
            GLib.Variant("(sa{sv}as)",(NAME,{"RegisteredStatusNotifierItems":GLib.Variant("as",sorted(self.items))},[])))
    def owner(self,service):
        if service.startswith(":"):return service
        reply=self.bus.call_sync("org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus","GetNameOwner",
            GLib.Variant("(s)",(service,)),GLib.VariantType.new("(s)"),Gio.DBusCallFlags.NONE,500,None)
        return reply.unpack()[0]
    def method(self,conn,sender,path,interface,method,parameters,invocation):
        try:
            if not self.owned:raise ValueError("Watcher not owned")
            value=parameters.unpack()[0]
            if method=="RegisterStatusNotifierHost":
                if not Gio.dbus_is_name(value) or self.owner(value)!=sender:raise ValueError("Host owner mismatch")
                invocation.return_value(None);return
            if method!="RegisterStatusNotifierItem":raise ValueError("Unknown method")
            service,path=item_target(value,sender)
            if self.owner(service)!=sender:raise ValueError("Item owner mismatch")
            key=service+path
            if key not in self.items:
                if len(self.items)>=32:raise ValueError("Tray capacity reached")
                self.items[key]={"owner":sender,"service":service,"path":path,"title":"Tray item","icon":"","status":"Active"}
                self.emit("StatusNotifierItemRegistered",key);self.properties()
                self.fetch(key)
            invocation.return_value(None);self.changed()
        except (ValueError,GLib.Error,TypeError) as exc:
            invocation.return_dbus_error("org.kde.StatusNotifierWatcher.Error.InvalidItem",str(exc)[:160])
    def owner_changed(self,conn,sender,path,interface,signal,parameters):
        name,old,new=parameters.unpack()
        removed=[k for k,v in self.items.items() if old and (v["service"]==name or v["owner"]==name) and old!=new]
        for key in removed:
            self.items.pop(key);self.pending.discard(key);self.emit("StatusNotifierItemUnregistered",key)
        if removed:self.properties();self.changed()
    def item_changed(self,conn,sender,path,interface,signal,parameters):
        for key,item in list(self.items.items()):
            if item["owner"]==sender and item["path"]==path:self.fetch(key)
    def fetch(self,key):
        if key in self.pending or key not in self.items or self.closed:return
        item=self.items[key];self.pending.add(key)
        def done(conn,result,*_):
            self.pending.discard(key)
            if self.closed or self.items.get(key) is not item:return
            try:props=conn.call_finish(result).unpack()[0]
            except GLib.Error:return
            title=props.get("Title") or props.get("Id") or "Tray item"
            icon=props.get("IconName","")
            item["title"]=" ".join(title.split())[:60] if isinstance(title,str) else "Tray item"
            item["icon"]=icon if isinstance(icon,str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,100}",icon) else ""
            status=props.get("Status","Active");item["status"]=status if status in ("Active","Passive","NeedsAttention") else "Active"
            item["menu_only"]=props.get("ItemIsMenu") is True
            path=props.get("Menu")
            item["menu"]=path if isinstance(path,str) and path!="/" and GLib.Variant.is_object_path(path) else ""
            item["pixmap"]=icon_pixmap(props.get("IconPixmap",[]))
            self.changed()
        self.bus.call(item["owner"],item["path"],"org.freedesktop.DBus.Properties","GetAll",
            GLib.Variant("(s)",(ITEM,)),GLib.VariantType.new("(a{sv})"),Gio.DBusCallFlags.NO_AUTO_START,1000,None,done)
    def refresh(self):
        if self.closed:return False
        for key in list(self.items):self.fetch(key)
        return True
    def activate(self,key,context=False):
        item=self.items.get(key)
        if not item or self.closed:return
        method="ContextMenu" if context or item.get("menu_only") else "Activate"
        self.bus.call(item["owner"],item["path"],ITEM,method,GLib.Variant("(ii)",(0,0)),None,
            Gio.DBusCallFlags.NO_AUTO_START,1000,None,None)
    def close(self):
        if self.closed:return
        self.closed=True
        GLib.source_remove(self.timer);self.bus.signal_unsubscribe(self.sub);self.bus.signal_unsubscribe(self.signal_sub)
        self.bus.unregister_object(self.reg)
        if self.owned:
            try:self.bus.call_sync("org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus","ReleaseName",
                GLib.Variant("(s)",(NAME,)),None,Gio.DBusCallFlags.NONE,500,None)
            except GLib.Error:pass
