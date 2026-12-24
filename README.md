<div align="center">

# 🎵 K Music

**A self-hosted music player web app with YouTube Music search.**
Single Python file, runs on your PC and works great on your phone.

[K Music page](https://klydo-hub.vercel.app/en/k-music) · [Türkçe](https://klydo-hub.vercel.app/k-music) · [All projects by Klydo](https://klydo-hub.vercel.app/en)

<img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python"/>
<img src="https://img.shields.io/badge/Flask-000000?style=flat-square&logo=flask&logoColor=white" alt="Flask"/>
<img src="https://img.shields.io/badge/license-MIT-green?style=flat-square" alt="MIT license"/>

<br/><br/>

<img src="assets/screenshot.png" width="90%" alt="K Music screenshot"/>

<sub>Screenshot with sample tracks. The UI is in Turkish.</sub>

</div>

---

## ✨ Features

- 🔎 **Search** songs on YouTube Music and stream them instantly
- 🚀 **Discover** page with picks based on your searches and favorites
- ❤️ **Favorites** and **custom playlists**, saved in your browser
- ⬇️ **Download** tracks to a local cache for offline playback
- 🎤 **Lyrics** for the current song (via [LRCLIB](https://lrclib.net))
- ⌨️ Keyboard and media-key controls (space, ←/→, play/pause keys)
- 📱 Mobile-friendly layout with a bottom tab bar

## 🚀 Getting started

```bash
git clone https://github.com/Nova6301/k-music.git
cd k-music
pip install -r requirements.txt
python app.py
```

Then open **http://localhost:5000**. To listen on your phone, open `http://<your-pc-ip>:5000` while on the same Wi-Fi.

Set the `PORT` environment variable to use a different port.

## 🛠️ How it works

| Part | Library |
|---|---|
| Web server | [Flask](https://flask.palletsprojects.com) + [Waitress](https://docs.pylonsproject.org/projects/waitress) |
| Search | [ytmusicapi](https://github.com/sigma67/ytmusicapi) |
| Audio streams & downloads | [yt-dlp](https://github.com/yt-dlp/yt-dlp) |
| Lyrics | [LRCLIB](https://lrclib.net) API |

The whole UI (HTML, CSS, JS) is embedded in `app.py`; downloaded tracks go to the `k_cache/` folder.

## ⚠️ Disclaimer

This is a personal project for learning purposes. Respect YouTube's Terms of Service and the rights of artists; only download content you are allowed to.

## 📄 License

[MIT](LICENSE)
