# Third-party components

simple-ytdlp itself is licensed under the [MIT License](LICENSE). The programs on the
[Releases page](https://github.com/WhisperScript/simple-ytdlp/releases) bundle, and the app downloads, the components
below. They keep their own licenses; follow the links for the full texts and the source code.

## Inside the downloadable programs (Windows, macOS, Linux)

| Component | License | Where |
|---|---|---|
| Python and its standard library | PSF License | https://docs.python.org/3/license.html |
| PyInstaller (packages the program) | GPL-2.0-or-later with an exception that allows distributing the packaged programs under any license | https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt |
| **Qt 6** (the window: Qt Core, Gui, Widgets and their plugins) | **LGPL-3.0** | https://www.qt.io/licensing/open-source-lgpl-obligations, source: https://download.qt.io/official_releases/qt/ |
| PySide6 and Shiboken6 (Qt for Python) | LGPL-3.0 | https://doc.qt.io/qtforpython-6/licenses.html, source: https://code.qt.io/cgit/pyside/pyside-setup.git/ |
| Libraries that come with Qt (ICU, FreeType, HarfBuzz, libpng, libjpeg-turbo, zlib, PCRE2, double-conversion and others) | permissive licenses (Unicode, FTL, MIT, libpng, IJG/BSD, zlib, BSD) | https://doc.qt.io/qt-6/licenses-used-in-qt.html |
| Inno Setup (the Windows installer and uninstaller) | Inno Setup License (permissive, modified BSD) | https://jrsoftware.org/files/is/license.txt |
| AppImage runtime (starts the Linux AppImage) | MIT | https://github.com/AppImage/type2-runtime |
| certifi (certificate bundle) | MPL-2.0 | https://github.com/certifi/python-certifi |
| imageio-ffmpeg (Python wrapper) | BSD-2-Clause | https://github.com/imageio/imageio-ffmpeg |
| **FFmpeg** (static build shipped by imageio-ffmpeg) | **GPL-3.0-or-later** (built with `--enable-gpl --enable-version3`) | https://ffmpeg.org/, build: https://johnvansickle.com/ffmpeg/ |

## Downloaded by the app when you use it

| Component | License | Where |
|---|---|---|
| yt-dlp (does the downloading) | Unlicense (public domain) | https://github.com/yt-dlp/yt-dlp |
| FFmpeg build with ffprobe (Tools → Get ffmpeg tools) | GPL-3.0-or-later | https://github.com/yt-dlp/FFmpeg-Builds |

## About the LGPL libraries (Qt, PySide6)

Qt and PySide6 are included unmodified, as separate library files that the program loads when it starts (on Windows
and Linux the single-file program unpacks them into a temporary folder; in the Mac app they are inside
`simple-ytdlp.app/Contents`). You may replace them with your own versions: the complete source of simple-ytdlp is in
this repository, and [docs/development.md](docs/development.md) ("Building the programs") shows how to build the program with any version of these
libraries - or run it from the source with the PySide6 of your choice ("Run it from the script").

## About FFmpeg

FFmpeg is a separate program that simple-ytdlp starts for converting and merging files; it is not linked into
simple-ytdlp's own code. Its source code is available from https://ffmpeg.org/download.html (the exact version is
printed by `ffmpeg -version`) and, for the builds named above, from their authors' pages. If you cannot get the source
there, open an issue at https://github.com/WhisperScript/simple-ytdlp/issues and it will be provided.

## Browser extension

The browser extension (`extension/`) has no third-party code.
