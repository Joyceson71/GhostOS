#!/usr/bin/env python3
"""Optional real Firefox headless DOM fixture, isolated profile and loopback only."""
import http.server
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading

ROOT=Path(__file__).resolve().parents[1]
SOURCE=(ROOT/"config/ghostos/luna-browser/page-tools.js").read_bytes()
HTML=b"""<!doctype html><title>Local fixture</title>
<h1>GhostOS documentation</h1><p>Port 8421</p>
<p hidden>HIDDEN_FIXTURE</p><div style="display:none">CSS_HIDDEN_FIXTURE</div>
<form><label>FORM_FIXTURE</label><input value="FORM_VALUE"></form>
<div contenteditable="true">EDITABLE_FIXTURE</div>
<a href="/guide">Guide</a><a href="/guide">Duplicate</a>
<a href="/logout">Logout</a><a href="/%64elete">Encoded action</a>
<a href="/guide?private=1">Query link</a><a href="https://example.invalid/">External</a>
<a href="/download" download>Download</a><a href="/ping" ping="/report">Ping</a>
<div style="height:2000px"></div><p>Footer fixture</p>
<script src="/page-tools.js"></script><script src="/test.js"></script>"""
TEST=b"""(() => {
  const failures=[];
  function check(value,name){if(!value)failures.push(name);}
  const first=pageTool({operation:"inspect"});
  check(first.status==="ok","inspect");
  check(first.text.includes("Port 8421"),"visible text");
  check(!/HIDDEN_FIXTURE|FORM_FIXTURE|FORM_VALUE|EDITABLE_FIXTURE/.test(first.text),"exclude hidden and editable");
  check(first.links.length===1&&first.links[0].label==="Guide","bounded safe links");
  const expected=location.href;
  check(pageTool({operation:"find",expected,query:"Port 8421"}).count===1,"find");
  check(pageTool({operation:"find",expected,query:"FORM_FIXTURE"}).count===0,"exclude form from find");
  check(pageTool({operation:"scroll",expected,direction:"bottom"}).status==="ok","scroll");
  check(pageTool({operation:"scroll",expected:"wrong",direction:"bottom"}).error,"stale page");
  const link=first.links[0];
  check(pageTool({operation:"follow",expected,target:link.url,label:link.label}).target===link.url,"follow recheck");
  document.querySelector("a").href="/other";
  check(pageTool({operation:"follow",expected,target:link.url,label:link.label}).error,"stale link");
  check(pageTool({operation:"execute",expected}).error,"arbitrary action rejected");
  fetch("/report",{method:"POST",body:JSON.stringify({failures})});
})();"""

def main():
    if not shutil.which("firefox"):raise SystemExit("Firefox required for optional live DOM fixture")
    done=threading.Event();report={}
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def do_GET(self):
            paths={"/":(HTML,"text/html"),"/page-tools.js":(SOURCE,"application/javascript"),"/test.js":(TEST,"application/javascript")}
            if self.path not in paths:self.send_error(404);return
            body,mime=paths[self.path];self.send_response(200);self.send_header("Content-Type",mime);self.end_headers();self.wfile.write(body)
        def do_POST(self):
            if self.path!="/report":self.send_error(404);return
            length=int(self.headers.get("Content-Length","0"))
            if not 0<length<=4096:self.send_error(400);return
            report.update(json.loads(self.rfile.read(length)));self.send_response(200);self.end_headers();done.set()
    with tempfile.TemporaryDirectory(prefix="luna-browser-test-") as tmp, http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        profile=Path(tmp)/"profile";profile.mkdir()
        (profile/"user.js").write_text('user_pref("browser.shell.checkDefaultBrowser", false);'+chr(10)+'user_pref("datareporting.healthreport.uploadEnabled", false);'+chr(10)+'user_pref("network.captive-portal-service.enabled", false);'+chr(10))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        proc=subprocess.Popen(["firefox","--headless","--no-remote","--profile",str(profile),f"http://127.0.0.1:{server.server_port}/"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            if not done.wait(20):raise AssertionError("Firefox DOM test timed out")
            assert report=={"failures":[]},report
            print("Firefox DOM fixture passed: inspection, hidden/forms, link filtering, search, scrolling, stale checks.")
        finally:
            proc.terminate()
            try:proc.wait(timeout=5)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
            server.shutdown()
if __name__=="__main__":main()
