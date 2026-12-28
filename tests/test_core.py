"""Tests for the non-GUI core of simple-ytdlp (run: python -m unittest discover -s tests)."""
import http.client
import json
import plistlib
import re
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gui_support as gs  # noqa: E402

app, _ = gs.load_app()                         # the core module, with its data folder in a temp dir


class Progress(unittest.TestCase):
    def test_regular_line(self):
        p = app.parse_progress("[download]  45.3% of   10.00MiB at    2.50MiB/s ETA 00:02")
        self.assertEqual(p, {"pct": 45.3, "size": "10.00MiB", "speed": "2.50MiB/s", "eta": "00:02"})

    def test_estimated_size_and_unknown(self):
        p = app.parse_progress("[download]   0.0% of ~  42.10MiB at  Unknown B/s ETA Unknown")
        self.assertEqual((p["pct"], p["size"], p["speed"]), (0.0, "42.10MiB", "Unknown"))

    def test_final_line(self):
        p = app.parse_progress("[download] 100% of   10.00MiB in 00:00:04 at 2.40MiB/s")
        self.assertEqual((p["pct"], p["speed"], p["eta"]), (100.0, "2.40MiB/s", ""))

    def test_other_lines(self):
        self.assertIsNone(app.parse_progress("[download] Destination: x.mp4"))
        self.assertIsNone(app.parse_progress("[info] something"))


class OutputFile(unittest.TestCase):
    def run_lines(self, lines, audio):
        found = {}
        for line in lines:
            app.track_output_file(found, line, audio)
        return app.output_file(found)

    def test_merged_video_wins_over_streams_and_audio_copy(self):
        lines = ["[download] Destination: /o/T.f137.mp4", "[download] Destination: /o/T.f251.webm",
                 '[Merger] Merging formats into "/o/T.mkv"', "[ExtractAudio] Destination: /o/T.mp3"]
        self.assertEqual(self.run_lines(lines, audio=False), "/o/T.mkv")

    def test_audio_mode_takes_extracted_file(self):
        lines = ["[download] Destination: /o/T.webm", "[ExtractAudio] Destination: /o/T.mp3"]
        self.assertEqual(self.run_lines(lines, audio=True), "/o/T.mp3")

    def test_already_downloaded(self):
        self.assertEqual(self.run_lines(["[download] /o/T.mp4 has already been downloaded"], False), "/o/T.mp4")


class Helpers(unittest.TestCase):
    def test_extract_urls(self):
        text = "a https://a.b/c?x=1, and (https://d.e/f). https://a.b/c?x=1"
        self.assertEqual(app.extract_urls(text), ["https://a.b/c?x=1", "https://d.e/f"])

    def test_durations_and_sizes(self):
        self.assertEqual(app.fmt_duration(3725), "1:02:05")
        self.assertEqual(app.fmt_duration(65), "1:05")
        self.assertEqual(app.fmt_duration(None), "")
        self.assertEqual(app.fmt_size(1536), "1.5 KiB")

    def test_looks_like_url(self):
        self.assertTrue(app.looks_like_url("https://example.com/x"))
        self.assertFalse(app.looks_like_url("hello world"))
        self.assertFalse(app.looks_like_url("https://a.b\nhttps://c.d"))


class TimeRange(unittest.TestCase):
    def test_parse_clock(self):
        self.assertEqual(app.parse_clock("90"), 90)
        self.assertEqual(app.parse_clock("1:30"), 90)
        self.assertEqual(app.parse_clock("1:02:03"), 3723)
        self.assertEqual(app.parse_clock("0:01.5"), 1.5)
        self.assertIsNone(app.parse_clock("abc"))
        self.assertIsNone(app.parse_clock("1:2:3:4"))

    def test_section_arg(self):
        self.assertEqual(app.section_arg("0:10", "0:30"), ("*0:00:10-0:00:30", ""))
        self.assertEqual(app.section_arg("", "30"), ("*0:00:00-0:00:30", ""))
        self.assertEqual(app.section_arg("1:00", ""), ("*0:01:00-inf", ""))
        self.assertEqual(app.section_arg("", ""), ("", ""))

    def test_section_errors(self):
        self.assertTrue(app.section_arg("x", "5")[1])
        self.assertTrue(app.section_arg("30", "10")[1])


class BuildArgs(unittest.TestCase):
    out = Path("/o")

    def args(self, mode="video", **kw):
        return app.build_args(mode, self.out, **kw)

    def value(self, args, flag):
        return args[args.index(flag) + 1]

    def test_quality_modes(self):
        self.assertEqual(self.value(self.args("video"), "-f"), "bv*+ba/b")
        self.assertEqual(self.value(self.args("video1440"), "-f"), "bv*[height<=1440]+ba/b[height<=1440]/b")
        self.assertIn("-x", self.args("mp3"))
        self.assertEqual(self.value(self.args("opus"), "--audio-format"), "opus")

    def test_music_tags_are_for_audio_only_and_use_the_playlist_as_album(self):
        album = {"title": "Mix: 100% (Live)", "artist": "Band", "track": 7}
        args = self.args("mp3", tags=True, album=album, thumb=True)
        rules = [args[i + 1] for i, a in enumerate(args) if a == "--parse-metadata"]
        self.assertEqual(len(rules), 4)
        self.assertIn(r"#Mix\: 100%% (Live):^#(?P<meta_album>.+)$", rules[1])
        self.assertTrue(rules[3].startswith("%(album|)s#7:"), rules[3])
        self.assertEqual(args.count("--embed-thumbnail"), 1)
        self.assertIn("crop", self.value(args, "--ppa"))
        self.assertNotIn("--embed-thumbnail", self.args("mp3", tags=True, cover=False, thumb=True))
        self.assertNotIn("--parse-metadata", self.args("video", tags=True, album=album, also_audio="mp3"))
        self.assertEqual(self.args("mp3", tags=True).count("--parse-metadata"), 1, "no playlist, no album")

    def test_a_playlist_as_an_album(self):
        def tag(title, *names):
            return app.album_tag({"title": title, "entries": [{"uploader": n} for n in names]})
        self.assertEqual(tag("Album - World Domination", "BAND - Topic", "BAND"), {"title": "World Domination", "artist": "BAND"})
        self.assertEqual(tag("My mix", "A", "B")["artist"], "Various Artists")
        self.assertEqual(tag("My mix", "", "")["artist"], "")

    def test_format_override_beats_mode_but_audio_still_extracts(self):
        a = self.args("mp3", format_override="251")
        self.assertEqual(self.value(a, "-f"), "251")
        self.assertIn("--audio-format", a)

    def test_also_audio_only_for_video(self):
        self.assertIn("-k", self.args("video", also_audio="mp3"))
        self.assertNotIn("-k", self.args("mp3", also_audio="mp3"))

    def test_subtitles_skip_audio_and_validate_languages(self):
        self.assertEqual(self.value(self.args(subs=True, sub_langs="en,fr"), "--sub-langs"), "en,fr")
        self.assertEqual(self.value(self.args(subs=True, sub_langs="en; rm -rf"), "--sub-langs"), "en,de")
        self.assertNotIn("--write-subs", self.args("mp3", subs=True))

    def test_name_template(self):
        self.assertTrue(self.value(self.args(), "-o").endswith("%(title)s.%(ext)s"))
        self.assertTrue(self.value(self.args(name_template="a - %(title)s"), "-o").endswith("a - %(title)s.%(ext)s"))
        self.assertIn("%(uploader)s/", self.value(self.args(sort_by_uploader=True), "-o").replace("\\", "/"))
        self.assertTrue(self.value(self.args(name_template="x.%(ext)s"), "-o").endswith("x.%(ext)s"))

    def test_cut_chapters_and_extras(self):
        a = self.args(section="*0:00:10-0:00:30", exact_cut=True, embed_chapters=True, split_chapters=True,
                      proxy="http://p:1", limit_rate="2M", sponsorblock=True, extra=["--foo", "bar"])
        self.assertEqual(self.value(a, "--download-sections"), "*0:00:10-0:00:30")
        for flag in ("--force-keyframes-at-cuts", "--embed-chapters", "--split-chapters", "--sponsorblock-remove"):
            self.assertIn(flag, a)
        self.assertEqual(self.value(a, "--proxy"), "http://p:1")
        self.assertEqual(a[-2:], ["--foo", "bar"])

    def test_defaults_add_nothing_special(self):
        a = self.args()
        for flag in ("--download-sections", "--proxy", "--limit-rate", "--embed-chapters", "--write-subs"):
            self.assertNotIn(flag, a)


class Errors(unittest.TestCase):
    def test_known_errors(self):
        self.assertIn("Age-restricted", app.friendly_error("ERROR: Sign in to confirm your age"))
        self.assertIn("Private video", app.friendly_error("This video is private"))
        self.assertIn("429", app.friendly_error("HTTP Error 429: Too Many Requests"))
        self.assertIn("Video unavailable", app.friendly_error("Video unavailable. This video has been removed"))

    def test_unknown_error_is_unchanged(self):
        self.assertEqual(app.friendly_error("something odd"), "something odd")


class InfoParsing(unittest.TestCase):
    def test_playlist_entries(self):
        info = app.parse_info({"_type": "playlist", "title": "P", "entries": [
            {"id": "abc", "ie_key": "Youtube", "url": "https://www.youtube.com/watch?v=abc", "title": "T", "duration": 5},
            None,
            {"id": "q", "ie_key": "Youtube", "title": "N"},           # url built from the id
            {"title": "no url at all"}]})
        self.assertTrue(info["is_playlist"])
        self.assertEqual([e["url"] for e in info["entries"]],
                         ["https://www.youtube.com/watch?v=abc", "https://www.youtube.com/watch?v=q"])
        self.assertTrue(info["entries"][0]["thumbnail"].endswith("/abc/mqdefault.jpg"))

    def test_single_video(self):
        info = app.parse_info({"title": "V", "uploader": "U", "duration": 12,
                               "thumbnails": [{"url": "a"}, {"url": "b"}]})
        self.assertEqual((info["title"], info["uploader"], info["thumbnail"], info["is_playlist"]), ("V", "U", "b", False))

    def test_formats_and_expression(self):
        rows = app.parse_formats({"formats": [
            {"format_id": "251", "ext": "webm", "vcodec": "none", "acodec": "opus", "abr": 130},
            {"format_id": "137", "ext": "mp4", "width": 1920, "height": 1080, "vcodec": "avc1.64", "acodec": "none"},
            {"format_id": "18", "ext": "mp4", "width": 640, "height": 360, "vcodec": "avc1", "acodec": "mp4a"},
            {"format_id": "sb0", "vcodec": "none", "acodec": "none"}]})
        self.assertEqual([r["id"] for r in rows], ["137", "18", "251"])
        by_id = {r["id"]: r for r in rows}
        self.assertEqual(app.format_expression([by_id["251"], by_id["137"]]), "137+251")
        self.assertEqual(app.format_expression([by_id["137"]]), "137+ba/137")
        self.assertEqual(app.format_expression([by_id["18"]]), "18")
        self.assertEqual(app.format_expression([]), "")

    def test_overrides_summary(self):
        text = app.overrides_summary({"mode": "video720", "section": "*0:00:10-inf", "extra": "--x"})
        self.assertIn("max. 720p", text)
        self.assertIn("cut 0:00:10-end", text)
        self.assertIn("custom arguments", text)
        self.assertEqual(app.overrides_summary({}), "")


class Storage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_queue_roundtrip_and_empty_removes_file(self):
        app.QUEUE_FILE = self.dir / "queue.json"
        app.save_queue([{"url": "https://a.b", "status": "queued", "overrides": {"mode": "mp3"}}])
        self.assertEqual(app.load_queue()[0]["overrides"], {"mode": "mp3"})
        app.save_queue([])
        self.assertEqual(app.load_queue(), [])
        self.assertFalse(app.QUEUE_FILE.exists())

    def test_broken_files_do_not_crash(self):
        app.QUEUE_FILE = self.dir / "queue.json"
        app.QUEUE_FILE.write_text("{not json")
        self.assertEqual(app.load_queue(), [])
        app.HISTORY_FILE = self.dir / "history.json"
        app.HISTORY_FILE.write_text('"a string"')
        self.assertEqual(app.load_history(), [])

    def test_history_is_capped(self):
        app.HISTORY_FILE = self.dir / "history.json"
        app.save_history([{"title": str(i)} for i in range(app.HISTORY_MAX + 20)])
        saved = json.loads(app.HISTORY_FILE.read_text())
        self.assertEqual(len(saved), app.HISTORY_MAX)
        self.assertEqual(saved[-1]["title"], str(app.HISTORY_MAX + 19))

    def test_legacy_data_folder_is_moved(self):
        new = self.dir / app.APP_NAME
        old = self.dir / app.LEGACY_APP_NAME
        old.mkdir()
        (old / "settings.json").write_text('{"mode": "mp3"}')
        app.data_dir = lambda: new
        app.migrate_legacy_data()
        self.assertTrue((new / "settings.json").exists())
        self.assertFalse(old.exists())
        app.migrate_legacy_data()              # a second run changes nothing


class DisplayHelpers(unittest.TestCase):
    def test_fit_text_cuts_with_an_ellipsis_at_the_right_place(self):
        measure = lambda t: len(t) * 10                       # 10 px per character
        self.assertEqual(app.fit_text(measure, "hello", 50), "hello")
        self.assertEqual(app.fit_text(measure, "hello world", 60), "hello…")
        self.assertEqual(app.fit_text(measure, "hello world", 5), "")
        self.assertEqual(app.fit_text(measure, "  spaced   out  ", 1000), "spaced out")
        self.assertEqual(app.fit_text(measure, "anything", 0), "")

    def test_fit_text_never_exceeds_the_limit(self):
        measure = lambda t: sum(14 if ord(c) > 255 else 7 for c in t)        # wide characters like CJK
        for text in ("x" * 40, "日本語のとても長いタイトル" * 3, "mixed 日本語 title"):
            for limit in range(0, 200, 9):
                self.assertLessEqual(measure(app.fit_text(measure, text, limit)), limit)

    def test_tilde_path(self):
        home = Path.home()
        self.assertEqual(app.tilde_path(home), "~")
        self.assertTrue(app.tilde_path(home / "Downloads" / "yt-dlp").startswith("~"))
        long = app.tilde_path(home / ("very-long-folder-name-" * 6) / "end", limit=40)
        self.assertLessEqual(len(long), 40)
        self.assertIn("…", long)
        self.assertTrue(long.endswith("end"))

    def test_humanize_when(self):
        import time
        now = time.mktime((2026, 9, 30, 15, 0, 0, 0, 0, -1))
        at = lambda d, h=9, m=5: time.mktime((2026, 9, d, h, m, 0, 0, 0, -1))
        self.assertEqual(app.humanize_when(at(30), now), "Today 09:05")
        self.assertEqual(app.humanize_when(at(29, 23, 59), now), "Yesterday 23:59")
        self.assertRegex(app.humanize_when(at(27), now), r"^[A-Z][a-z]{2} 09:05$")      # this week: weekday
        self.assertEqual(app.humanize_when(at(10), now), "2026-09-10")

    def test_speed(self):
        self.assertEqual(app.parse_speed("3.20MiB/s"), 3.2 * 1024 ** 2)
        self.assertEqual(app.parse_speed("512KiB/s"), 512 * 1024)
        self.assertEqual(app.parse_speed("Unknown"), 0.0)
        self.assertEqual(app.parse_speed(""), 0.0)
        self.assertEqual(app.fmt_rate(2.5 * 1024 ** 2), "2.5 MiB/s")

    def test_quality_labels(self):
        self.assertEqual(app.quality_label("video1080"), "Up to 1080p")
        self.assertEqual(app.mode_label("mp3"), "Audio · MP3")
        self.assertEqual(app.mode_label("video"), "Video · Best quality")
        self.assertEqual(app.mode_label("nonsense"), "")
        self.assertEqual(set(app.UI_QUALITY), set(app.MODES))                              # every mode has a short label
        self.assertEqual(len(set(app.UI_QUALITY.values())), len(app.UI_QUALITY))           # and they are unique


class Resume(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def part(self, name, size, byte=b"x"):
        (self.dir / (name + ".part")).write_bytes(byte * size)
        return str(self.dir / name)

    def test_partial_size_counts_only_unfinished_files(self):
        a = self.part("a.f137.mp4", 1000)
        b = self.part("b.webm", 500)
        done = self.dir / "done.mp4"
        done.write_bytes(b"x" * 9999)                                  # a complete file has no .part
        self.assertEqual(app.partial_size([a, b, str(done)]), 1500)
        self.assertEqual(app.partial_size([]), 0)
        self.assertEqual(app.partial_size(None), 0)

    def test_trim_cuts_the_tail_after_an_unclean_stop(self):
        dest = self.part("clip.mp4", 3000)
        self.assertEqual(app.trim_partial_tail([dest], margin=1000), 1000)
        self.assertEqual((self.dir / "clip.mp4.part").stat().st_size, 2000)

    def test_trim_never_goes_below_zero(self):
        dest = self.part("small.mp4", 300)
        self.assertEqual(app.trim_partial_tail([dest], margin=1000), 300)
        self.assertEqual((self.dir / "small.mp4.part").stat().st_size, 0)

    def test_trim_leaves_fragment_downloads_alone(self):
        dest = self.part("stream.mp4", 3000)
        (self.dir / "stream.mp4.ytdl").write_text("{}")                # yt-dlp tracks fragments in this file
        self.assertEqual(app.trim_partial_tail([dest], margin=1000), 0)
        self.assertEqual((self.dir / "stream.mp4.part").stat().st_size, 3000)

    def test_trim_handles_missing_files(self):
        self.assertEqual(app.trim_partial_tail([str(self.dir / "nope.mp4")]), 0)

    def test_discard_removes_partial_and_state_files(self):
        dest = self.part("x.mp4", 700)
        (self.dir / "x.mp4.ytdl").write_text("12345")
        self.assertEqual(app.discard_partial([dest]), 705)
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_transient_errors_get_a_retry_real_ones_do_not(self):
        yes = ["ERROR: [download] Got error: Downloaded 2621440 bytes, expected 31083202 bytes. Giving up after 3 retries",
               "urlopen error [Errno -3] Temporary failure in name resolution", "HTTP Error 503: Service Unavailable",
               "('Connection aborted.', ConnectionResetError(104, 'Connection reset by peer'))",
               "The read operation timed out", "IncompleteRead(1024 bytes read, 2048 more expected)"]
        no = ["Unable to download webpage: HTTP Error 404: Not Found", "Private video", "HTTP Error 403: Forbidden",
              "Sign in to confirm your age", "Unsupported URL: https://example.com", ""]
        for text in yes:
            self.assertTrue(app.is_transient_error(text), text)
        for text in no:
            self.assertFalse(app.is_transient_error(text), text)

    def test_retry_delays_grow(self):
        self.assertEqual(list(app.AUTO_RETRY_DELAYS), sorted(app.AUTO_RETRY_DELAYS))
        self.assertGreaterEqual(len(app.AUTO_RETRY_DELAYS), 3)

    def test_update_hint_and_dropping_connection_messages(self):
        self.assertTrue(app.suggests_update("ERROR: Unable to extract uploader id; please report this issue"))
        self.assertTrue(app.suggests_update("nsig extraction failed: Some formats may be missing"))
        self.assertFalse(app.suggests_update("Private video"))
        self.assertIn("update it", app.friendly_error("ERROR: Unable to extract player response"))
        self.assertIn("keeps dropping", app.friendly_error("Got error: Downloaded 2621440 bytes, expected 31083202 bytes. Giving up after 3 retries"))

    def test_resume_line_is_recognised(self):
        m = app.RESUME_RE.search("[download] Resuming download at byte 10008260")
        self.assertEqual(int(m.group("n")), 10008260)


class QueueStorageV2(unittest.TestCase):
    def test_overrides_summary_includes_paused_fields_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            app.QUEUE_FILE = Path(tmp) / "queue.json"
            entry = {"url": "https://a.b", "status": "paused", "pct": 32.0, "dests": ["/o/x.mp4"], "interrupted": True}
            app.save_queue([entry])
            self.assertEqual(app.load_queue()[0], entry)


if __name__ == "__main__":
    unittest.main()


class ReleaseNotes(unittest.TestCase):
    def test_markdown_becomes_plain_text_and_the_generated_part_is_cut(self):
        body = "## simple-ytdlp 2.5\n\n- **Drag and drop:** drop a `link`\n- More\n\n\n## What's Changed\n* PR by @x"
        self.assertEqual(app.release_notes_text(body), "simple-ytdlp 2.5\n\n\u2022 Drag and drop: drop a link\n\u2022 More")


class DropsAndLive(unittest.TestCase):
    def test_links_in_dropped_text(self):
        self.assertEqual(app.links_from_drop("look https://a.b/c and\nhttps://d.e/f"), ["https://a.b/c", "https://d.e/f"])

    def test_links_in_dropped_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            lst, shortcut = Path(tmp) / "list.txt", Path(tmp) / "x.url"
            lst.write_text("# videos\nhttps://a.b/1\nhttps://a.b/2\n")
            shortcut.write_text("[InternetShortcut]\nURL=https://c.d/3\n")
            self.assertEqual(app.links_from_drop("", [str(lst), str(shortcut)]),
                             ["https://a.b/1", "https://a.b/2", "https://c.d/3"])
            self.assertEqual(app.links_from_drop("", [str(Path(tmp) / "missing.txt")]), [])

    def test_live_streams_are_recognised(self):
        self.assertTrue(app.parse_info({"title": "t", "is_live": True})["live"])
        self.assertTrue(app.parse_info({"title": "t", "live_status": "is_upcoming"})["live"])
        self.assertFalse(app.parse_info({"title": "t", "live_status": "not_live"})["live"])


class TimeAndPower(unittest.TestCase):
    def test_clock_times(self):
        now = time.mktime((2026, 9, 30, 12, 0, 0, 0, 0, -1))
        self.assertEqual(time.localtime(app.parse_clock_time("14:30", now))[2:5], (30, 14, 30))
        later = app.parse_clock_time("02:30", now)
        self.assertEqual(time.localtime(later)[2:5], (1, 2, 30), "already past today: tomorrow")
        self.assertEqual(app.parse_clock_time(" 9.05 ", now), app.parse_clock_time("9:05", now))
        for bad in ("", "25:00", "12:60", "noon", "1230"):
            self.assertIsNone(app.parse_clock_time(bad, now))

    def test_power_commands(self):
        self.assertIsNone(app.power_command("hibernate"))
        self.assertTrue(app.power_command("sleep") and app.power_command("shutdown"))

    def test_free_space_of_a_folder_that_does_not_exist_yet(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertGreater(app.free_space(Path(tmp) / "a" / "b"), 0)

    def test_full_disk_error_is_explained(self):
        self.assertIn("disk is full", app.friendly_error("OSError: [Errno 28] No space left on device"))


class CompatAndCookies(unittest.TestCase):
    def test_compat_prefers_mp4_h264_without_lowering_the_resolution(self):
        a = app.build_args("video1080", Path("/o"), compat=True)
        self.assertEqual(a[a.index("-S") + 1], "res,vcodec:h264,acodec:m4a")
        self.assertEqual(a[a.index("--merge-output-format") + 1], "mp4")
        self.assertEqual(a[a.index("-f") + 1], "bv*[height<=1080]+ba/b[height<=1080]/b")

    def test_compat_leaves_audio_and_chosen_formats_alone(self):
        self.assertNotIn("-S", app.build_args("mp3", Path("/o"), compat=True))
        self.assertNotIn("-S", app.build_args("video", Path("/o"), compat=True, format_override="137+251"))
        self.assertNotIn("-S", app.build_args("video", Path("/o")))

    def test_cookie_sources(self):
        self.assertEqual(app.cookie_args(""), [])
        self.assertEqual(app.cookie_args("firefox"), ["--cookies-from-browser", "firefox"])
        self.assertEqual(app.cookie_args("file:/c/cookies.txt"), ["--cookies", "/c/cookies.txt"])
        a = app.build_args("video", Path("/o"), cookies_browser="file:/c/cookies.txt")
        self.assertIn("--cookies", a)
        self.assertNotIn("--cookies-from-browser", a)

    def test_unreadable_browser_cookies_are_explained(self):
        for err in ("ERROR: Could not copy Chrome cookie database. See https://github.com/yt-dlp/yt-dlp/issues/7271",
                    "ERROR: Failed to decrypt with DPAPI"):
            self.assertIn("cookies.txt", app.friendly_error(err))


class FfmpegTools(unittest.TestCase):
    def test_ffprobe_errors_are_recognised(self):
        err = "ERROR: Postprocessing: ffprobe and ffmpeg not found. Please install or provide the path using --ffmpeg-location"
        self.assertTrue(app.needs_ffprobe(err))
        self.assertIn("ffprobe is missing", app.friendly_error(err))
        self.assertEqual(app.friendly_error("ffmpeg not found"), "ffmpeg is missing")
        self.assertFalse(app.needs_ffprobe("ffmpeg not found"))

    def test_managed_ffmpeg_is_used_with_its_folder(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(app, "BIN_DIR", Path(tmp)), \
                mock.patch.object(app.shutil, "which", lambda name: None):
            (Path(tmp) / app._exe("ffmpeg")).write_bytes(b"x")
            self.assertEqual(app.find_ffmpeg(), (str(Path(tmp) / app._exe("ffmpeg")), "managed"))


class SameVideo(unittest.TestCase):
    def test_youtube_links_to_one_video_share_a_key(self):
        same = ["https://www.youtube.com/watch?v=abc123XYZ_-", "https://youtu.be/abc123XYZ_-?si=tracking",
                "https://m.youtube.com/watch?v=abc123XYZ_-&t=90s&list=PL1", "https://youtube.com/shorts/abc123XYZ_-",
                "https://www.youtube.com/embed/abc123XYZ_-"]
        self.assertEqual({app.url_key(u) for u in same}, {"youtube:abc123XYZ_-"})

    def test_different_videos_and_playlists_differ(self):
        self.assertNotEqual(app.url_key("https://youtu.be/aaa"), app.url_key("https://youtu.be/bbb"))
        self.assertEqual(app.url_key("https://www.youtube.com/playlist?list=PL9"), "youtube-list:PL9")

    def test_other_sites_ignore_noise_but_not_content(self):
        self.assertEqual(app.url_key("https://www.example.com/v/1/?utm_source=x#top"), app.url_key("https://example.com/v/1"))
        self.assertNotEqual(app.url_key("https://example.com/watch?id=1"), app.url_key("https://example.com/watch?id=2"))


class QueueSummary(unittest.TestCase):
    COUNTS = {"downloading": 2, "paused": 1, "queued": 4, "fetching": 1, "done": 3, "skipped": 1, "failed": 2}

    def test_most_detailed_text_comes_first_and_shrinks_step_by_step(self):
        options = app.summary_options(self.COUNTS, 11_744_051)
        self.assertEqual(options[0], "2 downloading · 11.2 MiB/s  ·  1 paused  ·  5 waiting  ·  4 done  ·  2 failed")
        self.assertEqual(options[1], "2 downloading  ·  1 paused  ·  5 waiting  ·  4 done  ·  2 failed")
        self.assertEqual(options[2], "2 active · 1 paused · 5 queued · 4 done · 2 failed")
        self.assertEqual(options[3], "2 active · 1 paused · 5 queued · 2 failed")
        self.assertEqual([len(o) for o in options], sorted((len(o) for o in options), reverse=True))

    def test_failures_survive_every_step(self):
        self.assertTrue(all(o.endswith("2 failed") for o in app.summary_options(self.COUNTS, 1)))

    def test_no_repeats_and_empty_queue(self):
        self.assertEqual(app.summary_options({"failed": 1}), ["1 failed"])
        self.assertEqual(app.summary_options({}), [""])
        self.assertEqual(len(set(app.summary_options({"done": 2}))), len(app.summary_options({"done": 2})))


class LegacyData(unittest.TestCase):
    """The app used to be called ytdl; its settings, history and tools move to the new folder once."""

    def run_migration(self, prepare):
        base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, base, ignore_errors=True)
        prepare(base)
        with mock.patch.object(app, "data_dir", lambda: base / "simple-ytdlp"):
            app.migrate_legacy_data()
        return base

    def test_old_folder_is_moved(self):
        def prepare(base):
            (base / "ytdl").mkdir()
            (base / "ytdl" / "settings.json").write_text('{"mode": "mp3"}')
        base = self.run_migration(prepare)
        self.assertEqual(json.loads((base / "simple-ytdlp" / "settings.json").read_text()), {"mode": "mp3"})
        self.assertFalse((base / "ytdl").exists())

    def test_existing_new_folder_wins(self):
        def prepare(base):
            (base / "ytdl").mkdir()
            (base / "ytdl" / "settings.json").write_text("old")
            (base / "simple-ytdlp").mkdir()
            (base / "simple-ytdlp" / "settings.json").write_text("new")
        base = self.run_migration(prepare)
        self.assertEqual((base / "simple-ytdlp" / "settings.json").read_text(), "new")
        self.assertTrue((base / "ytdl" / "settings.json").exists())

    def test_nothing_to_move(self):
        base = self.run_migration(lambda base: None)
        self.assertFalse((base / "simple-ytdlp").exists())


class BridgeEndpoint(unittest.TestCase):
    """The local endpoint of the browser extension, over real HTTP."""
    EXT = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"

    def setUp(self):
        self.added, self.asked, self.answer, self.trusted = [], [], True, set()

        def add(urls, mode):
            self.added.append((urls, mode))
            return {"added": len(urls), "skipped": 0, "queued": len(self.added)}

        def pair(origin):
            self.asked.append(origin)
            if self.answer:
                self.trusted.add(origin)
            return self.answer

        self.bridge = app.Bridge(lambda: {"version": "t"}, add, lambda o: o in self.trusted, pair)
        self.port = self.bridge.start()
        self.assertTrue(self.port)
        self.addCleanup(self.bridge.stop)

    def call(self, path="/v1/status", body=None, origin=EXT, host=None, method="POST"):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Host": host or f"127.0.0.1:{self.port}", "Content-Type": "application/json"}
        if origin is not None:
            headers["Origin"] = origin
        payload = body if isinstance(body, bytes) else json.dumps(body if body is not None else {}).encode()
        conn.request(method, path, body=payload if method == "POST" else None, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        conn.close()
        return resp.status, (json.loads(raw) if raw else None), resp

    def test_stays_on_this_computer(self):
        self.assertEqual(self.bridge.server.server_address[0], "127.0.0.1")

    def test_status_before_pairing_tells_nothing(self):
        code, out, _ = self.call()
        self.assertEqual((code, out), (200, {"ok": True, "app": "simple-ytdlp", "paired": False}))

    def test_first_add_asks_once_then_adds(self):
        code, out, resp = self.call("/v1/add", {"urls": ["https://youtu.be/abc"], "mode": "mp3"})
        self.assertEqual((code, out["ok"], out["added"]), (200, True, 1))
        self.assertEqual(self.asked, [self.EXT])
        self.assertEqual(self.added, [(["https://youtu.be/abc"], "mp3")])
        self.assertEqual(resp.getheader("Access-Control-Allow-Origin"), self.EXT)
        self.call("/v1/add", {"urls": ["https://youtu.be/def"]})
        self.assertEqual(len(self.asked), 1)                    # approved: not asked again
        self.assertEqual(self.added[1], (["https://youtu.be/def"], ""))
        code, out, _ = self.call()
        self.assertTrue(out["paired"] and out["version"] == "t")

    def test_denied_adds_nothing(self):
        self.answer = False
        code, out, _ = self.call("/v1/add", {"urls": ["https://example.com/v"]})
        self.assertEqual((code, out["error"]), (403, "denied"))
        self.assertEqual(self.added, [])

    def test_a_web_page_is_refused(self):
        for origin in ("https://evil.example", "http://127.0.0.1:%d" % self.port, "null", None):
            code, out, resp = self.call("/v1/add", {"urls": ["https://example.com/v"]}, origin=origin)
            self.assertEqual((code, out["error"]), (403, "forbidden"), origin)
            self.assertIsNone(resp.getheader("Access-Control-Allow-Origin"))
        self.assertEqual((self.added, self.asked), ([], []))

    def test_rebinding_host_is_refused(self):
        code, out, _ = self.call("/v1/add", {"urls": ["https://example.com/v"]}, host="evil.example")
        self.assertEqual(code, 403)
        code, _, _ = self.call("/v1/add", {"urls": ["https://example.com/v"]}, host=f"localhost:{self.port}")
        self.assertEqual(code, 200)
        self.assertEqual(len(self.added), 1)

    def test_preflight_for_extensions_only(self):
        code, _, resp = self.call("/v1/add", method="OPTIONS")
        self.assertEqual(code, 204)
        self.assertEqual(resp.getheader("Access-Control-Allow-Origin"), self.EXT)
        self.assertIn("POST", resp.getheader("Access-Control-Allow-Methods"))
        code, _, resp = self.call("/v1/add", method="OPTIONS", origin="https://evil.example")
        self.assertEqual(code, 403)
        self.assertIsNone(resp.getheader("Access-Control-Allow-Origin"))

    def test_bad_requests(self):
        self.trusted.add(self.EXT)
        self.assertEqual(self.call("/v1/add", b"not json")[0], 400)
        self.assertEqual(self.call("/v1/add", {"urls": []})[0], 400)
        self.assertEqual(self.call("/v1/add", {"urls": "https://example.com"})[0], 400)
        self.assertEqual(self.call("/v1/add", {"urls": ["file:///etc/passwd", "javascript:alert(1)"]})[1]["error"],
                         "no_links")
        self.assertEqual(self.call("/v1/add", {"urls": ["https://example.com/v"] * 201})[0], 400)
        self.assertEqual(self.call("/v1/other", {})[0], 404)
        self.assertEqual(self.call(method="GET")[0], 405)
        self.assertEqual(self.added, [])

    def test_only_web_links_and_known_modes_pass(self):
        self.trusted.add(self.EXT)
        self.call("/v1/add", {"urls": ["https://a.example/x", "ftp://b.example", 5, "http://c.example/y"],
                              "mode": "rm -rf"})
        self.assertEqual(self.added, [(["https://a.example/x", "http://c.example/y"], "")])

    def test_two_extensions_asking_at_once(self):
        import threading
        gate, started = threading.Event(), threading.Event()

        def slow_pair(origin):
            started.set()
            gate.wait(5)
            return True

        bridge = app.Bridge(lambda: {}, lambda u, m: {"added": 1, "skipped": 0, "queued": 1},
                            lambda o: False, slow_pair)
        port = bridge.start()
        self.addCleanup(bridge.stop)
        results = {}

        def post(name):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            conn.request("POST", "/v1/add", body=b'{"urls": ["https://example.com/v"]}',
                         headers={"Host": f"127.0.0.1:{port}", "Origin": self.EXT + name})
            results[name] = json.loads(conn.getresponse().read())

        first = threading.Thread(target=post, args=("a",))
        first.start()
        self.assertTrue(started.wait(5))
        post("b")                                               # a dialog is already open
        self.assertEqual(results["b"]["error"], "busy")
        gate.set()
        first.join(5)
        self.assertTrue(results["a"]["ok"])

    def test_next_free_port_and_restart(self):
        other = app.Bridge(lambda: {}, lambda u, m: {}, lambda o: True, lambda o: True)
        port = other.start()
        self.addCleanup(other.stop)
        self.assertNotEqual(port, self.port)
        self.assertIn(port, app.BRIDGE_PORTS)
        self.bridge.stop()
        self.assertEqual(self.bridge.port, 0)
        self.assertEqual(self.bridge.start(), self.port)        # the freed port is taken again


class Autostart(unittest.TestCase):
    """'Start with the computer' on the three systems and the single-instance lock."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        patch = mock.patch.dict("os.environ", {"XDG_CONFIG_HOME": ""})
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_command_that_starts_the_program(self):
        with mock.patch.object(app.sys, "executable", r"C:\Apps\simple-ytdlp.exe"):
            self.assertEqual(app.launch_command(frozen=True, platform="win32"), [r"C:\Apps\simple-ytdlp.exe"])
        with mock.patch.object(app.sys, "executable", "/Applications/simple-ytdlp.app/Contents/MacOS/simple-ytdlp"):
            self.assertEqual(app.launch_command(frozen=True, platform="darwin"),
                             ["/usr/bin/open", "-g", "-j", "-a", str(Path("/Applications/simple-ytdlp.app")), "--args"])
        with mock.patch.object(app.sys, "executable", "/opt/simple-ytdlp/simple-ytdlp"):
            self.assertEqual(app.launch_command(frozen=True, platform="linux"),
                             [str(Path("/opt/simple-ytdlp/simple-ytdlp"))])
        cmd = app.launch_command(frozen=False, platform="linux")
        self.assertEqual(cmd[0], app.sys.executable)
        self.assertTrue(cmd[1].endswith("simple-ytdlp.py"))
        self.assertTrue(Path(cmd[1]).exists(), "the launcher next to the package")

    def test_linux_desktop_entry(self):
        cmd = ["/opt/My Apps/simple-ytdlp"]
        self.assertFalse(app.autostart_enabled("linux", self.home))
        self.assertTrue(app.set_autostart(True, cmd, "linux", self.home))
        path = self.home / ".config" / "autostart" / "simple-ytdlp.desktop"
        text = path.read_text()
        self.assertIn('Exec="/opt/My Apps/simple-ytdlp" --background', text)
        self.assertIn("[Desktop Entry]", text)
        self.assertIn("X-GNOME-Autostart-enabled=true", text)
        self.assertTrue(app.autostart_enabled("linux", self.home))
        path.write_text("stale")                                       # the program was moved: the entry is repaired
        app.set_autostart(True, ["/new/place/simple-ytdlp"], "linux", self.home)
        self.assertIn("Exec=/new/place/simple-ytdlp --background", path.read_text())
        self.assertTrue(app.set_autostart(False, cmd, "linux", self.home))
        self.assertFalse(path.exists())
        self.assertTrue(app.set_autostart(False, cmd, "linux", self.home), "turning off twice is fine")

    def test_linux_honours_xdg_config_home(self):
        with mock.patch.dict("os.environ", {"XDG_CONFIG_HOME": str(self.home / "cfg")}):
            app.set_autostart(True, ["/x/simple-ytdlp"], "linux", self.home)
        self.assertTrue((self.home / "cfg" / "autostart" / "simple-ytdlp.desktop").exists())

    def test_mac_launch_agent(self):
        cmd = ["/usr/bin/open", "-a", "/Applications/simple-ytdlp.app", "--args"]
        self.assertTrue(app.set_autostart(True, cmd, "darwin", self.home))
        path = self.home / "Library" / "LaunchAgents" / "com.whisperscript.simple-ytdlp.plist"
        data = plistlib.loads(path.read_bytes())
        self.assertEqual(data["ProgramArguments"], [*cmd, "--background"])
        self.assertIs(data["RunAtLoad"], True)
        self.assertEqual(data["Label"], "com.whisperscript.simple-ytdlp")
        self.assertTrue(app.autostart_enabled("darwin", self.home))
        app.set_autostart(False, cmd, "darwin", self.home)
        self.assertFalse(path.exists())

    def test_windows_run_key(self):
        values = {}

        class Key:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        class FakeWinreg:
            HKEY_CURRENT_USER, REG_SZ, fail = "HKCU", 1, False

            def CreateKey(self, root, path):
                if self.fail:
                    raise PermissionError("no")
                assert (root, path) == ("HKCU", app.RUN_KEY)
                return Key()

            OpenKey = CreateKey

            def SetValueEx(self, key, name, _, kind, value):
                values[name] = value

            def DeleteValue(self, key, name):
                if name not in values:
                    raise FileNotFoundError(name)
                del values[name]

            def QueryValueEx(self, key, name):
                if name not in values:
                    raise FileNotFoundError(name)
                return values[name], 1

        reg = FakeWinreg()
        cmd = [r"C:\Program Files\simple-ytdlp\simple-ytdlp.exe"]
        self.assertFalse(app.autostart_enabled("win32", winreg=reg))
        self.assertTrue(app.set_autostart(True, cmd, "win32", winreg=reg))
        self.assertEqual(values["simple-ytdlp"], r'"C:\Program Files\simple-ytdlp\simple-ytdlp.exe" --background')
        self.assertTrue(app.autostart_enabled("win32", winreg=reg))
        self.assertTrue(app.set_autostart(False, cmd, "win32", winreg=reg))
        self.assertEqual(values, {})
        self.assertTrue(app.set_autostart(False, cmd, "win32", winreg=reg), "it was not there: fine")
        reg.fail = True
        self.assertFalse(app.set_autostart(True, cmd, "win32", winreg=reg), "the system said no")

    def test_unwritable_autostart_folder_reports_failure(self):
        blocker = self.home / ".config"
        blocker.write_text("a file where the folder should be")
        self.assertFalse(app.set_autostart(True, ["/x/simple-ytdlp"], "linux", self.home))

    @staticmethod
    def free_port():
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    def test_a_second_start_shows_the_first_window_and_quits(self):
        port, shown = self.free_port(), []
        first = app.InstanceLock(port)
        first.on_request(show=lambda: shown.append(1), quit_=lambda: None)
        self.addCleanup(first.release)
        self.assertTrue(first.claim())
        second = app.InstanceLock(port)
        self.assertFalse(second.claim(show=True))
        end = time.monotonic() + 5             # the first one answers, then shows its window - in its own thread
        while not shown and time.monotonic() < end:
            time.sleep(0.01)
        self.assertEqual(shown, [1])
        self.assertFalse(second.claim(show=False), "a start at login only checks")
        time.sleep(0.3)
        self.assertEqual(shown, [1], "... and does not pop the window up")

    def test_after_a_self_update_the_new_start_waits_for_the_old_one(self):
        port = self.free_port()
        old = app.InstanceLock(port)
        self.assertTrue(old.claim())
        threading.Timer(0.8, old.release).start()
        new = app.InstanceLock(port)
        self.addCleanup(new.release)
        self.assertTrue(new.claim(show=False, wait=5.0))

    def test_a_foreign_program_on_the_port_does_not_block_the_start(self):
        with socket.socket() as squatter:
            squatter.bind(("127.0.0.1", 0))
            squatter.listen(1)
            lock = app.InstanceLock(squatter.getsockname()[1])
            self.assertTrue(lock.claim())                              # nobody answers like simple-ytdlp
            self.assertIsNone(lock.sock)

    def test_what_is_asked_while_the_window_is_still_being_built_is_done_afterwards(self):
        port = self.free_port()
        starting = app.InstanceLock(port)
        self.assertTrue(starting.claim())
        self.addCleanup(starting.release)
        result = []
        asker = threading.Thread(target=lambda: result.append(app.InstanceLock(port).ask_to_quit(wait=10.0)))
        asker.start()
        end = time.monotonic() + 5
        while not starting._early and time.monotonic() < end:
            time.sleep(0.01)
        done = []
        starting.on_request(show=lambda: done.append("show"), quit_=lambda: (done.append("quit"), starting.release()))
        asker.join(10)
        self.assertEqual((done, result), (["quit"], [True]))

    def test_an_installer_can_ask_the_running_program_to_quit(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        self.assertTrue(app.InstanceLock(port).ask_to_quit(wait=1.0), "nothing runs: nothing to wait for")
        running = app.InstanceLock(port)
        self.assertTrue(running.claim())
        self.addCleanup(running.release)
        asked = []
        running.on_request(show=lambda: None,
                           quit_=lambda: (asked.append(1), threading.Timer(0.5, running.release).start()))
        self.assertTrue(app.InstanceLock(port).ask_to_quit(wait=10.0))
        self.assertEqual(asked, [1], "asked once, then only watched")
        stubborn = app.InstanceLock(port)
        self.assertTrue(stubborn.claim())
        self.addCleanup(stubborn.release)
        self.assertFalse(app.InstanceLock(port).ask_to_quit(wait=1.0), "it did not go away in time")
        with socket.socket() as squatter:                              # a foreign program on the port
            squatter.bind(("127.0.0.1", 0))
            squatter.listen(1)
            self.assertTrue(app.InstanceLock(squatter.getsockname()[1]).ask_to_quit(wait=3.0))


class InstalledKinds(unittest.TestCase):
    """The program comes as an installer (Windows), an AppImage (Linux), an app (Mac) and as a single file; each
    kind updates itself with its own file."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def frozen(self, exe, unpacked, platform="linux", windows=False, env=None):
        """Pretend to be a packaged program at exe whose files are in unpacked."""
        patches = [mock.patch.object(app.sys, "frozen", True, create=True),
                   mock.patch.object(app.sys, "executable", str(exe)),
                   mock.patch.object(app.sys, "_MEIPASS", str(unpacked), create=True),
                   mock.patch.object(app.sys, "platform", platform),
                   mock.patch.object(app, "IS_WINDOWS", windows),
                   mock.patch.dict(app.os.environ, env or {})]
        if not env:
            patches.append(mock.patch.dict(app.os.environ, {"APPIMAGE": "", "APPDIR": ""}))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_run_from_the_source(self):
        self.assertEqual(app.install_kind(), "source")
        self.assertFalse(app.can_self_update())
        self.assertEqual(app.installer_offer(), "")

    def test_the_installed_windows_program_updates_with_the_setup(self):
        folder = self.tmp / "Programs" / "simple-ytdlp"
        (folder / "_internal").mkdir(parents=True)
        self.frozen(folder / "simple-ytdlp.exe", folder / "_internal", "win32", True)
        self.assertEqual(app.install_kind(), "setup")
        self.assertEqual(app._release_asset_name(), "simple-ytdlp-setup.exe")
        self.assertEqual(app.installer_offer(), "", "it is installed already")

    def test_the_single_file_windows_program_keeps_its_zip_and_points_to_the_installer(self):
        (self.tmp / "Temp" / "_MEI1234").mkdir(parents=True)
        self.frozen(self.tmp / "Downloads" / "simple-ytdlp.exe", self.tmp / "Temp" / "_MEI1234", "win32", True)
        self.assertEqual(app.install_kind(), "portable")
        self.assertEqual(app._release_asset_name(), "simple-ytdlp-windows.zip")
        self.assertTrue(app.installer_offer().endswith("/releases/latest/download/simple-ytdlp-setup.exe"))

    def test_an_appimage_is_the_file_the_user_has_not_its_mount(self):
        image = self.tmp / "Apps" / "simple-ytdlp-x86_64.AppImage"
        mount = self.tmp / "mount"
        self.frozen(mount / "app" / "simple-ytdlp", mount / "app" / "_internal",
                    env={"APPIMAGE": str(image), "APPDIR": str(mount)})
        self.assertEqual(app.install_kind(), "appimage")
        self.assertEqual(app.program_path(), image)
        self.assertEqual(app.launch_command(), [str(image)])
        with mock.patch.object(app, "_machine", return_value="x64"):
            self.assertEqual(app._release_asset_name(), "simple-ytdlp-x86_64.AppImage")
        with mock.patch.object(app, "_machine", return_value="arm64"):
            self.assertIsNone(app._release_asset_name())

    def test_the_single_file_linux_program_and_the_mac_app(self):
        self.frozen(self.tmp / "simple-ytdlp", self.tmp / "_MEIabc")
        self.assertEqual((app.install_kind(), app._release_asset_name()), ("portable", "simple-ytdlp-linux.tar.gz"))
        with mock.patch.object(app, "_machine", return_value="x64"):
            self.assertTrue(app.installer_offer().endswith("simple-ytdlp-x86_64.AppImage"))
        bundle = self.tmp / "Applications" / "simple-ytdlp.app"
        with mock.patch.object(app.sys, "platform", "darwin"), \
                mock.patch.object(app.sys, "executable", str(bundle / "Contents" / "MacOS" / "simple-ytdlp")):
            self.assertEqual(app.install_kind(), "app")
            self.assertEqual(app.program_path(), bundle)
            self.assertEqual(app.installer_offer(), "")

    def update(self, name, data=b"new version"):
        import hashlib
        return {"version": "9.9", "asset_name": name, "asset_url": "https://example.invalid/" + name,
                "digest": "sha256:" + hashlib.sha256(data).hexdigest()}

    def test_updating_the_installed_program_runs_the_setup_without_questions(self):
        folder = self.tmp / "Programs" / "simple-ytdlp"
        (folder / "_internal").mkdir(parents=True)
        self.frozen(folder / "simple-ytdlp.exe", folder / "_internal", "win32", True)
        started = []
        with mock.patch.object(app, "data_dir", return_value=self.tmp / "data"), \
                mock.patch.object(app, "_fetch", lambda url, dest, log: dest.write_bytes(b"new version")), \
                mock.patch.object(app.subprocess, "Popen", lambda cmd, **kw: started.append(cmd)):
            self.assertTrue(app.install_app_update(self.update("simple-ytdlp-setup.exe"), log=lambda m: None))
        self.assertEqual(len(started), 1)
        self.assertEqual(Path(started[0][0]), self.tmp / "data" / "update" / "simple-ytdlp-setup.exe")
        self.assertEqual(started[0][1:], ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RELAUNCH=1"])
        self.assertTrue(Path(started[0][0]).exists(), "the setup must still be there when it runs")

    def test_a_setup_with_a_wrong_checksum_is_not_run(self):
        folder = self.tmp / "Programs" / "simple-ytdlp"
        (folder / "_internal").mkdir(parents=True)
        self.frozen(folder / "simple-ytdlp.exe", folder / "_internal", "win32", True)
        with mock.patch.object(app, "data_dir", return_value=self.tmp / "data"), \
                mock.patch.object(app, "_fetch", lambda url, dest, log: dest.write_bytes(b"tampered")), \
                mock.patch.object(app.subprocess, "Popen") as popen:
            self.assertFalse(app.install_app_update(self.update("simple-ytdlp-setup.exe"), log=lambda m: None))
        popen.assert_not_called()

    @unittest.skipIf(sys.platform == "win32", "replaces a file the way Linux does")
    def test_updating_an_appimage_replaces_the_file_and_starts_it(self):
        image = self.tmp / "Apps" / "simple-ytdlp-x86_64.AppImage"
        image.parent.mkdir()
        image.write_bytes(b"old version")
        mount = self.tmp / "mount"
        self.frozen(mount / "app" / "simple-ytdlp", mount / "app" / "_internal",
                    env={"APPIMAGE": str(image), "APPDIR": str(mount)})
        started = []
        with mock.patch.object(app, "data_dir", return_value=self.tmp / "data"), \
                mock.patch.object(app, "_machine", return_value="x64"), \
                mock.patch.object(app, "_fetch", lambda url, dest, log: dest.write_bytes(b"new version")), \
                mock.patch.object(app.subprocess, "Popen", lambda cmd, **kw: started.append(cmd)):
            self.assertTrue(app.install_app_update(self.update("simple-ytdlp-x86_64.AppImage"), log=lambda m: None))
            self.assertEqual(image.read_bytes(), b"new version")
            self.assertTrue(image.stat().st_mode & 0o100, "it must be executable")
            self.assertEqual(started, [[str(image)]])
            old = image.with_name(image.name + ".old")
            self.assertEqual(old.read_bytes(), b"old version")
            app.cleanup_old_versions()                                 # what the new version does when it starts
            self.assertFalse(old.exists())

    @unittest.skipIf(sys.platform == "win32", "writes a Linux desktop entry")
    def test_an_appimage_puts_itself_into_the_application_menu(self):
        image = self.tmp / "My Apps" / "simple-ytdlp-x86_64.AppImage"
        mount = self.tmp / "mount"
        mount.mkdir()
        (mount / "simple-ytdlp.png").write_bytes(b"png")
        home = self.tmp / "home"
        env = {"APPIMAGE": str(image), "APPDIR": str(mount), "XDG_DATA_HOME": ""}
        with mock.patch.dict(app.os.environ, env):
            self.assertTrue(app.integrate_desktop(home))
            entry = home / ".local" / "share" / "applications" / "simple-ytdlp.desktop"
            text = entry.read_text()
            self.assertIn(f'Exec="{image}"', text)
            self.assertIn(f"TryExec={image}", text, "the entry hides itself when the file is deleted")
            self.assertIn("Icon=simple-ytdlp", text)
            self.assertTrue((home / ".local/share/icons/hicolor/256x256/apps/simple-ytdlp.png").exists())
            self.assertFalse(app.integrate_desktop(home), "nothing to do the second time")
            moved = {**env, "APPIMAGE": str(self.tmp / "elsewhere.AppImage")}
            with mock.patch.dict(app.os.environ, moved):
                self.assertTrue(app.integrate_desktop(home))
                self.assertIn("elsewhere.AppImage", entry.read_text())
        with mock.patch.dict(app.os.environ, {"APPIMAGE": "", "APPDIR": ""}):
            self.assertFalse(app.integrate_desktop(self.tmp / "other"))
            self.assertFalse((self.tmp / "other").exists())


class SubscriptionHelpers(unittest.TestCase):
    def test_channel_links_point_at_the_list_of_videos(self):
        for given, wanted in (("https://www.youtube.com/@name", "https://www.youtube.com/@name/videos"),
                              ("https://youtube.com/channel/UC123/", "https://youtube.com/channel/UC123/videos"),
                              ("https://www.youtube.com/@name/streams", "https://www.youtube.com/@name/streams"),
                              ("https://www.youtube.com/playlist?list=PL1", "https://www.youtube.com/playlist?list=PL1"),
                              ("https://vimeo.com/channels/staffpicks", "https://vimeo.com/channels/staffpicks")):
            self.assertEqual(app.subscription_url(given), wanted)

    def test_only_unseen_entries_come_back_oldest_first(self):
        entries = [{"url": f"https://x.test/watch?v={n}"} for n in ("c", "b", "a")]
        sub = app.new_subscription("https://x.test/list", {"title": "L", "entries": entries[1:]}, "mp3")
        self.assertEqual((sub["title"], sub["mode"], len(sub["seen"])), ("L", "mp3", 2))
        fresh = app.unseen_entries(sub, entries)
        self.assertEqual([e["url"][-1] for e in fresh], ["c"])
        self.assertEqual(app.unseen_entries(sub, entries), [])
        more = [{"url": f"https://x.test/watch?v=n{i}"} for i in range(5)]
        self.assertEqual([e["url"][-2:] for e in app.unseen_entries(sub, more + entries)], ["n4", "n3", "n2", "n1", "n0"])
        self.assertLessEqual(len(sub["seen"]), app.SEEN_MAX)

    def test_what_is_only_announced_is_looked_at_again_later(self):
        sub = {"seen": []}
        premiere = {"url": "https://youtu.be/aaaaaaaaaaa", "live_status": "is_upcoming"}
        self.assertEqual(app.unseen_entries(sub, [premiere]), [])
        premiere["live_status"] = ""
        self.assertEqual(app.unseen_entries(sub, [premiere]), [premiere], "it has come out")

    def test_a_subscriptions_rules_leave_shorts_streams_and_the_oldest_out(self):
        def yt(n, **kw):
            return {"url": f"https://www.youtube.com/watch?v=video{n:06d}", "duration": 300, **kw}
        plain = [yt(n) for n in range(4)]
        short, by_url = yt(10, duration=45), {"url": "https://www.youtube.com/shorts/abcdefghijk"}
        live, unknown = yt(11, live_status="is_live"), yt(12, duration=None)
        elsewhere = {"url": "https://x.test/clip", "duration": 20}
        fresh = [short, *plain, by_url, live, unknown, elsewhere]
        self.assertEqual(app.wanted_entries({}, fresh), fresh)
        self.assertEqual(app.wanted_entries({"no_shorts": True}, fresh), [*plain, live, unknown, elsewhere])
        self.assertEqual(app.wanted_entries({"no_live": True}, [live, unknown]), [unknown])
        self.assertEqual(app.wanted_entries({"keep": 2}, plain), plain[-2:], "the newest ones")
        self.assertEqual(app.wanted_entries({"keep": 0}, plain), plain)
        self.assertEqual(app.subscription_rules({"keep": 5, "no_shorts": True}), "5 newest · no Shorts")

    def test_only_own_files_that_are_there_count_as_surplus(self):
        folder = gs.scratch_dir("keep-")
        paths = [folder / f"{n}.mp4" for n in range(5)]
        for p in paths:
            p.write_text("x")
        sub = {"keep": 2}
        for p in paths:
            app.remember_file(sub, "https://x.test/" + p.stem, str(p))
        app.remember_file(sub, "", "")
        self.assertEqual(len(sub["files"]), 5)
        paths[3].unlink()                                      # deleted by hand: does not count
        other = {"files": [{"path": str(paths[0])}]}
        self.assertEqual([Path(f["path"]).stem for f in app.surplus_files(sub, [sub, other])], ["1"])
        self.assertEqual(app.surplus_files({**sub, "keep": 0}), [])
        self.assertEqual(app.surplus_files({**sub, "keep": 9}), [])
        self.assertEqual(app.surplus_files({**sub, "keep": "junk"}), [])
        (folder / "1.en.vtt").write_text("x")
        (folder / "10.en.vtt").write_text("x")
        (folder / "1.txt").write_text("x")
        self.assertEqual([p.name for p in app.files_with(str(paths[1]))], ["1.mp4", "1.en.vtt"])

    def test_the_history_tells_what_is_still_there(self):
        folder = gs.scratch_dir("hist-")
        (folder / "a").write_text("x")
        rows = [{"url": "https://x.test/a", "mode": "mp3", "path": str(folder / "a")},
                {"url": "https://x.test/a", "mode": "mp3", "path": str(folder / "gone")},
                {"url": "https://x.test/b", "mode": "mp3", "path": str(folder / "gone")},
                {"url": "https://x.test/c", "mode": "video", "path": str(folder / "a")}]
        self.assertEqual(app.downloaded_files(rows, "mp3"), {"x.test/a": True, "x.test/b": False})

    def test_the_formats_of_a_video_are_summed_up(self):
        heights, sizes = app.format_summary([
            {"height": 1080, "vcodec": "avc1", "acodec": "none", "tbr": 4000, "filesize": 100},
            {"height": 1080, "vcodec": "vp9", "acodec": "none", "tbr": 2500, "filesize": 60},
            {"height": 720, "vcodec": "avc1", "acodec": "none", "tbr": 2000},
            {"height": 360, "vcodec": "avc1", "acodec": "mp4a", "tbr": 500, "filesize_approx": 12},
            {"height": 90, "vcodec": "none", "format_note": "storyboard"},
            {"vcodec": "none", "acodec": "opus", "abr": 160, "filesize": 5},
            {"vcodec": "none", "acodec": "mp4a", "abr": 128, "filesize": 4}], duration=10)
        self.assertEqual(heights, [1080, 720, 360])
        self.assertEqual(sizes, {"1080": 105, "720": 2000 * 125 * 10 + 5, "360": 12, "audio": 5})
        self.assertEqual(app.format_summary([], None), ([], {}))
        self.assertEqual([app.chosen_height(heights, m) for m in ("video", "video1440", "video720", "video240", "mp3")],
                         [1080, 1080, 720, 1080, None])
        self.assertEqual(app.chosen_height([], "video"), None)
        self.assertTrue(app.valid_mode("video360") and app.valid_mode("mp3") and not app.valid_mode("video"[:3]))
        self.assertEqual((app.mode_label("video360"), app.mode_label("bogus")), ("Video · Up to 360p", ""))


class German(unittest.TestCase):
    """The German texts: every text the windows are built from has a translation, templates keep their parts."""
    CALLS = (r'(?:QLabel|QPushButton|QCheckBox|QRadioButton|heading|accent\(QPushButton)\(\s*"([^"{}]+)"',
             r'\btr\(\s*"([^"{}]+)"', r'\.tell\(\s*"([^"{}]+)"', r'\.toast\(\s*"([^"{}]+)"', r'set_notice\(\s*"[\w-]+",\s*"([^"{}]+)"', r'add\(\s*m,\s*"([^"{}]+)"',
             r'\badd\(\s*"([^"{}]+)"', r'self\.(?:row|switch|line)\(\s*"([^"{}]+)"',
             r'set(?:PlaceholderText|ToolTip|AccessibleName|WindowTitle)\(\s*"([^"{}]+)"',
             r'\(\s*\("([A-Z][^"{}]+)",\s*self\.\w+\)', r'actions=\[\("([^"{}]+)"', r'addTab\(\s*"([^"{}]+)"',
             r'setHeaderLabels\(\[([^\]]+)\]\)')
    SAME = {"✕", "OK", "Proxy", "Codec", "ID", "Format", "Video", "Audio", "Link", "Status", "System", "Downloads",
            "http://host:8080", "%(title)s", "simple-ytdlp"}

    def setUp(self):
        import importlib
        self.i18n = importlib.import_module("simple_ytdlp.i18n")
        self.de = importlib.import_module("simple_ytdlp.lang_de")
        self.addCleanup(self.i18n.set_language, "en")

    def source_texts(self):
        found = set()
        for path in (gs.ROOT / "simple_ytdlp" / "gui").glob("*.py"):
            code = path.read_text(encoding="utf-8")
            for pattern in self.CALLS:
                for hit in re.findall(pattern, code):
                    found.update(re.findall(r'"([^"]+)"', hit) if hit.lstrip().startswith('"') else [hit])
        return found

    def test_every_text_of_the_windows_has_a_german_version(self):
        texts = self.source_texts()
        self.assertGreater(len(texts), 150, "the scan found suspiciously little")
        texts = {t for t in texts if not t.endswith(" ")}          # (the first half of a text written in two parts)
        missing = sorted(t for t in texts if t not in self.de.TEXTS and t not in self.SAME)
        self.assertEqual(missing, [])

    def test_the_friendly_errors_and_fixed_words_are_translated(self):
        for _pattern, message in app.FRIENDLY_ERRORS:
            self.assertIn(message, self.de.TEXTS)
        for label in app.UI_QUALITY.values():
            self.assertTrue(label in self.de.TEXTS or label in ("MP3", "M4A (AAC)", "Opus"), label)
        for label in app.PRIMARY_ACTION.values():
            self.assertIn(label, self.de.TEXTS)

    def test_templates_keep_their_parts_and_patterns_are_valid(self):
        for english, german in self.de.TEXTS.items():
            self.assertEqual(sorted(re.findall(r"\{(\w+)\}", english)), sorted(re.findall(r"\{(\w+)\}", german)), english)
            self.assertEqual(english.count("\n"), german.count("\n"), english)
        for pattern, template in self.de.PATTERNS:
            groups = re.compile(pattern).groups
            self.assertTrue(all(int(n) <= groups for n in re.findall(r"\\(\d)", template)), pattern)

    def test_texts_come_out_in_the_chosen_language(self):
        tr = self.i18n.tr
        self.assertEqual(self.i18n.set_language("de"), "de")
        self.assertEqual(tr("Pause all"), "Alle pausieren")
        self.assertEqual(tr("Paused at {percent}%", percent=40), "Pausiert bei 40 %")
        self.assertEqual(tr("Added 3 links (1 already there)"), "3 Links hinzugefügt (1 schon vorhanden)")
        self.assertEqual(tr("Some video title"), "Some video title", "what is not in the table stays")
        self.assertEqual(tr("{n} unknown things", n=2), "2 unknown things")
        item = app.Item("https://x.test/v")
        item.status, item.pct = "paused", 40
        self.assertEqual(app.status_text(item), "Pausiert bei 40 %")
        item.status, item.error = "failed", "ERROR: This video is private"
        self.assertTrue(app.status_text(item).startswith("✗ Privates Video"))
        self.assertEqual(app.mode_label("video1080"), "Video · Bis 1080p")
        self.assertEqual(app.summary_options({"downloading": 1, "failed": 2})[0], "1 laden  ·  2 fehlgeschlagen")
        self.assertEqual(self.i18n.set_language("en"), "en")
        self.assertEqual(tr("Pause all"), "Pause all")
        self.assertEqual(app.status_text(item)[:15], "✗ Private video")

    def test_the_computers_language_is_used_unless_one_is_chosen(self):
        with mock.patch.dict("os.environ", {"LC_ALL": "", "LC_MESSAGES": "", "LANG": "de_DE.UTF-8"}):
            self.assertEqual(self.i18n.set_language("system"), "de")
        with mock.patch.dict("os.environ", {"LC_ALL": "", "LC_MESSAGES": "", "LANG": "fr_FR.UTF-8"}):
            self.assertEqual(self.i18n.set_language("system"), "en")
            self.assertEqual(self.i18n.set_language("de"), "de")


class GroupHelpers(unittest.TestCase):
    def test_folder_names_are_safe_everywhere(self):
        self.assertEqual(app.folder_name('A/B: "best" of? <2026>|*  ..'), "A B best of 2026")
        self.assertEqual(app.folder_name("..."), "Playlist")
        self.assertEqual(app.folder_name(""), "Playlist")
        self.assertEqual(len(app.folder_name("x" * 300)), 80)
        self.assertEqual(app.folder_name("Lo-Fi Mix 2026 - 日本語 🎧"), "Lo-Fi Mix 2026 - 日本語 🎧")

    def test_members_are_put_next_to_each_other_and_nothing_else_moves(self):
        def item(name, group=""):
            it = app.Item(f"https://x.test/watch?v={name}")
            it.title, it.group = name, group
            return it
        items = [item("a"), item("p1", "p"), item("b"), item("q1", "q"), item("p2", "p"), item("c"), item("q2", "q")]
        self.assertEqual([it.title for it in app.grouped_order(items)], ["a", "p1", "p2", "b", "q1", "q2", "c"])
        self.assertEqual(app.grouped_order([]), [])

    def test_what_a_header_says(self):
        members = []
        for n, status in enumerate(("done", "downloading", "queued", "queued", "failed")):
            it = app.Item(f"https://x.test/watch?v=m{n}")
            it.status, it.heights, it.sizes = status, [720], {"720": 100 << 20}
            members.append(it)
        self.assertEqual(app.group_summary(members), "1 of 5 done  ·  1 downloading  ·  1 failed  ·  about 200.0 MiB to go")
        self.assertEqual(app.group_action(members), "Pause")
        self.assertEqual(app.group_summary(members[2:4]), "2 videos  ·  about 200.0 MiB to go")
        self.assertEqual((app.group_action(members[2:4]), app.group_action(members[:1])), ("Download", ""))
        group = app.Group.from_dict(app.Group("p:1", "T", "subscription", True, False).to_dict())
        self.assertEqual((group.id, group.title, group.kind, group.collapsed, group.folder), ("p:1", "T", "subscription", True, False))
        self.assertIsNone(app.Group.from_dict({"title": "no id"}))
