<h1 align="center">simple-ytdlp</h1>

<p align="center">
  <b>Save videos and music from YouTube and many other websites - with a simple window.</b><br>
  Free · no account · no ads · for Windows, macOS and Linux
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/hero-dark.png">
    <img src="docs/img/hero-light.png" alt="The simple-ytdlp window with a few downloads" width="760">
  </picture>
</p>

<p align="center">
  <a href="#download">Download</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#what-else-it-can-do">What else</a> ·
  <a href="#questions">Questions</a> ·
  <a href="#for-power-users">Power users</a> ·
  <a href="#for-developers">Developers</a>
</p>

## Download

| Your computer | Download | Then |
|---|---|---|
| **Windows** | [simple-ytdlp-setup.exe](https://github.com/WhisperScript/simple-ytdlp/releases/latest/download/simple-ytdlp-setup.exe) | run it - it installs for you only, no administrator rights needed |
| **Mac** with an Apple chip (M1, M2, M3, M4 …) | [simple-ytdlp-macos.dmg](https://github.com/WhisperScript/simple-ytdlp/releases/latest/download/simple-ytdlp-macos.dmg) | open it and drag **simple-ytdlp** onto **Applications** |
| **Mac** with an Intel chip | [simple-ytdlp-macos-intel.dmg](https://github.com/WhisperScript/simple-ytdlp/releases/latest/download/simple-ytdlp-macos-intel.dmg) | open it and drag **simple-ytdlp** onto **Applications** |
| **Linux** | [simple-ytdlp-x86_64.AppImage](https://github.com/WhisperScript/simple-ytdlp/releases/latest/download/simple-ytdlp-x86_64.AppImage) | make it executable and start it: `chmod +x simple-ytdlp-x86_64.AppImage && ./simple-ytdlp-x86_64.AppImage` |

Not sure which Mac you have? Apple menu → **About This Mac**: "Chip: Apple M…" means Apple chip, "Processor: Intel …" means Intel.
All versions are on the [Releases page](https://github.com/WhisperScript/simple-ytdlp/releases).

**Opening it the first time** - the app is free and not signed with a paid developer certificate, so your
system warns once:

- **Windows:** if "Windows protected your PC" appears when you start the setup, click **More info**, then
  **Run anyway**. Afterwards simple-ytdlp is in the Start menu; remove it like any program under
  **Settings → Apps**.
- **Mac:** if macOS says it cannot check the app, open **System Settings → Privacy & Security**, scroll down and
  click **Open Anyway** (older macOS: right-click the app → **Open**).
- **Linux:** the AppImage is one file - keep it wherever you like. On its first start it adds itself to your
  application menu. (Very few systems lack what AppImages need; there
  `./simple-ytdlp-x86_64.AppImage --appimage-extract-and-run` works.)

On the very first start the app fetches the tools it needs (a few seconds, internet required). After that it just works.

<details>
<summary><b>I would rather have a single file without installing anything</b></summary>

Still there: [simple-ytdlp-windows.zip](https://github.com/WhisperScript/simple-ytdlp/releases/latest/download/simple-ytdlp-windows.zip)
(unzip, double-click `simple-ytdlp.exe`) and
[simple-ytdlp-linux.tar.gz](https://github.com/WhisperScript/simple-ytdlp/releases/latest/download/simple-ytdlp-linux.tar.gz)
(`tar xzf simple-ytdlp-linux.tar.gz && ./simple-ytdlp`). They do the same, but unpack themselves at every start
and therefore take a few seconds longer to open. If you used one of them so far, you can switch any time: install
the version from the table and delete the old file - settings, queue and history are kept.
</details>

## How it works

### 1. Copy a link and paste it

Copy the address of a video from your browser, then press **Ctrl+V** (Mac: **Cmd+V**) in the app - or click
**Paste from clipboard**. The video appears as a card with its picture and title, and the download starts.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/step1-paste-dark.png">
    <img src="docs/img/step1-paste-light.png" alt="Paste the link into the field at the top, or click Paste from clipboard" width="720">
  </picture>
</p>

### 2. Video or audio?

Choose **Video** (pick the quality) or **Audio** to keep only the sound as MP3, M4A or Opus - handy for music and
podcasts. **Also save audio** gives you the video *and* a separate audio file in one go.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/step2-choose-dark.png">
    <img src="docs/img/step2-choose-light.png" alt="The Video / Audio switch, the quality menu and the option to also save the audio" width="720">
  </picture>
</p>

### 3. Get your file

When a card says **✓ Done**, click **Show** to open the folder with your file. Files are saved in
`Downloads/yt-dlp` inside your user folder; the **Save to** button at the bottom changes that.
Finished downloads stay in the **History** tab, where you can open them again or download them once more.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/step3-files-dark.png">
    <img src="docs/img/step3-files-light.png" alt="A finished download with the Show button, and the Save to folder at the bottom" width="720">
  </picture>
</p>

<sub>The pictures were taken on Linux; fonts look slightly different on Windows and macOS.</sub>

## What else it can do

### Playlists - pick what you want

Paste a playlist link and a list opens first. Untick the videos you don't want, press **Add … to queue** - done.
(A link to a single video that happens to be part of a playlist only downloads that video. Turn off
"Single video only" in the settings if you want the whole playlist then.)

**Paste the same playlist again** to bring your copy up to date: the list then shows what you have already, what is
new and which files have gone missing, and only the new and missing ones are ticked. They join the playlist's group
and folder.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/playlist-dark.png">
    <img src="docs/img/playlist-light.png" alt="The window for choosing the videos of a playlist" width="640">
  </picture>
</p>

### Playlists and subscriptions stay together

The videos of a playlist - and the new videos of a subscription - arrive as a **group**: one header with the name,
the progress of the whole group and its remaining size. Click the header to fold the group into a single line; its
button downloads, pauses or resumes all of it, and the **⋯** menu changes the quality for all, clears what is
finished or removes the group. A playlist of a hundred songs no longer buries everything else in the list.

Groups are also filed together: their downloads go into a folder named after the playlist or channel inside your
download folder. Switch that off for one group in its menu, or for all new ones under **Settings … → Downloads**.

**A place of your own choice.** Everything normally goes to the folder at the bottom left ("Save to"). You can
send things elsewhere:

- one **group**: its **⋯** menu → **Choose folder …**
- a **subscription**, for all videos to come: **Tools → Subscriptions …**, select it, **Choose folder …**
  (music subscriptions into your music folder, the rest where it always goes)
- a **single download**: **⋯ → Options … → Save to**

The most specific choice wins: the download's own folder, then its group's, then the standard folder.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/groups-dark.png">
    <img src="docs/img/groups-light.png" alt="A playlist as a group with its header, and a folded subscription below it" width="800">
  </picture>
</p>

### Pause and continue - nothing is lost

Press **Pause** and what has been downloaded stays on your disk; **Resume** carries on at exactly that spot, so
nothing is fetched twice. **Pause all** and **Resume all** do the same for the whole list.

- **Internet dropped?** The app waits a few seconds and continues by itself (up to five times), and tells you
  what it is doing. Problems a retry cannot fix - a private video, a removed video - are explained on the card.
- **Closed the app in the middle of a download?** The downloads are paused and continue the next time you start it.
- **Crash or power cut?** Same thing - and before continuing, the app re-checks the end of the half-finished
  file so the finished video is not damaged.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/pause-resume-dark.png">
    <img src="docs/img/pause-resume-light.png" alt="A running download with a Pause button, a paused one with a Resume button, and one that retries after a connection problem" width="800">
  </picture>
</p>

### Send videos from your browser - one click

Install the **simple-ytdlp browser extension** - one click on a video or playlist page sends it to the app. Right-click
any link for **Download link with simple-ytdlp** (or **as MP3**), and in the extension's settings choose whether the
icon fetches video or audio.

| Browser | Install |
|---|---|
| **Chrome**, **Edge**, **Brave**, Opera, Vivaldi (all Chromium browsers) | [Chrome Web Store](https://chromewebstore.google.com/detail/simple-ytdlp-send-to-app/fdogebppaahhhnchljpgkjbfibdjkion) |
| **Firefox** (140 or newer) | [Firefox Add-ons](https://addons.mozilla.org/firefox/addon/simple-ytdlp-send-to-app/) |

<p align="center">
  <img src="extension/store/screenshot-1.png" alt="The extension's popup says 'Added to the download list' and the video shows up in the app" width="720">
</p>

1. Start the app (it has to be running - by default it starts with your computer and stays in the background).
2. Click the extension's icon on a video page. The first time, the app asks **once** whether to allow the extension - choose **Yes**.
3. That is it. The extension only ever talks to the app on your own computer.

Who can use it: only an extension you allowed in the app - a website cannot add anything (see the FAQ below).
Switch it off completely under **Settings … → Login and network → Browser extension**. If Firefox asks for access to the
app on this computer, allow it (**Add-ons → the extension → Permissions**).

*Without a store* (to try a new version): download `simple-ytdlp-extension.zip` (Chrome) or
`simple-ytdlp-extension-firefox.zip` from the [latest release](https://github.com/WhisperScript/simple-ytdlp/releases/latest),
unzip it, and in Chrome open `chrome://extensions`, switch on **Developer mode**, **Load unpacked** and pick the folder;
in Firefox open `about:debugging#/runtime/this-firefox`, **Load Temporary Add-on …** and pick the `manifest.json`
(Firefox forgets it when you close the browser).

### Keep it running in the background

When you close the window, simple-ytdlp keeps running - downloads go on, and the browser extension has something to talk
to. It also starts with your computer, quietly and out of sight, so it is simply there when you need it. Both are
switched on by default and can be changed under **Settings … → General** (*Start with the computer*, *When I close the
window*).

| | Close button | Open it again | Quit for real |
|---|---|---|---|
| **Windows** | the window goes to the tray (the icons next to the clock; maybe behind the small arrow) | click the tray icon | right-click the tray icon → **Quit** |
| **Mac** | the window hides; the program stays in the Dock and shows an icon in the menu bar | click its Dock icon, or the menu-bar icon → **Open** | **⌘Q** or the menu-bar icon → **Quit** |
| **Linux** | the window goes to the tray (on desktops without tray icons it is minimized instead) | click the tray icon (or the window in the taskbar) | **File → Quit** or the tray menu |

**The tray menu does more than open and quit** (on a Mac: the icon in the menu bar). It shows how far everything is,
the speed and the running downloads - live, while the menu is open - and lets you add a link from the clipboard,
pause and resume, check your subscriptions, look for updates, and open what was downloaded recently, all without
the window. A click on
the "Done" notification shows the new file in its folder.

Starting the program again while it runs just brings its window to the front. Choose *Quit the app* for the close button
if you want the old behaviour (it asks first while downloads are running). *Start with the computer* uses the system's
own mechanism - a registry entry on Windows, a Login Item (launch agent) on a Mac, an autostart entry on Linux - and can
also be undone there.

### Pick the quality per video

Every waiting download has a small quality button on its card. It shows what you will really get - **1080p**, **4K**,
**MP3** - and its menu offers only what this video actually has, with the approximate size of each choice. An old
clip that exists in 480p at most is not offered in 4K. The size also shows next to "Waiting", so you know what is
coming before you start. For the videos of a playlist this is looked up in the background, one after the other, so
the real resolutions appear on the cards after a moment. Picking something there changes this one download; everything else follows the Video / Audio
and quality setting at the top.

### Subscribe to channels and playlists

**Tools → Subscriptions …**: paste the link of a channel or playlist and click **Subscribe**. From then on its new
videos are added to the queue and downloaded by themselves - in the format that was selected when you subscribed.
What is there already is not downloaded; only what appears later. The app looks when it starts and every few hours
while it runs (it keeps running in the background, see below).

Select a subscription to set its own rules below the list:

- **Keep** all videos (the default) or only the newest 5, 10, 20 or 50. With a limit, the oldest video goes to the
  **trash** whenever a new one has been downloaded. Only files that this subscription downloaded itself (since v3.6)
  are ever touched, and nothing is deleted for good.
- **Skip Shorts** and **Skip live streams** leave those out.

### Music with proper tags

MP3, M4A and Opus files get artist, title, album and track number and a square cover, so music players sort them
properly. If a video does not name an album, the playlist it was added from counts as the album and its place in it as
the track number. Switch it off under **Settings … → Video and audio**.

### More

- **Search and sort:** with more than one download a search field and a **Sort** button appear above the list
  (**Ctrl+F** / **⌘F**). Sort orders the queue by title, channel, length, size or status - downloads start from the
  top; choosing the same order again turns it round. In the History, click a column title to sort by it.
- **Drag the file out:** drag a finished card into a folder, a chat or an editor to use the file right away.
- **Progress at a glance:** while downloads run, the icon in the Dock or task bar carries a progress bar.
- **In your language:** English or German - follows your computer, or choose under **Settings … → General → Language** (no restart needed).
- **Drag and drop:** drag a link, some text with links, or a `.txt` list / internet shortcut onto the window.
- **Plays everywhere:** by default videos are saved as MP4 (H.264 + AAC when the website offers them), so they
  open on phones, TVs and in QuickTime. Turn it off in the settings if you prefer the original format.
- **Overnight:** *Queue → Start at a set time …* starts the queue later; *Queue → When the queue is done* puts the
  computer to sleep or shuts it down (after a 30-second countdown you can cancel). The app warns when the disk is nearly full.
- **Live streams** are marked **LIVE** and recorded until the stream ends.
- **Many links at once:** paste as many as you like; they wait in line and download two at a time (up to four in the settings).
- **Same video twice?** A video is in the list once per format - paste it again and the app jumps to its card (a failed one is retried). Want it as MP3 or in another quality? That is a new download, saved under its own file name. Deleted the file? Paste the link again and it downloads again. ("Skip already downloaded" in the settings only skips videos that are in the History *and* still on your disk.)
- **Finished?** You get a notification when everything is done (also when the window is in the tray).
- **Light or dark:** follows your system; change it under **View → Theme**.
- **Everything in one place:** the **Settings …** button has subtitles, speed limit, file names, proxy and more.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/settings-dark.png">
    <img src="docs/img/settings-light.png" alt="The settings window" width="520">
  </picture>
</p>

## Questions

<details>
<summary><b>Is it safe? Why does my computer warn me?</b></summary>

Windows and macOS warn about every app that is not signed with a paid developer certificate - that is all
the warning means. The source code is open for everyone to read right here. The app only talks to the website
of the video you give it and to GitHub (to fetch its helper tools and to look for updates). (If you use the browser
extension, the app also listens on a port that only your own computer can reach - see below.)
</details>

<details>
<summary><b>The browser extension says "simple-ytdlp is not running"</b></summary>

Start the app first - the extension hands links to the running app, it cannot start it. (With *Start with the computer* on, which is the default, it is already running in the background after you log in.) If the app is running and it
still does not connect, check **Settings … → Login and network → Browser extension** (the switch must be on) and that no firewall or
security program blocks local connections (`127.0.0.1`). The icon's right-click menu entries and the keyboard
shortcut (Alt+Shift+D) behave the same.
</details>

<details>
<summary><b>Is the browser extension safe?</b></summary>

It reads the address of the page you click on and sends it to the app on your own computer - nothing else, to nobody
else ([privacy policy](extension/PRIVACY.md)). The app listens on `127.0.0.1` only, answers only requests that come
from a browser *extension* (a web page is refused, and so is any request that is not addressed to this computer), and
asks you once before it accepts a new extension. **Settings … → Forget paired browsers** takes the permission back,
and the switch next to it closes the door completely.
</details>

<details>
<summary><b>How do I stop it from starting with my computer or staying in the background?</b></summary>

**Settings … → General**: switch off *Start with the computer*, and set *When I close the window* to *Quit the app*.
Windows tray: right-click the icon → **Quit**. On a Linux desktop without tray icons (GNOME shows them only with an
extension) the window is minimized to the taskbar instead.
</details>

<details>
<summary><b>Where are my files? Can I change the folder?</b></summary>

In `Downloads/yt-dlp` inside your user folder. Click **Save to …** at the bottom left: **Change folder …**
picks another one, **Open folder** shows it.
</details>

<details>
<summary><b>A video says "Age-restricted", "Private video" or "YouTube wants a login"</b></summary>

Some videos are only shown to logged-in users. Open **Settings …**, choose the browser you are logged in with under
**Cookies from browser**, then press **Retry** on the card. The app only reads the login from your browser to
ask the website for the video.
</details>

<details>
<summary><b>A card says "ffprobe is missing"</b></summary>

Some downloads (for example videos that come in separate picture and sound streams) need a second helper tool,
ffprobe. Use **Tools → Get ffmpeg tools** (about 150 MB, once; Windows and Linux), then press **Retry**. On a Mac:
`brew install ffmpeg`.
</details>

<details>
<summary><b>"The browser's cookies cannot be read"</b></summary>

Chrome (especially on Windows) locks its cookies while it is open and encrypts them in a way other programs often cannot read.
Close the browser, choose **Firefox** or **Edge** under Settings → **Cookies from browser**, or export a `cookies.txt`
file (browser extensions such as "Get cookies.txt LOCALLY" do that) and pick it under **Cookies file**.
</details>

<details>
<summary><b>Suddenly every download fails</b></summary>

The website probably changed something. Use **Tools → Update yt-dlp**, then **Retry**. The app also checks for
an update by itself once a day.
</details>

<details>
<summary><b>Which websites work?</b></summary>

YouTube and a lot of others - everything the open-source tool [yt-dlp](https://github.com/yt-dlp/yt-dlp) knows, see
its [list of supported sites](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md). If a site
is not on the list, the card tells you the link is not supported.
</details>

<details>
<summary><b>How do I update the app?</b></summary>

A banner appears when a new version is out: **What's new** shows the changes, **Update now** installs it. The app downloads it, replaces itself and restarts;
your settings stay. On a Mac, keep the app in **Applications** (not in Downloads) so it can replace itself.
Or simply download the new version from the [Releases page](https://github.com/WhisperScript/simple-ytdlp/releases/latest).
</details>

<details>
<summary><b>I used the old "ytdl" - is this the same app?</b></summary>

Yes, it was renamed. Settings, history and tools are moved over on the first start. Versions up to 2.0 cannot update
themselves to the new name - download the new version once from Releases, then the built-in update works again.
</details>

<details>
<summary><b>How do I uninstall it?</b></summary>

Delete the app. To remove its settings and helper tools as well, delete the data folder:
Windows `%LOCALAPPDATA%\simple-ytdlp`, macOS `~/Library/Application Support/simple-ytdlp`,
Linux `~/.local/share/simple-ytdlp`. Your downloaded videos are not touched.
</details>

<details>
<summary><b>Is this legal?</b></summary>

simple-ytdlp is a tool, like a web browser - you are responsible for what you save. Respect copyright and the
terms of the websites; download what you have the right to keep.
</details>

---

## For power users

### In the window

- **Per download:** right-click a card (or double-click it, or press Enter; finished ones open their file
  instead) to change just that download: video/audio quality, subtitles on or off, an exact format picked from the real format
  list (video + audio rows are combined), only a part of the video (start/end, optionally an exact re-encoded
  cut), chapters (embed markers, one file per chapter) and extra yt-dlp arguments. "Apply to all waiting"
  copies the choices to the rest of the queue. The menu also copies the link, opens it in the browser and
  shows finished files.
- **Settings (whole queue):** the *Settings …* button (Cmd/Ctrl+comma) opens a window sorted by topic: subtitles with
  your own languages, embedded thumbnail, skip already downloaded, folder per channel, file name template,
  SponsorBlock, chapters, speed limit, proxy, cookies from a browser, extra yt-dlp arguments, parallel downloads,
  start automatically (on by default).
- **Profiles:** save the current settings under a name ("Music", "Archive", …) and load them with one click.
- **Clipboard watcher:** optionally adds every link you copy, in any program.
- **Select and act on many:** click, Shift-click (range) and Ctrl/Cmd-click (add) select cards; the right-click
  menu and the keys below work on the whole selection. The list only builds the rows you can see, so a
  playlist with thousands of videos scrolls as smoothly as three links.
- **Resume in detail:** *Pause* keeps the `.part` file and *Resume* continues with an HTTP range request - the same idea
  as `rsync --partial`. Automatic retries wait 3, 10, 30, 60 and 120 seconds ("Download all" skips the
  wait). After a crash the last MiB of a partial file is fetched again (fragment downloads such as HLS/DASH
  track their state themselves and are left alone). *Start over* deletes the partial data. Servers that do not
  support range requests cannot continue - yt-dlp then starts over by itself.
- **The queue survives a restart:** waiting, paused and failed items are restored, with their options and partial data.
- **Clear error messages** on the card; the log (with filter and copy button) keeps the raw output.
- **Menu bar:** native on every system (top of the screen on macOS), with keyboard shortcuts.

On macOS use Cmd instead of Ctrl and Option instead of Alt.

| Key | Action |
|---|---|
| Ctrl+V | paste links |
| Ctrl+Enter | download / resume all |
| Ctrl+. | pause all |
| ↑ ↓ Home End, Shift+↑ ↓ | move / extend the selection |
| Space | pause or resume the selected downloads |
| Enter | options of the selected download |
| Delete | remove the selected downloads |
| Ctrl+A | select all |
| Alt+↑ / Alt+↓ | move the selected downloads in the queue |
| Ctrl+1 / 2 / 3 | Queue / History / Log |
| Ctrl+, | settings |

### Updates in detail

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

### Command line

The same program, without the window when you give it links:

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

### Run it from the script

The starter `simple-ytdlp.py` and the folder `simple_ytdlp/` next to it. With [uv](https://docs.astral.sh/uv/) the
machine needs **nothing** except uv itself - Python, the packages (Qt for the window) and ffmpeg are fetched on first
start and kept in a cache. yt-dlp and deno are downloaded into the user data folder.

1. Install uv - macOS / Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`,
   Windows (PowerShell): `powershell -c "irm https://astral.sh/uv/install.ps1 | iex"`. Then open a new terminal.
2. Get the code (`git clone https://github.com/WhisperScript/simple-ytdlp`, or **Code → Download ZIP** on GitHub)
   and start it in that folder: `uv run simple-ytdlp.py`
   (on macOS/Linux also `./simple-ytdlp.py` - the shebang line calls uv).

Without uv, an existing Python (3.10 or newer for the window) works too:
`pip install PySide6-Essentials imageio-ffmpeg certifi`, then `python3 simple-ytdlp.py`. The command line alone
needs neither Qt nor a display.

### What happens automatically

- **ffmpeg:** a system ffmpeg is preferred; if there is none, a bundled binary (`imageio-ffmpeg`) is used. It lacks
  ffprobe - standard cases such as mp3 extraction and video merging work fine (tested).
- **JS engine:** YouTube needs one, otherwise high-resolution formats are missing. The program downloads deno on
  first start; an existing deno/node/bun is used otherwise.
- **Playlists:** in the window "Single video only" is on by default, so a video URL with `&list=…` does not pull in
  the whole playlist.
- **Windows:** no flashing console windows from subprocesses.
- Settings and the downloaded tools live in the user data folder (Windows `%LOCALAPPDATA%\simple-ytdlp`,
  macOS `~/Library/Application Support/simple-ytdlp`, Linux `~/.local/share/simple-ytdlp`).

## For developers

### Tests

    python -m pip install pyflakes
    python -m pyflakes simple-ytdlp.py simple_ytdlp tests docs extension
    python -m unittest discover -s tests -v

The code: `simple-ytdlp.py` only starts the program. `simple_ytdlp/core.py` is everything without a window (settings,
yt-dlp arguments and output parsing, queue and history files, the browser extension's endpoint, autostart, updates),
`simple_ytdlp/cli.py` the command line, and `simple_ytdlp/gui/` the window, built with Qt (PySide6): `window.py` (the
main window and what happens in it), `queue.py` (the painted download cards), `dialogs.py`, `theme.py` (colours,
light/dark, icon).

Texts are written in English in the code. `simple_ytdlp/i18n.py` puts them into the chosen language: finished windows
are translated as a whole (`theme.localize`; each widget remembers its English text, so the language can change while
the program runs), texts with changing parts are templates (`tr("{n} links", n=3)`) or
matched by the patterns in `simple_ytdlp/lang_de.py`, the German table. A test checks that every text the windows
are built from is in that table.

- `tests/test_core.py` - the parts without a window (argument building, parsers, resume helpers, queue storage, ...).
- `tests/test_gui.py` - the real window, driven with a fake yt-dlp (`tests/fake_ytdlp.py`): the list,
  selection and keys, menus, pause/resume, automatic retries, options, persistence.
- `tests/test_resume_e2e.py` - the real yt-dlp against a local HTTP server that supports Range requests, throttles
  and drops connections; every finished file must be bit-identical to the source.
- `tests/test_real_ytdlp.py` - real yt-dlp and ffmpeg: video + audio in one go, exact cuts.
- `tests/test_extension_package.py`, `tests/test_extension_e2e.py` - the browser extension: manifest and permissions,
  and a real Chromium (Playwright) with the extension loaded that clicks the real popup against the running window.

The window tests need PySide6 (`pip install PySide6-Essentials yt-dlp imageio-ffmpeg pillow`) and skip themselves
without it. They need no display: the window is rendered off screen (Qt's `offscreen` platform; set
`QT_QPA_PLATFORM=xcb` or similar to watch them). They use a temporary data folder, never your real settings. They run
on every pull request (`.github/workflows/ci.yml`: `test` on Python 3.9 and 3.12 for the core, `gui` on Linux,
`gui-desktop` on Windows and macOS).

### Screenshots

The pictures in this README are generated by `docs/make_screenshots.py` (made-up downloads, light and dark,
with call-outs) - run it again after changing the look (needs PySide6 and Pillow, no display):

    python docs/make_screenshots.py

### The browser extension

The extension lives in `extension/` (Manifest V3, no build step, no dependencies). The app side is the `Bridge` class in
`simple_ytdlp/core.py`: a tiny HTTP endpoint on `127.0.0.1:17653-17657` (`POST /v1/status`, `POST /v1/add`) that only accepts
requests whose `Origin` is a browser extension and whose `Host` is its own address, and that asks the user once per
extension. Run the browser test with `pip install playwright && playwright install chromium`, then
`xvfb-run -a python -m unittest tests.test_extension_e2e -v`.

Publishing (both are live: [Chrome Web Store](https://chromewebstore.google.com/detail/simple-ytdlp-send-to-app/fdogebppaahhhnchljpgkjbfibdjkion), [Firefox Add-ons](https://addons.mozilla.org/firefox/addon/simple-ytdlp-send-to-app/)): raise `version` in `extension/manifest.json`, take `simple-ytdlp-extension.zip` (Chrome Web Store, Edge
Add-ons) and `simple-ytdlp-extension-firefox.zip` (addons.mozilla.org) from the release - or build them with
`python extension/store/pack.py [--firefox]` - and upload them in the
[Chrome developer dashboard](https://chrome.google.com/webstore/devconsole) and the
[Firefox developer hub](https://addons.mozilla.org/developers/). Listing texts, permission justifications and the pictures
are in `extension/store/` (`listing.md`, `listing-firefox.md`; `make_assets.py` regenerates the pictures). CI lints the
Firefox package with Mozilla's `web-ext`.

### Building the programs

The workflow [.github/workflows/build.yml](.github/workflows/build.yml) builds Windows, macOS (Apple chip and
Intel) and Linux. Started by hand (**Actions → Build → Run workflow**) without a tag it only produces downloadable
artifacts. Locally, e.g. on Windows:

    pip install pyinstaller PySide6-Essentials imageio-ffmpeg certifi pillow
    python simple-ytdlp.py --make-icons build-assets
    pyinstaller --windowed --name simple-ytdlp --distpath dist-dir --workpath build-dir --icon build-assets/icon.ico --collect-all imageio_ffmpeg --exclude-module PIL --exclude-module tkinter simple-ytdlp.py
    dist-dir\simple-ytdlp\simple-ytdlp.exe --self-test
    iscc /DAppVersion=3.1 packaging\windows\simple-ytdlp.iss

(The icon files are drawn by the program itself - that is all Pillow is needed for. `--self-test` opens the packaged
window off screen once and reports through its exit code whether that worked.)

PyInstaller writes the program as a folder; what is published is made from it:

| | Published | Made by |
|---|---|---|
| Windows | `simple-ytdlp-setup.exe` - installs for the current user into `%LOCALAPPDATA%\Programs\simple-ytdlp` | [Inno Setup](https://jrsoftware.org/isinfo.php), `packaging/windows/simple-ytdlp.iss` |
| macOS | `simple-ytdlp-macos*.dmg` (and the same app as `.zip` - that is what the program updates itself with) | `hdiutil` |
| Linux | `simple-ytdlp-x86_64.AppImage` | `packaging/linux/make_appimage.sh` with [appimagetool](https://github.com/AppImage/appimagetool) |

Windows and Linux additionally get the single-file programs (`pyinstaller --onefile …`, in
`simple-ytdlp-windows.zip` and `simple-ytdlp-linux.tar.gz`): versions before 3.1 update themselves with these files.
The program knows which kind it is (`install_kind()` in `simple_ytdlp/core.py`) and fetches the matching file. Before
the installer replaces files it runs `simple-ytdlp.exe --quit`, which asks a running copy to pause its downloads and
quit. The workflow tries all of it on the build machine: every packaged program has to start, and the Windows setup
has to install, update a running program and uninstall again.

### Package managers (winget, Homebrew)

Every release has `simple-ytdlp-package-manifests.zip` attached: the winget manifest and a Homebrew cask for that
version, with the right checksums (`packaging/make_manifests.py` writes them). Publishing them is a manual step,
because both live in other repositories:

- **winget:** copy the folder `winget/manifests/…` from the zip into a fork of
  [microsoft/winget-pkgs](https://github.com/microsoft/winget-pkgs) and open a pull request (or let
  `wingetcreate update WhisperScript.simple-ytdlp` do it). After it is merged: `winget install WhisperScript.simple-ytdlp`.
- **Homebrew:** put `homebrew/Casks/simple-ytdlp.rb` into a tap, a repository named `homebrew-tap` under your
  account. Then: `brew install --cask --no-quarantine WhisperScript/tap/simple-ytdlp`. (The official cask
  repository only takes signed apps.)

### Publishing a release

**Actions → Build → Run workflow**, enter the tag (e.g. `v2.3`) and optional release notes. The workflow writes
the tag into the app as its version number (`v2.3` → `2.3`), builds everything, creates the tag on the selected
branch and publishes the release. Or push a tag: `git tag v2.3 && git push origin v2.3`.

Use a higher number every time (`v2.3`, `v2.4`, `v2.10`, …) - that is how running apps recognize that something
newer exists.

## License

[MIT](LICENSE) - use it, change it, share it. The programs include or download other components (yt-dlp, FFmpeg and
more) under their own licenses, listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
