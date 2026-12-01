"""The command line of simple-ytdlp (without arguments it opens the window)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import core
from .core import APP_NAME, AUDIO_MODES, DEFAULT_OUT, MODES


def run_gui(background: bool = False) -> int:
    try:
        from .gui import run
    except ImportError as e:                   # PySide6 is missing
        print(f"The window needs PySide6 ({e}).")
        print("Install it with:  pip install PySide6-Essentials")
        return 1
    return run(background=background)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog=APP_NAME,
        description="Cross-platform yt-dlp wrapper (CLI + GUI).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:\n"
               "  python3 simple-ytdlp.py URL1 URL2\n"
               "  python3 simple-ytdlp.py -a urls.txt -m mp3 -o ~/Music\n"
               "  python3 simple-ytdlp.py --gui\n",
    )
    p.add_argument("urls", nargs="*", help="One or more URLs")
    p.add_argument("-a", "--batch-file", help="Text file with one URL per line (# = comment)")
    p.add_argument("-m", "--mode", choices=list(MODES), default="video",
                   help="Download mode (default: video)")
    p.add_argument("-o", "--out", default=str(DEFAULT_OUT), help="Output folder")
    p.add_argument("--also-audio", choices=AUDIO_MODES, default="", metavar="FORMAT",
                   help="with a video mode: also save a separate audio file (mp3, m4a or opus)")
    p.add_argument("--subs", action="store_true", help="Download subtitles (en/de)")
    p.add_argument("--thumb", action="store_true", help="Embed thumbnail")
    p.add_argument("--archive", action="store_true", help="Keep an archive.txt (skip already downloaded videos)")
    p.add_argument("--by-uploader", action="store_true", help="Sort into one subfolder per channel")
    p.add_argument("--cookies-from-browser", default="", metavar="BROWSER",
                   help="e.g. chrome, firefox, safari - for private/age-restricted videos")
    p.add_argument("--gui", action="store_true", help="Start the graphical interface")
    p.add_argument("--background", action="store_true",
                   help="Start the graphical interface out of sight (tray / Dock / minimized)")
    p.add_argument("--update", action="store_true", help="Install/update yt-dlp and exit")
    p.add_argument("--make-icons", metavar="DIR", help=argparse.SUPPRESS)      # used by the release build
    p.add_argument("--self-test", action="store_true", help=argparse.SUPPRESS)  # ... to check the packaged program
    p.add_argument("--quit", action="store_true", help=argparse.SUPPRESS)       # the installer: stop a running copy

    args, unknown = p.parse_known_args(argv)

    if args.make_icons:
        print("\n".join(core.write_icons(args.make_icons)))
        return 0
    if args.self_test:
        from .gui import self_test
        return self_test()
    if args.quit:
        return 0 if core.InstanceLock().ask_to_quit() else 1
    core.migrate_legacy_data()
    if args.update:
        return 0 if core.update_ytdlp() else 1
    if args.gui or args.background or (not args.urls and not args.batch_file):
        return run_gui(background=args.background)

    urls = list(args.urls)
    if args.batch_file:
        urls += core.read_url_file(args.batch_file)
    if not urls:
        p.error("No URLs given.")

    out_dir = Path(args.out).expanduser()
    ytdlp_args = core.build_args(args.mode, out_dir, subs=args.subs, thumb=args.thumb,
                            archive=args.archive, cookies_browser=args.cookies_from_browser,
                            sort_by_uploader=args.by_uploader, also_audio=args.also_audio,
                            extra=unknown)
    ok, bad = core.download(urls, ytdlp_args, out_dir,
                       clean_intermediates=bool(args.also_audio) and args.mode not in AUDIO_MODES)
    return 0 if bad == 0 else 1


def entry() -> None:
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nCancelled.")
        sys.exit(130)
