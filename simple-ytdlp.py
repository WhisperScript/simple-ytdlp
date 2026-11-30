#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["PySide6-Essentials", "imageio-ffmpeg", "certifi"]
# ///
"""
simple-ytdlp - cross-platform frontend for yt-dlp (macOS, Linux, Windows).

This file only starts the program; the code is in the folder simple_ytdlp/ next to it.

Easiest way (only uv needed), from a checkout of the repository:
    uv run simple-ytdlp.py
    ./simple-ytdlp.py                      (macOS/Linux, after chmod +x)

Without uv, using an existing Python (then: pip install PySide6-Essentials imageio-ffmpeg certifi):
    python3 simple-ytdlp.py                                      the window
    python3 simple-ytdlp.py "https://youtube.com/watch?v=XXXX"   download from the command line
    python3 simple-ytdlp.py -a urls.txt --mode mp3

Ready-made programs (Windows/macOS/Linux): see the README.
"""
from simple_ytdlp.cli import entry

if __name__ == "__main__":
    entry()
