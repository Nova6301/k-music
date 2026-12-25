"""K Music as a Windows program: the same app.py, in its own window and only reachable from this PC."""
import ctypes, hashlib, os, re, subprocess, sys, tempfile, threading, traceback, urllib.request

HERE = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
DATA = os.environ.get('KMUSIC_DATA') or os.path.join(os.environ['LOCALAPPDATA'], 'Klydo', 'K Music')
PORT = int(os.environ.get('KMUSIC_PORT', 47815))  # fixed: lists and favourites belong to this address
SITE = f'http://127.0.0.1:{PORT}'
RELEASES = 'https://github.com/Nova6301/k-music/releases'

if sys.stdout is None: sys.stdout = sys.stderr = open(os.devnull, 'w')  # a program without a console
os.makedirs(DATA, exist_ok=True)
os.environ['KMUSIC_CACHE'] = os.path.join(DATA, 'songs')
os.environ['PATH'] = os.path.join(HERE, 'bin') + os.pathsep + os.environ.get('PATH', '')  # Deno, needed by yt-dlp
try:
    import truststore; truststore.inject_into_ssl()  # certificates from Windows, so antivirus proxies work
except Exception: pass

import app as music
from flask import abort, jsonify, request

window, update = None, {}
number = lambda v: tuple(int(x) for x in v.split('.'))


@music.app.before_request
def only_here():
    # other websites must not be able to use this address
    if request.host != f'127.0.0.1:{PORT}': abort(403)
    if request.method == 'POST' and (not request.is_json or request.headers.get('Origin', SITE) != SITE): abort(403)


@music.app.after_request
def rules(r):
    r.headers['X-Content-Type-Options'] = 'nosniff'; r.headers['X-Frame-Options'] = 'DENY'; r.headers['Referrer-Policy'] = 'no-referrer'
    return r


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
    return jsonify({'version': music.VERSION, 'newer': update.get('version')})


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


@music.app.route('/api/show', methods=['POST'])
def show():
    if window: window.restore(); window.show()
    return jsonify({'success': True})


def check():
    """Used by the setup and by the tests: does this version open at all?"""
    c = music.app.test_client(); ok = c.get('/', base_url=SITE).status_code == 200 and c.get('/', base_url='http://evil.example').status_code == 403
    import webview, webview.platforms.edgechromium  # noqa: F401
    return ok and subprocess.run([os.path.join(HERE, 'bin', 'deno.exe'), '--version'], capture_output=True, creationflags=0x08000000).returncode == 0


def main():
    global window
    if '--check' in sys.argv: return 0 if check() else 1
    k = ctypes.WinDLL('kernel32', use_last_error=True); k.CreateMutexW(None, False, 'KlydoKMusic')
    if ctypes.get_last_error() == 183:  # already open: bring it to the front
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
        try: urllib.request.urlopen(urllib.request.Request(SITE + '/api/show', b'{}', {'Content-Type': 'application/json'}), timeout=5).close()
        except OSError: pass
        return 0
    import webview
    from waitress import create_server
    music.app.view_functions['api_version'] = version
    try: server = create_server(music.app, host='127.0.0.1', port=PORT, threads=16)
    except OSError: ctypes.windll.user32.MessageBoxW(None, f'{PORT} numaralı bağlantı noktasını başka bir program kullanıyor. O programı kapatıp yeniden dene.', 'K Music', 0x10); return 1
    threading.Thread(target=server.run, daemon=True).start()
    webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER'] = True
    window = webview.create_window('K Music', SITE, width=1320, height=860, min_size=(420, 620), background_color='#171114', text_select=False, hidden='--hidden' in sys.argv)
    webview.start(private_mode=False, storage_path=os.path.join(DATA, 'window'), gui='edgechromium', icon=os.path.join(HERE, 'assets', 'icon.ico'))
    return 0


if __name__ == '__main__':
    try: code = main()
    except Exception:
        with open(os.path.join(DATA, 'error.txt'), 'w', encoding='utf-8') as f: f.write(traceback.format_exc())
        code = 1
    os._exit(code)
