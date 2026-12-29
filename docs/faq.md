# Questions and answers

[README](../README.md) · [Guide](guide.md)

## Installing and updating

### Is it safe? Why does my computer warn me?

Windows and macOS warn about every app that is not signed with a paid developer certificate - that is all
the warning means. The source code is open for everyone to read right here. The app only talks to the website
of the video you give it and to GitHub (to fetch its helper tools and to look for updates). For the browser extension
it also listens on a port that only your own computer can reach, see
[below](#is-the-browser-extension-safe).

### How do I update the app?

A banner appears when a new version is out: **What's new** shows the changes, **Update now** installs it and
restarts the app; your settings stay. On a Mac, keep the app in **Applications** (not in Downloads) so it can replace itself.
Or simply download the new version from the [Releases page](https://github.com/WhisperScript/simple-ytdlp/releases/latest).

### I used the old "ytdl" - is this the same app?

Yes, it was renamed. Settings, history and tools are moved over on the first start. Versions up to 2.0 cannot update
themselves to the new name - download the new version once from Releases, then the built-in update works again.

### How do I uninstall it?

- **Windows:** **Settings → Apps**, like any program.
- **Mac and Linux:** delete the app.

Your downloaded videos are not touched. To remove settings and helper tools as well, delete the data folder:

| | |
|---|---|
| Windows | `%LOCALAPPDATA%\simple-ytdlp` |
| macOS | `~/Library/Application Support/simple-ytdlp` |
| Linux | `~/.local/share/simple-ytdlp` |

## Downloads

### Where are my files? Can I change the folder?

In `Downloads/yt-dlp` inside your user folder. Click **Save to …** at the bottom left: **Change folder …**
picks another one, **Open folder** shows it.

### Suddenly every download fails

The website probably changed something. Use **Tools → Update yt-dlp**, then **Retry**. The app also checks for
an update by itself once a day.

### A video says "Age-restricted", "Private video" or "YouTube wants a login"

Some videos are only shown to logged-in users. Under **Settings … → Login and network → Cookies from browser** choose
the browser you are logged in with, then press **Retry** on the card. The app only reads the login from your browser to
ask the website for the video.

### "The browser's cookies cannot be read"

Chrome (especially on Windows) locks its cookies while it is open and encrypts them in a way other programs often
cannot read. Close the browser, choose **Firefox** or **Edge** as **Cookies from browser**, or export a `cookies.txt`
file (browser extensions such as "Get cookies.txt LOCALLY" do that) and pick it under **Cookies file**.

### A card says "ffprobe is missing"

Some downloads (for example videos that come in separate picture and sound streams) need a second helper tool,
ffprobe. Use **Tools → Get ffmpeg tools** (about 150 MB, once; Windows and Linux), then press **Retry**. On a Mac:
`brew install ffmpeg`.

### Which websites work?

YouTube and a lot of others - everything the open-source tool [yt-dlp](https://github.com/yt-dlp/yt-dlp) knows, see
its [list of supported sites](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md). If a site
is not on the list, the card tells you the link is not supported.

## Browser extension and background

### The browser extension says "simple-ytdlp is not running"

Start the app first: the extension hands links to the running app, it cannot start it.

If the app is running, check that **Accept links from the browser extension** is on under **Settings … → Login and
network**, and that no firewall or security program blocks local connections (`127.0.0.1`).

### Is the browser extension safe?

It reads the address of the page you click on and sends it to the app on your own computer - nothing else, to nobody
else ([privacy policy](../extension/PRIVACY.md)). The app listens on `127.0.0.1` only, answers only requests that come
from a browser *extension* (a web page is refused, and so is any request that is not addressed to this computer), and
asks you once before it accepts a new extension. **Forget paired browsers** under **Settings … →
Login and network** takes the permission back, and the switch above it closes the door completely.

### How do I stop it from starting with my computer or staying in the background?

**Settings … → General**: switch off *Start with the computer*, and set *When I close the window* to *Quit the app*.
Windows tray: right-click the icon → **Quit**. On a Linux desktop without tray icons (GNOME shows them only with an
extension) the window is minimized to the taskbar instead.

## Legal

### Is this legal?

simple-ytdlp is a tool, like a web browser - you are responsible for what you save. Respect copyright and the
terms of the websites; download what you have the right to keep.
