from flask import Flask, render_template_string, jsonify, request, send_from_directory, Response, abort
from waitress import serve
from ytmusicapi import YTMusic
from functools import lru_cache
import threading, yt_dlp, os, time, urllib.request, urllib.parse, urllib.error, http.client, json, re
import logging

# Logları temizle
log = logging.getLogger('werkzeug')
log.setLevel(logging.ERROR)
logging.getLogger('waitress').setLevel(logging.ERROR)

VERSION = '1.0.0'
app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 64 * 1024

# --- MOTORLAR VE AYARLAR ---
ytmusic_instance = None
def get_ytmusic():
    global ytmusic_instance
    if ytmusic_instance is None:
        ytmusic_instance = YTMusic()
    return ytmusic_instance

ydl_opts = {'format': 'bestaudio[ext=m4a]/bestaudio/best', 'quiet': True, 'noprogress': True, 'noplaylist': True, 'no_warnings': True}

DOWNLOAD_FOLDER = os.path.abspath(os.environ.get('KMUSIC_CACHE', 'k_cache'))
os.makedirs(DOWNLOAD_FOLDER, exist_ok=True)

# Yalnızca YouTube şarkı adresleri ve kendi indirdiğimiz dosyalar kabul edilir
def song_id(url):
    m = re.fullmatch(r'https://(?:www|music)\.youtube\.com/watch\?v=([\w-]{11})', url or '', re.ASCII)
    return m.group(1) if m else None

def local_name(name): return bool(re.fullmatch(r'[\w-]{11}\.m4a', name or '', re.ASCII))

# --- ARAYÜZ (HTML/CSS/JS) ---
HTML_TEMPLATE = r'''
<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#131013">
<title>K Music</title>
<style>
/* A record player for the screen. --acc comes from the cover that is playing. */
:root { --acc: #ff5a4c; --bg: #131013; --side: #0d0b0d; --card: #1d191d; --line: #ffffff14; --ink: #f6f1ee; --sub: #a89fa3; --font: "Segoe UI Variable Display", "Segoe UI", system-ui, -apple-system, Roboto, sans-serif; color-scheme: dark; }
* { margin: 0; box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
[hidden] { display: none !important; }
body { font: 15px/1.45 var(--font); color: var(--ink); background: var(--bg); height: 100vh; height: 100dvh; overflow: hidden; }
button, input { font: inherit; color: inherit; background: none; border: 0; padding: 0; } button { cursor: pointer; }
:focus-visible { outline: 2px solid var(--acc); outline-offset: 3px; border-radius: 8px; }
svg { width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 1.9; stroke-linecap: round; stroke-linejoin: round; display: block; flex: none; }
.fill svg, svg.fill { fill: currentColor; }
h1, h2 { font-weight: 650; letter-spacing: -.02em; line-height: 1.12; }
.app { height: 100%; display: grid; grid-template: minmax(0, 1fr) 96px / 236px minmax(0, 1fr) 372px; }

/* left */
.side { background: var(--side); padding: 26px 16px; display: flex; flex-direction: column; gap: 3px; overflow-y: auto; scrollbar-width: none; }
.brand { display: flex; align-items: center; gap: 11px; font-size: 19px; font-weight: 700; padding: 0 10px 24px; } .brand svg { width: 32px; height: 32px; stroke: none; }
.nav { display: flex; align-items: center; gap: 13px; width: 100%; padding: 10px 12px; border-radius: 10px; color: var(--sub); font-weight: 550; text-align: left; transition: color .15s, background-color .15s; }
.nav span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .nav:hover { color: var(--ink); } .nav.on { color: var(--ink); background: #ffffff12; } .nav.on svg { color: var(--acc); }
.update { margin-top: auto; } .update[hidden] { display: none; }
.side h3 { display: flex; justify-content: space-between; align-items: center; font-size: 13px; font-weight: 600; color: var(--sub); padding: 24px 12px 8px; } .side h3 button { color: var(--sub); } .side h3 button:hover { color: var(--ink); }
.pl { width: 26px; height: 26px; border-radius: 6px; flex: none; background: var(--c, #554a50); display: grid; place-items: center; } .pl svg { width: 14px; height: 14px; color: #fff; }

/* middle */
.main { overflow-y: auto; padding: 24px 34px 40px; scrollbar-width: thin; scrollbar-color: #ffffff2b transparent; background: radial-gradient(900px 460px at 60% -120px, color-mix(in srgb, var(--acc) 26%, transparent), transparent); transition: background .6s; }
.find { display: flex; align-items: center; gap: 12px; height: 46px; max-width: 460px; padding: 0 18px; border-radius: 23px; background: #ffffff12; border: 1px solid transparent; color: var(--sub); transition: border-color .15s, background-color .15s; } .find:focus-within { border-color: var(--acc); background: #ffffff1c; } .find input { flex: 1; outline: 0; color: var(--ink); } .find input::placeholder { color: var(--sub); }
.head { display: flex; justify-content: space-between; align-items: end; gap: 20px; margin: 32px 0 18px; } .head h1 { font-size: 30px; } .head p { color: var(--sub); margin-top: 5px; } .text { color: var(--sub); font-weight: 550; } .text:hover { color: var(--ink); }
.big { display: grid; grid-template-columns: 208px 1fr; gap: 28px; align-items: end; padding: 22px; border-radius: 20px; background: linear-gradient(105deg, color-mix(in srgb, var(--mine, #7a5cff) 62%, #15101a), color-mix(in srgb, var(--mine, #7a5cff) 16%, #1b171b)); } .big img { width: 208px; height: 208px; border-radius: 12px; object-fit: cover; box-shadow: 0 18px 40px #0007; } .big h2 { font-size: clamp(30px, 3.6vw, 52px); letter-spacing: -.035em; } .big p { font-size: 17px; margin: 8px 0 20px; color: #ffffffc9; } .acts { display: flex; gap: 10px; align-items: center; }
.go { display: inline-flex; align-items: center; gap: 9px; background: #fff; color: #16110f; font-weight: 650; padding: 11px 22px 11px 18px; border-radius: 24px; } .go:hover { background: #ffe9df; } .go svg { width: 17px; height: 17px; }
.round { width: 42px; height: 42px; border-radius: 50%; display: grid; place-items: center; background: #ffffff1f; } .round:hover { background: #ffffff33; } .on-fav svg { fill: var(--acc); stroke: var(--acc); }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(158px, 1fr)); gap: 26px 20px; }
.tile { position: relative; cursor: pointer; } .tile .art { position: relative; aspect-ratio: 1; border-radius: 12px; overflow: hidden; background: var(--card); } .tile img { width: 100%; height: 100%; object-fit: cover; display: block; transition: transform .35s cubic-bezier(.2, .8, .2, 1); } .tile:hover img { transform: scale(1.045); } .tile b, .tile small, .row b, .row small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .tile b { font-weight: 600; margin-top: 11px; } .tile small, .row small { color: var(--sub); font-size: 13.5px; }
.tile .over { position: absolute; inset: auto 8px 8px; display: flex; justify-content: space-between; opacity: 0; transform: translateY(6px); transition: opacity .18s, transform .18s; } .tile:hover .over, .tile:focus-within .over, .tile.now .over { opacity: 1; transform: none; } .over button { width: 36px; height: 36px; border-radius: 50%; display: grid; place-items: center; background: #100d10d9; } .over button:hover { background: #000; } .over .play { background: #fff !important; color: #16110f; } .over svg { width: 17px; height: 17px; } .tile.now b, .row.now b { color: var(--acc); }
.list { display: grid; } .row { display: grid; grid-template-columns: 52px minmax(0, 1fr) auto; gap: 16px; align-items: center; padding: 9px 12px; border-radius: 12px; cursor: pointer; } .row:hover { background: #ffffff0d; } .row img { width: 52px; height: 52px; border-radius: 8px; object-fit: cover; background: var(--card); } .row b { font-weight: 600; } .tools { display: flex; gap: 6px; color: var(--sub); } .tools button { width: 36px; height: 36px; display: grid; place-items: center; border-radius: 50%; } .tools button:hover { color: var(--ink); background: #ffffff14; } .done { color: var(--acc); }
.past { display: flex; flex-wrap: wrap; gap: 10px; } .past button { display: flex; gap: 10px; align-items: center; padding: 10px 17px; border-radius: 21px; background: #ffffff12; font-weight: 550; } .past button:hover { background: #ffffff24; } .past svg { width: 16px; height: 16px; color: var(--sub); }
.empty { color: var(--sub); padding: 26px 2px; }

/* right: the record that is playing */
.deck { background: linear-gradient(180deg, color-mix(in srgb, var(--acc) 34%, #171217), #171317 62%); padding: 26px 26px 0; display: flex; flex-direction: column; min-height: 0; transition: background .6s; }
.disc { position: relative; width: 100%; aspect-ratio: 1; flex: none; } .vinyl { position: absolute; inset: 0; border-radius: 50%; background: repeating-radial-gradient(circle at 50%, #ffffff0a 0 1px, transparent 1px 4px), conic-gradient(from 20deg, #141114, #3a343a 8%, #141114 19%, #141114 48%, #37313a 58%, #141114 69%, #141114); box-shadow: 0 24px 50px #0008; animation: turn 6s linear infinite paused; } .playing .vinyl { animation-play-state: running; } .vinyl img, .vinyl i { position: absolute; inset: 27%; width: 46%; height: 46%; border-radius: 50%; object-fit: cover; } .vinyl i { background: var(--acc); } .vinyl::after { content: ""; position: absolute; inset: 48.4%; border-radius: 50%; background: #171317; box-shadow: 0 0 0 1px #0006; } @keyframes turn { to { transform: rotate(360deg); } }
.arm { position: absolute; right: -1%; top: -4%; width: 34%; height: 62%; overflow: visible; transform-origin: 82% 12%; transform: rotate(-17deg); transition: transform .9s cubic-bezier(.3, .8, .2, 1); stroke: none; } .playing .arm { transform: rotate(4deg); }
.who { display: flex; gap: 12px; align-items: start; justify-content: space-between; margin: 24px 0 14px; } .who h2 { font-size: 24px; overflow-wrap: anywhere; } .who p { color: #ffffffb0; margin-top: 3px; }
.tabs { display: flex; gap: 20px; border-bottom: 1px solid var(--line); } .tabs button { padding: 9px 0; font-weight: 600; color: var(--sub); border-bottom: 2px solid transparent; margin-bottom: -1px; } .tabs .on { color: var(--ink); border-color: var(--acc); }
.pane { flex: 1; min-height: 0; overflow-y: auto; padding: 12px 0 20px; scrollbar-width: none; } .pane .row { grid-template-columns: 42px minmax(0, 1fr); gap: 13px; padding: 7px 8px; margin: 0 -8px; } .pane .row img { width: 42px; height: 42px; } .words { white-space: pre-wrap; font-size: 17px; line-height: 1.85; font-weight: 550; color: #ffffffd9; }

/* bottom */
.bar { grid-column: 1 / -1; background: var(--side); border-top: 1px solid var(--line); display: grid; grid-template-columns: 236px minmax(0, 1fr) 346px; gap: 26px; align-items: center; padding: 0 26px; }
.mini { display: flex; align-items: center; gap: 13px; min-width: 0; } .mini img { width: 52px; height: 52px; border-radius: 9px; object-fit: cover; flex: none; } .mini div { min-width: 0; } .mini b, .mini small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .mini small { color: var(--sub); }
.mid { display: grid; gap: 7px; justify-items: center; } .keys { display: flex; align-items: center; gap: 22px; } .keys button { color: var(--sub); } .keys button:hover { color: var(--ink); } .keys .pp { width: 46px; height: 46px; border-radius: 50%; background: var(--ink); color: #16110f; display: grid; place-items: center; transition: transform .15s; } .keys .pp:hover { color: #16110f; transform: scale(1.06); } .busy .pp svg { animation: turn .9s linear infinite; }
.time { width: 100%; max-width: 640px; display: grid; grid-template-columns: 40px 1fr 40px; gap: 12px; align-items: center; color: var(--sub); font-size: 12.5px; font-variant-numeric: tabular-nums; } .time span:last-child { text-align: right; }
input[type=range] { -webkit-appearance: none; appearance: none; width: 100%; height: 18px; cursor: pointer; background: linear-gradient(to right, var(--ink) var(--v, 0%), #ffffff2e var(--v, 0%)) center / 100% 4px no-repeat; border-radius: 2px; } input[type=range]:hover { background-image: linear-gradient(to right, var(--acc) var(--v, 0%), #ffffff2e var(--v, 0%)); } input[type=range]::-webkit-slider-thumb { -webkit-appearance: none; width: 13px; height: 13px; border-radius: 50%; background: var(--ink); } input[type=range]::-moz-range-thumb { width: 13px; height: 13px; border: 0; border-radius: 50%; background: var(--ink); }
.end { display: flex; align-items: center; justify-content: flex-end; gap: 16px; color: var(--sub); position: relative; } .end > button:hover { color: var(--ink); } .end > input { width: 112px; }
.pop { position: fixed; z-index: 20; background: #262126; border: 1px solid #ffffff1c; border-radius: 14px; padding: 8px; box-shadow: 0 18px 44px #000a; min-width: 210px; } .pop button { display: flex; gap: 11px; align-items: center; width: 100%; padding: 10px 12px; border-radius: 9px; font-weight: 550; text-align: left; } .pop button:hover { background: #ffffff14; } .eq { padding: 16px 18px; width: 250px; display: grid; gap: 12px; } .eq label { display: grid; gap: 4px; font-weight: 550; } .eq label span { display: flex; justify-content: space-between; } .eq p { font-size: 13px; color: var(--sub); }
dialog { margin: auto; background: #211c21; color: var(--ink); border: 1px solid #ffffff1c; border-radius: 18px; padding: 26px; width: min(380px, 90vw); } dialog::backdrop { background: #000a; } dialog input { width: 100%; height: 46px; padding: 0 16px; border-radius: 11px; background: #ffffff12; margin: 18px 0; } dialog div { display: flex; justify-content: flex-end; gap: 16px; }
.say { position: fixed; left: 50%; bottom: 116px; translate: -50% 0; background: var(--ink); color: #16110f; font-weight: 600; padding: 11px 20px; border-radius: 22px; z-index: 30; }

@media (max-width: 1180px) { .app { grid-template-columns: 210px minmax(0, 1fr); } .deck { display: none; } .deck.show { display: flex; position: fixed; z-index: 10; inset: 0 0 96px auto; width: min(420px, 100vw); } .bar { grid-template-columns: 190px minmax(0, 1fr) 210px; } }
@media (max-width: 760px) { .app { grid-template: minmax(0, 1fr) auto 62px / minmax(0, 1fr); } .main { grid-row: 1; padding: 18px 18px 26px; } .side { grid-row: 3; flex-direction: row; justify-content: space-around; padding: 6px 8px; overflow: visible; border-top: 1px solid var(--line); } .brand, .side h3, #lists { display: none; } .nav { flex-direction: column; gap: 3px; font-size: 12px; padding: 6px 4px; width: 74px; text-align: center; } .nav.on { background: none; }
  .bar { grid-row: 2; grid-template-columns: minmax(0, 1fr) auto; gap: 14px; padding: 9px 14px 0; border: 0; background: #211c21; } .mini { cursor: pointer; } .mini img { width: 44px; height: 44px; } .mid { display: contents; } .keys { gap: 14px; } .keys .pp { width: 42px; height: 42px; } .time { grid-column: 1 / -1; max-width: none; grid-template-columns: 1fr; } .time span { display: none; } .end { display: none; }
  .head { margin: 24px 0 14px; } .head h1 { font-size: 26px; } .big { grid-template-columns: 112px 1fr; gap: 16px; padding: 14px; align-items: center; } .big img { width: 112px; height: 112px; } .big h2 { font-size: 23px; } .big p { margin: 3px 0 11px; font-size: 15px; } .big .round { display: none; } .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px 14px; } .tile .over { opacity: 1; transform: none; } .row { padding: 8px 0; } .deck.show { inset: 0 0 132px; width: auto; padding: 60px 26px 0; } .deck .disc { width: min(78vw, 42vh); margin: 0 auto; } .say { bottom: 150px; } }
.shut { display: none; } @media (max-width: 1180px) { .shut { display: grid; position: absolute; right: 16px; top: 14px; z-index: 2; } }
@media (prefers-reduced-motion: reduce) { *, ::before, ::after { animation: none !important; transition: none !important; } }
</style>
</head>
<body>
<svg hidden><defs>
<g id="i-home"><path d="M4 11.500 12 5l8 6.500V20h-5.500v-5h-5v5H4Z"/></g><g id="i-find"><circle cx="11" cy="11" r="6.500"/><path d="m20 20-4.300-4.300"/></g><g id="i-heart"><path d="M12 20S4 15 4 9.300A4.300 4.300 0 0 1 12 7a4.300 4.300 0 0 1 8 2.300C20 15 12 20 12 20Z"/></g><g id="i-down"><path d="M12 4v11m0 0 4.500-4.500M12 15l-4.500-4.500M5 20h14"/></g><g id="i-check"><path d="m5 12.500 4.500 4.500L19 7.500"/></g><g id="i-plus"><path d="M12 5v14M5 12h14"/></g><g id="i-list"><path d="M4 7h11M4 12h11M4 17h7M18.500 10v8"/><circle cx="16.500" cy="18" r="2"/></g><g id="i-play"><path d="M8 5.200v13.600L19 12Z" fill="currentColor"/></g><g id="i-pause"><path d="M8.500 5.500v13M15.500 5.500v13" stroke-width="3.600"/></g><g id="i-next"><path d="m6 6 9 6-9 6Z" fill="currentColor"/><path d="M18.500 6v12"/></g><g id="i-prev"><path d="m18 6-9 6 9 6Z" fill="currentColor"/><path d="M5.500 6v12"/></g><g id="i-vol"><path d="M4 9.500v5h3.500L12 18.500v-13L7.500 9.500Z"/><path d="M15.500 9a4.500 4.500 0 0 1 0 6M18.300 6.500a8 8 0 0 1 0 11"/></g><g id="i-mute"><path d="M4 9.500v5h3.500L12 18.500v-13L7.500 9.500Z"/><path d="m16 9.500 5 5m0-5-5 5"/></g><g id="i-eq"><path d="M6 4v8m0 4v4M12 4v3m0 4v9M18 4v9m0 4v3M3.500 14h5M9.500 9h5M15.500 15h5"/></g><g id="i-new"><path d="M19.500 12a7.500 7.500 0 1 1-2.200-5.300L19.500 9M19.500 4.500V9H15"/></g><g id="i-clock"><circle cx="12" cy="12" r="8"/><path d="M12 7.500V12l3 2"/></g><g id="i-wait"><path d="M12 4a8 8 0 1 0 8 8"/></g><g id="i-x"><path d="m6 6 12 12M18 6 6 18"/></g><g id="i-words"><path d="M5 6h14M5 11h9M5 16h12"/></g>
</defs></svg>
<div class="app" id="app">
  <nav class="side" aria-label="Menü">
    <div class="brand"><svg viewBox="0 0 32 32"><circle cx="16" cy="16" r="16" fill="#ff5a4c"/><path fill="#17110f" d="M9.500 8.500H14v15H9.500ZM15.300 16l5-7.500h5L20.200 16l5.100 7.500h-5Z"/></svg>K Music</div>
    <button class="nav on" data-view="home"><svg viewBox="0 0 24 24"><use href="#i-home"/></svg><span>Keşfet</span></button>
    <button class="nav" data-view="search"><svg viewBox="0 0 24 24"><use href="#i-find"/></svg><span>Ara</span></button>
    <button class="nav" data-view="favs"><svg viewBox="0 0 24 24"><use href="#i-heart"/></svg><span>Favoriler</span></button>
    <button class="nav" data-view="downloads"><svg viewBox="0 0 24 24"><use href="#i-down"/></svg><span>İndirilenler</span></button>
    <h3>Çalma listeleri <button id="newList" aria-label="Yeni çalma listesi"><svg viewBox="0 0 24 24"><use href="#i-plus"/></svg></button></h3>
    <div id="lists"></div>
    <button class="nav update" id="update" hidden><svg viewBox="0 0 24 24"><use href="#i-down"/></svg><span id="updateText"></span></button>
  </nav>
  <main class="main" id="main">
    <form class="find" id="find" role="search"><svg viewBox="0 0 24 24"><use id="findIcon" href="#i-find"/></svg><input id="q" type="search" placeholder="Şarkı ya da sanatçı ara" aria-label="Şarkı ya da sanatçı ara" autocomplete="off" enterkeyhint="search"></form>
    <div id="view"></div>
  </main>
  <aside class="deck" id="deck" aria-label="Çalan şarkı">
    <button class="round shut" id="shut" aria-label="Kapat"><svg viewBox="0 0 24 24"><use href="#i-x"/></svg></button>
    <div class="disc"><div class="vinyl"><i></i><img id="label" alt="" hidden></div><svg class="arm" viewBox="0 0 100 180" aria-hidden="true"><circle cx="82" cy="22" r="15" fill="#e8e2df"/><circle cx="82" cy="22" r="7" fill="#a89fa3"/><path d="M82 22 74 112 46 150" fill="none" stroke="#f6f1ee" stroke-width="5" stroke-linejoin="round"/><path d="m50 141 9 8-15 18-11-9Z" fill="#17110f" stroke="#f6f1ee" stroke-width="2"/></svg></div>
    <div class="who"><div><h2 id="title">Bir şarkı seç</h2><p id="artist">Çalan şarkı burada döner</p></div><button class="round" id="fav" aria-label="Favorilere ekle" hidden><svg viewBox="0 0 24 24"><use href="#i-heart"/></svg></button></div>
    <div class="tabs"><button class="on" data-pane="next">Sıradaki</button><button data-pane="words">Sözler</button></div>
    <div class="pane" id="pane"></div>
  </aside>
  <footer class="bar">
    <div class="mini" id="mini"><img id="thumb" alt="" hidden><div><b id="title2">Çalan bir şey yok</b><small id="artist2"></small></div></div>
    <div class="mid"><div class="keys"><button id="prev" aria-label="Önceki"><svg viewBox="0 0 24 24"><use href="#i-prev"/></svg></button><button class="pp" id="pp" aria-label="Çal"><svg viewBox="0 0 24 24"><use id="ppIcon" href="#i-play"/></svg></button><button id="next" aria-label="Sonraki"><svg viewBox="0 0 24 24"><use href="#i-next"/></svg></button></div>
      <div class="time"><span id="now">0:00</span><input type="range" id="seek" min="0" max="1000" value="0" aria-label="Şarkıda ilerle"><span id="len">0:00</span></div></div>
    <div class="end"><button id="dl" aria-label="İndir" hidden><svg viewBox="0 0 24 24"><use href="#i-down"/></svg></button><button id="add" aria-label="Listeye ekle" hidden><svg viewBox="0 0 24 24"><use href="#i-plus"/></svg></button><button id="eq" aria-label="Ekolayzer"><svg viewBox="0 0 24 24"><use href="#i-eq"/></svg></button><button id="mute" aria-label="Sesi kapat"><svg viewBox="0 0 24 24"><use id="volIcon" href="#i-vol"/></svg></button><input type="range" id="vol" min="0" max="100" value="100" aria-label="Ses"></div>
  </footer>
</div>
<div class="pop" id="menu" hidden></div>
<div class="pop eq" id="eqBox" hidden><label><span>Bas <b id="bassV">0</b></span><input type="range" id="bass" min="-12" max="12" value="0"></label><label><span>Tiz <b id="trebV">0</b></span><input type="range" id="treb" min="-12" max="12" value="0"></label><p>Yalnızca indirilen şarkılarda etkilidir.</p></div>
<dialog id="ask"><form method="dialog"><h2>Yeni çalma listesi</h2><input id="name" maxlength="40" placeholder="Örneğin: Yol şarkıları" aria-label="Liste adı"><div><button type="button" class="text" id="no">Vazgeç</button><button class="go">Oluştur</button></div></form></dialog>
<div class="say" id="say" role="status" hidden></div>
<script>
'use strict';
const $ = id => document.getElementById(id), read = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) || d; } catch { return d; } }, write = (k, v) => localStorage.setItem(k, JSON.stringify(v));
/* everything that comes from outside is put in as text, never as HTML */
const el = (tag, o = {}, ...kids) => { const e = document.createElement(tag); for (const [k, v] of Object.entries(o)) { if (k === 'class') e.className = v; else if (k.startsWith('on')) e.addEventListener(k.slice(2), v); else if (v !== null && v !== undefined) e.setAttribute(k, v); } e.append(...kids.filter(k => k !== null && k !== undefined)); return e; };
const icon = n => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), u = document.createElementNS('http://www.w3.org/2000/svg', 'use'); s.setAttribute('viewBox', '0 0 24 24'); u.setAttribute('href', '#i-' + n); s.append(u); return s; }, use = (id, n) => $(id).setAttribute('href', '#i-' + n);
const picture = (t, o = {}) => el('img', { src: /^(https?:|data:image|\/)/.test(t.thumbnail || '') ? t.thumbnail : null, alt: '', loading: 'lazy', referrerpolicy: 'no-referrer', ...o });

let library = read('k_library_v2', {}); library.favs ||= []; library.downloads ||= []; let past = read('k_search_history', []);
let view = 'home', listName = '', home = [], homeWhy = '', found = [], foundFor = '', queue = [], at = -1, playing = null, pane = 'next', turn = 0;
const id = t => t.original_url || t.url, same = (a, b) => a && b && id(a) === id(b), has = (list, t) => list.some(x => same(x, t)), save = () => write('k_library_v2', library), names = () => Object.keys(library).filter(k => k !== 'favs' && k !== 'downloads');
let sayT; const say = s => { $('say').textContent = s; $('say').hidden = false; clearTimeout(sayT); sayT = setTimeout(() => $('say').hidden = true, 2600); };

/* ---------- sound: two players for online songs, so one can fade into the next, and one for downloaded songs; the equaliser works on all of them ---------- */
const A = new Audio(), B = new Audio(), L = new Audio(); let cur = A, volume = 1, muted = false, chain = null; const HUES = ['#7a5cff', '#1f9d8a', '#e0793a', '#c9446e', '#3f7fd6', '#a08a2f'];
const equalise = () => { if (chain) { chain.bass.gain.value = +$('bass').value; chain.treb.gain.value = +$('treb').value; } };
const wire = () => { if (chain) return; try { const c = new AudioContext(), bass = c.createBiquadFilter(), treb = c.createBiquadFilter(); bass.type = 'lowshelf'; bass.frequency.value = 180; treb.type = 'highshelf'; treb.frequency.value = 3800; for (const p of [A, B, L]) c.createMediaElementSource(p).connect(bass); bass.connect(treb).connect(c.destination); chain = { c, bass, treb }; equalise(); } catch (e) { console.warn(e); } };
const clock = s => { if (!isFinite(s)) return '0:00'; return Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0'); }, fillBar = (e, v) => e.style.setProperty('--v', v + '%');
const state = () => { const on = !!playing && !cur.paused; $('app').classList.toggle('playing', on); use('ppIcon', on ? 'pause' : 'play'); $('pp').setAttribute('aria-label', on ? 'Duraklat' : 'Çal'); };
for (const p of [A, B, L]) { p.addEventListener('timeupdate', () => { if (p !== cur || !p.duration || dragging) return; $('seek').value = p.currentTime / p.duration * 1000; fillBar($('seek'), p.currentTime / p.duration * 100); $('now').textContent = clock(p.currentTime); $('len').textContent = clock(p.duration); }); p.addEventListener('ended', () => p === cur && step(1)); p.addEventListener('error', () => again(p)); p.addEventListener('play', state); p.addEventListener('pause', state); }
let dragging = false;
/* a broken connection: go on from the same second, three times at most */
const again = p => { if (p !== cur || !p.getAttribute('src') || (p.tries = (p.tries || 0) + 1) > 3) return; const at = p.currentTime, me = turn; setTimeout(() => { if (me !== turn || p !== cur) return; p.src = p.getAttribute('src').split('?')[0] + '?' + p.tries; p.currentTime = at; p.play().catch(() => { }); }, 700); };
async function play(i, list = queue) {
  const t = list[i]; if (!t) return; queue = list.slice(); at = i; playing = t; const me = ++turn; paint(); $('app').classList.add('busy'); use('ppIcon', 'wait'); const slow = setTimeout(() => me === turn && say('Şarkı hazırlanıyor, birkaç saniye sürebilir'), 2000); let d = {};
  try { d = await (await fetch('/api/play', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(t) })).json(); } catch { }
  clearTimeout(slow); if (me !== turn) return; $('app').classList.remove('busy'); if (!d.success) { state(); return say('Bu şarkı şu an çalınamıyor'); }
  const next = t.url === 'local' ? L : cur === A ? B : A, old = cur; wire(); chain?.c.resume(); next.tries = 0; next.src = d.stream_url; next.volume = muted ? 0 : volume; cur = next;
  if (old !== next && !old.paused) { const f = setInterval(() => { if (old === cur) return clearInterval(f); if (old.volume > .1) old.volume = Math.max(0, old.volume - .1); else { clearInterval(f); old.pause(); } }, 50); }
  try { await next.play(); } catch (e) { if (e.name !== 'AbortError') say(e.name === 'NotAllowedError' ? 'Çalmak için oynat düğmesine bas' : 'Bu şarkı şu an çalınamıyor'); } state(); setTimeout(() => { const n = queue[(at + 1) % queue.length]; if (me === turn && n && n !== t && n.url !== 'local') post('/api/play', { ...clean(n), prepare: true }).catch(() => { }); }, 4000);
}
const post = (u, o) => fetch(u, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(o) }).then(r => r.json());
const toggle = () => { if (!playing) { const l = view === 'home' ? home : current(); if (l.length) play(0, l); return; } cur.paused ? cur.play().catch(() => { }) : cur.pause(); }, step = d => { if (!queue.length) return; if (d < 0 && cur.currentTime > 3) { cur.currentTime = 0; return; } play((at + d + queue.length) % queue.length); };
const loud = v => { volume = v; muted = v === 0; cur.volume = v; $('vol').value = v * 100; fillBar($('vol'), v * 100); use('volIcon', muted ? 'mute' : 'vol'); };

/* the colour of the cover paints the room */
const tint = src => new Promise(r => { const i = new Image(); i.crossOrigin = 'anonymous'; i.referrerPolicy = 'no-referrer'; i.onload = () => { try { const c = document.createElement('canvas'); c.width = c.height = 24; const x = c.getContext('2d'); x.drawImage(i, 0, 0, 24, 24); const p = x.getImageData(0, 0, 24, 24).data; let best = null, top = -1; for (let k = 0; k < p.length; k += 4) { const m = Math.max(p[k], p[k + 1], p[k + 2]), n = Math.min(p[k], p[k + 1], p[k + 2]), s = (m - n) * (m > 70 ? 1 : .3); if (s > top) { top = s; best = [p[k], p[k + 1], p[k + 2]]; } } const k = 205 / Math.max(...best, 1); r(top < 24 ? null : `rgb(${best.map(v => Math.min(255, Math.round(v * Math.max(1, k)))).join()})`); } catch { r(null); } }; i.onerror = () => r(null); i.src = src; });

/* ---------- pictures of the state ---------- */
const actions = t => { const got = has(library.downloads, t), fav = has(library.favs, t); return [el('button', { class: got ? 'done' : '', 'aria-label': got ? 'İndirileni sil' : 'İndir', onclick: e => { e.stopPropagation(); fetchSong(t, e.currentTarget); } }, icon(got ? 'check' : 'down')), el('button', { 'aria-label': 'Listeye ekle', onclick: e => { e.stopPropagation(); choose(t, e.currentTarget); } }, icon('plus')), el('button', { class: fav ? 'on-fav' : '', 'aria-label': fav ? 'Favorilerden çıkar' : 'Favorilere ekle', onclick: e => { e.stopPropagation(); like(t); } }, icon('heart'))]; };
const row = (t, i, list, small) => el('div', { class: 'row' + (same(t, playing) ? ' now' : ''), tabindex: 0, onclick: () => play(i, list), onkeydown: e => { if (e.key === 'Enter' && e.target === e.currentTarget) play(i, list); } }, picture(t), el('div', {}, el('b', {}, t.title), el('small', {}, t.artist)), small ? null : el('div', { class: 'tools' }, ...actions(t)));
const tile = (t, i, list) => el('div', { class: 'tile' + (same(t, playing) ? ' now' : ''), onclick: () => play(i, list) }, el('div', { class: 'art' }, picture(t), el('div', { class: 'over' }, el('button', { class: has(library.favs, t) ? 'on-fav' : '', 'aria-label': 'Favori', onclick: e => { e.stopPropagation(); like(t); } }, icon('heart')), el('button', { class: 'play', 'aria-label': t.title + ' çal', onclick: e => { e.stopPropagation(); play(i, list); } }, icon('play')))), el('b', {}, t.title), el('small', {}, t.artist));
const head = (h, p, ...more) => el('div', { class: 'head' }, el('div', {}, el('h1', {}, h), p ? el('p', {}, p) : null), ...more), current = () => view === 'favs' ? library.favs : view === 'downloads' ? library.downloads : view === 'list' ? library[listName] || [] : found;
function paint() {
  const v = $('view'), out = []; for (const b of document.querySelectorAll('.nav')) b.classList.toggle('on', b.dataset.view === view && (view !== 'list' || b.dataset.name === listName));
  if (view === 'home') {
    out.push(head('Senin için', homeWhy, el('button', { class: 'round', 'aria-label': 'Yenile', onclick: discover }, icon('new')))); if (!home.length) out.push(el('p', { class: 'empty' }, homeWhy === null ? 'Şarkılar getirilemedi. İnternet bağlantını kontrol et.' : 'Şarkılar hazırlanıyor…'));
    else { const t = home[0], big = el('section', { class: 'big' }, picture(t, { loading: 'eager' }), el('div', {}, el('h2', {}, t.title), el('p', {}, t.artist), el('div', { class: 'acts' }, el('button', { class: 'go', onclick: () => play(0, home) }, icon('play'), 'Çal'), el('button', { class: 'round' + (has(library.favs, t) ? ' on-fav' : ''), 'aria-label': 'Favori', onclick: () => like(t) }, icon('heart')), el('button', { class: 'round', 'aria-label': 'Listeye ekle', onclick: e => { e.stopPropagation(); choose(t, e.currentTarget); } }, icon('plus'))))); if (t.tint) big.style.setProperty('--mine', t.tint); else if (t.tint === undefined) { t.tint = null; tint(t.thumbnail).then(c => { t.tint = c; if (c) big.style.setProperty('--mine', c); }); } out.push(big, head('Bugünün seçkisi'), el('div', { class: 'grid' }, ...home.slice(1).map((t, i) => tile(t, i + 1, home)))); }
  } else if (view === 'search') {
    if (foundFor) out.push(head(foundFor, found.length ? found.length + ' sonuç' : ''), found.length ? el('div', { class: 'list' }, ...found.map((t, i) => row(t, i, found))) : el('p', { class: 'empty' }, 'Sonuç yok. Başka bir ad dene.'));
    else out.push(head('Son aramalar', '', past.length ? el('button', { class: 'text', onclick: () => { past = []; write('k_search_history', past); paint(); } }, 'Temizle') : null), past.length ? el('div', { class: 'past' }, ...past.map(q => el('button', { onclick: () => { $('q').value = q; search(q); } }, icon('clock'), q))) : el('p', { class: 'empty' }, 'Aradıkların burada durur.'));
  } else { const l = current(), n = { favs: ['Favoriler', 'Kalbe bastığın şarkılar burada toplanır.'], downloads: ['İndirilenler', 'İndirdiğin şarkılar internetsiz de çalar.'] }[view] || [listName, 'Bu liste boş. Bir şarkıdaki artıya basıp ekleyebilirsin.']; out.push(head(n[0], l.length ? l.length + ' şarkı' : '', view === 'list' ? el('button', { class: 'text', onclick: () => { if (confirm('“' + listName + '” listesi silinsin mi?')) { delete library[listName]; save(); go('home'); } } }, 'Listeyi sil') : null), l.length ? el('div', { class: 'list' }, ...l.map((t, i) => row(t, i, l))) : el('p', { class: 'empty' }, n[1])); }
  v.replaceChildren(...out);
  $('lists').replaceChildren(...names().map((n, i) => { const m = el('span', { class: 'pl' }, icon('list')); m.style.setProperty('--c', HUES[i % HUES.length]); return el('button', { class: 'nav' + (view === 'list' && n === listName ? ' on' : ''), 'data-view': 'list', 'data-name': n, onclick: () => go('list', n) }, m, el('span', {}, n)); }));
  const t = playing; for (const i of ['fav', 'dl', 'add', 'label', 'thumb']) $(i).hidden = !t; if (t) { $('title').textContent = $('title2').textContent = t.title; $('artist').textContent = $('artist2').textContent = t.artist; if ($('thumb').getAttribute('src') !== t.thumbnail) { $('thumb').src = $('label').src = t.thumbnail; tint(t.thumbnail).then(c => playing === t && document.documentElement.style.setProperty('--acc', c || '#ff5a4c')); if ('mediaSession' in navigator) navigator.mediaSession.metadata = new MediaMetadata({ title: t.title, artist: t.artist, artwork: [{ src: t.thumbnail }] }); } $('fav').classList.toggle('on-fav', has(library.favs, t)); $('dl').classList.toggle('done', has(library.downloads, t)); $('dl').replaceChildren(icon(has(library.downloads, t) ? 'check' : 'down')); document.title = t.title + ' · K Music'; }
  side();
}
let wordsFor = null;
async function side() {
  for (const b of document.querySelectorAll('[data-pane]')) b.classList.toggle('on', b.dataset.pane === pane); const p = $('pane');
  if (pane === 'next') { const l = queue.length ? Array.from({ length: Math.min(8, queue.length - 1) }, (_, k) => (at + 1 + k) % queue.length) : []; p.replaceChildren(...(l.length ? l.map(i => row(queue[i], i, queue, true)) : [el('p', { class: 'empty' }, 'Sırada şarkı yok.')])); return; }
  if (!playing) return p.replaceChildren(el('p', { class: 'empty' }, 'Önce bir şarkı çal.')); if (wordsFor === playing) return; const t = wordsFor = playing; p.replaceChildren(el('p', { class: 'empty' }, 'Sözler aranıyor…')); let d = {}; try { d = await (await fetch(`/api/lyrics?artist=${encodeURIComponent(t.artist)}&title=${encodeURIComponent(t.title)}`)).json(); } catch { } if (pane === 'words' && wordsFor === t) p.replaceChildren(el('div', { class: 'words' }, d.lyrics || 'Sözler bulunamadı.'));
}
const go = (v, n = '') => { view = v; listName = n; if (v === 'search') foundFor = ''; paint(); $('main').scrollTop = 0; if (v === 'search') $('q').focus(); };

/* ---------- what the buttons do ---------- */
const ask = async q => (await (await fetch('/api/search?q=' + encodeURIComponent(q))).json()).results || [];
async function search(q) { q = q.trim(); if (!q) return; past = [q, ...past.filter(x => x !== q)].slice(0, 15); write('k_search_history', past); use('findIcon', 'wait'); try { found = await ask(q); } catch { found = []; say('Aramaya ulaşılamadı'); } use('findIcon', 'find'); foundFor = q; view = 'search'; paint(); $('main').scrollTop = 0; }
async function discover() { const pool = [...new Set([...past, ...library.favs.map(t => t.artist).filter(a => a && a !== 'Bilinmeyen')])], seeds = ['Top Hits', 'Global Top 50', 'Viral Müzikler', 'Pop Hits', 'Türkçe Pop'], pick = a => a[Math.floor(Math.random() * a.length)], s = pool.length ? pick(pool) : ''; home = []; homeWhy = s ? s + ' dinlediğin için' : 'Bugün için seçtiklerimiz'; if (view === 'home') paint(); try { home = await ask(s ? s + ' mix' : pick(seeds)); } catch { } if (!home.length) homeWhy = null; if (view === 'home') paint(); }
const like = t => { const i = library.favs.findIndex(x => same(x, t)); i < 0 ? library.favs.push(clean(t)) : library.favs.splice(i, 1); save(); paint(); }, clean = ({ tint, ...t }) => t;
async function fetchSong(t, b) { if (!t) return; if (has(library.downloads, t)) { library.downloads = library.downloads.filter(x => !same(x, t)); save(); return paint(); } b.replaceChildren(icon('wait')); try { const d = await (await fetch('/api/download_track', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(clean(t)) })).json(); if (!d.success) throw 0; library.downloads.push({ ...clean(t), url: 'local', original_url: id(t), local_filename: d.local_filename }); save(); say('İndirildi'); } catch { say('İndirilemedi'); } paint(); }
function choose(t, b) { const m = $('menu'), r = b.getBoundingClientRect(); if (!t) return; m.replaceChildren(...names().map(n => el('button', { onclick: () => { m.hidden = true; if (has(library[n], t)) return say('Zaten bu listede'); library[n].push(clean(t)); save(); say(n + ' listesine eklendi'); paint(); } }, icon('list'), n)), el('button', { onclick: () => { m.hidden = true; make(t); } }, icon('plus'), 'Yeni liste')); m.hidden = false; m.style.left = Math.max(10, Math.min(innerWidth - m.offsetWidth - 10, r.right - m.offsetWidth)) + 'px'; m.style.top = Math.max(10, r.bottom + m.offsetHeight + 8 > innerHeight ? r.top - m.offsetHeight - 8 : r.bottom + 8) + 'px'; }
let forSong = null; const make = t => { forSong = t; $('name').value = ''; $('ask').showModal(); };
$('ask').querySelector('form').addEventListener('submit', e => { const n = $('name').value.trim(); if (!n || library[n] || n === '__proto__') { e.preventDefault(); if (n) say('Bu adda bir liste var'); return; } library[n] = forSong ? [clean(forSong)] : []; save(); paint(); }); $('no').onclick = () => $('ask').close();
for (const b of document.querySelectorAll('.side > .nav')) b.onclick = () => go(b.dataset.view); for (const b of document.querySelectorAll('[data-pane]')) b.onclick = () => { pane = b.dataset.pane; wordsFor = null; side(); };
$('newList').onclick = () => make(null); $('find').onsubmit = e => { e.preventDefault(); search($('q').value); $('q').blur(); }; $('pp').onclick = toggle; $('next').onclick = () => step(1); $('prev').onclick = () => step(-1); $('fav').onclick = () => playing && like(playing); $('dl').onclick = e => fetchSong(playing, e.currentTarget); $('add').onclick = e => { e.stopPropagation(); choose(playing, e.currentTarget); };
$('seek').oninput = () => { dragging = true; fillBar($('seek'), $('seek').value / 10); }; $('seek').onchange = () => { dragging = false; if (cur.duration) cur.currentTime = $('seek').value / 1000 * cur.duration; }; $('vol').oninput = () => loud($('vol').value / 100); let before = 1; $('mute').onclick = () => { if (muted) loud(before || 1); else { before = volume; loud(0); } };
$('eq').onclick = e => { e.stopPropagation(); const b = $('eqBox'), r = $('eq').getBoundingClientRect(); b.hidden = !b.hidden; b.style.left = Math.min(innerWidth - 262, r.left - 100) + 'px'; b.style.bottom = innerHeight - r.top + 14 + 'px'; }; for (const [i, o] of [['bass', 'bassV'], ['treb', 'trebV']]) { const f = () => { $(o).textContent = $(i).value; fillBar($(i), (+$(i).value + 12) / 24 * 100); equalise(); }; $(i).oninput = f; f(); }
$('mini').onclick = () => { if (matchMedia('(max-width:1180px)').matches && playing) $('deck').classList.toggle('show'); }; $('shut').onclick = () => $('deck').classList.remove('show');
document.addEventListener('click', e => { if (!$('menu').contains(e.target)) $('menu').hidden = true; if (!$('eqBox').contains(e.target)) $('eqBox').hidden = true; });
addEventListener('keydown', e => { if (e.target.matches('input') || $('ask').open) return; const k = { ' ': toggle, MediaPlayPause: toggle, MediaTrackNext: () => step(1), ArrowRight: () => step(1), MediaTrackPrevious: () => step(-1), ArrowLeft: () => step(-1) }[e.key]; if (!k || e.key === ' ' && e.target.matches('button')) return; e.preventDefault(); k(); });
if ('mediaSession' in navigator) for (const [k, f] of [['play', toggle], ['pause', toggle], ['previoustrack', () => step(-1)], ['nexttrack', () => step(1)]]) navigator.mediaSession.setActionHandler(k, f);
/* the Windows program says when a newer version is out and installs it */
fetch('/api/version').then(r => r.json()).then(v => { if (!v.newer) return; const b = $('update'); $('updateText').textContent = 'Sürüm ' + v.newer + ' hazır'; b.hidden = false; b.onclick = async () => { b.disabled = true; $('updateText').textContent = 'İndiriliyor…'; const d = await post('/api/update', {}).catch(() => ({})); if (!d.success) { b.disabled = false; $('updateText').textContent = 'Yeniden dene'; say(d.error || 'Güncelleme yapılamadı'); } else $('updateText').textContent = 'Kuruluyor…'; }; }).catch(() => { });
loud(1); paint(); discover();
</script>
</body>
</html>
'''

@app.route('/')
def index(): return render_template_string(HTML_TEMPLATE)

@lru_cache(maxsize=30)
def cached_ytmusic_search(query):
    ytmusic_instance = get_ytmusic()
    results = ytmusic_instance.search(query, filter='songs', limit=15)
    parsed = []
    for item in results:
        artist = item.get('artists', [{'name': 'Bilinmeyen'}])[0]['name']
        thumbs = item.get('thumbnails', [])
        thumb_url = thumbs[-1]['url'] if thumbs else ''
        parsed.append({'title': item['title'], 'artist': artist, 'thumbnail': thumb_url, 'url': f"https://www.youtube.com/watch?v={item['videoId']}"})
    return parsed

@app.route('/api/search')
def api_search():
    q = request.args.get('q', '')
    if not q: return jsonify({'results': []})
    try: return jsonify({'results': cached_ytmusic_search(q)})
    except Exception as e: return jsonify({'results': []})

@app.route('/api/download_track', methods=['POST'])
def api_download_track():
    data = request.json
    vid_id = song_id(data.get('original_url') or data.get('url'))
    if not vid_id: return jsonify({'success': False, 'error': 'Geçersiz adres'})
    try:
        filename = f"{vid_id}.m4a"
        filepath = os.path.join(DOWNLOAD_FOLDER, filename)
        if not os.path.exists(filepath):
            with yt_dlp.YoutubeDL({**ydl_opts, 'outtmpl': filepath}) as ydl: ydl.download([f'https://www.youtube.com/watch?v={vid_id}'])
        return jsonify({'success': True, 'local_filename': filename})
    except Exception as e: return jsonify({'success': False, 'error': str(e)})

# --- ÇALMA ---
# YouTube yeni bir ses adresini ilk saniyelerde reddeder (403) ve adresler birkaç saatte eskir.
# Bu yüzden ses tarayıcıya doğrudan değil buradan verilir: doğru an beklenir, eskiyen adres yenilenir.
sources, source_locks, sources_guard = {}, {}, threading.Lock()

def source(vid, fresh=False):
    with sources_guard: lock = source_locks.setdefault(vid, threading.Lock())
    with lock:
        s = sources.get(vid)
        if fresh and s and time.time() - s['made'] > 20: s = None
        if s and s['until'] > time.time(): return s
        with yt_dlp.YoutubeDL(ydl_opts) as ydl: info = ydl.extract_info(f'https://www.youtube.com/watch?v={vid}', download=False)
        if 'manifest' in info['url'] or not str(info.get('protocol', '')).startswith('http'): raise ValueError('no direct stream')
        m = re.search(r'[?&]expire=(\d+)', info['url'])
        s = {'url': info['url'], 'headers': info.get('http_headers') or {}, 'made': time.time(), 'ready': info.get('available_at') or 0, 'until': min(int(m.group(1)) - 600 if m else time.time() + 3600, time.time() + 5 * 3600)}
        with sources_guard:
            sources[vid] = s
            for old in sorted(sources, key=lambda k: sources[k]['made'])[:-60]: sources.pop(old); source_locks.pop(old, None)
        return s

def fetch_part(vid, start, end):
    wait, last = 0, None
    for attempt in range(7):
        s = source(vid, fresh=attempt > 2)
        pause = max(wait, min(s['ready'] - time.time(), 15))
        if pause > 0: time.sleep(pause)
        try:
            with urllib.request.urlopen(urllib.request.Request(s['url'], headers={**s['headers'], 'Range': f'bytes={start}-{end}'}), timeout=10) as r:
                return r.read(), r.headers.get('Content-Range', ''), r.headers.get('Content-Type', 'audio/mp4')
        except urllib.error.HTTPError as e:
            if e.code == 416: raise
            wait, last = 1.5, e
        except (OSError, http.client.HTTPException) as e: wait, last = .3, e  # kopan bağlantı
    raise IOError(f'stream refused: {last!r}')

PART = 1 << 19
@app.route('/stream/<vid>')
def stream(vid):
    if not re.fullmatch(r'[\w-]{11}', vid, re.ASCII): abort(404)
    m = re.fullmatch(r'bytes=(\d+)-(\d*)', request.headers.get('Range', 'bytes=0-'))
    if not m: abort(416)
    start = int(m.group(1)); end = min(int(m.group(2)) if m.group(2) else start + PART - 1, start + PART - 1)
    try:
        body, about, kind = fetch_part(vid, start, end)
    except urllib.error.HTTPError: abort(416)
    except Exception as e:
        log.error('%s %s-%s: %r', vid, start, end, e); abort(502)
    return Response(body, 206, {'Content-Type': kind, 'Content-Range': about, 'Accept-Ranges': 'bytes', 'Cache-Control': 'no-store'})

@app.route('/api/play', methods=['POST'])
def api_play():
    data = request.json
    if data.get('url') == 'local':
        name = data.get('local_filename')
        if local_name(name) and os.path.exists(os.path.join(DOWNLOAD_FOLDER, name)): return jsonify({'success': True, 'stream_url': f'/local_stream/{name}'})
    vid = song_id(data.get('original_url') or data.get('url'))
    if not vid: return jsonify({'success': False})
    try:
        if data.get('prepare'): source(vid)
        else: fetch_part(vid, 0, 1023)
        return jsonify({'success': True, 'stream_url': f'/stream/{vid}'})
    except Exception: return jsonify({'success': False})

@app.route('/local_stream/<filename>')
def local_stream(filename):
    if not local_name(filename): abort(404)
    return send_from_directory(DOWNLOAD_FOLDER, filename, mimetype='audio/mp4')

@lru_cache(maxsize=50)
def cached_lyrics(artist, title):
    a = artist.replace(' - Topic', '').replace('VEVO', '').strip()
    t = re.sub(r'\(.*?\)|\[.*?\]', '', title).split(' ft.')[0].split(' feat.')[0].strip()
    search_query = f"{a} {t}".strip()
    display_title = f"{a} - {t}"
    try:
        url = f"https://lrclib.net/api/search?q={urllib.parse.quote(search_query)}"
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=4) as r:
            data = json.loads(r.read().decode('utf-8'))
            if data and len(data) > 0:
                lyrics = data[0].get('plainLyrics')
                if lyrics: return {'lyrics': lyrics, 'cleaned_title': display_title}
        return {'lyrics': f'"{display_title}" için sözler bulunamadı.', 'cleaned_title': display_title}
    except Exception as e: return {'lyrics': f'"{display_title}" için sözler bulunamadı.', 'cleaned_title': display_title}

@app.route('/api/lyrics')
def api_lyrics(): return jsonify(cached_lyrics(request.args.get('artist', ''), request.args.get('title', '')))

@app.route('/api/version')
def api_version(): return jsonify({'version': VERSION, 'newer': None})

if __name__ == '__main__':
    # PORT değişkeni bulut sunucuları (Render, Heroku vb.) için hayatidir.
    port = int(os.environ.get("PORT", 5000))
    print(f"K Music Bulut Sunucusu Başlatılıyor... Port: {port}")
    serve(app, host='0.0.0.0', port=port, threads=12)
