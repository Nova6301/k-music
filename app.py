"""K Music: searches and plays music from YouTube Music. The interface is ui.html; desktop.py puts both in a window of their own."""
import http.client, json, logging, os, queue, random, re, shutil, threading, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor, wait
from functools import lru_cache, partial

import requests, yt_dlp
from requests.adapters import HTTPAdapter, Retry
from yt_dlp.extractor.youtube import YoutubeIE
from flask import Flask, Response, abort, jsonify, request, send_from_directory
from waitress import serve
from ytmusicapi import YTMusic

import finder, spotify

VERSION = '3.0.0'
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.abspath(os.environ.get('KMUSIC_DATA', '.'))
SONGS, CACHE = os.path.join(DATA, 'songs'), os.path.join(DATA, 'cache')  # downloaded by the user / kept while playing
for d in (SONGS, CACHE): os.makedirs(d, exist_ok=True)
for name in ('werkzeug', 'waitress'): logging.getLogger(name).setLevel(logging.ERROR)
log = logging.getLogger('kmusic')

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 4 << 20

# ---------- settings ----------
SETTINGS = {'quality': 'high', 'cache': True, 'cache_gb': 2, 'spotify_max': 0, 'discord': True, 'hotkeys': True}
ALLOWED = {'quality': lambda v: v in ('high', 'low'), 'cache': lambda v: isinstance(v, bool), 'cache_gb': lambda v: type(v) is int and 1 <= v <= 50,
           'spotify_max': lambda v: type(v) is int and 0 <= v <= 5000, 'discord': lambda v: isinstance(v, bool), 'hotkeys': lambda v: isinstance(v, bool)}
SETTINGS_FILE, changed = os.path.join(DATA, 'settings.json'), []
try:
    with open(SETTINGS_FILE, encoding='utf-8') as f: SETTINGS.update({k: v for k, v in json.load(f).items() if k in ALLOWED and ALLOWED[k](v)})
except (OSError, ValueError, AttributeError): pass


@app.route('/api/settings', methods=['GET', 'POST'])
def api_settings():
    if request.method == 'POST':
        new = request.json or {}
        if not all(k in ALLOWED and ALLOWED[k](v) for k, v in new.items()): return jsonify({'success': False})
        if new.get('quality', SETTINGS['quality']) != SETTINGS['quality']: sources.clear(); [e.get_nowait() for e in engines.values() for _ in range(e.qsize())]
        SETTINGS.update(new)
        with open(SETTINGS_FILE + '.new', 'w', encoding='utf-8') as f: json.dump(SETTINGS, f, indent=2)
        os.replace(SETTINGS_FILE + '.new', SETTINGS_FILE)
        for call in changed: call()
    files = lambda d: [e for e in os.scandir(d) if e.is_file()]
    songs, cache = files(SONGS), files(CACHE)
    return jsonify({**SETTINGS, 'success': True, 'songs': len(songs), 'songs_mb': sum(e.stat().st_size for e in songs) / 1e6, 'cached': len(cache), 'cache_mb': sum(e.stat().st_size for e in cache) / 1e6})


# ---------- YouTube Music ----------
music_lock, music = threading.Lock(), None
def ytm():
    global music
    with music_lock:
        if music is None:
            s = requests.Session(); s.request = partial(s.request, timeout=10)  # a connection that breaks is tried again; all of these only read
            s.mount('https://', HTTPAdapter(max_retries=Retry(total=2, backoff_factor=.2, allowed_methods=None))); music = YTMusic(requests_session=s)
        return music

def cover(item):
    t = item.get('thumbnails') or item.get('thumbnail') or []
    if isinstance(t, dict): t = t.get('thumbnails') or []
    return re.sub(r'=w\d+-h\d+', '=w480-h480', t[-1]['url']) if t else ''

def song(item):
    names = ', '.join(a['name'] for a in item.get('artists') or [] if isinstance(a, dict) and a.get('name'))
    return {'title': item.get('title') or 'İsimsiz', 'artist': names or 'Bilinmeyen', 'thumbnail': cover(item), 'url': f"https://www.youtube.com/watch?v={item['videoId']}"}

def songs_of(items):
    out, seen = [], set()
    for i in items or []:
        if i.get('videoId') and i['videoId'] not in seen: seen.add(i['videoId']); out.append(song(i))
    return out

def remember(size, seconds):
    """Keeps good answers for a while; empty ones and errors are asked again"""
    def wrap(f):
        kept = {}
        def ask(*a):
            hit = kept.get(a)
            if hit and hit[0] > time.time(): return hit[1]
            r = f(*a)
            if r: kept[a] = (time.time() + seconds, r); [kept.pop(k, None) for k in list(kept)[:-size]]
            return r
        return ask
    return wrap

@remember(60, 3600)
def music_songs(q): return songs_of(ytm().search(q, filter='songs', limit=20))

def find_songs(q):
    try: r = music_songs(q)
    except Exception as e: log.error('search: %r', e); r = []
    if r: return r
    with yt_dlp.YoutubeDL({**ydl_opts(), 'extract_flat': True}) as y: found = y.extract_info(f'ytsearch15:{q}', download=False) or {}
    return [{'title': e.get('title') or 'İsimsiz', 'artist': e.get('uploader') or e.get('channel') or 'Bilinmeyen', 'thumbnail': f"https://i.ytimg.com/vi/{e['id']}/hqdefault.jpg", 'url': f"https://www.youtube.com/watch?v={e['id']}"} for e in found.get('entries') or [] if e and e.get('id')]

@remember(200, 86400)
def find_artist(q):
    r = ytm().search(q, filter='artists', limit=1)
    return {'name': r[0].get('artist') or q, 'thumbnail': cover(r[0]), 'id': r[0]['browseId']} if r and r[0].get('browseId') else None

@remember(40, 3600)
def artist_page(name):
    a = find_artist(name)
    if not a: return None
    d = ytm().get_artist(a['id']); part = d.get('songs') or {}; tracks = part.get('results') or []
    if part.get('browseId'):
        try: tracks = ytm().get_playlist(part['browseId'], limit=50).get('tracks') or tracks
        except Exception as e: log.error('artist songs: %r', e)
    return {'name': d.get('name') or a['name'], 'subscribers': d.get('subscribers') or '', 'thumbnail': cover(d) or a['thumbnail'], 'songs': songs_of(tracks),
            'related': [{'name': x['title'], 'thumbnail': cover(x)} for x in (d.get('related') or {}).get('results') or [] if x.get('title')][:10]}

@remember(60, 3600)
def related(vid): return songs_of(ytm().get_watch_playlist(videoId=vid, limit=30).get('tracks'))

@remember(60, 86400)
def video_of(q):
    r = ytm().search(q + ' official video', filter='videos', limit=1)
    return r[0].get('videoId') if r else None

def safe(f, *a, other=None):
    try: return f(*a)
    except Exception as e: log.error('%s: %r', getattr(f, '__name__', 'ask'), e); return other

@app.route('/api/search')
def api_search():
    q = request.args.get('q', '').strip()[:200]
    if not q: return jsonify({'results': [], 'artist': None})
    with ThreadPoolExecutor(2) as ex: s, a = ex.submit(safe, find_songs, q), ex.submit(safe, find_artist, q)
    return jsonify({'results': s.result() or [], 'artist': a.result()})

@app.route('/api/artist')
def api_artist():
    d = safe(artist_page, request.args.get('name', '')[:200])
    return jsonify({'success': bool(d), **(d or {})})

@app.route('/api/related', methods=['POST'])
def api_related():
    vid = song_id((request.json or {}).get('url')); return jsonify({'songs': (safe(related, vid) if vid else None) or []})

@app.route('/api/video')
def api_video(): return jsonify({'id': safe(video_of, request.args.get('q', '')[:200])})

asks = ThreadPoolExecutor(4)  # more at once makes a weak connection drop them
STARS = ['The Weeknd', 'Dua Lipa', 'Motive', 'Ezhel', 'Tarkan', 'Sezen Aksu', 'Eminem', 'Billie Eilish']
@app.route('/api/recommend', methods=['POST'])
def api_recommend():
    """New songs from what was played lately, and the artists behind them"""
    heard = [t for t in (request.json or {}).get('history', []) if isinstance(t, dict) and song_id(t.get('url'))][:30]; seeds = random.sample(heard, min(3, len(heard)))
    until = time.time() + 7  # a slow answer is left out; it is there the next time
    done = lambda jobs: (wait(jobs, max(0, until - time.time())), [j.result() if j.done() else None for j in jobs])[1]
    lists = done([asks.submit(safe, related, song_id(t['url'])) for t in seeds]); old = {t['url'] for t in heard}; mixed, seen = [], set()
    for s in (x for l in lists for x in l or []):
        if s['url'] not in seen and s['url'] not in old: seen.add(s['url']); mixed.append(s)
    random.shuffle(mixed); names = []
    for s in [*heard[:12], *mixed]:
        for n in str(s.get('artist', '')).split(', '):
            if n and n != 'Bilinmeyen' and n not in names: names.append(n)
    names = (names or STARS)[:8]; more = [] if mixed else names; until = time.time() + 7
    known, faces = [asks.submit(safe, music_songs, n) for n in more], [asks.submit(safe, find_artist, n) for n in names]
    # nothing to go by yet: some of the best known songs of these artists
    for n, k in zip(more, done(known)): own = [s for s in k or [] if n in s['artist'].split(', ')][:10]; mixed += random.sample(own, min(4, len(own)))
    if more: mixed = list({s['url']: s for s in mixed}.values()); random.shuffle(mixed)
    artists = [a for a in done(faces) if a]
    return jsonify({'songs': mixed[:31], 'artists': artists, 'why': seeds[0].get('artist', '').split(', ')[0] if seeds and lists and any(lists) else ''})

# ---------- playing ----------
# YouTube refuses a new audio address for its first seconds and lets it expire after some hours. So the sound is handed out here:
# the right moment is waited for, old addresses are renewed, and every part that was played stays on the disk.
def ydl_opts():
    o = {'format': 'bestaudio[abr<=80]/bestaudio[ext=m4a]/bestaudio/best' if SETTINGS['quality'] == 'low' else 'bestaudio[ext=m4a]/bestaudio/best', 'quiet': True, 'noprogress': True, 'noplaylist': True, 'no_warnings': True, 'socket_timeout': 15, 'cachedir': os.path.join(DATA, 'youtube')}
    cookies = os.path.join(DATA, 'cookies.txt')
    return {**o, 'cookiefile': cookies} if os.path.exists(cookies) else o

def song_id(url):
    m = re.fullmatch(r'https://(?:www|music)\.youtube\.com/watch\?v=([\w-]{11})', url or '', re.ASCII)
    return m.group(1) if m else None

def local_name(name): return bool(re.fullmatch(r'[\w-]{11}\.(m4a|webm|mp4|opus|mp3)', name or '', re.ASCII))
def stored(vid, *folders):
    for d in folders:
        for ext in ('m4a', 'webm', 'mp4', 'opus', 'mp3'):
            if os.path.exists(os.path.join(d, f'{vid}.{ext}')): return d, f'{vid}.{ext}'
    return None, None

codes, code_lock, load_code = {}, threading.Lock(), YoutubeIE._load_player
def shared_code(ie, video_id, player_url, fatal=True):
    """YouTube's player code is 3 MB and changes every few days: one copy for all engines, kept on the disk for the next start"""
    try: name = re.sub(r'[^\w-]', '_', str(ie._player_js_cache_key(player_url)))[:80]
    except Exception: return load_code(ie, video_id, player_url, fatal)
    folder = os.path.join(DATA, 'youtube', 'player'); file = os.path.join(folder, name + '.js')
    with code_lock:
        if name in codes: return codes[name]
        try:
            with open(file, encoding='utf-8') as f: code = f.read()
            if code.endswith('\n//whole'): codes[name] = code; return code
        except (OSError, ValueError): pass
        code = load_code(ie, video_id, player_url, fatal)
        if not code: return code
        codes[name] = code
        try:
            os.makedirs(folder, exist_ok=True)
            with open(file + '.new', 'w', encoding='utf-8', newline='') as f: f.write(code + '\n//whole')
            os.replace(file + '.new', file)
            for old in sorted((os.path.join(folder, n) for n in os.listdir(folder)), key=os.path.getmtime)[:-3]: os.remove(old)
        except OSError as e: log.error('player code: %r', e)
        return code
YoutubeIE._load_player = shared_code

sources, locks, guard = {}, {}, threading.Lock()
VIDEO = 'bestvideo[height<=480][ext=mp4][vcodec^=avc1][protocol^=http]/bestvideo[height<=480][protocol^=http]/best[height<=480]'
engines, refused, room = {(v, q): queue.LifoQueue() for v in (False, True) for q in (False, True)}, {}, threading.Semaphore(3)  # an engine keeps YouTube's player code, so the second song needs fewer steps; three at a time are enough
def look(vid, video=False, quick=False):
    """quick: the answer YouTube gives to one kind of player needs no player code and no waiting, but some songs are refused there"""
    free = engines[video, quick]
    with room:
        try: y = free.get_nowait()
        except queue.Empty: y = None
        y = y or yt_dlp.YoutubeDL({**ydl_opts(), 'extractor_args': {'youtube': {'skip': ['hls', 'dash', 'translated_subs'], **({'player_client': ['visionos']} if quick else {})}}, **({'format': VIDEO} if video else {})})
        info = y.extract_info(f'https://www.youtube.com/watch?v={vid}', download=False)
        free.put(y)
        return info

def refuse(vid, seconds):
    refused[vid] = time.time() + seconds
    with guard: [refused.pop(k, None) for k in list(refused)[:-500]]

def source(vid, fresh=False):
    """vid is the id of a song, or 'v:' and the id of a video"""
    with guard: lock = locks.setdefault(vid, threading.Lock())
    with lock:
        s = sources.get(vid)
        if fresh and s and time.time() - s['made'] > 20: s = None
        if s and s['until'] > time.time(): return s
        direct = lambda i: bool(i.get('url')) and 'manifest' not in i['url'] and str(i.get('protocol', '')).startswith('http')
        video, info = vid.startswith('v:'), None
        if refused.get(vid, 0) < time.time():
            try: info = look(vid[-11:], video, quick=True)
            except Exception: pass
            if not info or not direct(info): refuse(vid, 600); info = None
        quick = bool(info); info = info or look(vid[-11:], video)
        if not direct(info): raise ValueError('no direct stream')
        m = re.search(r'[?&]expire=(\d+)', info['url'])
        s = {'quick': quick, 'url': info['url'], 'headers': info.get('http_headers') or {}, 'made': time.time(), 'ready': info.get('available_at') or 0, 'until': min(int(m.group(1)) - 600 if m else time.time() + 3600, time.time() + 5 * 3600)}
        with guard:
            sources[vid] = s
            for old in sorted(sources, key=lambda k: sources[k]['made'])[:-60]: sources.pop(old); locks.pop(old, None)
        return s

def fetch_part(vid, start, end):
    wait, last = 0, None
    for attempt in range(7):
        s = source(vid, fresh=attempt > 2); pause = max(wait, min(s['ready'] - time.time(), 15))
        if pause > 0: time.sleep(pause)
        try:
            with urllib.request.urlopen(urllib.request.Request(s['url'], headers={**s['headers'], 'Range': f'bytes={start}-{end}'}), timeout=10) as r:
                return r.read(), int(r.headers.get('Content-Range', '/0').rsplit('/', 1)[1]), r.headers.get('Content-Type', 'audio/mp4')
        except urllib.error.HTTPError as e:
            if e.code == 416: raise
            if s['quick']:  # this one has to go the long way
                refuse(vid, 6 * 3600)
                with guard: sources.get(vid) is s and sources.pop(vid)
                wait, last = 0, e; continue
            wait, last = 1.5, e
        except (OSError, http.client.HTTPException) as e: wait, last = .3, e  # a connection that broke
    raise IOError(f'stream refused: {last!r}')

PART = 1 << 18  # small, so that a slow connection has the first seconds soon
parts, parts_lock = {}, threading.Lock()
def keep_part(vid, n, body, total, kind):
    """Writes a played part to its place; a song that is complete becomes a normal file"""
    tmp = os.path.join(CACHE, vid + '.part')
    try:
        with parts_lock:
            p = parts.setdefault(vid, {'have': set(), 'total': total})
            if p['total'] != total: p.update(have=set(), total=total)
            with open(tmp, 'r+b' if os.path.exists(tmp) else 'w+b') as f: f.seek(n * PART); f.write(body)
            p['have'].add(n)
            if len(p['have']) * PART >= total: parts.pop(vid); os.replace(tmp, os.path.join(CACHE, f"{vid}.{'webm' if 'webm' in kind else 'm4a'}")); trim_cache()
    except OSError as e: log.error('cache: %r', e)

def trim_cache(limit=None):
    files = sorted((e for e in os.scandir(CACHE) if e.is_file()), key=lambda e: e.stat().st_mtime, reverse=True); left = SETTINGS['cache_gb'] * 10 ** 9 if limit is None else limit
    for e in files:
        left -= e.stat().st_size
        if left < 0:
            try: os.remove(e.path)
            except OSError: pass
for e in os.scandir(CACHE):
    if e.name.endswith('.part'): os.remove(e.path)

@app.route('/stream/<vid>')
def stream(vid):
    if not re.fullmatch(r'[\w-]{11}', vid, re.ASCII): abort(404)
    folder, name = stored(vid, SONGS, CACHE)
    if name: os.utime(os.path.join(folder, name)); return send_from_directory(folder, name, mimetype='audio/webm' if name.endswith('webm') else 'audio/mp4')
    m = re.fullmatch(r'bytes=(\d+)-(\d*)', request.headers.get('Range', 'bytes=0-'))
    if not m: abort(416)
    start = int(m.group(1)); n = start // PART
    try: body, total, kind = fetch_part(vid, n * PART, (n + 1) * PART - 1)
    except urllib.error.HTTPError: abort(416)
    except Exception as e: log.error('%s part %s: %r', vid, n, e); abort(502)
    if SETTINGS['cache'] and total: keep_part(vid, n, body, total, kind)
    out = body[start - n * PART:]
    if m.group(2): out = out[:max(1, int(m.group(2)) - start + 1)]
    if not out: abort(416)
    return Response(out, 206, {'Content-Type': kind, 'Content-Range': f'bytes {start}-{start + len(out) - 1}/{total}', 'Accept-Ranges': 'bytes', 'Cache-Control': 'no-store'})

@app.route('/film/<vid>')
def film(vid):
    """The pictures of a music video, without sound. They are not stored."""
    m = re.fullmatch(r'bytes=(\d+)-(\d*)', request.headers.get('Range', 'bytes=0-'))
    if not m or not re.fullmatch(r'[\w-]{11}', vid, re.ASCII): abort(404)
    start = int(m.group(1)); size = PART if start == 0 else 4 * PART; end = min(int(m.group(2) or start + size - 1), start + size - 1)
    try: body, total, kind = fetch_part('v:' + vid, start, end)
    except urllib.error.HTTPError: abort(416)
    except Exception as e: log.error('film %s: %r', vid, e); abort(502)
    return Response(body, 206, {'Content-Type': kind, 'Content-Range': f'bytes {start}-{start + len(body) - 1}/{total}', 'Accept-Ranges': 'bytes', 'Cache-Control': 'no-store'})

@app.route('/api/play', methods=['POST'])
def api_play():
    data = request.json or {}
    if data.get('url') == 'local' and local_name(data.get('local_filename')) and os.path.exists(os.path.join(SONGS, data['local_filename'])): return jsonify({'success': True, 'stream_url': f"/local_stream/{data['local_filename']}"})
    vid = song_id(data.get('original_url') or data.get('url'))
    if not vid: return jsonify({'success': False})
    try:
        if not stored(vid, SONGS, CACHE)[1]: fetch_part(vid, 0, 1023)  # also when it is only prepared: a refusal shows here, not when the song should start
        return jsonify({'success': True, 'stream_url': f'/stream/{vid}'})
    except Exception as e: log.error('play %s: %r', vid, e); return jsonify({'success': False})

@app.route('/local_stream/<filename>')
def local_stream(filename):
    if not local_name(filename): abort(404)
    return send_from_directory(SONGS, filename, mimetype='audio/webm' if filename.endswith('webm') else 'audio/mp4')

@app.route('/api/download_track', methods=['POST'])
def api_download_track():
    data = request.json or {}; vid = song_id(data.get('original_url') or data.get('url'))
    if not vid: return jsonify({'success': False, 'error': 'Geçersiz adres'})
    try:
        _, name = stored(vid, SONGS)
        if not name:
            folder, kept = stored(vid, CACHE)
            if kept: shutil.copyfile(os.path.join(folder, kept), os.path.join(SONGS, kept))
            else:
                with yt_dlp.YoutubeDL({**ydl_opts(), 'outtmpl': os.path.join(SONGS, '%(id)s.%(ext)s'), 'updatetime': False}) as ydl: ydl.download([f'https://www.youtube.com/watch?v={vid}'])
            _, name = stored(vid, SONGS)
        return jsonify({'success': bool(name), 'local_filename': name})
    except Exception as e: log.error('download %s: %r', vid, e); return jsonify({'success': False})

@app.route('/api/remove', methods=['POST'])
def api_remove():
    name = (request.json or {}).get('local_filename')
    if local_name(name):
        try: os.remove(os.path.join(SONGS, name))
        except OSError: pass
    return jsonify({'success': True})

@app.route('/api/clear_cache', methods=['POST'])
def api_clear_cache():
    with parts_lock: parts.clear(); trim_cache(0)
    return api_settings_now()

def api_settings_now():
    with app.test_request_context('/api/settings'): return api_settings()

# ---------- lyrics ----------
def plain(title, artist):
    t = re.sub(r'[(\[][^)\]]*[)\]]', '', title); t = re.split(r'\s(?:ft|feat)\.?\s| \| ', t, flags=re.I)[0].strip()
    return t or title, re.sub(r'VEVO| - Topic', '', artist.split(', ')[0]).strip()

@lru_cache(maxsize=80)
def lyrics(artist, title, length):
    t, a = plain(title, artist); found = []
    for q in ({'track_name': t, 'artist_name': a}, {'q': f'{a} {t}'}):
        req = urllib.request.Request('https://lrclib.net/api/search?' + urllib.parse.urlencode(q), headers={'User-Agent': f'K Music {VERSION} (https://github.com/Nova6301/k-music)'})
        with urllib.request.urlopen(req, timeout=8) as r: found = [x for x in json.load(r) if x.get('plainLyrics') or x.get('syncedLyrics')]
        if found: break
    if not found: return None
    far = lambda x: abs((x.get('duration') or 0) - length) if length else 0  # the version whose length fits, with timed lines if there is one
    near = [x for x in found if far(x) <= 4] or sorted(found, key=far)[:3]; best = next((x for x in near if x.get('syncedLyrics')), near[0])
    return {'lyrics': best.get('plainLyrics'), 'synced': best.get('syncedLyrics') if far(best) <= 12 else None}

@app.route('/api/lyrics')
def api_lyrics():
    try: n = int(float(request.args.get('length') or 0))
    except ValueError: n = 0
    return jsonify(safe(lyrics, request.args.get('artist', '')[:200], request.args.get('title', '')[:300], n) or {'lyrics': None, 'synced': None})

# ---------- Spotify lists and the song finder ----------
@app.route('/api/spotify', methods=['POST'])
def api_spotify():
    job, error = spotify.start((request.json or {}).get('url', ''), SETTINGS['spotify_max'], lambda q: (songs_of(ytm().search(q, filter='songs', limit=3)) or [None])[0])
    return jsonify({'success': not error, 'job': job, 'error': error})

@app.route('/api/spotify/<job>')
def api_spotify_state(job): return jsonify(spotify.state(job) or {'state': 'failed', 'error': 'Aktarma bulunamadı'})

@app.route('/api/find', methods=['POST'])
def api_find():
    """A WAV recording from the microphone, or what the PC is playing right now"""
    return jsonify(finder.name(request.get_data() if request.mimetype == 'audio/wav' else finder.listen()))

@app.route('/api/version')
def api_version(): return jsonify({'version': VERSION, 'newer': None, 'desktop': False})

@app.route('/')
def index():
    with open(os.path.join(HERE, 'ui.html'), encoding='utf-8') as f: return Response(f.read(), mimetype='text/html')

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000)); print(f'K Music: http://localhost:{port}')
    serve(app, host='0.0.0.0', port=port, threads=16)
