"""The part of simple-ytdlp that needs no window: settings, fetching and locating the tools, building yt-dlp's
arguments, running downloads, parsing their output, the queue's data, the browser-extension endpoint and running
in the background. The command line (cli.py) and the window (gui/) are built on it."""
from __future__ import annotations

import datetime
import json
import os
import platform
import re
import shutil
import signal
import socket
import ssl
import stat
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile

from .i18n import tr
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

__version__ = "dev"          # the release workflow replaces this with the git tag (v1.2 -> "1.2")
IS_MAC = sys.platform == "darwin"
IS_WINDOWS = os.name == "nt"
REPO = "WhisperScript/simple-ytdlp"  # GitHub repo that hosts the releases (used for the update hint)

APP_NAME = "simple-ytdlp"
LEGACY_APP_NAME = "ytdl"     # the app used to be called ytdl
DEFAULT_OUT = Path.home() / "Downloads" / "yt-dlp"

MODES = {
    "video":      "Video - best quality",
    "video2160":  "Video - max. 4K",
    "video1440":  "Video - max. 1440p",
    "video1080":  "Video - max. 1080p",
    "video720":   "Video - max. 720p",
    "video480":   "Video - max. 480p",
    "mp3":        "Audio - mp3",
    "m4a":        "Audio - m4a",
    "opus":       "Audio - opus",
}
AUDIO_MODES = ("mp3", "m4a", "opus")
ALSO_AUDIO_NONE = "None"

NO_BROWSER = "None"
BROWSERS = ["", "chrome", "firefox", "safari", "edge", "brave", "chromium", "vivaldi", "opera"]


# ---------------------------------------------------------------- Folders & settings

def data_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / APP_NAME


def migrate_legacy_data() -> None:
    """Carry settings, history and downloaded tools over from the folder of the old app name (ytdl)."""
    new = data_dir()
    old = new.with_name(LEGACY_APP_NAME)
    try:
        if old.is_dir() and not new.exists():
            old.rename(new)
    except OSError:
        pass                                   # the old folder simply stays unused


BIN_DIR = data_dir() / "bin"
SETTINGS_FILE = data_dir() / "settings.json"


def load_settings() -> dict:
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(data: dict) -> None:
    """Merge data into the stored settings (unknown keys are kept)."""
    try:
        merged = {**load_settings(), **data}
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(json.dumps(merged, indent=2), encoding="utf-8")
    except Exception:
        pass


def _exe(name: str) -> str:
    return name + (".exe" if os.name == "nt" else "")


def _no_window() -> dict:
    """On Windows, keep console windows from flashing up."""
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
    return {}


# ---------------------------------------------------------------- Fetching tools

def _machine() -> str:
    m = platform.machine().lower()
    return "arm64" if m in ("arm64", "aarch64") else "x64"


def _ytdlp_asset() -> str:
    arm = _machine() == "arm64"
    if os.name == "nt":
        return "yt-dlp_arm64.exe" if arm else "yt-dlp.exe"
    if sys.platform == "darwin":
        return "yt-dlp_macos"
    return "yt-dlp_linux_aarch64" if arm else "yt-dlp_linux"


def _deno_triple() -> str:
    arm = _machine() == "arm64"
    if os.name == "nt":
        return "x86_64-pc-windows-msvc"
    if sys.platform == "darwin":
        return "aarch64-apple-darwin" if arm else "x86_64-apple-darwin"
    return "aarch64-unknown-linux-gnu" if arm else "x86_64-unknown-linux-gnu"


def _ssl_context() -> ssl.SSLContext:
    try:                                   # packaged Pythons often lack CA certificates
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _fetch(url: str, dest: Path, log) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": APP_NAME})
    with urllib.request.urlopen(req, timeout=60, context=_ssl_context()) as r, tmp.open("wb") as fh:
        shutil.copyfileobj(r, fh, 1 << 16)
    tmp.replace(dest)


def _make_executable(path: Path) -> None:
    if os.name != "nt":
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def managed_ytdlp() -> Path:
    return BIN_DIR / _exe("yt-dlp")


def managed_deno() -> Path:
    return BIN_DIR / _exe("deno")


def managed_ffmpeg() -> Path:
    return BIN_DIR / _exe("ffmpeg")


_tools_lock = threading.Lock()


def install_ytdlp(log=print) -> bool:
    """Download the latest yt-dlp standalone binary into the user data folder."""
    with _tools_lock:
        url = f"https://github.com/yt-dlp/yt-dlp/releases/latest/download/{_ytdlp_asset()}"
        log("Downloading yt-dlp ...")
        try:
            _fetch(url, managed_ytdlp(), log)
            _make_executable(managed_ytdlp())
        except Exception as e:
            log(f"ERROR downloading yt-dlp: {e}")
            return False
        log("yt-dlp ready.")
        return True


def update_ytdlp(log=print) -> bool:
    """Update yt-dlp (downloads it if it is not there yet)."""
    if not managed_ytdlp().exists():
        return install_ytdlp(log)
    log("Checking for yt-dlp update ...")
    return _stream([str(managed_ytdlp()), "-U"], log) == 0


def install_deno(log=print) -> bool:
    with _tools_lock:
        url = f"https://github.com/denoland/deno/releases/latest/download/deno-{_deno_triple()}.zip"
        zpath = BIN_DIR / "deno.zip"
        log("Downloading deno (JS engine for YouTube) ...")
        try:
            _fetch(url, zpath, log)
            with zipfile.ZipFile(zpath) as zf:
                zf.extract(_exe("deno"), BIN_DIR)
            zpath.unlink(missing_ok=True)
            _make_executable(managed_deno())
        except Exception as e:
            log(f"ERROR downloading deno: {e}")
            return False
        log("deno ready.")
        return True


def ffmpeg_build_name() -> str | None:
    """File name of the matching full ffmpeg build (with ffprobe) of yt-dlp/FFmpeg-Builds, None if there is none."""
    machine = platform.machine().lower()
    arm = machine in ("arm64", "aarch64")
    if os.name == "nt":
        return f"ffmpeg-master-latest-win{'arm64' if arm else '64'}-gpl.zip"
    if sys.platform.startswith("linux"):
        return f"ffmpeg-master-latest-linux{'arm64' if arm else '64'}-gpl.tar.xz"
    return None                                # macOS: brew install ffmpeg


def install_ffmpeg(log=print) -> bool:
    """Download a full ffmpeg (ffmpeg + ffprobe, about 150 MB) into the tools folder. The bundled ffmpeg has no
    ffprobe, which some downloads (merging HLS streams, ...) need."""
    name = ffmpeg_build_name()
    if name is None:
        log(ffmpeg_hint())
        return False
    with _tools_lock:
        archive = BIN_DIR / name
        log("Downloading ffmpeg with ffprobe (about 150 MB, one time) ...")
        try:
            _fetch("https://github.com/yt-dlp/FFmpeg-Builds/releases/latest/download/" + name, archive, log)
            wanted = {_exe("ffmpeg"), _exe("ffprobe")}
            if name.endswith(".zip"):
                with zipfile.ZipFile(archive) as zf:
                    for member in zf.namelist():
                        if Path(member).name in wanted and "/bin/" in member:
                            (BIN_DIR / Path(member).name).write_bytes(zf.read(member))
            else:
                import tarfile
                with tarfile.open(archive) as tf:
                    for member in tf:
                        if Path(member.name).name in wanted and "/bin/" in member.name and member.isfile():
                            with tf.extractfile(member) as src, (BIN_DIR / Path(member.name).name).open("wb") as dst:
                                shutil.copyfileobj(src, dst)
            archive.unlink(missing_ok=True)
            for exe in wanted:
                _make_executable(BIN_DIR / exe)
            if not (BIN_DIR / _exe("ffprobe")).exists():
                raise RuntimeError("the download does not contain ffprobe")
        except Exception as e:
            archive.unlink(missing_ok=True)
            log(f"ERROR downloading ffmpeg: {e}")
            return False
        log("ffmpeg ready.")
        return True


def _version_tuple(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v))


SETUP_ASSET = "simple-ytdlp-setup.exe"          # the Windows installer
APPIMAGE_ASSET = "simple-ytdlp-x86_64.AppImage"


def install_kind() -> str:
    """How this copy of the program got onto the computer - it decides how it updates itself:
    source (run with Python) | setup (Windows installer) | appimage (Linux) | app (Mac) | portable (a single
    program file, Windows or Linux)."""
    if not getattr(sys, "frozen", False):
        return "source"
    if sys.platform == "darwin":
        return "app"
    if os.environ.get("APPIMAGE") and os.environ.get("APPDIR"):
        return "appimage"
    # a single-file program unpacks itself into a temporary folder; an installed one has its files next to it
    unpacked = Path(getattr(sys, "_MEIPASS", "") or ".").resolve()
    if IS_WINDOWS and Path(sys.executable).resolve().parent in (unpacked, unpacked.parent):
        return "setup"
    return "portable"


def program_path() -> Path:
    """The file (or .app folder) that is this program on disk - what an update replaces and what starts it."""
    exe = Path(sys.executable)
    if install_kind() == "appimage":
        return Path(os.environ["APPIMAGE"])
    if sys.platform == "darwin" and getattr(sys, "frozen", False):
        for parent in exe.parents:
            if parent.suffix == ".app":
                return parent
    return exe


def _release_asset_name() -> str | None:
    """Name of this platform's file in a release (None = no self-update for this platform)."""
    kind = install_kind()
    if kind == "setup":
        return SETUP_ASSET
    if kind == "appimage":
        return APPIMAGE_ASSET if _machine() == "x64" else None
    if IS_WINDOWS:
        return "simple-ytdlp-windows.zip"
    if sys.platform == "darwin":
        return "simple-ytdlp-macos.zip" if _machine() == "arm64" else "simple-ytdlp-macos-intel.zip"
    return "simple-ytdlp-linux.tar.gz"


def check_app_update() -> dict | None:
    """Info about a newer simple-ytdlp release, or None.

    Returns {"version", "page", "asset_url", "asset_name", "digest", "notes"}; asset_url is None when
    the release has no file for this platform. Silent on any failure (offline, private repo,
    rate limit) - it is only a hint.
    """
    if __version__ == "dev":
        return None
    try:
        req = urllib.request.Request(
            f"https://api.github.com/repos/{REPO}/releases/latest",
            headers={"User-Agent": APP_NAME, "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=10, context=_ssl_context()) as r:
            data = json.load(r)
        latest = str(data["tag_name"])
        if _version_tuple(latest) <= _version_tuple(__version__):
            return None
        wanted = _release_asset_name()
        asset = next((a for a in data.get("assets", []) if a.get("name") == wanted), None)
        url = str(asset["browser_download_url"]) if asset else None
        if url and not url.startswith(f"https://github.com/{REPO}/releases/download/"):
            url = None                          # only ever fetch from our own releases
        return {"version": latest.lstrip("v"), "asset_name": wanted, "asset_url": url,
                "notes": str(data.get("body") or "")[:3000],
                "digest": str(asset.get("digest") or "") if asset else "",
                "page": str(data.get("html_url") or f"https://github.com/{REPO}/releases")}
    except Exception:
        return None


def release_notes_text(body: str) -> str:
    """A GitHub release description as plain text for a message box (markdown marks removed, the generated
    'What's Changed' part cut off)."""
    body = re.split(r"\n#+\s*What's Changed", body or "")[0]
    text = re.sub(r"^#+\s*", "", body, flags=re.M)
    text = re.sub(r"\*\*|`", "", text)
    text = re.sub(r"^[ \t]*[-*][ \t]+", "\u2022 ", text, flags=re.M)
    return text.strip()


def can_self_update() -> bool:
    """Self-update only makes sense for the packaged program, not for `uv run simple-ytdlp.py`."""
    return bool(getattr(sys, "frozen", False)) and _release_asset_name() is not None


def _relaunch_env() -> dict:
    env = dict(os.environ)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"   # the new process must not reuse this one's temp folder
    env["SIMPLE_YTDLP_RELAUNCH"] = "1"           # ... and waits until this one has quit (see InstanceLock)
    return env


def cleanup_old_versions() -> None:
    """Remove the leftovers of a previous self-update (the renamed old program)."""
    if not getattr(sys, "frozen", False):
        return
    target = program_path()
    old = target.with_name(target.name + ".old")
    shutil.rmtree(data_dir() / "update", ignore_errors=True)     # a downloaded installer that has done its job
    try:
        if old.is_dir():
            shutil.rmtree(old, ignore_errors=True)
        else:
            old.unlink(missing_ok=True)
    except OSError:
        pass                                   # still locked -> next start


def install_app_update(update: dict, log=print, *, exe: Path | None = None, start_new: bool = True) -> bool:
    """Download the new release, swap it in for the running program and start it.

    Returns True when the new version has been started (the caller should then quit).
    The running program is renamed to '<name>.old' first - Windows locks a running .exe against
    overwriting but allows renaming it - and removed by the new version on its next start.
    """
    if not update.get("asset_url"):
        log("No download for this platform in the release.")
        return False
    kind = install_kind()
    exe = Path(exe or sys.executable)
    work = data_dir() / "update"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    archive = work / update["asset_name"]
    try:
        log(f"Downloading simple-ytdlp v{update['version']} ...")
        _fetch(update["asset_url"], archive, log)
        digest = update.get("digest", "")
        if digest.startswith("sha256:"):
            import hashlib
            if hashlib.sha256(archive.read_bytes()).hexdigest() != digest.split(":", 1)[1]:
                log("ERROR: the downloaded file does not match its checksum - update aborted.")
                return False

        if kind == "setup":
            # The installer does the rest: it waits until this program has quit, replaces the files and starts
            # the new version. Nothing is asked - it installs for this user into the folder it is in already.
            if start_new:
                subprocess.Popen([str(archive), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RELAUNCH=1"],
                                 close_fds=True, **({"creationflags": 0x00000008 | 0x00000200} if IS_WINDOWS else {}))
            log("Update downloaded - the installer takes over ...")
            return True
        if kind == "appimage":
            new, target = archive, program_path()
            new.chmod(0o755)
            launch = [str(target)]
        elif os.name == "nt":
            with zipfile.ZipFile(archive) as zf:
                zf.extract("simple-ytdlp.exe", work)
            new, target = work / "simple-ytdlp.exe", exe
            launch = [str(target)]
        elif sys.platform == "darwin":
            subprocess.run(["ditto", "-x", "-k", str(archive), str(work)], check=True)   # keeps permissions
            new, target = work / "simple-ytdlp.app", exe.parents[2]                      # .../simple-ytdlp.app
            launch = ["open", "-n", str(target)]
        else:
            import tarfile
            new = work / "simple-ytdlp"
            with tarfile.open(archive) as tf, tf.extractfile("simple-ytdlp") as src, new.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            new.chmod(0o755)
            target = exe
            launch = [str(target)]

        old = target.with_name(target.name + ".old")
        if old.is_dir():
            shutil.rmtree(old, ignore_errors=True)
        else:
            old.unlink(missing_ok=True)
        target.rename(old)
        try:
            shutil.move(str(new), str(target))
        except Exception:
            old.rename(target)                 # put the working version back
            raise
        if os.name != "nt":
            try:
                target.chmod(target.stat().st_mode | stat.S_IXUSR)
            except OSError:
                pass
        shutil.rmtree(work, ignore_errors=True)
    except Exception as e:
        log(f"ERROR: update failed: {e}")
        return False

    if start_new:
        extra = ({"creationflags": 0x00000008 | 0x00000200} if os.name == "nt"      # DETACHED | NEW_GROUP
                 else {"start_new_session": True})
        subprocess.Popen(launch, env=_relaunch_env(), close_fds=True, **extra)
    log("Update installed - restarting ...")
    return True


def ensure_tools(log=print) -> bool:
    """Make sure yt-dlp and a JS engine are present. False = yt-dlp is missing."""
    if find_ytdlp() is None and not install_ytdlp(log):
        return False
    if find_js_runtime() is None:
        install_deno(log)                  # not critical: only affects high-resolution formats
    return True


# ---------------------------------------------------------------- Locating tools

def find_ytdlp() -> list[str] | None:
    """Return the command prefix for yt-dlp, or None."""
    if managed_ytdlp().exists():
        return [str(managed_ytdlp())]
    candidates = []
    exe = shutil.which("yt-dlp") or shutil.which("yt-dlp.exe")
    if exe:
        candidates.append([exe])
    if not getattr(sys, "frozen", False):
        candidates.append([sys.executable, "-m", "yt_dlp"])
    for cmd in candidates:
        try:
            r = subprocess.run(cmd + ["--version"], capture_output=True,
                               text=True, timeout=30, **_no_window())
            if r.returncode == 0:
                return cmd
        except Exception:
            continue
    return None


def find_ffmpeg() -> tuple[str | None, str]:
    """(path, source) of the ffmpeg to use. source: system | managed (downloaded, with ffprobe) | bundled | none."""
    exe = shutil.which("ffmpeg") or shutil.which("ffmpeg.exe")
    if exe:
        return exe, "system"
    if managed_ffmpeg().exists():
        return str(managed_ffmpeg()), "managed"
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe(), "bundled"
    except Exception:
        return None, "none"


def find_js_runtime() -> list[str] | None:
    """yt-dlp arguments for the JS engine (YouTube needs one for all formats)."""
    if managed_deno().exists():
        return ["--js-runtimes", f"deno:{managed_deno()}"]
    for name in ("deno", "node", "bun"):
        path = shutil.which(name) or shutil.which(name + ".exe")
        if path:
            return ["--js-runtimes", f"{name}:{path}"]
    return None


def ffmpeg_hint() -> str:
    if sys.platform == "darwin":
        return "ffmpeg missing - install with:  brew install ffmpeg"
    if os.name == "nt":
        return "ffmpeg missing - install with:  winget install Gyan.FFmpeg"
    return "ffmpeg missing - install with:  sudo apt install ffmpeg  (or dnf/pacman)"


# ---------------------------------------------------------------- Building arguments

def build_args(mode: str, out_dir: Path, *, subs=False, thumb=False,
               archive=False, cookies_browser="", sort_by_uploader=False,
               no_playlist=False, also_audio="", limit_rate="", sponsorblock=False,
               sub_langs="en,de", format_override="", section="", exact_cut=False,
               embed_chapters=False, split_chapters=False, proxy="", name_template="", compat=False,
               tags=False, album: dict | None = None, cover=True, no_live=False,
               extra: list[str] | None = None) -> list[str]:
    """The yt-dlp arguments of one download. tags: music tags for audio files (album: the playlist it comes from,
    see album_tag), with a square cover unless cover is off. no_live: leave live streams and their recordings out."""
    out_dir = Path(out_dir).expanduser()
    name = name_template.strip() or "%(title)s"
    if "%(ext)s" not in name:
        name += ".%(ext)s"
    tmpl = ("%(uploader)s/" if sort_by_uploader else "") + name

    args = [
        "-o", str(out_dir / tmpl),
        "--no-overwrites",
        "--retries", "3",
        "--embed-metadata",
        "--newline",              # one progress line per update -> works well in the log
        "--progress",
    ]

    if format_override:
        args += ["-f", format_override]
    elif mode not in AUDIO_MODES:
        m = re.fullmatch(r"video(\d+)", mode)
        if m:
            h = m.group(1)
            args += ["-f", f"bv*[height<={h}]+ba/b[height<={h}]/b"]
        else:
            args += ["-f", "bv*+ba/b"]
    if compat and mode not in AUDIO_MODES and not format_override:
        # same resolution as before, but among equals H.264 + AAC (plays on phones, TVs, QuickTime) in an .mp4
        args += ["-S", "res,vcodec:h264,acodec:m4a", "--merge-output-format", "mp4"]
    if mode in AUDIO_MODES:
        args += ["-x", "--audio-format", mode, "--audio-quality", "0"]

    if also_audio and mode not in AUDIO_MODES:   # keep the video AND save a separate audio file
        args += ["-x", "--audio-format", also_audio, "--audio-quality", "0", "-k"]

    if subs and mode not in AUDIO_MODES:      # subtitles cannot be embedded in audio files
        langs = sub_langs if re.fullmatch(r"[A-Za-z0-9_.*,-]+", sub_langs or "") else "en,de"
        args += ["--write-subs", "--write-auto-subs", "--sub-langs", langs, "--embed-subs",
                 "--sleep-subtitles", "3",         # YouTube answers quick subtitle requests with HTTP 429
                 "--ignore-errors"]                # ...so a failed subtitle track must not fail the video
    if tags and mode in AUDIO_MODES:
        args += tag_args(album) + (SQUARE_COVER if cover else [])
    elif thumb:
        args += ["--embed-thumbnail"]
    if no_live:
        args += ["--match-filters", NO_LIVE_FILTER]
    if archive:
        args += ["--download-archive", str(out_dir / "archive.txt")]
    args += cookie_args(cookies_browser)
    if no_playlist:
        args += ["--no-playlist"]
    if limit_rate:
        args += ["--limit-rate", limit_rate]
    if sponsorblock:
        args += ["--sponsorblock-remove", "sponsor,selfpromo,interaction"]
    if section:
        args += ["--download-sections", section]
        if exact_cut:
            args += ["--force-keyframes-at-cuts"]
    if embed_chapters:
        args += ["--embed-chapters"]
    if split_chapters:
        args += ["--split-chapters"]
    if proxy:
        args += ["--proxy", proxy]
    if extra:
        args += extra
    return args


# The largest square from the middle of the picture. yt-dlp splits the value like a shell does and ffmpeg needs the
# commas quoted, hence both kinds of quotes. Converting jpg to png and back makes every picture go through the filter.
SQUARE_COVER = ["--embed-thumbnail", "--convert-thumbnails", "webp>jpg/jpg>png/jpeg>png/png>jpg/jpg",
                "--ppa", "ThumbnailsConvertor+ffmpeg_o:-vf crop=\"'min(iw,ih)':'min(iw,ih)'\""]
COVER_ERROR_RE = re.compile(r"preprocessing|postprocessing|thumbnail|mutagen|atomicparsley", re.I)
NO_LIVE_FILTER = "live_status!=?is_live & live_status!=?is_upcoming & live_status!=?post_live & live_status!=?was_live"


def tag_args(album: dict | None) -> list[str]:
    """Music tags beyond what yt-dlp writes by itself (title, artist, and the album if the video names one): the
    artist without YouTube's ' - Topic', and for a video without an album the playlist as its album, with the
    place in it as the track number."""
    rules = [r"%(artist,creator,uploader|)s:^(?P<meta_artist>.+?)(?: - Topic)?$"]
    title = " ".join(str((album or {}).get("title") or "").split())
    if title:
        def literal(text) -> str:              # a text inside a yt-dlp template, left of the separating colon
            return str(text).replace("%", "%%").replace(":", r"\:")
        own_album = "%(album&has|)s#"          # starts with '#' only if the video has no album of its own
        rules.append(own_album + literal(title) + ":^#(?P<meta_album>.+)$")
        if album.get("artist"):
            rules.append(own_album + literal(album["artist"]) + ":^#(?P<meta_album_artist>.+)$")
        if album.get("track"):
            rules.append(f"%(album|)s#{int(album['track'])}:^(?:{re.escape(title)})?#(?P<meta_track>\\d+)$")
    return [part for rule in rules for part in ("--parse-metadata", rule)]


def album_tag(info: dict) -> dict:
    """What the songs of a playlist have in common: the album's title and artist."""
    title = re.sub(r"^Album - ", "", info.get("title") or "")          # how YouTube Music names its albums
    names = {re.sub(r" - Topic$", "", e.get("uploader") or "") for e in info.get("entries") or []}
    names.discard("")
    return {"title": title, "artist": names.pop() if len(names) == 1 else "Various Artists" if names else ""}


def cookie_args(spec: str) -> list[str]:
    """yt-dlp arguments for a cookie source: a browser name, or 'file:<path>' for a cookies.txt file."""
    if not spec:
        return []
    if spec.startswith("file:"):
        return ["--cookies", spec[5:]]
    return ["--cookies-from-browser", spec]


def parse_clock(text: str) -> float | None:
    """Seconds from '90', '1:30', '01:02:03' or '1:02.5'; None if it is not a time."""
    text = (text or "").strip()
    if not re.fullmatch(r"\d+(?::\d{1,2}){0,2}(?:\.\d+)?", text):
        return None
    total = 0.0
    for part in text.split(":"):
        total = total * 60 + float(part)
    return total


def section_arg(start: str, end: str) -> tuple[str, str]:
    """(--download-sections value, error) for a start/end pair; both may be empty (= no cut)."""
    if not start.strip() and not end.strip():
        return "", ""
    a = parse_clock(start) if start.strip() else 0.0
    b = parse_clock(end) if end.strip() else None
    if a is None or (end.strip() and b is None):
        return "", "Times look like 90, 1:30 or 01:02:03."
    if b is not None and b <= a:
        return "", "The end must be after the start."
    return f"*{fmt_clock(a)}-{fmt_clock(b) if b is not None else 'inf'}", ""


def fmt_clock(seconds: float) -> str:
    whole = int(seconds)
    frac = seconds - whole
    h, rem = divmod(whole, 3600)
    m, s = divmod(rem, 60)
    text = f"{h}:{m:02d}:{s:02d}"
    return text + (f"{frac:.2f}"[1:].rstrip("0") if frac else "")


UPDATE_HINT = "yt-dlp is probably out of date - update it (Tools > Update yt-dlp) and retry"
UPDATE_RE = re.compile(r"unable to extract|nsig extraction failed|player response|precondition check failed|"
                       r"http error 403|no video formats found", re.I)

FRIENDLY_ERRORS = [
    (UPDATE_RE.pattern, UPDATE_HINT),
    (r"could not (?:copy|find|read).{0,40}cookie|failed to decrypt|dpapi|cookies? database|cookiejar",
     "The browser's cookies cannot be read (Chrome locks them) - close the browser, pick Firefox or Edge, "
     "or use a cookies.txt file (Settings > Login and network)"),
    (r"confirm your age|age-restricted|age restricted",
     "Age-restricted - pick your browser under Settings > Cookies from browser"),
    (r"private video|this video is private",
     "Private video - sign in in your browser and pick it under Settings > Cookies from browser"),
    (r"sign in to confirm",
     "YouTube wants a login - use Settings > Cookies from browser, or update yt-dlp"),
    (r"http error 429|too many requests",
     "Rate limited (HTTP 429) - wait a few minutes, lower Parallel, or use cookies"),
    (r"not available in your country|geo.?restrict|blocked it in your country",
     "Not available in your country"),
    (r"video unavailable|has been removed|no longer available|does not exist",
     "Video unavailable (removed, private or blocked)"),
    (r"no space left|not enough (?:disk )?space|disk full|errno 28",
     "The disk is full - free some space, then Retry"),
    (r"unsupported url", "This link is not supported by yt-dlp"),
    (r"requested format is not available", "That format is not offered for this video - choose another"),
    (r"ffprobe.*(not found|not installed)", "ffprobe is missing - Tools > Get ffmpeg tools, then Retry"),
    (r"ffmpeg.*(not found|not installed)", "ffmpeg is missing"),
    (r"premieres in|live event will begin|will begin in", "The live stream or premiere has not started yet"),
    (r"giving up after|got error: downloaded \d+ bytes",
     "The connection keeps dropping - what was downloaded is kept, Retry continues from there"),
    (r"unable to download|getaddrinfo|name resolution|timed out|connection (reset|refused)",
     "Network problem - check your connection"),
]


def needs_ffprobe(text: str) -> bool:
    return bool(re.search(r"ffprobe.*(not found|not installed)", text or "", re.I))


def suggests_update(text: str) -> bool:
    """True if the error looks like "YouTube changed something", which a yt-dlp update usually fixes."""
    return bool(UPDATE_RE.search(text or ""))


def friendly_error(text: str) -> str:
    """A short human explanation for a yt-dlp error line (the line itself if nothing matches)."""
    for pattern, message in FRIENDLY_ERRORS:
        if re.search(pattern, text or "", re.I):
            return tr(message)
    return text


def fetch_formats(url: str, *, cookies_browser: str = "", timeout: int = 90) -> list[dict] | None:
    """All formats of a video for the manual format picker (None if yt-dlp cannot read the URL)."""
    base = find_ytdlp()
    if base is None:
        return None
    cmd = base + ["--dump-single-json", "--no-warnings", "--skip-download", "--no-playlist"]
    cmd += find_js_runtime() or []
    cmd += cookie_args(cookies_browser)
    try:
        r = subprocess.run(cmd + ["--", url], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, **_no_window())
        if r.returncode != 0 or not r.stdout.strip():
            return None
        return parse_formats(json.loads(r.stdout))
    except Exception:
        return None


def parse_formats(data: dict) -> list[dict]:
    """Rows for the format picker, best first: video formats by height, then audio-only by bitrate."""
    rows = []
    for f in data.get("formats") or []:
        if not f.get("format_id") or f.get("vcodec") == f.get("acodec") == "none":
            continue                                   # storyboards etc.
        has_v, has_a = f.get("vcodec") not in (None, "none"), f.get("acodec") not in (None, "none")
        size = f.get("filesize") or f.get("filesize_approx")
        rows.append({
            "id": str(f["format_id"]), "ext": f.get("ext") or "",
            "video": has_v, "audio": has_a,
            "res": (f"{f['width']}x{f['height']}" if f.get("width") and f.get("height")
                    else (f"{f['height']}p" if f.get("height") else ("audio only" if not has_v else ""))),
            "height": f.get("height") or 0, "fps": f.get("fps") or 0,
            "vcodec": (f.get("vcodec") or "").split(".")[0] if has_v else "",
            "acodec": (f.get("acodec") or "").split(".")[0] if has_a else "",
            "size": size or 0, "tbr": f.get("tbr") or f.get("abr") or 0,
            "note": f.get("format_note") or "",
        })
    rows.sort(key=lambda r: (not r["video"], -r["height"], -r["tbr"]))
    return rows


def format_expression(rows: list[dict]) -> str:
    """The yt-dlp -f expression for the rows picked in the format picker."""
    if not rows:
        return ""
    if len(rows) == 1:
        r = rows[0]
        return f"{r['id']}+ba/{r['id']}" if r["video"] and not r["audio"] else r["id"]
    ordered = sorted(rows[:2], key=lambda r: not r["video"])     # video first, then audio
    return "+".join(r["id"] for r in ordered)


# ---------------------------------------------------------------- Running

def _kill_tree(proc: subprocess.Popen) -> None:
    """Kill the process and its children (yt-dlp spawns ffmpeg)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       capture_output=True, **_no_window())
    else:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass


def _stream(cmd: list[str], log, stop_flag=None) -> int:
    """Run cmd and pass every output line to log(). Returns the return code."""
    extra = _no_window()
    if os.name != "nt":
        extra["start_new_session"] = True     # own process group -> can be cancelled cleanly
    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1, encoding="utf-8", errors="replace", **extra
        )
    except OSError as e:
        log(f"ERROR: {e}")
        return 127

    if stop_flag is not None:
        def watch():                          # works even while no output is coming in
            while proc.poll() is None:
                if stop_flag.wait(0.3):
                    _kill_tree(proc)
                    log("-- stopped --")
                    return
        threading.Thread(target=watch, daemon=True).start()

    assert proc.stdout is not None
    try:
        for line in proc.stdout:
            log(line.rstrip())
    except KeyboardInterrupt:
        _kill_tree(proc)
        raise
    finally:
        proc.stdout.close()
    return proc.wait()


INTERMEDIATE_RE = re.compile(r"\.f\d[0-9A-Za-z_-]*\.[A-Za-z0-9]+$")   # e.g. "Title.f251.webm"


def _intermediates(folder: Path) -> set[Path]:
    """Per-stream files yt-dlp leaves behind when told to keep the video (-k)."""
    return {p for p in folder.rglob("*") if p.is_file() and INTERMEDIATE_RE.search(p.name)}


def prepare_command(args: list[str], log=print) -> tuple[list[str], list[str]] | None:
    """(yt-dlp command prefix, arguments incl. ffmpeg/JS engine), or None if yt-dlp is unavailable."""
    if not ensure_tools(log):
        log("Could not download yt-dlp. Check your internet connection and try again.")
        return None
    base = find_ytdlp()
    assert base is not None

    ffmpeg, source = find_ffmpeg()
    if source in ("bundled", "managed"):
        args = args + ["--ffmpeg-location", ffmpeg]
    elif source == "none":
        log("WARNING: " + ffmpeg_hint())

    js = find_js_runtime()
    if js:
        args = args + js
    else:
        log("Note: no JS engine found - high-resolution formats may be missing.")
    return base, args


def download_one(base: list[str], args: list[str], url: str, out_dir: Path, log=print,
                 stop_flag=None, clean_intermediates: bool = False, second_try=None) -> int:
    """Download one URL. Returns the yt-dlp exit code (-1 = cancelled). Failed URLs are appended
    to failed.log; clean_intermediates removes the raw stream files that -k leaves behind (only
    files created by this run, so nothing that was already there is touched).
    second_try() is asked after a failure: other arguments to try once more with, or None."""
    out_dir = Path(out_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    before = _intermediates(out_dir) if clean_intermediates else set()
    rc = _stream(base + args + ["--", url], log, stop_flag)
    if rc != 0 and second_try is not None and not (stop_flag is not None and stop_flag.is_set()):
        other = second_try()
        if other:
            rc = _stream(base + other + ["--", url], log, stop_flag)
    if clean_intermediates:
        for leftover in _intermediates(out_dir) - before:
            try:
                leftover.unlink()
            except OSError:
                pass
    if stop_flag is not None and stop_flag.is_set():
        return -1
    if rc != 0:
        log(f"FAILED ({rc}): {url}")
        with (out_dir / "failed.log").open("a", encoding="utf-8") as fh:
            fh.write(url + "\n")
    return rc


def download(urls: list[str], args: list[str], out_dir: Path, log=print, stop_flag=None,
             clean_intermediates: bool = False) -> tuple[int, int]:
    """Download every URL one after another (CLI). Returns (succeeded, failed)."""
    prepared = prepare_command(args, log)
    if prepared is None:
        return (0, len(urls))
    base, args = prepared
    out_dir = Path(out_dir).expanduser()

    ok = bad = 0
    for i, url in enumerate(urls, 1):
        if stop_flag is not None and stop_flag.is_set():
            log("-- cancelled --")
            break
        log(f"\n[{i}/{len(urls)}] {url}")
        rc = download_one(base, args, url, out_dir, log, stop_flag, clean_intermediates)
        if rc == -1:
            break
        if rc == 0:
            ok += 1
        else:
            bad += 1

    log(f"\nDone. {ok} succeeded, {bad} failed.")
    if bad:
        log(f"List of failures: {out_dir / 'failed.log'}")
    return (ok, bad)


# ---------------------------------------------------------------- Metadata, progress, history

URL_RE = re.compile(r"https?://[^\s<>\"']+")


def extract_urls(text: str) -> list[str]:
    """All http(s) URLs in a text, in order, without duplicates."""
    seen: dict[str, None] = {}
    for u in URL_RE.findall(text):
        seen.setdefault(u.rstrip(".,;)"), None)
    return list(seen)


_TRACKING = re.compile(r"^(utm_.*|fbclid|gclid|igshid|si|feature|pp|ref|ref_src|source)$", re.I)
_SAME_SITE = {"twitter.com": "x.com", "fxtwitter.com": "x.com", "vxtwitter.com": "x.com"}   # one site, several names
_YT_HOSTS = {"youtube.com", "youtube-nocookie.com", "music.youtube.com", "youtu.be"}


def url_key(url: str) -> str:
    """What makes two links the same download: youtu.be/ID, youtube.com/watch?v=ID&t=30s and /shorts/ID are one
    video, and so is a post on x.com and twitter.com; for other sites www., the fragment, a trailing slash and
    tracking parameters do not count."""
    import urllib.parse as up
    try:
        u = up.urlsplit(url.strip())
    except ValueError:
        return url.strip()
    host = (u.hostname or "").lower()
    host = re.sub(r"^(www|m|mobile)\.", "", host)
    host = _SAME_SITE.get(host, host)
    query = up.parse_qs(u.query)
    if host in _YT_HOSTS:
        parts = [p for p in u.path.split("/") if p]
        vid = (query.get("v") or [""])[0]
        if not vid and host == "youtu.be" and parts:
            vid = parts[0]
        if not vid and len(parts) >= 2 and parts[0] in ("shorts", "embed", "live", "v"):
            vid = parts[1]
        if vid:
            return "youtube:" + vid
        if query.get("list"):
            return "youtube-list:" + query["list"][0]
    if host == "x.com":                        # /user/status/ID, also with /video/1, /photo/1 or share parameters
        post = re.search(r"/status(?:es)?/(\d+)", u.path)
        if post:
            return "x:" + post.group(1)
    kept = sorted((k, v) for k, vals in query.items() if not _TRACKING.match(k) for v in vals)
    return f"{host}{u.path.rstrip('/')}" + (("?" + up.urlencode(kept)) if kept else "")


def fmt_duration(seconds) -> str:
    try:
        s = int(seconds)
    except (TypeError, ValueError):
        return ""
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _entry_url(entry: dict) -> str:
    url = entry.get("webpage_url") or entry.get("url") or ""
    if url.startswith("http"):
        return url
    if entry.get("id") and str(entry.get("ie_key", "")).lower().startswith("youtube"):
        return "https://www.youtube.com/watch?v=" + entry["id"]
    return ""


def parse_info(data: dict) -> dict:
    """Reduce yt-dlp's JSON to what the GUI needs (see fetch_info)."""
    thumb = data.get("thumbnail") or ""
    if not thumb and data.get("thumbnails"):
        thumb = (data["thumbnails"][-1] or {}).get("url", "")
    info = {"title": data.get("title") or "", "uploader": data.get("uploader") or data.get("channel") or "",
            "duration": data.get("duration"), "thumbnail": thumb, "is_playlist": False, "entries": [],
            "live": bool(data.get("is_live")) or data.get("live_status") in ("is_live", "is_upcoming")}
    info["heights"], info["sizes"] = format_summary(data.get("formats") or [], data.get("duration"))
    if data.get("_type") == "playlist" or "entries" in data:
        info["is_playlist"] = True
        for e in data.get("entries") or []:
            if not e:
                continue
            url = _entry_url(e)
            if url:
                thumb = e.get("thumbnail") or ((e.get("thumbnails") or [{}])[-1] or {}).get("url", "")
                if not thumb and e.get("id") and str(e.get("ie_key", "")).lower().startswith("youtube"):
                    thumb = f"https://i.ytimg.com/vi/{e['id']}/mqdefault.jpg"
                info["entries"].append({"title": e.get("title") or url, "url": url,
                                        "duration": e.get("duration"), "thumbnail": thumb,
                                        "live_status": e.get("live_status") or "",
                                        "uploader": e.get("uploader") or e.get("channel") or ""})
    return info


def fetch_info(url: str, *, no_playlist: bool = False, cookies_browser: str = "",
               timeout: int = 90, newest: int = 0) -> dict | None:
    """Title, channel, duration, thumbnail URL (and the entries of a playlist) for a URL,
    without downloading anything. None if yt-dlp cannot read the URL."""
    base = find_ytdlp()
    if base is None:
        return None
    cmd = base + ["--dump-single-json", "--flat-playlist", "--no-warnings", "--skip-download"]
    cmd += find_js_runtime() or []
    cmd += cookie_args(cookies_browser)
    if no_playlist:
        cmd += ["--no-playlist"]
    if newest:                                 # only the first entries of a long channel (see subscriptions)
        cmd += ["--playlist-items", f"1:{int(newest)}"]
    try:
        r = subprocess.run(cmd + ["--", url], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, **_no_window())
        if r.returncode != 0 or not r.stdout.strip():
            return None
        return parse_info(json.loads(r.stdout))
    except Exception:
        return None


PROGRESS_RE = re.compile(
    r"\[download\]\s+(?P<pct>\d+(?:\.\d+)?)%(?:\s+of\s+~?\s*(?P<size>\S+))?(?:\s+in\s+\S+)?"
    r"(?:\s+at\s+(?P<speed>\S+))?(?:\s+ETA\s+(?P<eta>\S+))?")
ITEM_RE = re.compile(r"^\s*\[(\d+)/(\d+)\]\s")
DEST_RE = re.compile(r'^\[download\] Destination: (?P<path>.+)$')
MERGE_RE = re.compile(r'^\[Merger\] Merging formats into "(?P<path>.+)"$')
EXTRACT_RE = re.compile(r'^\[ExtractAudio\] Destination: (?P<path>.+)$')
EXISTS_RE = re.compile(r'^\[download\] (?P<path>.+) has already been downloaded$')
ARCHIVED_RE = re.compile(r"has already been recorded in the archive")
FILTERED_RE = re.compile(r"does not pass filter \(live_status")          # see NO_LIVE_FILTER


def parse_progress(line: str) -> dict | None:
    """{"pct", "size", "speed", "eta"} from a yt-dlp progress line (missing parts are ""), or None."""
    m = PROGRESS_RE.search(line)
    if not m:
        return None
    return {"pct": float(m.group("pct")), "size": m.group("size") or "",
            "speed": m.group("speed") or "", "eta": m.group("eta") or ""}


def track_output_file(found: dict, line: str, audio_mode: bool) -> None:
    """Remember which file a run produced (found is updated in place; read it with output_file)."""
    line = line.strip()
    for key, rx in (("merge", MERGE_RE), ("extract", EXTRACT_RE), ("dest", DEST_RE), ("dest", EXISTS_RE)):
        m = rx.match(line)
        if m:
            path = m.group("path")
            if key == "extract" and not audio_mode:
                return                           # the extra audio copy is not "the" result
            if key == "dest" and INTERMEDIATE_RE.search(path):
                return
            found[key] = path
            return


RESUME_RE = re.compile(r"Resuming download at byte (?P<n>\d+)")

# --- Resuming interrupted downloads -------------------------------------------------------------
# yt-dlp keeps unfinished data in "<file>.part" and continues from its end (an HTTP range request), so a
# stopped download only fetches what is missing - the same idea as rsync --partial. The helpers below make
# that dependable: they find the partial data, repair its end after a crash, and recognise network errors
# that are worth an automatic retry.

TAIL_MARGIN = 1 << 20                       # after an unclean stop the last MiB is fetched again
AUTO_RETRY_DELAYS = (3, 10, 30, 60, 120)    # seconds to wait before each automatic retry
TRANSIENT_RE = re.compile(
    r"getaddrinfo|name resolution|timed out|timeout|connection (?:reset|refused|aborted)|"
    r"http error 5\d\d|incompleteread|remote end closed|eof occurred|network is unreachable|"
    r"temporary failure|giving up after|broken pipe|urlopen error", re.I)


def is_transient_error(text: str) -> bool:
    """True for errors a retry can fix (network trouble, server hiccups) - not for 404, private videos etc."""
    return bool(TRANSIENT_RE.search(text or "")) and not re.search(r"http error 4\d\d", text or "", re.I)


def partial_files(dests) -> list[Path]:
    """The unfinished '<file>.part' files of a download (nothing for files that are complete)."""
    return [p for p in (Path(str(d) + ".part") for d in dests or []) if p.is_file()]


def partial_size(dests) -> int:
    total = 0
    for p in partial_files(dests):
        try:
            total += p.stat().st_size
        except OSError:
            pass
    return total


def trim_partial_tail(dests, margin: int = TAIL_MARGIN) -> int:
    """Cut the last `margin` bytes off the partial files so they are downloaded again.

    After a crash or power loss the end of a partial file can be incomplete or zero-filled, and appending to
    it would corrupt the finished video. Re-fetching one MiB costs next to nothing (rsync --append-verify
    checks the existing part with checksums instead). Fragment downloads (HLS/DASH) track their position
    per fragment in a '.ytdl' file and are left alone. Returns the number of bytes removed."""
    removed = 0
    for p in partial_files(dests):
        if Path(str(p)[:-len(".part")] + ".ytdl").exists():
            continue
        try:
            size = p.stat().st_size
            keep = max(size - margin, 0)
            with open(p, "r+b") as fh:
                fh.truncate(keep)
            removed += size - keep
        except OSError:
            pass
    return removed


def discard_partial(dests) -> int:
    """Delete the partial data of a download ('start over'). Returns the bytes freed."""
    freed = 0
    for d in dests or []:
        for p in (Path(str(d) + ".part"), Path(str(d) + ".ytdl")):
            try:
                freed += p.stat().st_size
                p.unlink()
            except OSError:
                pass
    return freed


def output_file(found: dict) -> str:
    return found.get("merge") or found.get("extract") or found.get("dest") or ""


QUEUE_FILE = data_dir() / "queue.json"


def load_queue() -> list[dict]:
    try:
        data = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
        return [d for d in data if isinstance(d, dict) and d.get("url")] if isinstance(data, list) else []
    except Exception:
        return []


def save_queue(entries: list[dict]) -> None:
    try:
        if entries:
            QUEUE_FILE.parent.mkdir(parents=True, exist_ok=True)
            QUEUE_FILE.write_text(json.dumps(entries, indent=1), encoding="utf-8")
        else:
            QUEUE_FILE.unlink(missing_ok=True)
    except Exception:
        pass


def overrides_summary(o: dict) -> str:
    """Short text for the changes a queue item has compared to the main-window settings."""
    parts = []
    if o.get("mode") in MODES:
        parts.append(tr(MODES[o["mode"]].split(" - ", 1)[-1]))
    elif valid_mode(o.get("mode")):
        parts.append(tr("max. {height}p", height=o["mode"][5:]))
    if o.get("format"):
        parts.append(tr("format") + " " + o["format"])
    if o.get("section"):
        parts.append(tr("cut") + " " + o["section"].lstrip("*").replace("-inf", "-" + tr("end")))
    if o.get("chapters"):
        parts.append(tr("chapters"))
    if o.get("split"):
        parts.append(tr("split chapters"))
    if o.get("extra"):
        parts.append(tr("custom arguments"))
    if "subs" in o:
        parts.append(tr("subtitles" if o["subs"] else "no subtitles"))
    if o.get("name"):
        parts.append(tr("file named by quality"))
    if o.get("out"):
        parts.append(tr("folder") + " " + tilde_path(o["out"], 28))
    return "  ·  ".join(parts)


# ---------------------------------------------------------------- Subscriptions

SUBSCRIPTIONS_FILE = data_dir() / "subscriptions.json"
SUBSCRIPTION_INTERVAL = 3 * 3600               # how often (seconds) channels and playlists are checked for new videos
SUBSCRIPTION_NEWEST = 30                       # how many of the newest entries a check looks at
SEEN_MAX = 600
SHORT_MAX = 60                                 # seconds: a YouTube video up to this length counts as a Short
SUBTITLE_FILES = {".vtt", ".srt", ".ass", ".lrc"}


def load_subscriptions() -> list[dict]:
    try:
        data = json.loads(SUBSCRIPTIONS_FILE.read_text(encoding="utf-8"))
        return [d for d in data if isinstance(d, dict) and d.get("url")] if isinstance(data, list) else []
    except Exception:
        return []


def save_subscriptions(subs: list[dict]) -> None:
    try:
        SUBSCRIPTIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
        SUBSCRIPTIONS_FILE.write_text(json.dumps(subs, indent=1), encoding="utf-8")
    except Exception:
        pass


def subscription_url(url: str) -> str:
    """The address to watch: for a YouTube channel its list of videos (the channel page itself lists tabs)."""
    url = url.strip()
    m = re.fullmatch(r"(https?://(?:www\.|m\.)?youtube\.com/(?:@[^/?#]+|channel/[^/?#]+|c/[^/?#]+|user/[^/?#]+))/?",
                     url)
    return m.group(1) + "/videos" if m else url


def new_subscription(url: str, info: dict, mode: str) -> dict:
    """A subscription to a channel or playlist. What it contains today counts as seen: only videos that appear
    later are downloaded."""
    return {"url": url, "title": info.get("title") or url, "mode": mode, "added": time.time(), "checked": time.time(),
            "seen": [url_key(e["url"]) for e in info.get("entries") or []][:SEEN_MAX]}


def unseen_entries(sub: dict, entries: list[dict]) -> list[dict]:
    """The entries of a fresh look at the channel that the subscription has not seen yet (oldest first, so they
    are downloaded in the order they came out); they are remembered as seen. What has only been announced (a
    premiere, a stream) is left for a later look."""
    seen = list(sub.get("seen") or [])
    known = set(seen)
    fresh = []
    for e in entries:
        key = url_key(e["url"])
        if key not in known and e.get("live_status") != "is_upcoming":
            known.add(key)
            fresh.append(e)
    sub["seen"] = ([url_key(e["url"]) for e in fresh] + seen)[:SEEN_MAX]
    sub["checked"] = time.time()
    return fresh[::-1]


def is_short(entry: dict) -> bool:
    """A YouTube Short: by its address, or because it is that short."""
    url = entry.get("url") or ""
    if "/shorts/" in url:
        return True
    duration = entry.get("duration")
    return bool(duration) and duration <= SHORT_MAX and url_key(url).startswith("youtube:")


def wanted_entries(sub: dict, fresh: list[dict]) -> list[dict]:
    """The new entries (oldest first) that the subscription's own rules let through."""
    if sub.get("no_shorts"):
        fresh = [e for e in fresh if not is_short(e)]
    if sub.get("no_live"):
        fresh = [e for e in fresh if e.get("live_status") in (None, "", "not_live")]
    keep = keep_limit(sub)
    return fresh[-keep:] if keep else fresh    # no point in loading what would be cleared away right after


def keep_limit(sub: dict) -> int:
    """How many of its newest videos a subscription keeps (0: all of them)."""
    try:
        return max(0, int(sub.get("keep") or 0))
    except (TypeError, ValueError):
        return 0


def remember_file(sub: dict, url: str, path: str) -> None:
    """Note a file that this subscription downloaded: only noted files are ever cleared away."""
    if path:
        files = [f for f in sub.get("files") or [] if f.get("path") != path]
        sub["files"] = [*files, {"path": path, "url": url, "time": time.time()}][-SEEN_MAX:]


def surplus_files(sub: dict, others=()) -> list[dict]:
    """The oldest files the subscription downloaded beyond the number it keeps. Files that are gone do not count,
    and a file that another subscription downloaded too is left alone."""
    keep = keep_limit(sub)
    if not keep:
        return []
    shared = {f.get("path") for other in others if other is not sub for f in other.get("files") or []}
    there = [f for f in sub.get("files") or [] if f.get("path") and Path(f["path"]).is_file()]
    return [f for f in there[:-keep] if f["path"] not in shared]


def files_with(path: str) -> list[Path]:
    """A downloaded file and the subtitle files saved next to it."""
    main = Path(path)
    try:
        extra = [p for p in main.parent.iterdir()
                 if p.suffix.lower() in SUBTITLE_FILES and p.name.startswith(main.stem + ".") and p != main]
    except OSError:
        extra = []
    return [main, *extra]


def subscription_rules(sub: dict) -> str:
    """'10 newest · no Shorts' - what a subscription keeps and leaves out."""
    keep = keep_limit(sub)
    parts = [tr("{n} newest", n=keep) if keep else tr("All videos")]
    if sub.get("no_shorts"):
        parts.append(tr("no Shorts"))
    if sub.get("no_live"):
        parts.append(tr("no live streams"))
    return " · ".join(parts)


HISTORY_FILE = data_dir() / "history.json"
HISTORY_MAX = 500


def load_history() -> list[dict]:
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_history(entries: list[dict]) -> None:
    try:
        HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        HISTORY_FILE.write_text(json.dumps(entries[-HISTORY_MAX:], indent=1), encoding="utf-8")
    except Exception:
        pass


def downloaded_files(history: list[dict], mode: str) -> dict:
    """{url_key: is its file still there} for everything the history has in this format."""
    out: dict = {}
    for h in history:
        if h.get("mode") == mode and h.get("path"):
            key = url_key(h.get("url", ""))
            out[key] = out.get(key, False) or Path(h["path"]).exists()
    return out


def read_url_file(path: str | Path) -> list[str]:
    urls = []
    for raw in Path(path).expanduser().read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            urls.append(line)
    return urls


def links_from_drop(text: str, files=()) -> list[str]:
    """The links in something dropped on the window: dragged text/links, or files (.txt lists, .url/.webloc
    shortcuts)."""
    urls = extract_urls(text or "")
    if urls:
        return urls
    for part in files:
        try:
            path = Path(part)
            if path.is_file() and path.stat().st_size < 2_000_000:
                for u in extract_urls(path.read_text(encoding="utf-8", errors="ignore")):
                    if u not in urls:
                        urls.append(u)
        except OSError:
            continue
    return urls


def open_folder(path: Path) -> None:
    path = Path(path).expanduser()
    path.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        os.startfile(str(path))               # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


def open_path(path: Path) -> None:
    """Open a file with its default program (a folder is opened in the file manager)."""
    path = Path(path).expanduser()
    if os.name == "nt":
        os.startfile(str(path))               # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


def reveal_file(path: Path) -> None:
    """Show a file selected in the file manager (falls back to opening its folder)."""
    path = Path(path).expanduser()
    if not path.exists():
        open_folder(path.parent)
    elif os.name == "nt":
        subprocess.Popen(["explorer", "/select,", str(path)])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path.parent)])


# ---------------------------------------------------------------- Display helpers (no GUI needed)

# Short quality names for the interface (the long MODES texts stay for the command line).
UI_QUALITY = {
    "video": "Best quality", "video2160": "Up to 4K", "video1440": "Up to 1440p", "video1080": "Up to 1080p",
    "video720": "Up to 720p", "video480": "Up to 480p", "mp3": "MP3", "m4a": "M4A (AAC)", "opus": "Opus",
}


def valid_mode(mode) -> bool:
    """A mode of the list, or 'video<height>' for any height a video happens to have (video360, video240, ...)."""
    return isinstance(mode, str) and (mode in MODES or re.fullmatch(r"video[1-9]\d{1,3}", mode) is not None)


def quality_label(mode: str) -> str:
    if mode not in UI_QUALITY and valid_mode(mode):
        return f"Up to {mode[5:]}p"
    return UI_QUALITY.get(mode, mode)


def mode_label(mode: str) -> str:
    """'Video · Up to 1080p' - for places that do not show the Video/Audio switch next to it."""
    if not valid_mode(mode):
        return ""
    return tr("Audio" if mode in AUDIO_MODES else "Video") + " · " + tr(quality_label(mode))


def format_summary(formats: list, duration=None) -> tuple[list[int], dict]:
    """What a video is available in: its heights (largest first) and how big a download would be - sizes[str(h)]
    for the best video of that height together with the best sound, sizes['audio'] for the sound alone. Sizes
    are estimates (bytes); a height whose size is unknown is missing from sizes."""
    def size(f: dict) -> int:
        known = f.get("filesize") or f.get("filesize_approx")
        if known:
            return int(known)
        rate = f.get("tbr") or (f.get("vbr") or 0) + (f.get("abr") or 0)
        return int(rate * 125 * duration) if rate and duration else 0       # kbit/s -> bytes

    def rate(f: dict) -> float:
        return float(f.get("tbr") or f.get("vbr") or f.get("abr") or 0)

    video, audio = {}, None
    for f in formats or []:
        if not isinstance(f, dict) or str(f.get("format_note") or "").lower() == "storyboard":
            continue
        has_video = f.get("vcodec") not in (None, "none") and f.get("height")
        has_audio = f.get("acodec") not in (None, "none")
        if has_video:
            h = int(f["height"])
            if h >= 100 and (h not in video or rate(f) > rate(video[h])):
                video[h] = f
        elif has_audio and (audio is None or rate(f) > rate(audio)):
            audio = f
    sound = size(audio) if audio else 0
    sizes = {}
    for h, f in video.items():
        own = size(f)
        if own:
            sizes[str(h)] = own + (sound if f.get("acodec") in (None, "none") else 0)
    if sound:
        sizes["audio"] = sound
    return sorted(video, reverse=True), sizes


def chosen_height(heights: list[int], mode: str) -> int | None:
    """The height a video mode ends up with for a video that has these heights (None: unknown, or audio)."""
    if not heights or mode in AUDIO_MODES:
        return None
    limit = re.fullmatch(r"video(\d+)", mode)
    fitting = [h for h in heights if not limit or h <= int(limit.group(1))]
    return max(fitting) if fitting else max(heights)       # nothing that small: yt-dlp takes what there is


def height_name(h: int) -> str:
    return {2160: "4K", 4320: "8K"}.get(h, f"{h}p")


def fit_text(measure, text: str, max_px: int, ellipsis: str = "…") -> str:
    """text cut with an ellipsis so that measure(text) <= max_px ('measure' returns the pixel width)."""
    text = " ".join(str(text).split())
    if max_px <= 0:
        return ""
    if measure(text) <= max_px:
        return text
    lo, hi = 0, len(text)
    while lo < hi:                                 # longest prefix that still fits together with the ellipsis
        mid = (lo + hi + 1) // 2
        if measure(text[:mid].rstrip() + ellipsis) <= max_px:
            lo = mid
        else:
            hi = mid - 1
    if lo == 0:
        return ellipsis if measure(ellipsis) <= max_px else ""
    return text[:lo].rstrip() + ellipsis


def tilde_path(path, limit: int = 44) -> str:
    """A path for display: home folder as ~, the middle cut out when it is long."""
    text, home = str(path), str(Path.home())
    if text == home or text.startswith(home + os.sep):
        text = "~" + text[len(home):]
    if len(text) > limit:
        tail = max(limit * 2 // 3, 8)
        text = text[:limit - tail - 1] + "…" + text[-tail:]
    return text


def humanize_when(ts: float, now: float | None = None) -> str:
    """'Today 14:05', 'Yesterday 09:12', 'Mon 18:30' (this week) or '2026-09-28'."""
    now = time.time() if now is None else now
    t, n = time.localtime(ts), time.localtime(now)
    days = (datetime.date(n.tm_year, n.tm_mon, n.tm_mday) - datetime.date(t.tm_year, t.tm_mon, t.tm_mday)).days
    clock = time.strftime("%H:%M", t)
    if days == 0:
        return tr("Today {clock}", clock=clock)
    if days == 1:
        return tr("Yesterday {clock}", clock=clock)
    if 1 < days < 7:
        return tr(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")[t.tm_wday]) + f" {clock}"
    return time.strftime("%Y-%m-%d", t)


_RATE_UNITS = {"B": 1, "KiB": 1024, "MiB": 1024 ** 2, "GiB": 1024 ** 3, "KB": 1000, "MB": 1000 ** 2, "GB": 1000 ** 3}


def parse_speed(text: str) -> float:
    """Bytes per second from yt-dlp's '3.20MiB/s' (0 for 'Unknown' and everything else)."""
    m = re.fullmatch(r"\s*([\d.]+)\s*([KMG]?i?B)/s\s*", text or "")
    return float(m.group(1)) * _RATE_UNITS.get(m.group(2), 0) if m else 0.0


def fmt_size(num: float) -> str:
    for unit in ("B", "KiB", "MiB", "GiB"):
        if num < 1024 or unit == "GiB":
            return f"{num:.0f} B" if unit == "B" else f"{num:.1f} {unit}"
        num /= 1024
    return ""


def fmt_rate(bytes_per_second: float) -> str:
    return fmt_size(bytes_per_second) + "/s"


def summary_options(counts: dict, speed: float = 0.0) -> list[str]:
    """Texts for the queue summary above the list, most detailed first - the tab bar shows the first one that
    fits. Finished and failed counts are the last things to go."""
    waiting = counts.get("queued", 0) + counts.get("fetching", 0)
    finished = counts.get("done", 0) + counts.get("skipped", 0)

    def build(short: bool, with_speed: bool, with_done: bool) -> str:
        parts = []
        if counts.get("downloading"):
            parts.append(f"{counts['downloading']} " + tr("active" if short else "downloading")
                         + (f" · {fmt_rate(speed)}" if with_speed and speed else ""))
        if counts.get("paused"):
            parts.append(f"{counts['paused']} " + tr("paused"))
        if waiting:
            parts.append(f"{waiting} " + tr("queued" if short else "waiting"))
        if finished and with_done:
            parts.append(f"{finished} " + tr("done"))
        if counts.get("failed"):
            parts.append(f"{counts['failed']} " + tr("failed"))
        return (" · " if short else "  ·  ").join(parts)

    options = [build(False, True, True), build(False, False, True), build(True, False, True),
               build(True, False, False)]
    return list(dict.fromkeys(options))            # without repeats, order kept


def shorten(text: str, limit: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


LOW_DISK = 1 << 30                          # below this much free space the window warns
MIN_DISK = 50 << 20                         # below this a download is not even started


def free_space(path) -> int | None:
    """Free bytes on the disk that holds path (or its nearest existing parent), None if unknown."""
    p = Path(path).expanduser()
    while not p.exists() and p != p.parent:
        p = p.parent
    try:
        return shutil.disk_usage(p).free
    except OSError:
        return None


def parse_clock_time(text: str, now: float | None = None) -> float | None:
    """The next moment it is HH:MM (today, or tomorrow if that has passed) as a timestamp; None if not a time."""
    m = re.fullmatch(r"\s*(\d{1,2})[:.](\d{2})\s*", text or "")
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None
    now = time.time() if now is None else now
    t = time.localtime(now)
    target = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, int(m.group(1)), int(m.group(2)), 0, 0, 0, -1))
    return target if target > now else target + 86400


def power_command(kind: str) -> list[str] | None:
    """The command that puts the computer to sleep or shuts it down (kind: sleep | shutdown), None if unknown."""
    if os.name == "nt":
        return {"sleep": ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
                "shutdown": ["shutdown", "/s", "/t", "0"]}.get(kind)
    if sys.platform == "darwin":
        event = {"sleep": "sleep", "shutdown": "shut down"}.get(kind)
        return ["osascript", "-e", f'tell application "System Events" to {event}'] if event else None
    return {"sleep": ["systemctl", "suspend"], "shutdown": ["systemctl", "poweroff"]}.get(kind)


# ---------------------------------------------------------------- Browser extension bridge (no GUI needed)

BRIDGE_PORTS = range(17653, 17658)             # the extension tries these in order
EXTENSION_SCHEMES = ("chrome-extension://", "moz-extension://")
BRIDGE_MAX_URLS = 200


class Bridge:
    """The small local web server the browser extension talks to (127.0.0.1 only, POST + JSON).

    Websites must not be able to use it, so every request needs
      - a Host header naming this very address (stops DNS rebinding), and
      - an Origin header of a browser extension (web pages send their own origin, which is refused).
    A new extension has to be approved once in the app (pair); only approved origins may add links.
    The callbacks do the work on the app's side and may block (they are called from request threads):
      status() -> dict, add(urls, mode) -> dict, trusted(origin) -> bool, pair(origin) -> bool."""

    def __init__(self, status, add, trusted, pair):
        self._status, self._add, self._trusted, self._pair = status, add, trusted, pair
        self._pairing = threading.Lock()
        self.server: ThreadingHTTPServer | None = None
        self.port = 0

    def start(self) -> int:
        """Listen on the first free port of BRIDGE_PORTS; returns it (0 if none is free)."""
        if self.server is not None:
            return self.port
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            server_version = APP_NAME
            timeout = 10                            # a client that stalls while sending is dropped

            def log_message(self, *args) -> None:
                pass

            def reply(self, code: int, body: dict | None = None, origin: str = "") -> None:
                data = json.dumps(body).encode("utf-8") if body is not None else b""
                self.send_response(code)
                if origin:
                    self.send_header("Access-Control-Allow-Origin", origin)
                    self.send_header("Access-Control-Allow-Methods", "POST")
                    self.send_header("Access-Control-Allow-Headers", "Content-Type")
                    self.send_header("Access-Control-Allow-Private-Network", "true")
                    self.send_header("Access-Control-Max-Age", "600")
                    self.send_header("Vary", "Origin")
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def gate(self) -> str | None:
                """The caller's origin if this is a request from a browser extension to this address."""
                port = self.server.server_address[1]
                if self.headers.get("Host", "") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                    self.reply(403, {"ok": False, "error": "forbidden"})
                    return None
                origin = self.headers.get("Origin", "")
                if not origin.startswith(EXTENSION_SCHEMES) or len(origin) > 200:
                    self.reply(403, {"ok": False, "error": "forbidden"})
                    return None
                return origin

            def do_OPTIONS(self) -> None:
                origin = self.gate()
                if origin:
                    self.reply(204, None, origin)

            def do_GET(self) -> None:
                self.reply(405, {"ok": False, "error": "use POST"})

            def do_POST(self) -> None:
                origin = self.gate()
                if not origin:
                    return
                try:
                    size = int(self.headers.get("Content-Length") or 0)
                    if not 0 <= size <= 262144:
                        raise ValueError
                    body = json.loads(self.rfile.read(size) or b"{}")
                    if not isinstance(body, dict):
                        raise ValueError
                except (ValueError, OSError):
                    self.reply(400, {"ok": False, "error": "bad_request"}, origin)
                    return
                try:
                    code, out = bridge.handle(self.path, body, origin)
                except Exception as exc:                # the app is closing, or its window is gone
                    code, out = 503, {"ok": False, "error": "unavailable", "detail": str(exc)}
                self.reply(code, out, origin)

        class Server(ThreadingHTTPServer):
            # Windows would let a second program listen on a port that is in use if this were set there
            allow_reuse_address = os.name != "nt"

        for port in BRIDGE_PORTS:
            try:
                self.server = Server(("127.0.0.1", port), Handler)
            except OSError:
                continue
            self.server.daemon_threads = True
            self.port = port
            threading.Thread(target=self.server.serve_forever, args=(0.1,), daemon=True, name="bridge").start()
            return port
        return 0

    def stop(self) -> None:
        server, self.server, self.port = self.server, None, 0
        if server is not None:
            stopper = threading.Thread(target=server.shutdown, daemon=True)
            stopper.start()
            stopper.join(1.0)                       # the port is only free once the serving loop has ended
            server.server_close()

    def handle(self, path: str, body: dict, origin: str) -> tuple[int, dict]:
        paired = bool(self._trusted(origin))
        if path == "/v1/status":
            if not paired:
                return 200, {"ok": True, "app": APP_NAME, "paired": False}
            return 200, {"ok": True, "app": APP_NAME, "paired": True, **self._status()}
        if path != "/v1/add":
            return 404, {"ok": False, "error": "not_found"}
        urls = body.get("urls")
        if not isinstance(urls, list) or not urls or len(urls) > BRIDGE_MAX_URLS:
            return 400, {"ok": False, "error": "bad_request"}
        urls = [u for u in urls if isinstance(u, str) and len(u) <= 4096 and re.fullmatch(r"https?://\S+", u)]
        if not urls:
            return 400, {"ok": False, "error": "no_links"}
        mode = body.get("mode") if body.get("mode") in MODES else ""
        if not paired:
            if not self._pairing.acquire(blocking=False):
                return 409, {"ok": False, "error": "busy"}
            try:
                if not self._pair(origin):
                    return 403, {"ok": False, "error": "denied"}
            finally:
                self._pairing.release()
        return 200, {"ok": True, **self._add(urls, mode)}


# ---------------------------------------------------------------- Running in the background (no GUI needed)

LAUNCH_AGENT_ID = "com.whisperscript.simple-ytdlp"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
INSTANCE_PORT = 17660                           # only one simple-ytdlp runs per user (see InstanceLock)


def launch_command(frozen: bool | None = None, platform: str | None = None) -> list[str]:
    """The command that starts this program again (for 'Start with the computer'), without any option."""
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    platform = platform or sys.platform
    exe = Path(sys.executable)
    if frozen:
        if platform == "darwin":
            for parent in exe.parents:
                if parent.suffix == ".app":
                    # -g -j: in the background and hidden - starting at login must not push itself to the front
                    return ["/usr/bin/open", "-g", "-j", "-a", str(parent), "--args"]
        if platform.startswith("linux") and os.environ.get("APPIMAGE") and os.environ.get("APPDIR"):
            return [os.environ["APPIMAGE"]]     # the file the user has, not its temporary mount
        return [str(exe)]
    if platform == "win32":                     # no console window
        pythonw = exe.with_name("pythonw.exe")
        exe = pythonw if pythonw.exists() else exe
    return [str(exe), str(Path(__file__).resolve().parent.parent / "simple-ytdlp.py")]


def integrate_desktop(home: Path | None = None) -> bool:
    """Linux, AppImage: give the program an entry (with icon) in the desktop's application menu - an AppImage is
    just a file somewhere. The entry follows the file when it is moved (rewritten at the next start) and hides
    itself when the file is deleted. True if something was written."""
    appimage, appdir = os.environ.get("APPIMAGE"), os.environ.get("APPDIR")
    if not (appimage and appdir):
        return False
    home = home or Path.home()
    share = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share")
    entry = share / "applications" / f"{APP_NAME}.desktop"
    icon = share / "icons" / "hicolor" / "256x256" / "apps" / f"{APP_NAME}.png"
    content = (f"[Desktop Entry]\nType=Application\nName={APP_NAME}\n"
               f"Comment=Downloads videos with yt-dlp\nExec={_desktop_quote(appimage)}\n"
               f"TryExec={appimage}\nIcon={APP_NAME}\nTerminal=false\nCategories=AudioVideo;Network;\n"
               f"StartupWMClass={APP_NAME}\n").encode("utf-8")
    try:
        if entry.exists() and entry.read_bytes() == content and icon.exists():
            return False
        source = Path(appdir) / f"{APP_NAME}.png"
        if source.exists():
            icon.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, icon)
        entry.parent.mkdir(parents=True, exist_ok=True)
        entry.write_bytes(content)
        return True
    except OSError:
        return False


def installer_offer() -> str:
    """For the single-file programs: the download address of the installed kind for this system, or ''."""
    if install_kind() != "portable":
        return ""
    base = f"https://github.com/{REPO}/releases/latest/download/"
    if IS_WINDOWS:
        return base + SETUP_ASSET
    return base + APPIMAGE_ASSET if _machine() == "x64" else ""


def _desktop_quote(arg: str) -> str:
    """One argument of the Exec line of a .desktop file."""
    if re.fullmatch(r"[A-Za-z0-9_./:=+@%,-]+", arg):
        return arg
    return '"' + re.sub(r'(["`$\\])', r"\\\1", arg) + '"'


def autostart_file(platform: str | None = None, home: Path | None = None) -> Path | None:
    """The file that makes the system start the program at login (None on Windows: that is a registry entry)."""
    platform = platform or sys.platform
    home = home or Path.home()
    if platform == "darwin":
        return home / "Library" / "LaunchAgents" / f"{LAUNCH_AGENT_ID}.plist"
    if platform == "win32":
        return None
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    return config / "autostart" / f"{APP_NAME}.desktop"


def autostart_content(cmd: list[str], platform: str | None = None) -> bytes:
    """What the autostart file contains: the command with --background, so it starts out of sight."""
    platform = platform or sys.platform
    full = [*cmd, "--background"]
    if platform == "darwin":
        import plistlib
        return plistlib.dumps({"Label": LAUNCH_AGENT_ID, "ProgramArguments": full, "RunAtLoad": True,
                               "ProcessType": "Interactive", "LimitLoadToSessionType": "Aqua"})
    exec_line = " ".join(_desktop_quote(a) for a in full)
    return (f"[Desktop Entry]\nType=Application\nName={APP_NAME}\n"
            f"Comment=Downloads videos with yt-dlp\nExec={exec_line}\nTerminal=false\n"
            "X-GNOME-Autostart-enabled=true\n").encode("utf-8")


def autostart_enabled(platform: str | None = None, home: Path | None = None, winreg=None) -> bool:
    platform = platform or sys.platform
    if platform == "win32":
        try:
            winreg = winreg or __import__("winreg")
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                winreg.QueryValueEx(key, APP_NAME)
            return True
        except OSError:
            return False
    path = autostart_file(platform, home)
    return bool(path and path.exists())


def set_autostart(enable: bool, cmd: list[str] | None = None, platform: str | None = None,
                  home: Path | None = None, winreg=None) -> bool:
    """Turn 'Start with the computer' on or off (also repairs a stale entry, e.g. after the program was moved).
    False if the system did not let us."""
    platform = platform or sys.platform
    cmd = cmd or launch_command(platform=platform)
    try:
        if platform == "win32":
            winreg = winreg or __import__("winreg")
            line = subprocess.list2cmdline([*cmd, "--background"])
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                if enable:
                    winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, line)
                else:
                    try:
                        winreg.DeleteValue(key, APP_NAME)
                    except OSError:
                        pass                    # was not there
            return True
        path = autostart_file(platform, home)
        if not enable:
            path.unlink(missing_ok=True)
            return True
        content = autostart_content(cmd, platform)
        if not path.exists() or path.read_bytes() != content:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        return True
    except OSError:
        return False


class InstanceLock:
    """Only one simple-ytdlp runs per user. Now that the program stays in the background, a second start (from the
    Start menu, the Dock, a double click) must bring the first one's window to the front instead of opening another
    copy. The first instance listens on a local port; a second one connects, says so and quits."""

    SHOW, PING, QUIT = b"simple-ytdlp show\n", b"simple-ytdlp ping\n", b"simple-ytdlp quit\n"

    def __init__(self, port: int = INSTANCE_PORT):
        self.port = port
        self.sock: socket.socket | None = None
        self._handlers: dict = {}              # request -> what to do, once the window is there (see on_request)
        self._early: list = []                 # requests that came before that
        self._guard = threading.Lock()

    def on_request(self, show, quit_) -> None:
        """What to do when another start wants the window, or an installer wants the program gone. The port is taken
        before the window is built, which can take seconds: what was asked meanwhile is done now."""
        with self._guard:
            self._handlers = {self.SHOW: show, self.QUIT: quit_}
            early, self._early = self._early, []
        for request in early:
            self._handlers[request]()

    def _requested(self, request: bytes) -> None:
        with self._guard:
            handler = self._handlers.get(request)
            if handler is None:
                self._early.append(request)
        if handler is not None:
            handler()

    def ask_to_quit(self, wait: float = 20.0) -> bool:
        """Tell a running simple-ytdlp to quit (an installer does that before it replaces the files) and wait
        until it is gone. True if none is running any more."""
        end = time.monotonic() + wait
        asked = False
        while True:
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=1.5) as conn:
                    conn.sendall(self.PING if asked else self.QUIT)
                    if not conn.recv(16).startswith(b"ok"):
                        return True             # something else has the port
                    asked = True
            except OSError:
                return True                     # nobody answers
            if time.monotonic() >= end:
                return False
            time.sleep(0.3)

    def claim(self, show: bool = True, wait: float = 0.0) -> bool:
        """True: we are the first instance. False: another one is running (and was asked to show its window if
        show is set). wait: how long to wait for a running instance to go away (after a self-update)."""
        end = time.monotonic() + wait
        while True:
            if self._bind():
                return True
            if self._ask(show):
                if time.monotonic() >= end:
                    return False
                time.sleep(0.3)
                continue
            return True                         # the port belongs to something else: carry on without a lock

    def _bind(self) -> bool:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if os.name != "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", self.port))
            sock.listen(4)
        except OSError:
            sock.close()
            return False
        self.sock = sock
        threading.Thread(target=self._serve, daemon=True, name="instance").start()
        return True

    def _ask(self, show: bool) -> bool:
        """Another simple-ytdlp answers on the port?"""
        try:
            with socket.create_connection(("127.0.0.1", self.port), timeout=1.5) as conn:
                conn.sendall(self.SHOW if show else self.PING)
                return conn.recv(16).startswith(b"ok")
        except OSError:
            return False

    def _serve(self) -> None:
        sock = self.sock
        while sock is not None and self.sock is sock:
            try:
                conn, _ = sock.accept()
            except OSError:
                return
            with conn:
                try:
                    conn.settimeout(2.0)
                    data = conn.recv(64)
                    if data in (self.SHOW, self.PING, self.QUIT):
                        conn.sendall(b"ok\n")
                        if data != self.PING:
                            self._requested(data)
                except OSError:
                    pass

    def release(self) -> None:
        sock, self.sock = self.sock, None
        if sock is not None:
            sock.close()


# ---------------------------------------------------------------- The queue's data (no GUI needed)

UPDATE_INTERVAL = 24 * 3600      # how often (seconds) to silently check for yt-dlp updates at startup
STATUS_ORDER = ("downloading", "paused", "queued", "fetching", "failed", "cancelled", "done", "skipped")
PRIMARY_ACTION = {"fetching": "Remove", "queued": "Download", "downloading": "Pause", "paused": "Resume",
                  "done": "Show", "skipped": "Show", "failed": "Retry", "cancelled": "Retry"}


def looks_like_url(text: str) -> bool:
    text = text.strip()
    return bool(text) and "\n" not in text and re.match(r"https?://\S+$", text) is not None


def mode_kind(mode: str) -> str:
    return "audio" if mode in AUDIO_MODES else "video"


class Item:
    """One download in the queue."""
    _counter = 0

    def __init__(self, url: str):
        Item._counter += 1
        self.id = Item._counter
        self.url = url
        self.vkey = url_key(url)               # the same video behind different links has the same key
        self.added_mode = ""                   # the format chosen when it was added
        self.live = False                      # a live stream: it records until the stream ends
        self.title = url
        self.uploader = ""
        self.duration = None
        self.thumb = None                      # the picture (set by the window), loaded when its card gets visible
        self.thumb_state = None                # None (not asked yet) | "loading" | "done" | "failed"
        self.thumb_url = ""
        self.status = "fetching"               # fetching queued downloading done skipped failed cancelled
        self.pct = 0.0
        self.speed = self.eta = self.size = ""
        self.path = ""
        self.error = ""
        self.mode = ""
        self.overrides: dict = {}              # per-item changes, see ItemDialog
        self.group = ""                        # id of the Group it belongs to (a playlist, a subscription), or ""
        self.heights: list[int] = []           # the heights this video is available in (empty: not known)
        self.sizes: dict = {}                  # estimated download sizes, see format_summary
        self.formats_asked = False             # its formats were looked up (even if nothing came of it)
        self.album: dict = {}                  # the playlist it comes from, as an album: title, artist, track
        self.stop = threading.Event()
        self.removed = False
        self.dests: list[str] = []             # files yt-dlp writes for this item (their '.part' files hold the partial data)
        self.resumed = False                   # yt-dlp reported that it continues from partial data
        self.interrupted = False               # stopped uncleanly (crash, power loss): repair the partial end first
        self.pause_requested = False
        self.retries = 0                       # automatic retries after network problems
        self.retry_at = 0.0                    # when the next automatic retry starts

    @property
    def key(self) -> str:
        """Which download this is: the video and the format - the same video in another format is another card."""
        return f"{self.vkey}|{self.overrides.get('mode') or self.added_mode}"

    @property
    def wanted_mode(self) -> str:
        """The format this item is downloaded in: what was chosen for it, else what the window was set to."""
        return self.overrides.get("mode") or self.added_mode or "video"

    @property
    def active(self) -> bool:
        return self.status in ("fetching", "queued", "downloading")

    @property
    def finished(self) -> bool:
        return self.status in ("done", "skipped", "failed", "cancelled")


class Group:
    """Downloads that belong together - the videos of a playlist or of a subscription. In the queue they sit under
    one header that can be folded, acts on all of them and can give them a folder of their own."""
    KINDS = {"playlist": "Playlist", "subscription": "Subscription"}

    def __init__(self, gid: str, title: str, kind: str = "playlist", collapsed: bool = False, folder: bool = True,
                 path: str = ""):
        self.id = gid
        self.title = title or "Playlist"
        self.kind = kind if kind in self.KINDS else "playlist"
        self.collapsed = collapsed
        self.folder = folder                   # save its downloads in a folder named after it
        self.path = path                       # ... or in this folder, chosen for the group

    def to_dict(self) -> dict:
        return {"id": self.id, "title": self.title, "kind": self.kind, "collapsed": self.collapsed,
                "folder": self.folder, "path": self.path}

    @classmethod
    def from_dict(cls, d) -> "Group | None":
        if not isinstance(d, dict) or not d.get("id"):
            return None
        return cls(str(d["id"]), str(d.get("title") or ""), str(d.get("kind") or ""), bool(d.get("collapsed")),
                   bool(d.get("folder", True)), str(d.get("path") or ""))


def target_dir(out, item: "Item", group: "Group | None" = None) -> Path:
    """The folder an item's files go to. The most specific choice wins: a folder chosen for this download, the
    one chosen for its group, the folder named after its group, the download folder."""
    out = Path(out).expanduser()
    if item.overrides.get("out"):
        return Path(item.overrides["out"]).expanduser()
    if group is not None and group.path:
        return Path(group.path).expanduser()
    if group is not None and group.folder:
        return out / folder_name(group.title)
    return out


def folder_name(title: str) -> str:
    """A folder name made from a title: without the characters file systems refuse, not too long, never empty."""
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", title or "")
    name = " ".join(name.split()).strip(" .")[:80].rstrip(" .")
    return name or "Playlist"


def group_summary(members: list) -> str:
    """What a group's header says about its downloads: '3 of 12 done · 2 downloading · about 1.4 GiB to go'."""
    total = len(members)
    done = sum(1 for it in members if it.status in ("done", "skipped"))
    running = sum(1 for it in members if it.status == "downloading")
    failed = sum(1 for it in members if it.status == "failed")
    paused = sum(1 for it in members if it.status == "paused")
    parts = [tr("{done} of {total} done", done=done, total=total) if done
             else tr("{total} videos", total=total)]
    if running:
        parts.append(f"{running} " + tr("downloading"))
    if paused:
        parts.append(f"{paused} " + tr("paused"))
    if failed:
        parts.append(f"{failed} " + tr("failed"))
    left = sum(estimated_size(it) for it in members if it.status in ("queued", "fetching"))
    if left:
        parts.append(tr("about {size} to go", size=fmt_size(left)))
    return "  ·  ".join(parts)


def group_action(members: list) -> str:
    """What the main button of a group's header does: Pause | Resume | Download | '' (nothing to do)."""
    if any(it.status == "downloading" for it in members):
        return "Pause"
    if any(it.status == "paused" for it in members):
        return "Resume"
    if any(it.status == "queued" for it in members):
        return "Download"
    return ""


def grouped_order(items: list) -> list:
    """The items with the members of each group next to each other (at the place of its first member); nothing
    else moves. Downloads start from the top, so what is shown together is also downloaded together."""
    by_group: dict = {}
    for it in items:
        if it.group:
            by_group.setdefault(it.group, []).append(it)
    out, placed = [], set()
    for it in items:
        if not it.group:
            out.append(it)
        elif it.group not in placed:
            placed.add(it.group)
            out.extend(by_group[it.group])
    return out


class Jobs:
    """A few worker threads for the slow network jobs (video info first, then thumbnails, newest first).
    A queue of hundreds of links therefore never means hundreds of threads."""

    def __init__(self, workers: int = 3):
        import itertools
        import queue
        self.q: "queue.PriorityQueue" = queue.PriorityQueue()
        self.seq = itertools.count()
        for _ in range(workers):
            threading.Thread(target=self._run, daemon=True).start()

    def submit(self, priority: int, fn, *args) -> None:
        n = next(self.seq)
        self.q.put((priority, -n if priority else n, fn, args))   # info: first in first out; thumbnails: newest first

    def _run(self) -> None:
        while True:
            _, _, fn, args = self.q.get()
            try:
                fn(*args)
            except Exception:
                pass


def estimated_size(it: Item, mode: str | None = None) -> int:
    """About how many bytes the item's download will have in a mode (0: unknown). A cut-out part, a format picked
    by hand or a live stream cannot be estimated."""
    mode = mode or it.wanted_mode
    if it.live or it.overrides.get("section") or it.overrides.get("format"):
        return 0
    if mode in AUDIO_MODES:
        return int(it.sizes.get("audio") or 0)
    h = chosen_height(it.heights, mode)
    return int(it.sizes.get(str(h)) or 0) if h else 0


def quality_chip(it: Item) -> str:
    """What the quality button of a card says: the resolution the download will really have, or the audio format."""
    mode = it.wanted_mode
    if it.overrides.get("format"):
        return tr("Custom")
    if mode in AUDIO_MODES:
        return quality_label(mode).split(" ")[0]
    h = chosen_height(it.heights, mode)
    if h:
        return height_name(h)
    return tr("Best") if mode == "video" else height_name(int(mode[5:]))


def quality_choices(it: Item) -> list:
    """The entries of a card's quality menu: (mode, text) pairs, None for a separating line. For a video whose
    formats are known only the resolutions it really has are offered."""
    def with_size(text: str, mode: str) -> str:
        size = estimated_size(it, mode) if not it.overrides.get("format") else 0
        return f"{text}  ·  ~{fmt_size(size)}" if size else text

    out: list = []
    if it.heights:
        top = it.heights[0]
        out.append(("video", with_size(tr("Best available ({height})", height=height_name(top)), "video")))
        out += [(f"video{h}", with_size(height_name(h), f"video{h}")) for h in it.heights[1:]]
    else:
        out += [(m, tr(quality_label(m))) for m in MODES if m not in AUDIO_MODES]
    out.append(None)
    out += [(m, with_size(tr("Audio only") + "  ·  " + quality_label(m), m)) for m in AUDIO_MODES]
    return out


def can_change_quality(it: Item) -> bool:
    return it.status in ("queued", "failed", "cancelled") and not it.live


def status_text(it: Item) -> str:
    """The status line of a queue card."""
    st = it.status
    if st == "fetching":
        return tr("Loading info …")
    if st == "queued":
        if it.retry_at > time.time():
            return tr("Connection problem - retrying in {seconds} s ({attempt}/{attempts})",
                      seconds=max(int(it.retry_at - time.time()) + 1, 1), attempt=it.retries,
                      attempts=len(AUTO_RETRY_DELAYS))
        if it.live:
            return tr("Waiting - live stream, records until it ends")
        size = estimated_size(it)
        return tr("Waiting") + ("  ·  " + tr("about {size}", size=fmt_size(size)) if size else "")
    if st == "paused":
        kept = partial_size(it.dests)
        return tr("Paused at {percent}%", percent=f"{it.pct:.0f}") + (
            "  ·  " + tr("{size} kept", size=fmt_size(kept)) if kept else "")
    if st == "downloading":
        if it.pause_requested:
            return tr("Pausing …")
        if it.pct >= 100:
            return tr("Processing …")
        parts = [("↻ " if it.resumed else "") + f"{it.pct:.0f}%"]
        if it.size:
            parts.append(it.size)
        if it.speed and it.speed != "Unknown":
            parts.append(it.speed)
        if it.eta and it.eta != "Unknown":
            parts.append(f"ETA {it.eta}")
        return "  ·  ".join(parts)
    if st == "done":
        return "✓ " + tr("Done") + (f"  ·  {it.size}" if it.size else "")
    if st == "skipped":
        return "✓ " + tr("Left out - it is a live stream" if it.live else "Already downloaded")
    if st == "failed":
        return "✗ " + (friendly_error(it.error) if it.error else tr("Failed"))
    kept = partial_size(it.dests)
    return tr("Cancelled") + ("  ·  " + tr("{size} kept", size=fmt_size(kept)) if kept else "")


NO_PREVIEW = "No preview available - will still try to download"


def card_meta(it: Item) -> str:
    """The grey line under a card's title: channel and what was changed for this item (or the link)."""
    return "  ·  ".join(x for x in (tr(it.uploader) if it.uploader == NO_PREVIEW else it.uploader,
                                    ("⚙ " + overrides_summary(it.overrides)) if it.overrides else "")
                        if x) or (it.url if it.title != it.url else "")


def card_tooltip(it: Item) -> str:
    return f"{it.title}\n{it.url}" if it.title != it.url else it.url


# ---------------------------------------------------------------- The icon (needs Pillow; only for the release build)

def make_icon(size: int = 256):
    """The app icon as a PIL image (None without Pillow): rounded square, download arrow and tray. The window draws
    the same icon with Qt (gui/theme.py); this one writes the .ico/.icns files of the release build."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    S = 1024
    top, bottom = (92, 156, 255), (104, 72, 238)
    grad = Image.new("RGBA", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        t = y / (S - 1)
        gd.line([(0, y), (S, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)) + (255,))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((44, 44, S - 44, S - 44), radius=224, fill=255)
    icon = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    icon.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(icon)
    white, cx = (255, 255, 255, 255), S // 2
    d.rounded_rectangle((cx - 58, 214, cx + 58, 560), radius=44, fill=white)               # arrow shaft
    d.polygon([(cx - 214, 504), (cx + 214, 504), (cx, 722)], fill=white)                   # arrow head
    d.line([(262, 640), (262, 790), (S - 262, 790), (S - 262, 640)], fill=white, width=68, joint="curve")
    for x, y in ((262, 640), (S - 262, 640)):                                              # round tray ends
        d.ellipse((x - 34, y - 34, x + 34, y + 34), fill=white)
    return icon.resize((size, size), Image.LANCZOS)


def write_icons(folder: str) -> list[str]:
    """Write icon.png/.ico/.icns into folder (used by the release build). Returns the file names."""
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    big = make_icon(1024)
    if big is None:
        raise SystemExit("Pillow is needed to draw the icon (pip install pillow).")
    big.save(out / "icon.png")
    big.save(out / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    big.save(out / "icon.icns")
    return ["icon.png", "icon.ico", "icon.icns"]
