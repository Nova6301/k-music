"""Copies playlists out of the older KMusic program. Its lists live in the storage of its own web view, which only opens for the same address;
so a copy of that storage is opened in a hidden window, read once and thrown away. The older program and its files are not changed."""
import json, os, shutil, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

OLD = os.environ.get('KMUSIC_OLD') or os.path.join(os.environ.get('LOCALAPPDATA', ''), 'KMusic')
PAGE = b'<script>const o={};for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i);if(k.startsWith("k_"))o[k]=localStorage.getItem(k)}fetch("/",{method:"POST",body:JSON.stringify(o)})</script>'
there = lambda: os.path.isdir(os.path.join(OLD, 'webview'))


def read(out):
    """Runs as a process of its own: one program can only use one web view storage"""
    import webview
    tmp = tempfile.mkdtemp(prefix='KMusicOld_'); copy = os.path.join(tmp, 'w'); got = {}

    def take(a, b):
        try: shutil.copy2(a, b)
        except OSError: pass
    shutil.copytree(os.path.join(OLD, 'webview'), copy, copy_function=take, ignore=shutil.ignore_patterns('Cache', 'Code Cache', 'GPUCache', 'LOCK', 'lockfile', '*.pma', 'Crashpad'))

    class Page(BaseHTTPRequestHandler):
        def do_GET(self): self.send_response(200); self.send_header('Content-Type', 'text/html'); self.end_headers(); self.wfile.write(PAGE if self.path == '/' else b'')
        def do_POST(self): got.update(json.loads(self.rfile.read(int(self.headers['Content-Length'])))); self.send_response(204); self.end_headers(); threading.Timer(.3, win.destroy).start()
        def log_message(self, *a): pass
    try: server = HTTPServer(('127.0.0.1', 5000), Page)
    except OSError: return 2
    threading.Thread(target=server.serve_forever, daemon=True).start(); win = webview.create_window('K Music', 'http://127.0.0.1:5000/', hidden=True); threading.Timer(25, win.destroy).start()
    webview.start(private_mode=False, storage_path=copy, gui='edgechromium')
    with open(out, 'w', encoding='utf-8') as f: json.dump(got, f)
    shutil.rmtree(tmp, ignore_errors=True); return 0


def lists(raw, songs, local_name):
    """The stored texts as lists; downloaded songs are copied over"""
    def value(k):
        try: return json.loads(raw.get(k) or '')
        except ValueError: return None
    out = {}
    for k in raw:
        lib = value(k) if k.startswith('k_library') else None
        for n, l in (lib or {}).items() if isinstance(lib, dict) else ():
            if isinstance(l, list): out.setdefault(str(n)[:40], []).extend(t for t in l if isinstance(t, dict) and t.get('title'))
    kept = []
    for t in out.get('downloads', []):
        name = t.get('local_filename')
        if not local_name(name): continue
        a, b = os.path.join(OLD, 'k_cache', name), os.path.join(songs, name)
        try:
            if not os.path.exists(b): shutil.copyfile(a, b)
            kept.append({**t, 'url': 'local', 'original_url': t.get('original_url') or f"https://www.youtube.com/watch?v={name[:11]}"})
        except OSError: pass
    out['downloads'] = kept; pick = lambda k: [x for x in value(k) or [] if isinstance(x, dict)]
    return {'lists': out, 'follows': pick('k_followed') + [{'name': x} for x in value('k_followed') or [] if isinstance(x, str)], 'heard': [t for t in pick('k_played_history') if t.get('url')]}
