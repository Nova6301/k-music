<div align="center">

# 🎵 K Music

**A music player for your own PC, with YouTube Music search.**
Install it on Windows, or run the single Python file and open it on your phone too.

[K Music page](https://klydo-hub.vercel.app/en/k-music) · [Türkçe](https://klydo-hub.vercel.app/k-music) · [All projects by Klydo](https://klydo-hub.vercel.app/en)

<p>
  <a href="https://github.com/Nova6301/k-music/releases/latest/download/K-Music-Setup.exe"><img src="https://img.shields.io/badge/Download-K%20Music%20for%20Windows-ff5a4c?style=for-the-badge&logo=github&logoColor=white" alt="Download K Music for Windows"/></a>
</p>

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
- ❤️ **Favorites** and **custom playlists**, saved on your PC
- ⬇️ **Download** tracks to a local cache for offline playback
- 🎤 **Lyrics** for the current song (via [LRCLIB](https://lrclib.net))
- ⌨️ Keyboard and media-key controls (space, ←/→, play/pause keys)
- 📱 Mobile-friendly layout with a bottom tab bar

## 🚀 Getting started

### Windows

Download **[K-Music-Setup.exe](https://github.com/Nova6301/k-music/releases/latest/download/K-Music-Setup.exe)** (about 46 MB, Windows 10 and 11, 64-bit) and open it. It needs no administrator rights and no Python. The file is not code signed, so Windows SmartScreen may show a warning on the first start.

The program can only be reached from your own PC. It asks GitHub for a newer version when it starts, and installs it only when you click.

### From source

Python 3.10 or newer. YouTube playback also needs [Deno](https://deno.com) on your PATH.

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

The whole UI (HTML, CSS, JS) is embedded in `app.py`; downloaded tracks go to the `k_cache/` folder. `desktop.py` puts it in a window of its own (WebView2), and `build.ps1` makes the installer. See [THIRD-PARTY.md](THIRD-PARTY.md) for what the Windows program contains.

## ⚠️ Disclaimer

This is a personal project for learning purposes. Respect YouTube's Terms of Service and the rights of artists; only download content you are allowed to.

## 📄 License

[MIT](LICENSE)
