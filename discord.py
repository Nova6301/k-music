"""Shows the current song on the user's Discord profile, through the pipe of the Discord program on this PC."""
import json, logging, os, struct, threading, time, uuid

log, ID = logging.getLogger('kmusic'), '1490255538867540049'


class Presence:
    def __init__(self): self.pipe, self.want, self.shown, self.wake, self.lock = None, None, 0, threading.Event(), threading.Lock(); threading.Thread(target=self.run, daemon=True).start()

    def show(self, song):
        """None takes the song away"""
        with self.lock: self.want = song
        self.wake.set()

    def send(self, op, data):
        b = json.dumps(data).encode(); self.pipe.write(struct.pack('<II', op, len(b)) + b); self.pipe.flush()
        _, n = struct.unpack('<II', self.pipe.read(8)); r = json.loads(self.pipe.read(n)); return r

    def connect(self):
        for i in range(10):
            try: self.pipe = open(rf'\\.\pipe\discord-ipc-{i}', 'r+b', buffering=0); self.send(0, {'v': 1, 'client_id': ID}); return True
            except (OSError, ValueError, struct.error): self.close()
        return False

    def close(self):
        if self.pipe:
            try: self.pipe.close()
            except OSError: pass
        self.pipe = None

    @staticmethod
    def activity(s):
        cut = lambda t: (t or ' ')[:120].ljust(2); now = int((time.time() - s.get('at', 0)) * 1000)
        a = {'type': 2, 'details': cut(s['title']), 'state': cut(s.get('artist')), 'assets': {'large_text': 'K Music'}}
        if str(s.get('thumbnail', '')).startswith('https://'): a['assets']['large_image'] = s['thumbnail'][:250]
        if s.get('paused'): a['state'] = cut((s.get('artist') or '') + ' · duraklatıldı')
        else: a['timestamps'] = {'start': now, **({'end': now + int(s['length'] * 1000)} if s.get('length') else {})}
        return a

    def run(self):
        while True:
            self.wake.wait(); self.wake.clear()
            with self.lock: s = self.want
            try:
                if not self.pipe and (not s or not self.connect()): continue
                self.send(1, {'cmd': 'SET_ACTIVITY', 'nonce': uuid.uuid4().hex, 'args': {'pid': os.getpid(), 'activity': self.activity(s) if s else None}}); time.sleep(2)
            except (OSError, ValueError, struct.error) as e: log.error('discord: %r', e); self.close()
