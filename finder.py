"""Names the song that is playing around you or on the PC, with Shazam. The recording is only used for that and is not stored."""
import asyncio, io, logging, wave

log = logging.getLogger('kmusic')


def listen(seconds=6, rate=44100):
    """What the PC is playing on its default speaker"""
    try:
        import ctypes, numpy as np, soundcard as sc
        ctypes.windll.ole32.CoInitializeEx(None, 0)
        with sc.get_microphone(id=str(sc.default_speaker().name), include_loopback=True).recorder(samplerate=rate) as r: d = r.record(numframes=rate * seconds)
        d = d.mean(axis=1); top = float(np.abs(d).max())
        if top < .002: return None
        out = io.BytesIO()
        with wave.open(out, 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes((d / top * 30000).astype(np.int16).tobytes())
        return out.getvalue()
    except Exception as e: log.error('listen: %r', e); return None


def name(sound):
    if not sound: return {'success': False, 'error': 'Ses duyulmadı'}
    try:
        from shazamio import Shazam
        async def ask():
            async with Shazam() as s: return await s.recognize(sound)
        t = (asyncio.run(ask()) or {}).get('track') or {}
        if not t.get('title'): return {'success': False, 'error': 'Şarkı tanınamadı. Sesi biraz açıp yeniden dene.'}
        return {'success': True, 'title': t['title'], 'artist': t.get('subtitle') or '', 'thumbnail': (t.get('images') or {}).get('coverart') or ''}
    except Exception as e: log.error('shazam: %r', e); return {'success': False, 'error': 'Tanıma hizmetine ulaşılamadı'}
