"""Bounded, read-only PipeWire monitor with incremental graph updates."""
import json,os,selectors,subprocess,threading,time
from native_services import privacy

class Graph:
    def __init__(self):self.rows={};self.buffer="";self.decoder=json.JSONDecoder()
    def feed(self,text):
        self.buffer+=text
        if len(self.buffer)>4*1024*1024:raise ValueError("PipeWire frame too large")
        changed=False;decoded=False
        while self.buffer.strip():
            self.buffer=self.buffer.lstrip()
            try:rows,end=self.decoder.raw_decode(self.buffer)
            except ValueError:break
            self.buffer=self.buffer[end:];decoded=True
            if not isinstance(rows,list) or len(rows)>8192:raise ValueError("Invalid graph frame")
            for item in rows:
                if not isinstance(item,dict) or type(item.get("id")) is not int:raise ValueError("Invalid object")
                ident=item["id"]
                if item.get("info") is None:
                    if ident in self.rows:del self.rows[ident];changed=True
                    continue
                kind=item.get("type")
                if kind not in ("PipeWire:Interface:Node","PipeWire:Interface:Port","PipeWire:Interface:Link"):continue
                info=item.get("info")
                if not isinstance(info,dict):raise ValueError("Invalid info")
                props=info.get("props") or {}
                if not isinstance(props,dict):raise ValueError("Invalid props")
                # Keep only fields needed by privacy classification; discard metadata and content.
                kept={k:info[k] for k in ("state","output-node-id","input-node-id","output-port-id") if k in info}
                kept["props"]={k:props[k] for k in ("media.class","port.monitor") if k in props}
                row={"id":ident,"type":kind,"info":kept}
                if self.rows.get(ident)!=row:self.rows[ident]=row;changed=True
                if len(self.rows)>8192:raise ValueError("Graph object limit")
        if not self.buffer.strip():self.buffer=""
        return decoded,changed
    def state(self):return privacy(json.dumps(list(self.rows.values())))

class CaptureMonitor:
    def __init__(self,deliver):
        from gi.repository import GLib
        self.GL=GLib;self.deliver=deliver;self.stop=threading.Event()
        self.lock=threading.Lock();self.pending=False;self.latest=None;self.available=False
        self.wake_read,self.wake_write=os.pipe2(os.O_NONBLOCK|os.O_CLOEXEC)
        self.thread=threading.Thread(target=self.work,daemon=True);self.thread.start()
    def publish(self,data,available):
        with self.lock:
            self.latest=(data,available)
            if self.pending:return
            self.pending=True
        self.GL.idle_add(self.flush)
    def flush(self):
        with self.lock:
            data,available=self.latest;self.pending=False
        if not self.stop.is_set():
            self.available=available;self.deliver(data,available)
        return False
    def work(self):
        import codecs
        while not self.stop.is_set():
            p=None
            try:
                p=subprocess.Popen(["pw-dump","-m","-N"],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
                graph=Graph();decoder=codecs.getincrementaldecoder("utf-8")("strict")
                started=time.monotonic();received=False;last=object()
                with selectors.DefaultSelector() as selector:
                    selector.register(p.stdout,selectors.EVENT_READ,"graph")
                    selector.register(self.wake_read,selectors.EVENT_READ,"stop")
                    while not self.stop.is_set():
                        # Once initialized, sleep until the graph changes or close wakes us.
                        ready=selector.select(None if received else max(0,4-(time.monotonic()-started)))
                        if not ready:raise TimeoutError("No initial graph")
                        if self.stop.is_set() or any(k.data=="stop" for k,_ in ready):break
                        chunk=os.read(p.stdout.fileno(),65536)
                        if not chunk:break
                        decoded,changed=graph.feed(decoder.decode(chunk))
                        if decoded and (changed or not received):
                            value=graph.state()
                            if not received or value!=last:self.publish(value,True);last=value
                            received=True
            except (OSError,ValueError,UnicodeError,TimeoutError):pass
            finally:
                if p is not None:
                    if p.poll() is None:
                        p.terminate()
                        try:p.wait(timeout=1)
                        except subprocess.TimeoutExpired:p.kill();p.wait()
                    if p.stdout:p.stdout.close()
                self.publish(None,False)
            self.stop.wait(30)
    def close(self):
        if self.stop.is_set():return
        self.stop.set()
        try:os.write(self.wake_write,b"x")
        except OSError:pass
        self.thread.join(timeout=3)
        if not self.thread.is_alive():
            os.close(self.wake_read);os.close(self.wake_write)
