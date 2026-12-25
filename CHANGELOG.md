# Changelog

## 3.0.0

Everything the KMusic 2.0 desktop program could do is now in the new K Music.

### New
- **Spotify:** paste the link of a public playlist or album and its songs are found and saved as a list, with no limit of 100 songs
- **Song finder:** names the song playing around you or on your PC
- **Artists:** pages with the popular songs and similar artists, following, and suggested artists on the home page
- **Discover** learns from what you play; a song from the home page or a search goes on with songs like it
- **Lyrics that follow the song:** click a line to jump there
- **Video** of the song, in step with the sound
- **Whole screen** view and a **mini player** that stays on top of other windows
- **Repeat** a list or one song, **shuffle**, play next, rename lists, remove songs from lists
- **Equaliser** with five bands and presets, and up to three times the volume
- **Discord** can show what you are listening to
- **Shortcuts that work everywhere:** Ctrl+Alt+Space, right and left
- **Settings:** sound quality, how much of what you played stays on the disk, and more
- **Lists from KMusic 2.0** can be copied over in Settings

### Changed
- Songs you played stay on the disk (2 GB at most, adjustable) and start at once the next time
- Resting the mouse on a song prepares it, so it starts sooner
- Songs start in 1 to 5 seconds instead of 8 or more, videos open sooner too
- The home page fills quickly on weak connections and starts with known songs instead of long compilations

## 1.0.0

### New
- **Windows installer:** K Music now installs like any other program and opens in its own window. No Python needed, no administrator rights
- **Updates:** the program says when a new version is out and installs it with one click
- **Equaliser** also works on songs that are not downloaded

### Fixed
- **Playing online songs:** YouTube refuses a new audio address for the first seconds, which could stop a song from starting. K Music now waits for the right moment, prepares the next song in advance and goes on by itself after a broken connection
- The server only accepts YouTube song addresses and its own downloaded files
