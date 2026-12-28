"""German texts (see i18n.py). TEXTS maps the English text - or template with {parts} - to German; PATTERNS covers
texts that are put together with numbers or names elsewhere in the code: (regular expression, German with \\1)."""

TEXTS = {
    # menu bar
    "&File": "&Datei", "&Queue": "&Warteschlange", "&View": "&Ansicht", "&Tools": "E&xtras", "&Help": "&Hilfe",
    "Paste links": "Links einfügen", "Import list …": "Liste importieren …",
    "Open download folder": "Download-Ordner öffnen", "Quit": "Beenden",
    "Download / resume all": "Alle laden / fortsetzen", "Pause all": "Alle pausieren",
    "Cancel running": "Laufende abbrechen", "Retry failed": "Fehlgeschlagene wiederholen",
    "Select all": "Alle auswählen", "Remove selected": "Ausgewählte entfernen",
    "Move up": "Nach oben", "Move down": "Nach unten", "Sort by": "Sortieren nach", "Search …": "Suchen …",
    "Title": "Titel", "Channel": "Kanal", "Length": "Länge", "Size": "Größe", "Status": "Status",
    "Start at a set time …": "Zu einer Uhrzeit starten …", "When the queue is done": "Wenn die Warteschlange fertig ist",
    "Do nothing": "Nichts tun", "Put the computer to sleep": "Computer in den Ruhezustand versetzen",
    "Shut the computer down": "Computer herunterfahren", "Clear finished": "Fertige entfernen",
    "Follow system theme": "Design des Systems verwenden", "Light theme": "Helles Design",
    "Dark theme": "Dunkles Design", "Settings …": "Einstellungen …",
    "Show Queue": "Warteschlange anzeigen", "Show History": "Verlauf anzeigen", "Show Log": "Protokoll anzeigen",
    "Subscriptions …": "Abos …", "Update yt-dlp": "yt-dlp aktualisieren",
    "Get ffmpeg tools (ffmpeg + ffprobe) …": "ffmpeg-Werkzeuge holen (ffmpeg + ffprobe) …",
    "Check for simple-ytdlp updates …": "Nach Updates für simple-ytdlp suchen …",
    "Open settings folder": "Einstellungsordner öffnen", "Project page": "Projektseite",
    "Report a problem": "Problem melden", "About simple-ytdlp": "Über simple-ytdlp",
    "Open simple-ytdlp": "simple-ytdlp öffnen",

    # main window
    "Paste a video or playlist link here": "Link zu einem Video oder einer Playlist hier einfügen",
    "Link": "Link", "Paste": "Einfügen", "Add": "Hinzufügen", "Video": "Video", "Audio": "Audio",
    "Quality": "Qualität", "Also save audio": "Zusätzlich Audio speichern", "None": "Nein",
    "Keeps the video and saves the sound as a separate file next to it":
        "Behält das Video und speichert den Ton zusätzlich als eigene Datei",
    "Settings": "Einstellungen", "Queue": "Warteschlange", "History": "Verlauf", "Log": "Protokoll",
    "Search the queue": "Warteschlange durchsuchen", "Sort": "Sortieren", "Sort the queue": "Warteschlange sortieren",
    "Put the downloads in order - they start from the top": "Downloads ordnen – sie starten von oben", "Download queue": "Warteschlange",
    "Best quality": "Beste Qualität", "Up to 4K": "Bis 4K", "Up to 1440p": "Bis 1440p", "Up to 1080p": "Bis 1080p",
    "Up to 720p": "Bis 720p", "Up to 480p": "Bis 480p",
    "Paste a link to get started": "Füge einen Link ein, um loszulegen",
    "Press {key}V anywhere in this window, or drop a link on it.\nPlaylists let you choose the videos first.":
        "Drücke irgendwo in diesem Fenster {key}V oder ziehe einen Link hinein.\n"
        "Bei Playlists wählst du die Videos vorher aus.",
    "Paste from clipboard": "Aus der Zwischenablage einfügen",
    "Setting up …": "Einrichtung …", "Setting up": "Einrichtung",
    "Downloading yt-dlp - this happens once, on the first start.":
        "yt-dlp wird geladen – das passiert einmalig beim ersten Start.",
    "Setup did not finish": "Einrichtung nicht abgeschlossen", "Try again": "Erneut versuchen",
    "Could not download yt-dlp. Check your internet connection.":
        "yt-dlp konnte nicht geladen werden. Prüfe deine Internetverbindung.",
    "Could not download yt-dlp.": "yt-dlp konnte nicht geladen werden.",
    "Setting up: downloading yt-dlp (first start only) …": "Einrichtung: yt-dlp wird geladen (nur beim ersten Start) …",
    "Checking for yt-dlp updates …": "Suche nach yt-dlp-Updates …", "Updating yt-dlp …": "yt-dlp wird aktualisiert …",
    "Updating simple-ytdlp …": "simple-ytdlp wird aktualisiert …",
    "Downloading ffmpeg with ffprobe (about 150 MB, one time) …":
        "ffmpeg mit ffprobe wird geladen (ca. 150 MB, einmalig) …",
    "Save to": "Speichern in", "Download folder": "Download-Ordner", "Downloads are saved in": "Downloads landen in",
    "Change folder …": "Ordner ändern …", "Open folder": "Ordner öffnen",
    "Pause": "Pause", "Resume": "Fortsetzen", "Download": "Laden", "Show": "Anzeigen", "Retry": "Wiederholen",
    "Remove": "Entfernen", "Download all": "Alle laden", "Resume all": "Alle fortsetzen",
    "Dismiss": "Schließen", "No download matches the search": "Kein Download passt zur Suche",
    "More actions (or right-click the card)": "Weitere Aktionen (oder Rechtsklick auf die Karte)",
    "Choose the quality for this download": "Qualität für diesen Download wählen",

    # cards: status, quality
    "Loading info …": "Infos werden geladen …", "Waiting": "Wartet", "Pausing …": "Wird pausiert …",
    "Waiting - live stream, records until it ends": "Wartet – Livestream, nimmt bis zum Ende auf",
    "Processing …": "Wird verarbeitet …", "Done": "Fertig", "Already downloaded": "Schon geladen",
    "Failed": "Fehlgeschlagen", "Cancelled": "Abgebrochen", "about {size}": "ca. {size}",
    "Paused at {percent}%": "Pausiert bei {percent} %", "{size} kept": "{size} behalten",
    "Connection problem - retrying in {seconds} s ({attempt}/{attempts})":
        "Verbindungsproblem – neuer Versuch in {seconds} s ({attempt}/{attempts})",
    "No preview available - will still try to download": "Keine Vorschau verfügbar – der Download wird trotzdem versucht",
    "Best": "Beste", "Custom": "Eigenes", "Best available ({height})": "Beste verfügbare ({height})",
    "Audio only": "Nur Audio", "max. {height}p": "max. {height}p", "best quality": "beste Qualität",
    "max. 4K": "max. 4K", "max. 1440p": "max. 1440p", "max. 1080p": "max. 1080p", "max. 720p": "max. 720p",
    "max. 480p": "max. 480p",
    "format": "Format", "cut": "Schnitt", "end": "Ende", "chapters": "Kapitel", "split chapters": "Kapitel getrennt",
    "custom arguments": "eigene Argumente", "subtitles": "Untertitel", "no subtitles": "keine Untertitel",
    "file named by quality": "Dateiname mit Qualität",
    "active": "aktiv", "downloading": "laden", "paused": "pausiert", "queued": "warten", "waiting": "warten",
    "done": "fertig", "failed": "fehlgeschlagen",

    # groups
    "Playlist": "Playlist", "Subscription": "Abo", "{done} of {total} done": "{done} von {total} fertig",
    "{total} videos": "{total} Videos", "about {size} to go": "noch ca. {size}",
    "Quality for all": "Qualität für alle", "Save in its own folder": "In eigenem Ordner speichern",
    "Fold": "Einklappen", "Unfold": "Ausklappen", "Remove the whole group": "Ganze Gruppe entfernen",
    "Quality changed for {n} downloads": "Qualität für {n} Downloads geändert", "Nothing to change": "Nichts zu ändern",
    "Folder per playlist and subscription": "Ordner pro Playlist und Abo",
    "Videos added as a playlist or by a subscription are saved in a folder named after it.":
        "Videos, die als Playlist oder über ein Abo dazukommen, landen in einem Ordner mit deren Namen.",

    # tray menu
    "Add link from clipboard": "Link aus der Zwischenablage hinzufügen",
    "Check subscriptions now": "Abos jetzt prüfen", "Recently downloaded": "Zuletzt geladen",
    "No downloads": "Keine Downloads", "Check for updates": "Nach Updates suchen",
    "Update available: v{version}": "Update verfügbar: v{version}",

    # folders for single downloads, groups and subscriptions
    "Choose folder …": "Ordner wählen …", "Use the standard folder": "Standardordner verwenden",
    "Standard folder": "Standardordner", "Standard": "Standard", "Saved in": "Gespeichert in", "folder": "Ordner",
    "Folder": "Ordner", "Select a subscription first": "Wähle zuerst ein Abo aus",
    "Where the new videos of the selected subscriptions are saved":
        "Wohin die neuen Videos der ausgewählten Abos gespeichert werden",

    # card menu
    "Options …": "Optionen …", "Download now": "Jetzt laden", "Cancel": "Abbrechen",
    "Retry (continues where it stopped)": "Wiederholen (setzt an der Stelle fort)",
    "Get ffmpeg tools, then retry": "ffmpeg-Werkzeuge holen, dann wiederholen",
    "Update yt-dlp, then retry": "yt-dlp aktualisieren, dann wiederholen",
    "Open file": "Datei öffnen", "Show in folder": "Im Ordner anzeigen", "Copy link": "Link kopieren",
    "Open link in browser": "Link im Browser öffnen", "Copy error message": "Fehlermeldung kopieren",

    # toasts
    "There is no link in the clipboard": "In der Zwischenablage ist kein Link",
    "That does not look like a link - it must start with http:// or https://":
        "Das sieht nicht nach einem Link aus – er muss mit http:// oder https:// beginnen",
    "That does not look like a link": "Das sieht nicht nach einem Link aus",
    "No link found in what you dropped": "In dem, was du hineingezogen hast, ist kein Link",
    "Already downloaded - it is in the History": "Schon geladen – steht im Verlauf",
    "Already in the queue - trying again": "Schon in der Warteschlange – neuer Versuch",
    "Already in the queue": "Schon in der Warteschlange", "Link copied": "Link kopiert",
    "Starting over": "Beginne von vorn", "Log copied to the clipboard": "Protokoll in die Zwischenablage kopiert",
    "Please wait until the current downloads have finished": "Bitte warte, bis die laufenden Downloads fertig sind",
    "Please wait until the current downloads have finished (or cancel them)":
        "Bitte warte, bis die laufenden Downloads fertig sind (oder brich sie ab)",
    "ffmpeg tools are ready": "ffmpeg-Werkzeuge sind bereit",
    "Could not download ffmpeg - see the Log": "ffmpeg konnte nicht geladen werden – siehe Protokoll",
    "yt-dlp is being set up - try again in a moment": "yt-dlp wird gerade eingerichtet – versuch es gleich noch einmal",
    "Cancel the download first to change its options": "Brich den Download erst ab, um seine Optionen zu ändern",
    "yt-dlp is up to date": "yt-dlp ist aktuell", "simple-ytdlp is up to date": "simple-ytdlp ist aktuell",
    "Development version - the update check is disabled": "Entwicklungsversion – die Update-Prüfung ist aus",
    "The file is no longer at its old location": "Die Datei liegt nicht mehr am alten Ort",
    "The system did not allow changing this": "Das System hat die Änderung nicht erlaubt",
    "Browsers forgotten - the extension asks again": "Browser vergessen – die Erweiterung fragt erneut",
    "Type a name for the profile first": "Gib zuerst einen Namen für das Profil ein",
    "Times look like 02:30": "Uhrzeiten sehen so aus: 02:30",
    "This video is already in the list in that quality": "Dieses Video steht in dieser Qualität schon in der Liste",
    "You are subscribed to that already": "Das hast du schon abonniert",
    "That link is not a channel or playlist": "Dieser Link ist kein Kanal und keine Playlist",
    "Could not read that link - see the Log": "Der Link konnte nicht gelesen werden – siehe Protokoll",
    "No subscriptions yet": "Noch keine Abos", "No new videos": "Keine neuen Videos",
    "Copied to the clipboard - paste it into your bug report":
        "In die Zwischenablage kopiert – füge es in deinen Fehlerbericht ein",
    "Added to the download list": "Zur Download-Liste hinzugefügt",
    "Already in the download list": "Schon in der Download-Liste",
    "simple-ytdlp keeps running here. Click the icon to open it, right-click to quit.":
        "simple-ytdlp läuft hier weiter. Klick auf das Symbol öffnet es, Rechtsklick beendet es.",

    # notices, questions
    "Release page": "Release-Seite", "What's new": "Was ist neu",
    "Update now": "Jetzt aktualisieren", "Download it": "Herunterladen",
    "simple-ytdlp now starts with your computer and keeps running when you close the window. You can change that "
    "in the settings.":
        "simple-ytdlp startet jetzt mit deinem Computer und läuft weiter, wenn du das Fenster schließt. Das kannst du "
        "in den Einstellungen ändern.",
    "New: simple-ytdlp is available as an installer. It starts much faster than this single-file version; your "
    "settings, queue and history are kept.":
        "Neu: simple-ytdlp gibt es als Installer. Er startet viel schneller als diese Einzeldatei; Einstellungen, "
        "Warteschlange und Verlauf bleiben erhalten.",
    "New: simple-ytdlp is available as an AppImage. It starts much faster than this single-file version; your "
    "settings, queue and history are kept.":
        "Neu: simple-ytdlp gibt es als AppImage. Es startet viel schneller als diese Einzeldatei; Einstellungen, "
        "Warteschlange und Verlauf bleiben erhalten.",
    "Browser extension": "Browser-Erweiterung",
    "Remove all entries from the history?\n(Downloaded files are not touched.)":
        "Alle Einträge aus dem Verlauf entfernen?\n(Geladene Dateien bleiben unberührt.)",
    "Start the queue at": "Warteschlange starten um", "Time (24 h, like 02:30):": "Uhrzeit (24 h, z. B. 02:30):",
    "Update failed": "Update fehlgeschlagen",
    "The automatic update did not work (see the log).\nUse 'Release page' to download the new version manually.":
        "Das automatische Update hat nicht geklappt (siehe Protokoll).\n"
        "Über „Release-Seite“ kannst du die neue Version von Hand laden.",
    "See the release page for the details.": "Details stehen auf der Release-Seite.",
    "Import": "Import", "Text file with one link per line": "Textdatei mit einem Link pro Zeile",
    "Cookies file (cookies.txt)": "Cookie-Datei (cookies.txt)", "ffmpeg tools": "ffmpeg-Werkzeuge",
    "Only this part": "Nur dieser Teil", "Extra arguments": "Zusätzliche Argumente",
    "Unbalanced quotes in the extra arguments.": "Anführungszeichen in den zusätzlichen Argumenten passen nicht.",

    # history, log
    "Search the history": "Verlauf durchsuchen", "Format": "Format", "Downloaded": "Geladen", "File": "Datei",
    "Download again": "Erneut laden", "Clear history": "Verlauf leeren", "Remove from history": "Aus dem Verlauf entfernen",
    "missing": "fehlt", "{shown} of {total}": "{shown} von {total}", "{total} downloads": "{total} Downloads",
    "Today {clock}": "Heute {clock}", "Yesterday {clock}": "Gestern {clock}",
    "Mon": "Mo", "Tue": "Di", "Wed": "Mi", "Thu": "Do", "Fri": "Fr", "Sat": "Sa", "Sun": "So",
    "Filter the log": "Protokoll filtern", "Copy": "Kopieren", "Clear": "Leeren",

    # playlist window
    "Select videos": "Videos auswählen", "Videos of the playlist": "Videos der Playlist", "All": "Alle", "Nothing": "Keine",

    # item options
    "Download options": "Download-Optionen", "Download as": "Laden als",
    "Default (as chosen in the main window)": "Standard (wie im Hauptfenster gewählt)",
    "Exact format": "Genaues Format", "Automatic": "Automatisch", "Choose …": "Wählen …", "Reset": "Zurücksetzen",
    "Loading formats …": "Formate werden geladen …",
    "Pick one row, or a video-only row plus an audio-only row.":
        "Wähle eine Zeile – oder eine Zeile nur mit Video plus eine nur mit Audio.",
    "Could not read the formats of this link.": "Die Formate dieses Links konnten nicht gelesen werden.",
    "Resolution": "Auflösung", "Type": "Typ", "Codec": "Codec", "Note": "Hinweis",
    "Start of the part": "Beginn des Teils", "End of the part": "Ende des Teils", "to": "bis",
    "Times like 90, 1:30 or 01:02:03; leave the end empty for 'until the end'.":
        "Zeiten wie 90, 1:30 oder 01:02:03; Ende leer lassen für „bis zum Schluss“.",
    "Exact cut (slower, re-encodes)": "Genauer Schnitt (langsamer, kodiert neu)",
    "Chapters": "Kapitel", "Embed chapter markers": "Kapitelmarken einbetten",
    "One file per chapter": "Eine Datei pro Kapitel", "As in the settings": "Wie in den Einstellungen",
    "Yes": "Ja", "No": "Nein",
    "Passed to yt-dlp for this item only, e.g. --write-info-json":
        "Wird nur für diesen Eintrag an yt-dlp übergeben, z. B. --write-info-json",
    "Apply to all waiting": "Auf alle wartenden anwenden", "OK": "OK",

    # settings
    "Settings pages": "Seiten der Einstellungen", "General": "Allgemein", "Downloads": "Downloads",
    "Video and audio": "Video und Audio", "Login and network": "Anmeldung und Netzwerk", "Advanced": "Erweitert",
    "Appearance": "Aussehen", "System": "System", "Light": "Hell", "Dark": "Dunkel",
    "System follows the light or dark setting of your computer.":
        "„System“ folgt der Hell-/Dunkel-Einstellung deines Computers.",
    "Language": "Sprache", "Same as the computer": "Wie der Computer",
    "Start with the computer": "Mit dem Computer starten",
    "Starts quietly in the background when you log in.": "Startet beim Anmelden unauffällig im Hintergrund.",
    "When I close the window": "Wenn ich das Fenster schließe",
    "In the background the downloads go on and the browser extension can send links; you find the app in the "
    "notification area (tray).":
        "Im Hintergrund laufen die Downloads weiter und die Browser-Erweiterung kann Links schicken; du findest "
        "die App im Infobereich (Tray).",
    "In the background the downloads go on and the browser extension can send links; you find the app in the "
    "menu bar and Dock.":
        "Im Hintergrund laufen die Downloads weiter und die Browser-Erweiterung kann Links schicken; du findest "
        "die App in der Menüleiste und im Dock.",
    "Keep running in the background": "Im Hintergrund weiterlaufen", "Quit the app": "App beenden",
    "Start as soon as a link is added": "Starten, sobald ein Link hinzugefügt wird",
    "Watch the clipboard for links": "Zwischenablage auf Links überwachen",
    "Every link you copy anywhere is added. Off again at the next start.":
        "Jeder Link, den du irgendwo kopierst, wird hinzugefügt. Beim nächsten Start wieder aus.",
    "Skip already downloaded": "Schon Geladenes überspringen",
    "Videos that are in the History and still on the disk are not downloaded again.":
        "Videos, die im Verlauf stehen und noch auf der Festplatte liegen, werden nicht erneut geladen.",
    "Single video only (no playlist)": "Nur das einzelne Video (keine Playlist)",
    "A link to a video inside a playlist downloads just that video.":
        "Ein Link zu einem Video innerhalb einer Playlist lädt nur dieses Video.",
    "Folder per channel": "Ordner pro Kanal", "Parallel downloads": "Gleichzeitige Downloads",
    "Speed limit": "Tempolimit", "Per download; empty for no limit.": "Pro Download; leer für kein Limit.",
    "e.g. 2M": "z. B. 2M", "File name": "Dateiname", "A yt-dlp template.": "Eine yt-dlp-Vorlage.",
    "MP4 files that play everywhere": "MP4-Dateien, die überall laufen",
    "Prefers H.264 video and AAC sound, so phones, TVs and QuickTime open the file.":
        "Bevorzugt H.264-Video und AAC-Ton, damit Handys, Fernseher und QuickTime die Datei öffnen.",
    "Subtitles": "Untertitel", "Subtitle languages": "Untertitelsprachen", "en,de or all": "en,de oder all",
    "Embed thumbnail": "Vorschaubild einbetten", "Embed chapters": "Kapitel einbetten",
    "Remove sponsor segments": "Sponsor-Abschnitte entfernen", "Uses SponsorBlock (YouTube).": "Nutzt SponsorBlock (YouTube).",
    "Cookies from browser": "Cookies aus dem Browser",
    "For private or age-restricted videos.": "Für private oder altersbeschränkte Videos.",
    "Cookies file": "Cookie-Datei",
    "A cookies.txt - if the browser's cookies cannot be read.":
        "Eine cookies.txt – falls sich die Cookies des Browsers nicht lesen lassen.",
    "Browse …": "Durchsuchen …", "Proxy": "Proxy",
    "Accept links from the browser extension": "Links von der Browser-Erweiterung annehmen",
    "Listens on this computer only; a new browser has to be allowed once.":
        "Lauscht nur auf diesem Computer; ein neuer Browser muss einmal erlaubt werden.",
    "Paired browsers": "Gekoppelte Browser", "Forget paired browsers": "Gekoppelte Browser vergessen",
    "Extra yt-dlp arguments": "Zusätzliche yt-dlp-Argumente", "Added to every download.": "Wird an jeden Download angehängt.",
    "Profiles": "Profile", "Profile": "Profil", "Save": "Speichern", "Delete": "Löschen",
    "Pick a profile to load it. Type a new name and press Save to store the current settings (quality, folder and "
    "everything here) under it.":
        "Wähle ein Profil, um es zu laden. Gib einen neuen Namen ein und drücke „Speichern“, um die aktuellen "
        "Einstellungen (Qualität, Ordner und alles hier) darunter abzulegen.",
    "Close": "Schließen",
    "Music tags and square cover": "Musik-Tags und quadratisches Cover",
    "MP3, M4A and Opus files get artist, album and track number (a playlist counts as an album).":
        "MP3-, M4A- und Opus-Dateien bekommen Interpret, Album und Titelnummer (eine Playlist zählt als Album).",

    # subscriptions
    "Subscriptions": "Abos", "Subscribe": "Abonnieren", "Looking …": "Prüfe …", "Check now": "Jetzt prüfen",
    "Link to a channel or playlist": "Link zu einem Kanal oder einer Playlist",
    "Channel or playlist": "Kanal oder Playlist", "Downloads as": "Lädt als", "Last checked": "Zuletzt geprüft",
    "New videos of these channels and playlists are added to the queue and downloaded by themselves - checked "
    "when the program starts and every few hours while it runs.":
        "Neue Videos dieser Kanäle und Playlists landen von selbst in der Warteschlange und werden geladen – "
        "geprüft wird beim Programmstart und alle paar Stunden, solange das Programm läuft.",

    "Keep": "Behalten", "Keeps": "Behält", "How many videos to keep": "Wie viele Videos behalten werden",
    "All videos": "Alle Videos", "The newest {n}": "Die neuesten {n}", "{n} newest": "{n} neueste",
    "Skip Shorts": "Shorts überspringen", "Skip live streams": "Livestreams überspringen",
    "no Shorts": "keine Shorts", "no live streams": "keine Livestreams",
    "YouTube Shorts, and YouTube videos of up to a minute": "YouTube-Shorts und YouTube-Videos bis zu einer Minute",
    "Live streams and their recordings; premieres are still downloaded":
        "Livestreams und ihre Aufzeichnungen; Premieren werden weiterhin geladen",
    "When a new video has been downloaded, the oldest one goes to the trash. Only files this subscription downloaded "
    "are touched.":
        "Wenn ein neues Video geladen wurde, kommt das älteste in den Papierkorb. Angefasst werden nur Dateien, die "
        "dieses Abo geladen hat.",
    "Keep only the newest videos": "Nur die neuesten Videos behalten",
    "Only the newest {n} videos are kept: whenever a new one has been downloaded, the oldest one is moved to the "
    "trash.\n\nOnly files this subscription downloads are touched, nothing else in the folder.":
        "Es werden nur die neuesten {n} Videos behalten: Sobald ein neues geladen wurde, kommt das älteste in den "
        "Papierkorb.\n\nAngefasst werden nur Dateien, die dieses Abo lädt, sonst nichts in dem Ordner.",
    "Files that go to the trash right now: {n}": "Dateien, die jetzt sofort in den Papierkorb kommen: {n}",
    "Left out - it is a live stream": "Ausgelassen – es ist ein Livestream",

    # choosing the videos of a playlist
    "downloaded": "geladen", "file is missing": "Datei fehlt", "in the queue": "in der Warteschlange",
    "Only what is missing": "Nur was fehlt", "{new} of {total} videos are new": "{new} von {total} Videos sind neu",
    "{n} downloaded already": "{n} schon geladen", "{n} whose file is missing": "{n}, deren Datei fehlt",
    "{n} failed": "{n} fehlgeschlagen", "{n} in the queue": "{n} in der Warteschlange",

    # about
    "A friendly graphical front end for yt-dlp.": "Eine freundliche Oberfläche für yt-dlp.",
    "development version": "Entwicklungsversion", "Checking tools …": "Werkzeuge werden geprüft …",
    "Copy diagnostics": "Diagnose kopieren",

    # errors (what yt-dlp reports, in plain words)
    "yt-dlp is probably out of date - update it (Tools > Update yt-dlp) and retry":
        "yt-dlp ist vermutlich veraltet – aktualisiere es (Extras > yt-dlp aktualisieren) und wiederhole",
    "The browser's cookies cannot be read (Chrome locks them) - close the browser, pick Firefox or Edge, or use a "
    "cookies.txt file (Settings > Login and network)":
        "Die Cookies des Browsers lassen sich nicht lesen (Chrome sperrt sie) – schließe den Browser, nimm Firefox "
        "oder Edge oder nutze eine cookies.txt (Einstellungen > Anmeldung und Netzwerk)",
    "Age-restricted - pick your browser under Settings > Cookies from browser":
        "Altersbeschränkt – wähle deinen Browser unter Einstellungen > Cookies aus dem Browser",
    "Private video - sign in in your browser and pick it under Settings > Cookies from browser":
        "Privates Video – melde dich im Browser an und wähle ihn unter Einstellungen > Cookies aus dem Browser",
    "YouTube wants a login - use Settings > Cookies from browser, or update yt-dlp":
        "YouTube verlangt eine Anmeldung – nutze Einstellungen > Cookies aus dem Browser oder aktualisiere yt-dlp",
    "Rate limited (HTTP 429) - wait a few minutes, lower Parallel, or use cookies":
        "Zu viele Anfragen (HTTP 429) – warte ein paar Minuten, senke die gleichzeitigen Downloads oder nutze Cookies",
    "Not available in your country": "In deinem Land nicht verfügbar",
    "Video unavailable (removed, private or blocked)": "Video nicht verfügbar (entfernt, privat oder gesperrt)",
    "The disk is full - free some space, then Retry": "Die Festplatte ist voll – schaffe Platz, dann „Wiederholen“",
    "This link is not supported by yt-dlp": "Dieser Link wird von yt-dlp nicht unterstützt",
    "That format is not offered for this video - choose another":
        "Dieses Format gibt es für dieses Video nicht – wähle ein anderes",
    "ffprobe is missing - Tools > Get ffmpeg tools, then Retry":
        "ffprobe fehlt – Extras > ffmpeg-Werkzeuge holen, dann „Wiederholen“",
    "ffmpeg is missing": "ffmpeg fehlt",
    "The live stream or premiere has not started yet": "Der Livestream oder die Premiere hat noch nicht begonnen",
    "The connection keeps dropping - what was downloaded is kept, Retry continues from there":
        "Die Verbindung bricht immer wieder ab – das Geladene bleibt erhalten, „Wiederholen“ setzt dort fort",
    "Network problem - check your connection": "Netzwerkproblem – prüfe deine Verbindung",
}

PATTERNS = [
    (r"Added (\d+) links \((\d+) already there\)", r"\1 Links hinzugefügt (\2 schon vorhanden)"),
    (r"Added (\d+) links", r"\1 Links hinzugefügt"),
    (r"(\d+) links are already in the queue or downloaded", r"\1 Links sind schon in der Warteschlange oder geladen"),
    (r"(\d+) links copied", r"\1 Links kopiert"),
    (r"Add (\d+) to queue", r"\1 zur Warteschlange hinzufügen"),
    (r"(\d+) videos - untick the ones you do not want", r"\1 Videos – entferne den Haken bei denen, die du nicht willst"),
    (r"Deleted (.+) of partial data", r"\1 Teildaten gelöscht"),
    (r"Quality changed - deleted (.+) of the old partial download",
     r"Qualität geändert – \1 des alten Teil-Downloads gelöscht"),
    (r"Start over \(delete (.+) partial data\)", r"Von vorn beginnen (\1 Teildaten löschen)"),
    (r"Retry (\d+)", r"\1 wiederholen"), (r"Pause (\d+)", r"\1 pausieren"), (r"Cancel (\d+)", r"\1 abbrechen"),
    (r"Resume (\d+)", r"\1 fortsetzen"), (r"Copy (\d+) links", r"\1 Links kopieren"),
    (r"Remove (\d+) items", r"\1 Einträge entfernen"),
    (r"Profile '(.+)' saved", r"Profil „\1“ gespeichert"), (r"Profile '(.+)' loaded", r"Profil „\1“ geladen"),
    (r"Delete the profile '(.+)'\?", r"Profil „\1“ löschen?"),
    (r"Subscribed to (.+) - new videos download by themselves", r"\1 abonniert – neue Videos laden von selbst"),
    (r"(\d+) new videos? from your subscriptions", r"\1 neue(s) Video(s) aus deinen Abos"),
    (r"The queue starts at (\d\d:\d\d)\. Leave the app open\.",
     r"Die Warteschlange startet um \1. Lass die App geöffnet."),
    (r"Only (.+) free in the download folder - downloads may fail\.",
     r"Nur noch \1 frei im Download-Ordner – Downloads können scheitern."),
    (r"(\d+) downloads? (?:was|were) paused when the app was closed\. They continue where they stopped\.",
     r"\1 Download(s) waren pausiert, als die App geschlossen wurde. Sie setzen dort fort, wo sie aufgehört haben."),
    (r"(\d+) download\(s\) are still running\. Pause them and quit\?\n"
     r"They continue where they stopped the next time you start the app\.",
     r"\1 Download(s) laufen noch. Pausieren und beenden?\n"
     r"Beim nächsten Start der App setzen sie dort fort, wo sie aufgehört haben."),
    (r"A new version of simple-ytdlp is available: v(.+)", r"Eine neue Version von simple-ytdlp ist verfügbar: v\1"),
    (r"What's new in (.+)", r"Was ist neu in \1"),
    (r"Done: (\d+) succeeded, (\d+) failed", r"Fertig: \1 erfolgreich, \2 fehlgeschlagen"),
    (r"Done: (\d+) succeeded", r"Fertig: \1 erfolgreich"),
    (r"Shutting down in (\d+) s", r"Fährt in \1 s herunter"), (r"Going to sleep in (\d+) s", r"Ruhezustand in \1 s"),
    (r"A browser extension wants to add downloads to simple-ytdlp\.\n\n"
     r"Allow it only if you just installed the simple-ytdlp extension yourself\.\n\nExtension: (.+)",
     r"Eine Browser-Erweiterung möchte Downloads zu simple-ytdlp hinzufügen.\n\n"
     r"Erlaube das nur, wenn du die simple-ytdlp-Erweiterung gerade selbst installiert hast.\n\nErweiterung: \1"),
    (r"Video · (.+)", r"Video · \1"), (r"Audio · (.+)", r"Audio · \1"), (r"Up to (\d+)p", r"Bis \1p"),
]
