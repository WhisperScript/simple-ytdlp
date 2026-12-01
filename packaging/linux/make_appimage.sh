#!/bin/bash
# Packs the folder PyInstaller wrote (dist-dir/simple-ytdlp) into an AppImage:
#   packaging/linux/make_appimage.sh dist-dir/simple-ytdlp build-assets/icon.png simple-ytdlp-x86_64.AppImage APPIMAGETOOL
# APPIMAGETOOL is the appimagetool program (https://github.com/AppImage/appimagetool); the release workflow
# downloads a fixed version of it.
# An AppImage is one file that runs on any distribution; unlike the single-file program it does not unpack
# itself at every start (it is mounted), so it opens much faster.
set -euo pipefail
SRC=$(realpath "$1"); ICON=$(realpath "$2"); OUT=$(realpath -m "$3"); TOOL=$(realpath "$4")
WORK=$(mktemp -d)
APPDIR="$WORK/simple-ytdlp.AppDir"
mkdir -p "$APPDIR/app"
cp -a "$SRC/." "$APPDIR/app/"

python3 - "$ICON" "$APPDIR/simple-ytdlp.png" <<'PY'
import sys
from PIL import Image
Image.open(sys.argv[1]).convert("RGBA").resize((256, 256), Image.LANCZOS).save(sys.argv[2])
PY
cp "$APPDIR/simple-ytdlp.png" "$APPDIR/.DirIcon"

cat > "$APPDIR/AppRun" <<'RUN'
#!/bin/sh
exec "$(dirname "$(readlink -f "$0")")/app/simple-ytdlp" "$@"
RUN
chmod +x "$APPDIR/AppRun"

cat > "$APPDIR/simple-ytdlp.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=simple-ytdlp
Comment=Downloads videos with yt-dlp
Exec=simple-ytdlp
Icon=simple-ytdlp
Terminal=false
Categories=AudioVideo;Network;
StartupWMClass=simple-ytdlp
DESKTOP

# the tool is an AppImage itself; build machines often have no FUSE, so it unpacks itself to run
ARCH=x86_64 "$TOOL" --appimage-extract-and-run --no-appstream "$APPDIR" "$OUT"
chmod +x "$OUT"
rm -rf "$WORK"
ls -la "$OUT"
