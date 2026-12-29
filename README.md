<h1 align="center">simple-ytdlp</h1>

<p align="center">
  <b>Save videos and music from YouTube and many other websites - with a simple window.</b><br>
  Free · no account · no ads · for Windows, macOS and Linux · in English and German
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
  <a href="#features">Features</a> ·
  <a href="#browser-extension">Browser extension</a> ·
  <a href="docs/guide.md">Guide</a> ·
  <a href="docs/faq.md">Questions</a>
</p>

## Download

| Your computer | Download | Then |
|---|---|---|
| **Windows** | [simple-ytdlp-setup.exe](https://github.com/WhisperScript/simple-ytdlp/releases/latest/download/simple-ytdlp-setup.exe) | run it (no administrator rights needed) |
| **Mac** with an Apple chip | [simple-ytdlp-macos.dmg](https://github.com/WhisperScript/simple-ytdlp/releases/latest/download/simple-ytdlp-macos.dmg) | drag the app onto **Applications** |
| **Mac** with an Intel chip | [simple-ytdlp-macos-intel.dmg](https://github.com/WhisperScript/simple-ytdlp/releases/latest/download/simple-ytdlp-macos-intel.dmg) | drag the app onto **Applications** |
| **Linux** | [simple-ytdlp-x86_64.AppImage](https://github.com/WhisperScript/simple-ytdlp/releases/latest/download/simple-ytdlp-x86_64.AppImage) | `chmod +x` it and start it |

Which Mac do you have? Apple menu → **About This Mac** says "Chip: Apple M…" or "Processor: Intel …".

**Your system warns once**, because the app is not signed with a paid developer certificate:

- **Windows:** click **More info**, then **Run anyway**.
- **Mac:** open **System Settings → Privacy & Security**, scroll down and click **Open Anyway**.

On its first start the app fetches the tools it needs, which takes a few seconds. It keeps them up to date and
tells you when a new version of itself is out. There are also [versions that need no installation](docs/guide.md#without-installing).

## How it works

1. **Copy a link** in your browser and paste it into the app with **Ctrl+V** (Mac: **⌘V**).
2. **Choose** video or audio and the quality at the top.
3. **Done?** Click **Show** on the card to see your file. The **Save to** button at the bottom left sets the folder.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/step2-choose-dark.png">
    <img src="docs/img/step2-choose-light.png" alt="The Video / Audio switch, the quality menu and the option to also save the audio" width="720">
  </picture>
</p>

## Features

- **Real qualities:** each card offers only what the video really has, with the approximate size.
- **Nothing is lost:** pause and resume at any time. Lost connections, a closed app and even a crash continue where they stopped.
- **[Playlists](docs/guide.md#playlists):** pick the videos you want. Add the playlist again later and only the new ones are fetched.
- **[Subscriptions](docs/guide.md#subscriptions):** new videos of a channel or playlist download by themselves.
- **[Music](docs/guide.md#music):** MP3, M4A or Opus with artist, album, track number and a square cover.
- **[Groups and folders](docs/guide.md#groups-and-folders):** playlists and subscriptions stay together, each in its own folder.
- **[In the background](docs/guide.md#in-the-background):** keeps downloading with the window closed. The tray icon shows progress and speed.
- **[Much more](docs/guide.md):** subtitles, only a part of a video, chapters, SponsorBlock, speed limit, start at a set time, profiles, live streams, a [command line](docs/guide.md#command-line).

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/groups-dark.png">
    <img src="docs/img/groups-light.png" alt="A playlist as a group with its header, and a folded subscription below it" width="760">
  </picture>
</p>

## Browser extension

One click on a video page sends it to the app. Install it for
[Chrome, Edge, Brave and other Chromium browsers](https://chromewebstore.google.com/detail/simple-ytdlp-send-to-app/fdogebppaahhhnchljpgkjbfibdjkion) or for [Firefox](https://addons.mozilla.org/firefox/addon/simple-ytdlp-send-to-app/).

The first time, the app asks whether to allow the extension: choose **Yes**. It only talks to the app on your own
computer. [More about it](docs/guide.md#browser-extension)

## Help

- **Every download suddenly fails?** The website changed something: **Tools → Update yt-dlp**, then **Retry**.
- **A video needs a login?** Choose your browser under **Settings … → Login and network → Cookies from browser**.
- **Anything else?** See the [questions and answers](docs/faq.md) or [report a problem](https://github.com/WhisperScript/simple-ytdlp/issues).

simple-ytdlp is a tool, like a web browser: respect copyright and the terms of the websites you use it with.

## Development

The app is written in Python with Qt and uses [yt-dlp](https://github.com/yt-dlp/yt-dlp) and FFmpeg. Running it from
source, tests, builds and releases are described in [docs/development.md](docs/development.md).

## License

[MIT](LICENSE). The programs include or download other components under their own licenses, listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
