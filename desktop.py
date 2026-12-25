"""K Music as a Windows program: the same app.py, in its own window and only reachable from this PC."""
import ctypes, hashlib, json, logging, os, re, subprocess, sys, tempfile, threading, traceback, urllib.request
from ctypes import wintypes
from logging.handlers import RotatingFileHandler

HERE = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
DATA = os.environ['KMUSIC_DATA'] = os.environ.get('KMUSIC_DATA') or os.path.join(os.environ['LOCALAPPDATA'], 'Klydo', 'K Music')
PORT = int(os.environ.get('KMUSIC_PORT', 47815))  # fixed: lists and favourites belong to this address
SITE = f'http://127.0.0.1:{PORT}'
RELEASES = 'https://github.com/Nova6301/k-music/releases'
ME = [sys.executable] if getattr(sys, 'frozen', False) else [sys.executable, os.path.abspath(__file__)]

if sys.stdout is None: sys.stdout = sys.stderr = open(os.devnull, 'w')  # a program without a console
os.makedirs(DATA, exist_ok=True)
os.environ['PATH'] = os.path.join(HERE, 'bin') + os.pathsep + os.environ.get('PATH', '')  # Deno, needed by yt-dlp
logging.getLogger('kmusic').addHandler(RotatingFileHandler(os.path.join(DATA, 'log.txt'), maxBytes=200_000, backupCount=1, encoding='utf-8', delay=True))
try:
    import truststore; truststore.inject_into_ssl()  # certificates from Windows, so antivirus proxies work
except Exception: pass

import app as music, discord, oldlists
from flask import abort, jsonify, request

window, update, size, presence, keys = None, {}, [1320, 860], None, None
number = lambda v: tuple(int(x) for x in v.split('.'))


@music.app.before_request
def only_here():
    # other websites must not be able to use this address
    if request.host != f'127.0.0.1:{PORT}': abort(403)
    if request.method == 'POST' and (request.mimetype not in ('application/json', 'audio/wav') or request.headers.get('Origin', SITE) != SITE): abort(403)


@music.app.after_request
def rules(r):
    r.headers['X-Content-Type-Options'] = 'nosniff'; r.headers['X-Frame-Options'] = 'DENY'; r.headers['Referrer-Policy'] = 'no-referrer'
    return r


# ---------- updates ----------
class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None


def newest():
    """The newest release from GitHub's release page, with the checksum of its setup file"""
    try: urllib.request.build_opener(Stay).open(urllib.request.Request(RELEASES + '/latest', method='HEAD'), timeout=10); return None
    except urllib.error.HTTPError as e: m = re.search(r'/tag/v(\d+\.\d+\.\d+)$', e.headers.get('Location') or '')
    if not m or number(m[1]) <= number(music.VERSION): return None
    base = f'{RELEASES}/download/v{m[1]}/'
    with urllib.request.urlopen(base + 'SHA256SUMS.txt', timeout=10) as r: s = re.search(r'^([0-9a-f]{64}) +\*?K-Music-Setup\.exe$', r.read(4096).decode(), re.M)
    return {'version': m[1], 'url': base + 'K-Music-Setup.exe', 'sha': s[1]} if s else None


def version():
    try: update.clear(); update.update(newest() or {})
    except Exception: pass
    return jsonify({'version': music.VERSION, 'newer': update.get('version'), 'desktop': True})


@music.app.route('/api/update', methods=['POST'])
def install_update():
    if not update: return jsonify({'success': False})
    try:
        file = os.path.join(tempfile.mkdtemp(prefix='KMusicUpdate_'), 'K-Music-Setup.exe'); h = hashlib.sha256()
        with urllib.request.urlopen(update['url'], timeout=30) as r, open(file, 'wb') as f:
            while part := r.read(1 << 18): f.write(part); h.update(part)
        if h.hexdigest() != update['sha']: os.remove(file); return jsonify({'success': False, 'error': 'İndirilen dosya doğrulanamadı'})
        subprocess.Popen([file, '/SILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/RELAUNCH=1', '/DIR=' + os.path.dirname(sys.executable)])
        threading.Timer(1.2, lambda: window and window.destroy()).start(); return jsonify({'success': True})
    except OSError as e:
        return jsonify({'success': False, 'error': 'Antivirüs programı güncellemeyi engelledi' if getattr(e, 'winerror', 0) in (225, 226) else 'Güncelleme yapılamadı'})


# ---------- the window ----------
@music.app.route('/api/show', methods=['POST'])
def show():
    if window: window.restore(); window.show()
    return jsonify({'success': True})


state = {'mode': 'normal'}
@music.app.route('/api/window', methods=['POST'])
def window_mode():
    mode, old = (request.json or {}).get('mode'), state['mode']
    if window and mode in ('normal', 'mini', 'full') and mode != old:
        state['mode'] = mode
        if old == 'normal' and mode == 'mini': size[:] = [window.width, window.height]
        if (mode == 'full') != (old == 'full'): window.toggle_fullscreen()
        if mode == 'mini': window.resize(430, 190); window.on_top = True
        elif old == 'mini': window.on_top = False; window.resize(*size)
    return jsonify({'success': True})


# ---------- Discord, shortcuts, the older program ----------
@music.app.route('/api/discord', methods=['POST'])
def tell():
    global presence
    s = request.json or {}
    if music.SETTINGS['discord'] and s.get('title') or presence:
        presence = presence or discord.Presence(); presence.show(s if music.SETTINGS['discord'] and s.get('title') else None)
    return jsonify({'success': True})


class Keys(threading.Thread):
    """Ctrl+Alt+Space, right and left, wherever the user is; Windows itself passes them on, nothing is listened to"""
    def __init__(self): super().__init__(daemon=True); self.on = False; self.start()

    def run(self):
        u, k = ctypes.windll.user32, ctypes.windll.kernel32; self.tid = k.GetCurrentThreadId(); m = wintypes.MSG(); u.PeekMessageW(ctypes.byref(m), None, 0, 0, 0); self.apply()
        while u.GetMessageW(ctypes.byref(m), None, 0, 0) > 0:
            if m.message == 0x0312 and window: window.evaluate_js('kmusic.' + ('toggle', 'next', 'prev')[m.wParam - 1] + '()')
            if m.message == 0x8001: self.apply()

    def apply(self):
        u, want = ctypes.windll.user32, music.SETTINGS['hotkeys']
        if want != self.on:
            for i, code in enumerate((0x20, 0x27, 0x25), 1): u.RegisterHotKey(None, i, 0x4003, code) if want else u.UnregisterHotKey(None, i)
            self.on = want

    def ask(self): ctypes.windll.user32.PostThreadMessageW(self.tid, 0x8001, 0, 0)


def settings_changed():
    if keys: keys.ask()
    if presence and not music.SETTINGS['discord']: presence.show(None)
music.changed.append(settings_changed)


@music.app.route('/api/old', methods=['POST'])
def old_lists():
    out = os.path.join(DATA, 'old.json')
    try:
        code = subprocess.run([*ME, '--old', out], timeout=60, creationflags=0x08000000).returncode
        if code == 2: return jsonify({'success': False, 'error': 'Önce eski KMusic’i kapat'})
        with open(out, encoding='utf-8') as f: raw = json.load(f)
        os.remove(out)
        if not any(k.startswith('k_library') for k in raw): return jsonify({'success': False, 'error': 'Eski programda liste bulunamadı'})
        return jsonify({'success': True, **oldlists.lists(raw, music.SONGS, music.local_name)})
    except (OSError, ValueError, subprocess.SubprocessError) as e: music.log.error('old lists: %r', e); return jsonify({'success': False, 'error': 'Eski listeler okunamadı'})


settings_of = music.app.view_functions['api_settings']
def settings():
    r = settings_of(); return jsonify({**r.get_json(), 'old': oldlists.there()})


def check():
    """Used by the setup and by the tests: does this version open at all, with everything it needs?"""
    c = music.app.test_client(); ok = c.get('/', base_url=SITE).status_code == 200 and c.get('/', base_url='http://evil.example').status_code == 403
    import shazamio, soundcard, spotify_scraper, webview, webview.platforms.edgechromium  # noqa: F401
    return ok and subprocess.run([os.path.join(HERE, 'bin', 'deno.exe'), '--version'], capture_output=True, creationflags=0x08000000).returncode == 0


def main():
    global window, keys
    if '--check' in sys.argv: return 0 if check() else 1
    if '--old' in sys.argv: return oldlists.read(sys.argv[sys.argv.index('--old') + 1])
    k = ctypes.WinDLL('kernel32', use_last_error=True); k.CreateMutexW(None, False, 'KlydoKMusic')
    if ctypes.get_last_error() == 183:  # already open: bring it to the front
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
        try: urllib.request.urlopen(urllib.request.Request(SITE + '/api/show', b'{}', {'Content-Type': 'application/json'}), timeout=5).close()
        except OSError: pass
        return 0
    import webview
    from waitress import create_server
    music.app.view_functions['api_version'] = version; music.app.view_functions['api_settings'] = settings
    try: server = create_server(music.app, host='127.0.0.1', port=PORT, threads=16)
    except OSError: ctypes.windll.user32.MessageBoxW(None, f'{PORT} numaralı bağlantı noktasını başka bir program kullanıyor. O programı kapatıp yeniden dene.', 'K Music', 0x10); return 1
    threading.Thread(target=server.run, daemon=True).start()
    webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER'] = True
    s = webview.screens[0] if webview.screens else None
    if s: size[:] = [min(1500, max(1100, int(s.width * .78))), min(960, max(700, int(s.height * .82)))]
    away = {'x': -4000, 'y': 100, 'focus': False} if '--away' in sys.argv else {}  # for the tests: a real window nobody sees
    window = webview.create_window('K Music', SITE, width=size[0], height=size[1], min_size=(380, 160), background_color='#131013', text_select=False, **away)
    if not away: window.events.shown += lambda: globals().update(keys=Keys())
    webview.start(private_mode=False, storage_path=os.path.join(DATA, 'window'), gui='edgechromium', icon=os.path.join(HERE, 'assets', 'icon.ico'))
    return 0


if __name__ == '__main__':
    try: code = main()
    except Exception:
        with open(os.path.join(DATA, 'error.txt'), 'w', encoding='utf-8') as f: f.write(traceback.format_exc())
        code = 1
    os._exit(code)
