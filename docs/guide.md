# Guide

Everything simple-ytdlp can do, in detail. The basics are in the [README](../README.md), answers to common problems in the
[questions](faq.md).

**Downloading:** [Adding links](#adding-links) · [Quality](#quality) · [Music](#music) · [Pause and resume](#pause-and-resume) ·
[Options of one download](#options-of-one-download)<br>
**Many videos:** [Playlists](#playlists) · [Subscriptions](#subscriptions) · [Groups and folders](#groups-and-folders) ·
[Keeping order](#keeping-order)<br>
**The app:** [In the background](#in-the-background) · [Browser extension](#browser-extension) · [Settings](#settings) ·
[Keyboard](#keyboard) · [Updates](#updates) · [Without installing](#without-installing) · [Command line](#command-line)

## Adding links

- Paste one or many links with **Ctrl+V** (Mac: **⌘V**) anywhere in the window, or drag a link, a text with links, a
  `.txt` list or an internet shortcut onto it. **File → Import list …** reads a text file.
- Two downloads run at a time; the settings allow up to four.
- **The same video twice?** The app jumps to its card, and retries it if it had failed. In another format it is a new
  download with its own file name. If you deleted the file, pasting the link downloads it again.
- **Live streams** are marked **LIVE** and recorded until they end.
- **Watch the clipboard for links** (Settings … → General) adds every link you copy, in any program.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="img/step1-paste-dark.png">
    <img src="img/step1-paste-light.png" alt="Paste the link into the field at the top, or click Paste from clipboard" width="720">
  </picture>
</p>

## Quality

The switch at the top applies to everything you add: **Video** in the quality you choose, or **Audio**. **Also save
audio** gives you the video and a separate audio file.

Every waiting card also has its own quality button. It shows what you will really get (**1080p**, **4K**, **MP3**) and
offers only what this video has, with the approximate size. For the videos of a playlist this is looked up in the
background, so it appears after a moment.

Videos are saved as MP4 that plays on phones, TVs and in QuickTime. Switch that off under **Settings … → Video and
audio** if you prefer the website's original format.

## Music

MP3, M4A and Opus files get artist, title, album, track number and a square cover. If a video does not name an album,
the playlist it was added from counts as the album, and its place there as the track number. Switch this off under
**Settings … → Video and audio**.

## Pause and resume

**Pause** keeps what has been downloaded, **Resume** continues at that spot.

- **Connection lost:** the app tries again by itself, up to five times (after 3, 10, 30, 60 and 120 seconds).
- **App closed:** running downloads are paused and can be resumed at the next start. The whole queue is kept.
- **Crash or power cut:** the same, and the end of the unfinished file is fetched again so it is not damaged.
- **Start over** in a card's menu deletes the partial data.

A few servers cannot continue a download; those start again from the beginning.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="img/pause-resume-dark.png">
    <img src="img/pause-resume-light.png" alt="A running download with a Pause button, a paused one with a Resume button, and one that retries after a connection problem" width="760">
  </picture>
</p>

## Options of one download

Right-click a waiting card and choose **Options …** (or select it and press Enter):

- an exact format from the website's list, subtitles, a folder of its own
- only a part of the video (start and end, optionally cut exactly)
- chapter markers, or one file per chapter
- extra yt-dlp arguments

**Apply to all waiting** copies the choices to the rest of the queue.

## Playlists

Paste a playlist link and choose the videos from a list. A link to one video *inside* a playlist downloads only that
video, unless you turn off **Single video only** under **Settings … → Downloads**.

**Add the same playlist again** to bring your copy up to date. The list shows what is new, what you have, which files
are missing and what failed. Only what you lack is ticked, and it joins the same group and folder.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="img/playlist-dark.png">
    <img src="img/playlist-light.png" alt="The window for choosing the videos of a playlist" width="640">
  </picture>
</p>

## Subscriptions

**Tools → Subscriptions …**: paste the link of a channel or playlist and click **Subscribe**. New videos then download by
themselves, in the format selected at that moment. What is there already is not downloaded. The app checks when it starts
and every few hours while it runs.

Select a subscription to give it its own rules:

- **Keep** all videos, or only the newest 5, 10, 20 or 50. The oldest then goes to the **trash** when a new one has been
  downloaded. Only files this subscription downloaded itself (since version 3.6) are touched.
- **Skip Shorts** and **Skip live streams**.
- **Choose folder …** sends its videos somewhere else, e.g. into your music folder.

## Groups and folders

The videos of a playlist or subscription share one header with their progress and remaining size. Click it to fold the
group. Its button downloads, pauses or resumes everything; its **⋯** menu changes the quality, the folder and more.

Files go to the most specific folder you chose:

1. the download's own (**⋯ → Options … → Save to**)
2. its group's or subscription's (**⋯ → Choose folder …**)
3. a folder named after the playlist or channel, inside the standard folder (can be switched off for one group in its
   menu, or for new ones under **Settings … → Downloads**)
4. the standard folder (**Save to** at the bottom left)

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="img/groups-dark.png">
    <img src="img/groups-light.png" alt="A playlist as a group with its header, and a folded subscription below it" width="760">
  </picture>
</p>

## Keeping order

- **Search and sort** appear above the list with more than one download. Sorting the same way again reverses it.
  Downloads start from the top.
- **Select several** with Shift or Ctrl/⌘ and right-click to act on all of them.
- **History** keeps finished downloads: open them again, show them in their folder or download them once more. A click on a
  column title sorts.
- **Drag a finished card** into a folder, a chat or an editor to use the file.
- **Queue → Start at a set time …** starts later. **Queue → When the queue is done** puts the computer to sleep or shuts it
  down, after a countdown you can cancel.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="img/step3-files-dark.png">
    <img src="img/step3-files-light.png" alt="A finished download with the Show button, and the Save to folder at the bottom" width="720">
  </picture>
</p>

## In the background

The app starts with your computer, out of sight, and keeps running when you close its window. Change both under
**Settings … → General**.

| | After closing the window | Open it again | Quit |
|---|---|---|---|
| **Windows** | in the tray, next to the clock | click the tray icon | right-click the icon → **Quit** |
| **Mac** | in the Dock and the menu bar | click the Dock icon | **⌘Q** |
| **Linux** | in the tray, or minimized on desktops without one | click the tray icon or the window in the taskbar | **File → Quit** |

The tray icon's menu shows progress, speed and the running downloads. It also adds a link from the clipboard, pauses and
resumes, checks subscriptions, looks for updates and opens recent files. Click a "Done" notification to see the new file.

## Browser extension

Install it from the [Chrome Web Store](https://chromewebstore.google.com/detail/simple-ytdlp-send-to-app/fdogebppaahhhnchljpgkjbfibdjkion) (also for Edge, Brave, Opera, Vivaldi) or from
[Firefox Add-ons](https://addons.mozilla.org/firefox/addon/simple-ytdlp-send-to-app/) (Firefox 140 or newer).

- **Click its icon** on a video or playlist page to send the page to the app (or press Alt+Shift+D). The app has to be running.
- **Right-click a link** for **Download link with simple-ytdlp**, or **as MP3**.
- **In its settings** you choose whether the icon fetches video or audio.

The app asks once before it accepts an extension. To take that back, use **Forget paired browsers** under **Settings … →
Login and network**; the switch above it turns the connection off completely. If Firefox asks for access to the app on this
computer, allow it.

<p align="center">
  <img src="../extension/store/screenshot-1.png" alt="The extension's popup says 'Added to the download list' and the video shows up in the app" width="720">
</p>

## Settings

**Settings …** (Ctrl+, or ⌘,) has a page per topic. Changes apply at once.

| Page | What is there |
|---|---|
| **General** | light or dark, language, start with the computer, what closing the window does, clipboard |
| **Downloads** | skip what you have already, folders per channel or playlist, parallel downloads, speed limit, file names |
| **Video and audio** | MP4, subtitles and their languages, music tags, thumbnail, chapters, SponsorBlock |
| **Login and network** | cookies from your browser, proxy, browser extension |
| **Advanced** | extra yt-dlp arguments, profiles |

A **profile** stores all of this together with quality and folder under a name, e.g. "Music" or "Archive".

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="img/settings-dark.png">
    <img src="img/settings-light.png" alt="The settings window" width="520">
  </picture>
</p>

## Keyboard

On a Mac use ⌘ instead of Ctrl and Option instead of Alt.

| Key | Action |
|---|---|
| Ctrl+V | paste links |
| Ctrl+Enter | download / resume all |
| Ctrl+. | pause all |
| ↑ ↓ Home End, Shift+↑ ↓ | move / extend the selection |
| Space | pause or resume the selected downloads |
| Enter | options of the selected download |
| Delete | remove the selected downloads |
| Ctrl+F | search the queue |
| Ctrl+A | select all |
| Alt+↑ / Alt+↓ | move the selected downloads in the queue |
| Ctrl+1 / 2 / 3 | Queue / History / Log |
| Ctrl+, | settings |

## Updates

- **yt-dlp** updates itself (daily check at startup, or **Tools → Update yt-dlp**).
- **The app itself** shows a banner ("A new version of simple-ytdlp is available") when a newer release exists
  on GitHub. **"Update now"** downloads it (checksum-verified), replaces the running program and restarts it; your
  settings are kept. "Release page" opens the download page instead. The check is silent if you are offline.
  - Windows (installed): the new setup is downloaded and run without questions; it installs over the old
    version and starts the program again.
  - Linux (AppImage) and the single-file programs: the file is replaced in place. It must be in a folder you can
    write to.
  - macOS: `simple-ytdlp.app` is replaced; it has to be in Applications (or another folder of yours) - started
    straight from the disk image or the Downloads folder, macOS runs it from a read-only location and the
    automatic update falls back to the manual download.
  - If anything goes wrong the old version stays in place and you get the release page link.
- If macOS still refuses to open the app: `xattr -dr com.apple.quarantine simple-ytdlp.app`

## Without installing

- **Windows:** [simple-ytdlp-windows.zip](https://github.com/WhisperScript/simple-ytdlp/releases/latest/download/simple-ytdlp-windows.zip) - unzip it and double-click `simple-ytdlp.exe`.
- **Linux:** [simple-ytdlp-linux.tar.gz](https://github.com/WhisperScript/simple-ytdlp/releases/latest/download/simple-ytdlp-linux.tar.gz) - `tar xzf simple-ytdlp-linux.tar.gz && ./simple-ytdlp`

They do the same but take a few seconds longer to open. You can switch to the installed version at any time; settings,
queue and history are kept.

If a Linux system lacks what AppImages need, `./simple-ytdlp-x86_64.AppImage --appimage-extract-and-run` works.

## Command line

The same program works without the window when you give it links:

    uv run simple-ytdlp.py "https://youtube.com/watch?v=XXXX"
    uv run simple-ytdlp.py -a urls.txt -m mp3 -o ~/Music --archive
    uv run simple-ytdlp.py URL --mode video1080 --subs --thumb --by-uploader

Modes: `video` (best quality), `video2160`, `video1440`, `video1080`, `video720`, `video480`, `mp3`, `m4a`, `opus`.

Video **and** audio in one go: with a video mode, `--also-audio mp3` (or `m4a` / `opus`) keeps the video and
additionally saves a separate audio file with the same name (in the window: "Also save audio").

    uv run simple-ytdlp.py URL -m video1080 --also-audio mp3

Unknown flags are passed on to yt-dlp unchanged:

    uv run simple-ytdlp.py URL --playlist-items 1-5
    uv run simple-ytdlp.py URL --simulate          # only check, download nothing

The default output folder is `~/Downloads/yt-dlp`. Failed URLs end up there in `failed.log`; with `--archive`,
`archive.txt` remembers videos that were already downloaded, so running the same list again only fetches what is
new (handy for cron). For private or age-restricted videos use `--cookies-from-browser chrome`, or the browser
dropdown in the settings. Without links, or with `--gui`, the window opens.

How to get the script and uv: [development.md](development.md#run-it-from-source).
