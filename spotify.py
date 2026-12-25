"""Reads a public Spotify playlist or album and finds every song on YouTube Music."""
import json, logging, re, threading, time, urllib.request, uuid
from concurrent.futures import ThreadPoolExecutor

log, jobs = logging.getLogger('kmusic'), {}
WHERE = re.compile(r'(?:open\.spotify\.com/(?:intl-[a-z]+/)?(?:embed/)?|^spotify:)(playlist|album)[/:]([A-Za-z0-9]{22})')


def tracks_in(o, out):
    if isinstance(o, dict):
        name, who = o.get('name') or o.get('title'), o.get('artists') or o.get('subtitle')
        if name and who and ('spotify:track:' in str(o.get('uri', '')) or 'duration_ms' in o or o.get('type') == 'track'):
            who = ', '.join((a.get('name') or '') if isinstance(a, dict) else str(a) for a in who) if isinstance(who, (list, tuple)) else str(who); out.append((str(name).strip(), who.replace('\xa0', ' ').strip(', '))); return
        for v in o.values(): tracks_in(v, out)
    elif isinstance(o, (list, tuple)):
        for v in o: tracks_in(v, out)


def whole(kind, sid, most):
    from spotify_scraper import SpotifyClient
    with SpotifyClient() as c: d = c.get_playlist(sid, max_tracks=most or 10000) if kind == 'playlist' else c.get_album(sid)
    d = d.to_dict() if hasattr(d, 'to_dict') else d; out = []; tracks_in(d.get('tracks'), out); return d.get('name') or '', out


def first_hundred(kind, sid):
    req = urllib.request.Request(f'https://open.spotify.com/embed/{kind}/{sid}', headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'})
    with urllib.request.urlopen(req, timeout=15) as r: page = r.read().decode('utf-8')
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', page, re.S); d = json.loads(m.group(1)) if m else {}; out = []; tracks_in(d, out)
    e = (((d.get('props') or {}).get('pageProps') or {}).get('state') or {}).get('data', {}).get('entity') or {}; return e.get('name') or e.get('title') or '', out


def start(url, most, find):
    m = WHERE.search((url or '').strip())
    if not m: return None, 'Bu bir Spotify listesi ya da albümü bağlantısı değil'
    for k in [k for k, v in jobs.items() if time.time() - v['at'] > 3600]: jobs.pop(k)
    j = uuid.uuid4().hex; jobs[j] = {'at': time.time(), 'state': 'reading', 'name': '', 'done': 0, 'total': 0, 'songs': [], 'missing': [], 'cut': False, 'error': ''}
    threading.Thread(target=work, args=(jobs[j], m.group(1), m.group(2), most, find), daemon=True).start(); return j, None


def work(j, kind, sid, most, find):
    try:
        try: name, tracks = whole(kind, sid, most)
        except Exception as e: log.error('spotify: %r', e); tracks = []
        if not tracks: name, tracks = first_hundred(kind, sid); j['cut'] = len(tracks) >= 100
        tracks = list(dict.fromkeys(tracks)); tracks = tracks[:most] if most else tracks
        if not tracks: j.update(state='failed', error='Liste boş ya da gizli'); return
        j.update(state='matching', name=name or 'Spotify listesi', total=len(tracks))
        def one(t):
            for n in range(3):
                try: return find(f'{t[0]} {t[1]}')
                except Exception: time.sleep(.5 * (n + 1))
        got = []
        with ThreadPoolExecutor(6) as ex:
            for t, s in zip(tracks, ex.map(one, tracks)):
                j['done'] += 1; got.append(s) if s else j['missing'].append(' - '.join(t))
        j.update(songs=list({s['url']: s for s in got}.values()), state='done')
    except Exception as e: log.error('spotify: %r', e); j.update(state='failed', error='Spotify’a ulaşılamadı. Listenin herkese açık olduğundan emin ol.')


def state(j):
    s = jobs.get(j); return {k: v for k, v in s.items() if k != 'at' and (k != 'songs' or s['state'] == 'done')} if s else None
