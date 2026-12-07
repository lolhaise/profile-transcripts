"""Checks the transcripts tool: every video on a profile as text in one run from the profile's link, one file a video and one
file of them all. Cut from Yerk AI's tests/test_transcripts.py to the standalone shape. Offline: a fake yt-dlp put first on
PATH answers by its argv (the listing prints a placeholder profile, a video's -J its page, a caption run writes a WebVTT file,
and `-o -` writes a second of sound made by ffmpeg to its standard output), and a fake engine stands in for the paid pass, so
no key is real, nothing is sent and nothing is paid. A video with captions is read free, two with none are glued into one
chunk and heard once, each line goes back to its own video, nothing but text is left in the folder and a second run pays
nothing. A paced site's pulls (YouTube's) start apart, never more at once than its pace; the first bot check stops a run,
the rest left for the same command later, which pulls only those, and captions refused at it are never paid for as sound;
the closing line names the most common failure, never the first. The last test runs the command end to end with yt-dlp,
ffmpeg and the speech-to-text service all stood in."""
from __future__ import annotations

import json
import math
import os
import random
import shutil
import sys
import threading
import time
import urllib.request

import pytest

from profile_transcripts import transcripts, words
from profile_transcripts.__main__ import main

FFMPEG = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg is not installed")
PROFILE = "https://www.example.com/@placeholder.maker"
VIDEO = "https://www.example.com/@placeholder.maker/video/{n}"
FAKE = '''
import json, os, subprocess, sys
from pathlib import Path

here = Path(__file__).parent
knobs = json.loads((here / "knobs.json").read_text())
args = sys.argv[1:]
with (here / "runs.jsonl").open("a") as f:
    f.write(json.dumps({"cwd": os.getcwd(), "args": args, "env": sorted(os.environ)}) + "\\n")
if "--flat-playlist" in args:
    print(json.dumps(knobs.get("tabs", {}).get(args[-1], knobs["listing"])))
elif "-J" in args:
    vid = args[-1].rsplit("/", 1)[-1]
    if vid in knobs.get("said", {}):        # the site refuses the page: yt-dlp's last line, then exit 1
        print(knobs["said"][vid], file=sys.stderr)
        sys.exit(1)
    print(json.dumps({"id": vid, "title": "clip " + vid, "duration": 1, **knobs.get("pages", {}).get(vid, {})}))
elif "--write-subs" in args:
    out = args[args.index("-o") + 1]
    lang, ext = args[args.index("--sub-langs") + 1], args[args.index("--sub-format") + 1]
    vid = json.loads(Path(args[args.index("--load-info-json") + 1]).read_text())["id"]
    if vid in knobs.get("subs_said", {}):   # the site refuses the captions: no file, yt-dlp's last line, exit 1
        print(knobs["subs_said"][vid], file=sys.stderr)
        sys.exit(1)
    Path(f"{out}.{lang}.{ext}").write_text("WEBVTT\\n\\n00:00:00.500 --> 00:00:01.500\\na placeholder caption line\\n")
elif "-o" in args and args[args.index("-o") + 1] == "-":
    vid = json.loads(Path(args[args.index("--load-info-json") + 1]).read_text())["id"]
    if vid in knobs.get("pieces", []):      # a site served in pieces: yt-dlp keeps each in its working folder, reads it back, drops it
        Path("--Frag1").write_bytes(b"a piece of its sound")
        Path("--Frag1").unlink()
    wav = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"sine=f=440:d={knobs.get('long', {}).get(vid, 1)}", "-f", "wav", "pipe:1"],
                         capture_output=True).stdout
    sys.stdout.buffer.write(wav[:len(wav) // 2] if vid in knobs.get("cut", []) else wav)
    print("ERROR: placeholder connection reset" if vid in knobs.get("cut", []) else "", file=sys.stderr)
    sys.exit(1 if vid in knobs.get("cut", []) else 0)
'''


def fake_ytdlp(tmp_path, monkeypatch, n=3, captioned=("1",), **knobs):
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    exe = bin_ / "yt-dlp"
    exe.write_text(f"#!{sys.executable}\n{FAKE}")
    exe.chmod(0o755)
    entries = [{"_type": "url", "id": str(i), "url": VIDEO.format(n=i), "title": f"clip {i}", "duration": 1} for i in range(1, n + 1)]
    pages = {c: {"subtitles": {"eng-US": [{"ext": "vtt", "url": "https://captions.example.com/x.vtt"}]}} for c in captioned}
    (bin_ / "knobs.json").write_text(json.dumps({"listing": {"_type": "playlist", "id": "placeholder.maker", "title": "placeholder.maker",
                                                             "uploader_id": "placeholder.maker", "entries": entries}, "pages": pages, **knobs}))
    monkeypatch.setenv("PATH", f"{bin_}{os.pathsep}{os.environ['PATH']}")
    return bin_


def test_a_profile_lists_its_videos_and_a_reel_profile_or_one_video_is_said_with_the_way(tmp_path, monkeypatch):
    bin_ = fake_ytdlp(tmp_path, monkeypatch)
    got = transcripts.listing(PROFILE)
    assert got["ok"] and got["name"] == "example-placeholdermaker" and [v["id"] for v in got["videos"]] == ["1", "2", "3"]
    assert transcripts.listing(PROFILE, most=2)["videos"][-1]["id"] == "2"
    runs = (bin_ / "runs.jsonl").read_text().count("\n")
    shut = transcripts.listing("https://www.instagram.com/example-profile/")
    assert shut == {"ok": False, "error": words.TRANSCRIPTS_INSTAGRAM}
    assert (bin_ / "runs.jsonl").read_text().count("\n") == runs
    knobs = json.loads((bin_ / "knobs.json").read_text())
    (bin_ / "knobs.json").write_text(json.dumps({**knobs, "listing": {"_type": "video", "id": "1"}}))
    assert transcripts.listing(VIDEO.format(n=1)) == {"ok": False, "error": words.TRANSCRIPTS_ONE_VIDEO}


def test_captions_and_cues_read_as_lines():
    vtt = "WEBVTT\n\n1\n00:00:01.000 --> 00:00:02.500\n<c>hello</c> there\n\n00:01:00,000 --> 00:01:01,000\nagain\n"
    assert transcripts.cues(vtt) == [(1.0, 2.5, "hello there"), (60.0, 61.0, "again")]
    assert transcripts.track({"subtitles": {"eng-US": [{"ext": "vtt"}], "live_chat": [{"ext": "json"}]}}) == ("eng-US", "vtt")
    assert transcripts.track({"automatic_captions": {"en": [{"ext": "json3"}]}}) == ("en", "json3")
    assert transcripts.track({}) == ("", "")


def test_each_line_goes_back_to_its_own_video_by_its_middle():
    pieces = [("a", 0.0, 10.0), ("b", 12.0, 20.0)]
    segs = [{"start": 1, "end": 3, "text": "one"}, {"start": 5.5, "end": 6.5, "text": "two"}, {"start": 10.2, "end": 11.5, "text": "gap"}]
    assert transcripts.place(segs, pieces, 2.0) == {"a": [(2.0, 6.0, "one")], "b": [(0.0, 1.0, "two")]}


@FFMPEG
def test_a_profile_run_reads_captions_free_glues_the_rest_into_one_heard_chunk_and_keeps_only_text(tmp_path, monkeypatch):
    fake_ytdlp(tmp_path, monkeypatch)
    sent, rows = [], []

    def hear(name, secret, mp3, n):                 # the paid pass: a line in the middle of each glued second of sound
        sent.append(len(mp3))
        return [{"start": 0.2, "end": 0.8, "text": "first said"}, {"start": 2.4, "end": 3.0, "text": "second said"}]
    monkeypatch.setattr(transcripts, "hear", hear)
    monkeypatch.setenv("GROQ_API_KEY", "placeholder-key")
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    videos = transcripts.listing(PROFILE)["videos"]
    r = transcripts.run(PROFILE, videos, folder, lambda e, usd, note: rows.append((e, usd, note)))
    assert r["ok"] and (r["captions"], r["heard"], r["failed"], r["speed"]) == (1, 2, [], 1.0) and len(sent) == 1
    assert "a placeholder caption line" in (folder / "1.txt").read_text() and words.TRANSCRIPTS_CAPTIONS in (folder / "1.txt").read_text()
    assert "first said" in (folder / "2.txt").read_text() and "second said" in (folder / "3.txt").read_text()
    assert "second said" not in (folder / "2.txt").read_text()
    every = (folder / transcripts.ALL).read_text()
    assert every.index("clip 1") < every.index("clip 2") < every.index("clip 3") and "3 of 3" in every
    assert sorted(p.name for p in folder.iterdir()) == ["1.txt", "2.txt", "3.txt", transcripts.ALL]     # no video, no sound
    assert [e for e, _, _ in rows] == ["groq/whisper-large-v3-turbo"] and rows[0][1] > 0
    again = transcripts.run(PROFILE, videos, folder, lambda *a: rows.append(a))
    assert (again["before"], again["heard"], len(sent), len(rows)) == (3, 0, 1, 1)


SAID = {"1x": "the quick fox ran past the old mill", "holds": "the quick fox ran past the mill", "lost": "the quick fox ran by the mill"}


@FFMPEG
@pytest.mark.parametrize("says, speed", [({"2x": "holds"}, 2.0), ({"2x": "lost", "1.5x": "holds"}, 1.5), ({"2x": "fails", "1.5x": "holds"}, 1.5),
                                         ({"2x": "lost", "1.5x": "lost"}, 1.0), ({"2x": "fails", "1.5x": "fails"}, 1.0)])
def test_the_speed_check_keeps_its_paid_1x_reading_and_the_rest_go_at_the_fastest_speed_that_holds(tmp_path, monkeypatch, says, speed):
    fake_ytdlp(tmp_path, monkeypatch, captioned=())
    monkeypatch.setattr(transcripts, "CHUNK", 0.25)      # each one-second clip a chunk of its own: chunk 1 is the check
    monkeypatch.setattr(transcripts, "faster", lambda mp3, s, cwd: mp3 if s == 1 else f"{s:g}x|".encode() + mp3)
    sent, rows = [], []

    def hear(name, secret, mp3, n):                 # "lost" keeps 6 of the 8 words (80%, under HOLD), "holds" 7 of them (93%)
        at = next((x for x in ("2x", "1.5x") if mp3.startswith(f"{x}|".encode())), "1x")
        sent.append((n, at))
        if says.get(at) == "fails":
            raise transcripts.transcribe.Failed("HTTP 503 from the placeholder engine")
        return [{"start": 0.2, "end": 0.8, "text": SAID["1x"]}] if at == "1x" else [{"start": 0.1, "end": 0.4, "text": SAID[says[at]]}]
    monkeypatch.setattr(transcripts, "hear", hear)
    monkeypatch.setenv("GROQ_API_KEY", "placeholder-key")
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    videos = transcripts.listing(PROFILE)["videos"]
    r = transcripts.run(PROFILE, videos, folder, lambda e, usd, note: rows.append(note))
    tried, kept = list(says), f"{speed:g}x"              # 2x first; 1.5x only when 2x does not hold
    assert r["ok"] and (r["heard"], r["failed"], r["speed"]) == (3, [], speed)
    assert sent[:1 + len(tried)] == [(1, "1x"), *((1, x) for x in tried)] and sorted(sent[1 + len(tried):]) == [(2, kept), (3, kept)]
    assert all(SAID[says.get(kept, "1x")] in (folder / f"{n}.txt").read_text() for n in ("2", "3"))
    assert all(f"at {kept} speed" in (folder / f"{n}.txt").read_text() for n in ("2", "3"))
    assert SAID["1x"] in (folder / "1.txt").read_text() and "at 1x speed" in (folder / "1.txt").read_text()
    assert sorted(p.name for p in folder.iterdir()) == ["1.txt", "2.txt", "3.txt", transcripts.ALL]
    paid = ["transcripts chunk 1 at 1x"] + [f"transcripts chunk 1 at {x}" for x in tried if says[x] != "fails"]
    assert rows[:len(paid)] == paid and sorted(rows[len(paid):]) == [f"transcripts chunk {n} at {kept}" for n in (2, 3)]
    assert r["check"] == ", then ".join(f"the first chunk's {x} check was not heard (HTTP 503 from the placeholder engine)" if says[x] == "fails"
                                        else f"the first chunk heard at 1x and {x} shared {dict(holds=93, lost=80)[says[x]]}% of its words" for x in tried)


def test_a_stopped_run_ends_with_nothing_more_pulled(tmp_path, monkeypatch):
    bin_ = fake_ytdlp(tmp_path, monkeypatch)
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    videos = transcripts.listing(PROFILE)["videos"]
    runs, stop = (bin_ / "runs.jsonl").read_text().count("\n"), threading.Event()
    stop.set()
    r = transcripts.run(PROFILE, videos, folder, lambda *a: None, stop)
    assert r["ok"] and [why for _, why in r["failed"]] == [words.TRANSCRIPTS_STOPPED] * 3 and (r["captions"], r["heard"]) == (0, 0)
    assert (bin_ / "runs.jsonl").read_text().count("\n") == runs and "0 of 3" in (folder / transcripts.ALL).read_text()


def calls(bin_):
    """Each run of the fake yt-dlp as (its working folder, its argv), in the order they began."""
    return [(r["cwd"], r["args"]) for r in map(json.loads, (bin_ / "runs.jsonl").read_text().splitlines())]


@FFMPEG
def test_a_video_whose_sound_comes_in_pieces_fails_in_words_with_nothing_written_and_each_pull_has_a_folder_of_its_own(tmp_path, monkeypatch):
    bin_ = fake_ytdlp(tmp_path, monkeypatch, captioned=(), pieces=["2"])
    home = tmp_path / "home"                        # the command's own working folder: no program of the run may write in it
    home.mkdir()
    monkeypatch.chdir(home)
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    sent, left = [], []

    def hear(name, secret, mp3, n):                 # heard once every pull has ended: the run's own folder holds none of theirs
        sent.append(n)
        left.extend(str(p) for p in folder.glob(".transcripts-*/*"))
        return [{"start": 0.2, "end": 0.8, "text": "first said"}, {"start": 2.4, "end": 3.0, "text": "second said"}]
    monkeypatch.setattr(transcripts, "hear", hear)
    monkeypatch.setenv("GROQ_API_KEY", "placeholder-key")
    videos = transcripts.listing(PROFILE)["videos"]
    r = transcripts.run(PROFILE, videos, folder, lambda *a: None)
    assert r["failed"] == [(VIDEO.format(n=2), words.TRANSCRIPTS_PIECES)] and (r["heard"], sent, left) == (2, [1], [])
    assert "first said" in (folder / "1.txt").read_text() and "second said" in (folder / "3.txt").read_text()
    assert not list(tmp_path.rglob("--Frag1")) and not list(home.iterdir())
    assert sorted(p.name for p in folder.iterdir()) == ["1.txt", "3.txt", transcripts.ALL]
    page = {args[-1]: cwd for cwd, args in calls(bin_) if "-J" in args and "--flat-playlist" not in args}
    heard = {cwd: args[args.index("--load-info-json") + 1] for cwd, args in calls(bin_) if "--load-info-json" in args}
    assert len(set(page.values())) == 3 and all(os.path.dirname(c).startswith(str(folder / ".transcripts-")) for c in page.values())
    assert sorted(heard) == sorted(os.path.join(c, "sound") for c in page.values())
    assert all(os.path.dirname(info) == os.path.dirname(cwd) for cwd, info in heard.items())
    for _, args in calls(bin_):
        if "--load-info-json" in args and "-o" in args:
            at = args.index("--downloader")
            assert args[at:at + 4] == ["--downloader", "m3u8,dash:ffmpeg", "--downloader-args", "ffmpeg_o:-movflags +frag_keyframe+empty_moov"]


@FFMPEG
def test_no_program_of_the_module_starts_without_a_working_folder_of_its_own(tmp_path, monkeypatch):
    fake_ytdlp(tmp_path, monkeypatch, captioned=("1",))
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.chdir(home)
    monkeypatch.setattr(transcripts, "CHUNK", 0.25)      # each clip a chunk of its own: the check runs, so ffmpeg plays one faster
    monkeypatch.setattr(transcripts, "hear", lambda name, secret, mp3, n: [{"start": 0.2, "end": 0.8, "text": "the same words said"}])
    real, started = transcripts.subprocess.Popen, []

    def popen(argv, *a, **k):
        started.append((" ".join(map(str, argv)), k.get("cwd")))
        return real(argv, *a, **k)
    monkeypatch.setattr(transcripts.subprocess, "Popen", popen)
    transcripts.pause.cache_clear()                     # the silence made in this run, not kept from an earlier one
    monkeypatch.setenv("GROQ_API_KEY", "placeholder-key")
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    r = transcripts.run(PROFILE, transcripts.listing(PROFILE)["videos"], folder, lambda *a: None)
    assert r["ok"] and (r["captions"], r["heard"], r["failed"]) == (1, 2, [])
    sites = {"--flat-playlist": "listing", "--no-playlist": "page", "--write-subs": "captions", "-o - --no-part": "sound",
             "pipe:0 -vn": "its ffmpeg", "anullsrc": "silence", "atempo": "faster"}
    seen = {site for argv, _ in started for flag, site in sites.items() if flag in argv}
    own = [(home / str(cwd)).resolve() for _, cwd in started if cwd is not None]     # the run's, a pull's, the listing's or the silence's
    tops = (folder.resolve(), transcripts.Path(transcripts.tempfile.gettempdir()).resolve())
    assert seen == set(sites.values()) and len(own) == len(started) and all(
        any(p.name.startswith(".transcripts-") and p.parent in tops for p in (c, *c.parents)) for c in own)


def test_only_a_web_address_reaches_yt_dlp_and_always_after_a_double_dash(tmp_path, monkeypatch):
    tab = "https://www.example.com/@placeholder/{}"
    bad = [{"_type": "url", "ie_key": "YoutubeTab"}, {"_type": "url", "ie_key": "YoutubeTab", "url": None},
           {"_type": "url", "ie_key": "YoutubeTab", "url": "--exec=placeholder"}]
    good = [{"_type": "url", "ie_key": "YoutubeTab", "url": tab.format(t)} for t in ("videos", "shorts")]
    tabs = {tab.format(t): {"_type": "playlist", "entries": [{"_type": "url", "id": f"{t}1", "url": VIDEO.format(n=f"{t}1")}]}
            for t in ("videos", "shorts")}
    bin_ = fake_ytdlp(tmp_path, monkeypatch, tabs=tabs)
    knobs = json.loads((bin_ / "knobs.json").read_text())
    (bin_ / "knobs.json").write_text(json.dumps({**knobs, "listing": {**knobs["listing"], "entries": [*bad, *good]}}))
    got = transcripts.listing(PROFILE)
    assert got["ok"] and [v["id"] for v in got["videos"]] == ["videos1", "shorts1"]     # each tab listed in turn, the others skipped
    assert [args[-2:] for _, args in calls(bin_)] == [["--", PROFILE], ["--", tab.format("videos")], ["--", tab.format("shorts")]]
    assert not any(a in ("None", "--exec=placeholder") for _, args in calls(bin_) for a in args)
    one = [{"id": "7", "url": VIDEO.format(n=7), "title": "", "seconds": None}]
    folder = transcripts.folder_for(tmp_path / "out", "links-placeholder")
    transcripts.run(PROFILE, one, folder, lambda *a: None)
    assert calls(bin_)[-1][1][-2:] == ["--", VIDEO.format(n=7)] and calls(bin_)[-1][1][0] == "-J"


@FFMPEG
@pytest.mark.parametrize("lengths", [[30.0], [15.0] * 5, [None], [15.0] * 200])
def test_the_estimate_counts_each_glued_gap_the_least_billed_and_the_check(tmp_path, lengths):
    videos = [{"id": str(i), "url": VIDEO.format(n=i), "title": "", "seconds": s} for i, s in enumerate(lengths)]
    price, least = transcripts.transcribe.PASSES["groq"][2], transcripts.transcribe.PASSES["groq"][3]
    glued = (transcripts.OVER + len(transcripts.silence(transcripts.GAP, tmp_path))) / transcripts.BYTES * len(lengths)   # as run glues
    sound = sum(s or transcripts.GUESS for s in lengths) + glued      # each clip, its mp3's most past its length, the silence after it
    full = transcripts.CHUNK * transcripts.SPEEDS[0] + max(s or transcripts.GUESS for s in lengths) + glued
    check = min(sound, full) * (1 / 2 + 1 / 1.5)     # the check's chunk at 2x and 1.5x: all of a short run, else what fills a chunk
    assert transcripts.estimate(videos, "groq") == pytest.approx((sound + least + check) * price)
    assert transcripts.estimate(videos, "") == 0.0


@FFMPEG
def test_a_pull_cut_short_fails_its_video_alone_and_its_neighbours_are_heard(tmp_path, monkeypatch):
    fake_ytdlp(tmp_path, monkeypatch, captioned=(), cut=["2"])
    sent = []
    monkeypatch.setattr(transcripts, "hear", lambda name, secret, mp3, n: sent.append(n) or [
        {"start": 0.2, "end": 0.8, "text": "first said"}, {"start": 2.4, "end": 3.0, "text": "second said"}])
    monkeypatch.setenv("GROQ_API_KEY", "placeholder-key")
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    r = transcripts.run(PROFILE, transcripts.listing(PROFILE)["videos"], folder, lambda *a: None)
    assert r["failed"] == [(VIDEO.format(n=2), "placeholder connection reset")] and (r["heard"], sent) == (2, [1])
    assert "first said" in (folder / "1.txt").read_text() and "second said" in (folder / "3.txt").read_text()
    assert sorted(p.name for p in folder.iterdir()) == ["1.txt", "3.txt", transcripts.ALL]


@FFMPEG
def test_a_run_stops_hearing_before_a_request_would_book_past_the_line_it_was_let_through(tmp_path, monkeypatch):
    fake_ytdlp(tmp_path, monkeypatch, captioned=())
    monkeypatch.setattr(transcripts, "CHUNK", 0.25)      # each one-second clip a chunk of its own, each request billed its least
    monkeypatch.setitem(transcripts.transcribe.PASSES, "groq", (*transcripts.transcribe.PASSES["groq"][:2], 0.06, 10))   # US$0.60 each
    sent, rows = [], []
    monkeypatch.setattr(transcripts, "hear", lambda name, secret, mp3, n: sent.append(n) or [{"start": 0.2, "end": 0.8, "text": "said"}])
    monkeypatch.setenv("GROQ_API_KEY", "placeholder-key")
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    r = transcripts.run(PROFILE, transcripts.listing(PROFILE)["videos"], folder,
                        lambda e, usd, note: rows.append((usd, note)), None, transcripts.transcribe.GATE_USD)
    line = words.TRANSCRIPTS_AT_LINE
    assert (r["heard"], sent, rows, r["usd"]) == (1, [1], [(pytest.approx(0.6), "transcripts chunk 1 at 1x")], 0.6)
    assert sorted(r["failed"]) == [(VIDEO.format(n=2), line), (VIDEO.format(n=3), line)] and line in r["check"]
    assert sorted(p.name for p in folder.iterdir()) == ["1.txt", transcripts.ALL]


@FFMPEG
def test_a_slower_check_that_would_pass_the_line_is_not_heard_and_neither_is_any_chunk_after_it(tmp_path, monkeypatch):
    fake_ytdlp(tmp_path, monkeypatch, captioned=())
    monkeypatch.setattr(transcripts, "CHUNK", 0.25)      # three one-clip chunks, chunk 1 the check, US$0.60 a request
    monkeypatch.setitem(transcripts.transcribe.PASSES, "groq", (*transcripts.transcribe.PASSES["groq"][:2], 0.06, 10))
    monkeypatch.setattr(transcripts, "faster", lambda mp3, s, cwd: mp3 if s == 1 else f"{s:g}x|".encode() + mp3)
    sent = []

    def hear(name, secret, mp3, n):                 # 2x keeps under HOLD of the words, so 1.5x is next
        sent.append((n, next((x for x in ("2x", "1.5x") if mp3.startswith(f"{x}|".encode())), "1x")))
        return [{"start": 0.1, "end": 0.4, "text": SAID["lost" if sent[-1][1] == "2x" else "1x"]}]
    monkeypatch.setattr(transcripts, "hear", hear)
    monkeypatch.setenv("GROQ_API_KEY", "placeholder-key")
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    r = transcripts.run(PROFILE, transcripts.listing(PROFILE)["videos"], folder, lambda *a: None, None, 1.5)
    assert (sent, r["heard"], r["speed"], r["usd"]) == ([(1, "1x"), (1, "2x")], 1, 1.0, pytest.approx(1.2))     # 1x and 2x only
    assert r["check"].endswith(f", then the first chunk's 1.5x check was not heard ({words.TRANSCRIPTS_AT_LINE})")
    assert [why for _, why in r["failed"]] == [words.TRANSCRIPTS_AT_LINE] * 2


@FFMPEG
def test_a_2x_check_refused_at_the_line_is_the_whole_check_line_and_no_slower_check_is_tried(tmp_path, monkeypatch):
    fake_ytdlp(tmp_path, monkeypatch, captioned=())
    monkeypatch.setattr(transcripts, "CHUNK", 0.25)      # three one-clip chunks, chunk 1 the check, US$0.60 a request
    monkeypatch.setitem(transcripts.transcribe.PASSES, "groq", (*transcripts.transcribe.PASSES["groq"][:2], 0.06, 10))
    sent = []
    monkeypatch.setattr(transcripts, "hear", lambda name, secret, mp3, n: sent.append(n) or [{"start": 0.2, "end": 0.8, "text": "said"}])
    monkeypatch.setenv("GROQ_API_KEY", "placeholder-key")
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    r = transcripts.run(PROFILE, transcripts.listing(PROFILE)["videos"], folder, lambda *a: None, None, 1.0)
    assert (sent, r["heard"], r["speed"], r["usd"]) == ([1], 1, 1.0, pytest.approx(0.6))     # 1x alone: 2x would book US$1.20
    assert r["check"] == words.TRANSCRIPTS_CHECK_FAILED.format(speed="2", why=words.TRANSCRIPTS_AT_LINE)     # no 1.5x clause after it


@FFMPEG
def test_the_silence_glued_between_two_clips_is_a_second_and_more_than_half_of_one_as_heard_at_the_fastest_speed():
    transcripts.pause.cache_clear()
    gap = len(transcripts.pause()) / transcripts.BYTES     # whole mp3 frames: 1.08 s, where 2 s of it were 2.088 s
    assert 1.0 <= gap < 1.1 and gap / max(transcripts.SPEEDS) > 0.5


@FFMPEG
def test_a_chunk_is_full_at_the_fastest_speeds_length_never_the_slowest(tmp_path, monkeypatch):
    fake_ytdlp(tmp_path, monkeypatch, captioned=())
    monkeypatch.setattr(transcripts, "CHUNK", 1.25)      # full at 10,000 bytes at 2x, three one-second clips; two fill 1.5x's 7,500
    sent = []
    monkeypatch.setattr(transcripts, "hear", lambda name, secret, mp3, n: sent.append(n) or [{"start": 0.2, "end": 0.8, "text": "said"}])
    monkeypatch.setenv("GROQ_API_KEY", "placeholder-key")
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    r = transcripts.run(PROFILE, transcripts.listing(PROFILE)["videos"], folder, lambda *a: None)
    assert (sent, r["heard"], r["speed"]) == ([1, 1], 3, 2.0)       # one chunk of all three, heard at 1x and at 2x: no chunk 2


@FFMPEG
@pytest.mark.parametrize("seconds, failed, chunks", [(5, ["2"], [1]), (3, [], [1, 1, 2, 3])])
def test_one_long_clip_never_takes_its_neighbours_down(tmp_path, monkeypatch, seconds, failed, chunks):
    fake_ytdlp(tmp_path, monkeypatch, captioned=(), long={"2": seconds})
    monkeypatch.setattr(transcripts, "CARRY", 20_000)    # a one-second clip and its gap twice fit, five seconds alone do not
    sent = []
    monkeypatch.setattr(transcripts, "hear", lambda name, secret, mp3, n: sent.append(n) or [{"start": 0.2, "end": 0.8, "text": "said"}])
    monkeypatch.setenv("GROQ_API_KEY", "placeholder-key")
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    r = transcripts.run(PROFILE, transcripts.listing(PROFILE)["videos"], folder, lambda *a: None)
    big = "its sound alone is more than one request to the engine may carry (past 0.02 MB), so it was not heard"     # at 20,000
    assert r["failed"] == [(VIDEO.format(n=n), big) for n in failed] and r["heard"] == 3 - len(failed) and sorted(sent) == chunks


@FFMPEG
@pytest.mark.parametrize("fails, line, heard, usd", [(False, 1.0, 1, 0.6), (True, 2.0, 3, 1.8)])
def test_a_request_not_heard_gives_back_the_dollars_it_held_against_the_line(tmp_path, monkeypatch, fails, line, heard, usd):
    fake_ytdlp(tmp_path, monkeypatch, captioned=())
    monkeypatch.setattr(transcripts, "CHUNK", 0.25)      # three one-clip chunks, chunk 1 the check, US$0.60 a request
    monkeypatch.setitem(transcripts.transcribe.PASSES, "groq", (*transcripts.transcribe.PASSES["groq"][:2], 0.06, 10))
    monkeypatch.setattr(transcripts, "faster", lambda mp3, s, cwd: mp3 if s == 1 else b"FAST" + mp3)

    def hear(name, secret, mp3, n):                 # chunk 1's 1x reading, or its 2x check, is not heard
        if n == 1 and mp3.startswith(b"FAST") == fails:
            raise transcripts.transcribe.Failed("HTTP 503 from the placeholder engine")
        return [{"start": 0.1, "end": 0.4, "text": "the same words said"}]
    monkeypatch.setattr(transcripts, "hear", hear)
    monkeypatch.setenv("GROQ_API_KEY", "placeholder-key")
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    r = transcripts.run(PROFILE, transcripts.listing(PROFILE)["videos"], folder, lambda *a: None, None, line)
    assert (r["heard"], r["usd"]) == (heard, usd) and ("placeholder engine" in r["check"]) == fails


# The wall: the tool's one pass had two engines, Groq's whisper-large-v3-turbo at US$0.04 an hour and OpenAI's whisper-1,
# and no entry for a host selling Groq's same model for less, so a run asked for a cheaper engine had none to pick.
def test_deepinfra_hears_a_chunk_on_its_openai_compatible_endpoint_and_its_answer_reads_as_groqs_does(monkeypatch):
    sent = []
    said = {"text": "A placeholder line. Thank you.", "segments": [{"id": 0, "start": 0.0, "end": 2.5, "text": " A placeholder line."},
            {"id": 1, "start": 2.5, "end": 4.0, "text": " Thank you.", "no_speech_prob": 0.95, "avg_logprob": -1.2}]}
    monkeypatch.setattr(transcripts.transcribe, "send", lambda url, model, secret, edge, body, timeout: sent.append((url, model, secret, body)) or said)
    got = transcripts.hear("deepinfra", "placeholder-deepinfra-key", b"\xff\xf3 a placeholder mp3", 7)
    assert got == [{"start": 0.0, "end": 2.5, "text": "A placeholder line."}]      # a segment with no marks kept, a near-silent one dropped
    [(url, model, secret, body)] = sent
    assert (url, model, secret) == ("https://api.deepinfra.com/v1/openai/audio/transcriptions", "openai/whisper-large-v3-turbo", "placeholder-deepinfra-key")
    assert all(f'name="{k}"\r\n\r\n{v}\r\n'.encode() in body for k, v in (("model", model), ("response_format", "verbose_json"), ("language", "en")))
    assert b'filename="chunk-0007.mp3"' in body and b"\xff\xf3 a placeholder mp3" in body


@FFMPEG
def test_with_a_deepinfra_key_beside_groqs_the_run_hears_on_deepinfra_and_books_its_price(tmp_path, monkeypatch):
    fake_ytdlp(tmp_path, monkeypatch, captioned=())
    heard, rows = [], []
    monkeypatch.setattr(transcripts, "hear", lambda name, secret, mp3, n: heard.append((name, secret, len(mp3))) or [
        {"start": 0.2, "end": 0.8, "text": "a placeholder line"}])
    for e in ("deepinfra", "groq"):
        monkeypatch.setenv(f"{e.upper()}_API_KEY", f"placeholder-{e}-key")
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    r = transcripts.run(PROFILE, transcripts.listing(PROFILE)["videos"], folder, lambda e, usd, note: rows.append((e, usd)))
    [(name, secret, size)] = heard                       # three one-second clips glued into one chunk, heard once
    assert (r["ok"], r["engine"], r["heard"], name, secret) == (True, "deepinfra", 3, "deepinfra", "placeholder-deepinfra-key")
    price, groq = transcripts.transcribe.PASSES["deepinfra"][2], transcripts.transcribe.PASSES["groq"]
    assert rows == [("deepinfra/openai/whisper-large-v3-turbo", pytest.approx(size / transcripts.BYTES * price))]
    assert r["usd"] == round(rows[0][1], 4) and rows[0][1] < max(size / transcripts.BYTES, groq[3]) * groq[2] / 3


# Where the parts meet: the speed check on DeepInfra, and on a paced run.
@FFMPEG
def test_the_speed_checks_every_request_goes_to_deepinfra_booked_at_its_price_and_the_estimate_is_never_under_it(tmp_path, monkeypatch):
    fake_ytdlp(tmp_path, monkeypatch, captioned=())
    monkeypatch.setattr(transcripts, "CHUNK", 0.25)      # each one-second clip a chunk of its own: chunk 1 is the check
    monkeypatch.setattr(transcripts, "faster", lambda mp3, s, cwd: mp3 if s == 1 else f"{s:g}x|".encode() + mp3)
    sent, rows = [], []

    def hear(name, secret, mp3, n):                 # 2x keeps 80% of the words, under HOLD, so 1.5x is heard too and holds (93%)
        at = next((x for x in ("2x", "1.5x") if mp3.startswith(f"{x}|".encode())), "1x")
        sent.append((n, at, name, secret, len(mp3) - (0 if at == "1x" else len(at) + 1)))     # the glued chunk's bytes, as held
        return [{"start": 0.2, "end": 0.8, "text": SAID[{"1x": "1x", "2x": "lost", "1.5x": "holds"}[at]]}]
    monkeypatch.setattr(transcripts, "hear", hear)
    for e in ("deepinfra", "groq"):
        monkeypatch.setenv(f"{e.upper()}_API_KEY", f"placeholder-{e}-key")
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    videos = transcripts.listing(PROFILE)["videos"]
    r = transcripts.run(PROFILE, videos, folder, lambda e, usd, note: rows.append((note, e, usd)))
    price = transcripts.transcribe.PASSES["deepinfra"][2]
    assert (r["engine"], r["speed"], {(name, secret) for _, _, name, secret, _ in sent}) == ("deepinfra", 1.5, {("deepinfra", "placeholder-deepinfra-key")})
    assert [(n, at) for n, at, *_ in sent[:3]] == [(1, "1x"), (1, "2x"), (1, "1.5x")] and sorted((n, at) for n, at, *_ in sent[3:]) == [(2, "1.5x"), (3, "1.5x")]
    assert sorted(rows) == sorted((f"transcripts chunk {n} at {at}", "deepinfra/openai/whisper-large-v3-turbo",
                                   pytest.approx(size / transcripts.BYTES / float(at[:-1]) * price)) for n, at, _, _, size in sent)
    assert 0 < sum(usd for *_, usd in rows) <= transcripts.estimate(videos, "deepinfra")


@FFMPEG
def test_a_paced_run_hears_the_whole_check_first_and_a_wall_after_it_keeps_the_speed_it_chose(tmp_path, monkeypatch):
    fake_ytdlp(tmp_path, monkeypatch, n=0, captioned=(), long={"1": 3}, said={"3": "ERROR: [youtube] 3: Sign in to confirm you're not a bot."})
    monkeypatch.setattr(transcripts, "PULLS", 1)
    monkeypatch.setattr(transcripts, "PACED", {"youtu": transcripts.Pace(1, 0.0)})     # YouTube's pace, without its 15 s
    monkeypatch.setattr(transcripts, "CHUNK", 1.0)       # 8,000 bytes at 2x: video 1's 3 s fill chunk 1 alone, video 2's 1 s is heard after the wall
    monkeypatch.setattr(transcripts, "faster", lambda mp3, s, cwd: mp3 if s == 1 else f"{s:g}x|".encode() + mp3)
    sent = []

    def hear(name, secret, mp3, n):                 # 2x keeps 80% of the words, under HOLD, so 1.5x is heard too and holds (93%)
        at = next((x for x in ("2x", "1.5x") if mp3.startswith(f"{x}|".encode())), "1x")
        sent.append((n, at)) or time.sleep(1.0 if at == "2x" else 0.0)     # a slow check: every pull after it is in first
        return [{"start": 0.2, "end": 0.8, "text": SAID[{"1x": "1x", "2x": "lost", "1.5x": "holds"}[at]]}]
    monkeypatch.setattr(transcripts, "hear", hear)
    monkeypatch.setenv("GROQ_API_KEY", "placeholder-key")
    tube = [{"id": str(n), "url": f"https://youtu.be/{n}", "title": "", "seconds": 1.0} for n in range(1, 5)]
    folder = transcripts.folder_for(tmp_path / "out", "youtube-placeholder")
    r = transcripts.run("https://www.youtube.com/playlist?list=EXAMPLE", tube, folder, lambda *a: None, None, float("inf"))
    assert sent == [(1, "1x"), (1, "2x"), (1, "1.5x"), (2, "1.5x")]      # the check whole before chunk 2, which goes at what it chose
    assert (r["heard"], r["failed"], r["left"], r["speed"]) == (2, [], 2, 1.5)
    assert r["wall"] == "Sign in to confirm you're not a bot."
    assert r["check"] == words.TRANSCRIPTS_CHECK_THEN.join(words.TRANSCRIPTS_CHECK.format(speed=x, share=s) for x, s in (("2", 80), ("1.5", 93)))
    assert "at 1.5x speed" in (folder / "2.txt").read_text() and sorted(p.name for p in folder.iterdir()) == ["1.txt", "2.txt", transcripts.ALL]


class Sized(bytes):
    """A clip's mp3 that holds one byte and says it is `n` long: run counts, glues and books a clip by its length alone, so a
    list of hundreds of long clips runs through the real run in memory a few bytes deep."""
    n = 0

    def __len__(self) -> int:
        return self.n


def sized(n):
    clip = Sized(b"\xff")
    clip.n = n
    return clip


def mp3_bytes(seconds):
    """The most the module's ffmpeg writes for `seconds` of sound, by the frames measured: the encoder's 1,105 samples first,
    whole 144-byte frames of 576 samples at 16 kHz, and one frame more, as an AAC source gives."""
    return 144 * (math.ceil((16000 * seconds + 1105) / 576) + 1)


def booked(tmp_path, monkeypatch, engine, videos, clips, sent=None, runs=None):
    """What the module's real run books on `engine`, its pulls stood in (each page answered, each sound `clips[id]`) and the
    stand-in engine saying other words at 2x and 1.5x, so the run stays at 1x, the most it books; each request's mp3 length in `sent`."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(transcripts, "run_quiet", lambda argv, timeout, cwd: (0, json.dumps({"id": argv[-1].rsplit("/", 1)[-1], "title": "c"}), ""))
    monkeypatch.setattr(transcripts, "sound", lambda exe, info: clips[json.loads(info.read_text())["id"]])
    monkeypatch.setattr(transcripts, "faster", lambda mp3, s, cwd: mp3 if s == 1 else b"FAST" + mp3)
    monkeypatch.setattr(transcripts, "hear", lambda name, secret, mp3, n: (sent if sent is not None else []).append(len(mp3)) or [
        {"start": 0.1, "end": 0.4, "text": "other words entirely" if mp3.startswith(b"FAST") else "the same words said"}])
    rows: list[float] = []
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    r = transcripts.run(PROFILE, videos, folder, lambda e, usd, note: rows.append(usd), None, math.inf,
                       {f"{engine.upper()}_API_KEY": "placeholder-key"})
    assert r["ok"] and r["engine"] == engine and r["speed"] == 1.0
    (runs if runs is not None else []).append(r)
    return sum(rows)


@FFMPEG
@pytest.mark.parametrize("engine", ["deepinfra", "groq", "openai"])
def test_the_estimate_is_never_under_what_the_run_books_when_the_first_chunk_holds_nearly_every_clip(tmp_path, monkeypatch, engine):
    bin_ = fake_ytdlp(tmp_path, monkeypatch, n=0, long={"t": 5.695})
    (pull := tmp_path / "pull").mkdir()
    (pull / "info.json").write_text(json.dumps({"id": "t"}))
    clip = transcripts.sound(str(bin_ / "yt-dlp"), pull / "info.json")       # 5.695 s through the module's own ffmpeg
    videos = [{"id": str(i), "url": VIDEO.format(n=i), "title": "", "seconds": 5.695} for i in range(295)]
    run = booked(tmp_path / "run", monkeypatch, engine, videos, {v["id"]: clip for v in videos})
    assert len(clip) > 5.695 * transcripts.BYTES and 0 < run <= transcripts.estimate(videos, engine)


@FFMPEG
def test_no_list_with_lengths_books_more_than_its_estimate(tmp_path, monkeypatch):
    fake_ytdlp(tmp_path, monkeypatch, n=0)
    rng = random.Random(149)
    for i in range(200):
        if i % 20 < 2:                                   # the tight road: a first chunk of nearly every clip, the check heard on it
            n = rng.randint(150, 300)
            lengths = [round((1680 + rng.uniform(0, 12)) / n, 3)] * n
        else:                                            # 1 to 300 clips of 1 s to 2 h, as many short as long
            lengths = [round(math.exp(rng.uniform(0, math.log(7200))), 3) for _ in range(round(math.exp(rng.uniform(0, math.log(300)))))]
        videos = [{"id": str(k), "url": VIDEO.format(n=k), "title": "", "seconds": s} for k, s in enumerate(lengths)]
        engine = ("groq", "openai")[i % 2]
        run = booked(tmp_path / str(i), monkeypatch, engine, videos, {v["id"]: sized(mp3_bytes(v["seconds"])) for v in videos})
        assert run <= transcripts.estimate(videos, engine), (i, engine, len(lengths), lengths[:3])


@FFMPEG
def test_a_chunk_of_the_smallest_real_clips_never_makes_a_request_larger_than_carry(tmp_path, monkeypatch):
    fake_ytdlp(tmp_path, monkeypatch, n=0)
    least = transcripts.silence(0.01, tmp_path)         # the shortest sound ffmpeg writes: three frames
    monkeypatch.setattr(transcripts, "CARRY", 10 * (len(least) + transcripts.GAP * transcripts.BYTES))   # ten, were a gap GAP's bytes
    videos = [{"id": str(k), "url": VIDEO.format(n=k), "title": "", "seconds": 0.01} for k in range(30)]
    sent: list[int] = []
    booked(tmp_path / "run", monkeypatch, "groq", videos, {v["id"]: least for v in videos}, sent)
    assert len(sent) == 6 and max(sent) <= transcripts.CARRY      # chunks of 9, 9, 9 and 3, the first at 1x, 2x and 1.5x


def test_carry_is_the_engines_cap_less_the_room_kept_for_the_requests_form(monkeypatch):
    bodies: list[bytes] = []
    monkeypatch.setattr(transcripts.transcribe, "send", lambda url, model, secret, edge, body, timeout: bodies.append(body) or {})
    for name in ("groq", "openai"):
        transcripts.hear(name, "placeholder", bytes(transcripts.CARRY), 9999)     # the most one chunk may glue
    cap = 25_000_000                                     # both engines' upload cap (transcribe.CHUNK's note)
    assert transcripts.CARRY == cap - 1_000_000 and all(transcripts.CARRY < len(b) <= cap for b in bodies) and len(bodies) == 2



@FFMPEG
def test_a_clip_past_carry_less_the_silence_after_it_fails_alone_said_at_that_size(tmp_path, monkeypatch):
    fake_ytdlp(tmp_path, monkeypatch, n=0)
    most = transcripts.CARRY - len(transcripts.pause())      # the longest clip one request carries with its silence
    videos = [{"id": str(k), "url": VIDEO.format(n=k), "title": "", "seconds": 1.0} for k in range(2)]
    runs: list[dict] = []
    booked(tmp_path / "run", monkeypatch, "groq", videos, {"0": sized(most), "1": sized(most + 1)}, None, runs)
    line = "its sound alone is more than one request to the engine may carry (past 24.00 MB), so it was not heard"
    assert (runs[0]["heard"], runs[0]["failed"]) == (1, [(VIDEO.format(n=1), line)])


@FFMPEG
def test_once_a_request_is_refused_at_the_line_no_later_smaller_one_of_the_run_is_heard(tmp_path, monkeypatch):
    fake_ytdlp(tmp_path, monkeypatch, captioned=(), long={"1": 5})
    monkeypatch.setattr(transcripts, "CHUNK", 0.25)      # each clip a chunk of its own: 6.156 s, its check 3.078 s, then 2.16 s each
    monkeypatch.setitem(transcripts.transcribe.PASSES, "openai", (*transcripts.transcribe.PASSES["openai"][:2], 0.1, 0))   # US$0.10 a second
    sent = []
    monkeypatch.setattr(transcripts, "hear", lambda name, secret, mp3, n: sent.append(n) or [{"start": 0.2, "end": 0.8, "text": "said"}])
    monkeypatch.setenv("OPENAI_API_KEY", "placeholder-key")
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    line = 0.1 * (6.156 + 2.6)                           # the check would pass it, the next chunk alone would not
    r = transcripts.run(PROFILE, transcripts.listing(PROFILE)["videos"], folder, lambda *a: None, None, line)
    assert (sent, r["heard"], [why for _, why in r["failed"]]) == ([1], 1, [words.TRANSCRIPTS_AT_LINE] * 2)


def test_a_paced_sites_pulls_start_apart_never_more_at_once_than_its_pace_and_a_stop_ends_the_wait(monkeypatch):
    monkeypatch.setattr(transcripts, "TICK", 0.05)

    class Seen(transcripts.Pace):                   # each turn's start read where the pace sets it, under its own lock
        @property
        def last(self) -> float:
            return self.at

        @last.setter
        def last(self, at: float) -> None:
            self.at = at
            starts.append(at)
    starts: list[float] = []
    pace, under, most, lock = Seen(2, 0.1), [0], [0], threading.Lock()

    def pull():                                     # each run takes its turn from the one pace of the site
        assert pace.turn(lambda: False)
        with lock:
            under[0] += 1
            most[0] = max(most[0], under[0])
        time.sleep(0.35)
        with lock:
            under[0] -= 1
        pace.end()
    pulls = [threading.Thread(target=pull) for _ in range(5)]
    for t in pulls:
        t.start()
    for t in pulls:
        t.join()
    starts.pop(0)                                   # the pace's own -inf, set as it was made
    assert most[0] == 2 and len(starts) == 5 and min(b - a for a, b in zip(starts, starts[1:])) >= 0.1 - 1e-9
    stop, slow = threading.Event(), transcripts.Pace(1, 60.0)
    assert slow.turn(stop.is_set)                   # the first starts at once
    threading.Timer(0.1, stop.set).start()
    began = time.monotonic()
    assert not slow.turn(stop.is_set) and time.monotonic() - began < 1.0      # a stop ends the wait, the minute never waited


def test_the_first_bot_check_stops_the_run_and_the_same_call_later_pulls_only_the_videos_it_left(tmp_path, monkeypatch):
    bot = "ERROR: [example] 3: Sign in to confirm you're not a bot. Use --cookies-from-browser or --cookies for the authentication."
    bin_ = fake_ytdlp(tmp_path, monkeypatch, n=6, captioned=tuple("123456"), said={"3": bot})
    monkeypatch.setattr(transcripts, "PULLS", 1)        # one pull at a time, in the list's order
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    videos = transcripts.listing(PROFILE)["videos"]
    listed = len(calls(bin_))
    r = transcripts.run(PROFILE, videos, folder, lambda *a: None)
    assert [args[-1] for _, args in calls(bin_)[listed:] if "--no-playlist" in args] == [VIDEO.format(n=n) for n in (1, 2, 3)]
    assert (r["captions"], r["failed"], r["left"], r["wall"]) == (2, [], 4, "Sign in to confirm you're not a bot.")
    assert sorted(p.name for p in folder.iterdir()) == ["1.txt", "2.txt", transcripts.ALL] and "2 of 6" in (folder / transcripts.ALL).read_text()
    knobs = json.loads((bin_ / "knobs.json").read_text())
    (bin_ / "knobs.json").write_text(json.dumps({**knobs, "said": {}}))      # the check lifted
    listed = len(calls(bin_))
    again = transcripts.run(PROFILE, videos, folder, lambda *a: None)
    assert (again["before"], again["captions"], again["left"], again["wall"]) == (2, 4, 0, "")
    assert [args[-1] for _, args in calls(bin_)[listed:] if "--no-playlist" in args] == [VIDEO.format(n=n) for n in (3, 4, 5, 6)]


def test_youtubes_own_rate_limit_answer_stops_the_run_like_its_bot_check(tmp_path, monkeypatch):
    """YouTube's answer past its rate limit, the line yt-dlp's wiki names its rate-limit section for, is a wall as its bot
    check is: said alone, or with the advice yt-dlp adds after it, on a session or an account."""
    limit = "ERROR: [youtube] 3: Video unavailable. This content isn't available, try again later."
    for said in (limit, limit + " The current session has been rate-limited by YouTube for up to an hour.",
                 limit.replace("isn't", "isn\u2019t") + " Your account has been rate-limited by YouTube for up to an hour."):
        assert transcripts.WALL.search(said)
    assert not transcripts.WALL.search("ERROR: [youtube] 3: Sign in to confirm your age. This video may be inappropriate for some users.")
    bin_ = fake_ytdlp(tmp_path, monkeypatch, n=6, captioned=tuple("123456"), said={"3": limit})
    monkeypatch.setattr(transcripts, "PULLS", 1)
    monkeypatch.setattr(transcripts, "PACED", {"youtu": transcripts.Pace(1, 0.0)})     # YouTube's pace, without its 15 s
    tube = [{"id": str(n), "url": f"https://youtu.be/{n}", "title": "", "seconds": 1.0} for n in range(1, 7)]
    folder = transcripts.folder_for(tmp_path / "out", "youtube-placeholder")
    r = transcripts.run("https://www.youtube.com/playlist?list=EXAMPLE", tube, folder, lambda *a: None)
    assert [args[-1] for _, args in calls(bin_) if "--no-playlist" in args] == [f"https://youtu.be/{n}" for n in (1, 2, 3)]
    assert (r["captions"], r["failed"], r["left"], r["wall"]) == (2, [], 4, "Video unavailable. This content isn't available, try again later.")


def test_a_pull_waiting_for_a_read_when_the_bot_check_comes_is_never_pulled(tmp_path, monkeypatch):
    """Another run holding every read but one: this run's second pull waits for it, past its own look for the wall,
    and the first meets the bot check meanwhile, so the second never starts."""
    bot = "ERROR: [example] {n}: Sign in to confirm you're not a bot."
    bin_ = fake_ytdlp(tmp_path, monkeypatch, n=2, captioned=("1", "2"), said={n: bot.format(n=n) for n in ("1", "2")})
    monkeypatch.setattr(transcripts, "PULLING", threading.BoundedSemaphore(1))
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    videos = transcripts.listing(PROFILE)["videos"]
    listed = len(calls(bin_))
    r = transcripts.run(PROFILE, videos, folder, lambda *a: None)
    assert len([args for _, args in calls(bin_)[listed:] if "--no-playlist" in args]) == 1
    assert (r["captions"], r["failed"], r["left"], r["wall"]) == (0, [], 2, "Sign in to confirm you're not a bot.")


def test_captions_refused_at_the_bot_check_stop_the_run_and_are_never_paid_for_as_sound(tmp_path, monkeypatch):
    many = "ERROR: Unable to download video subtitles for 'eng-US': HTTP Error 429: Too Many Requests"
    bin_ = fake_ytdlp(tmp_path, monkeypatch, n=3, captioned=("1", "2", "3"), subs_said={"2": many})
    monkeypatch.setattr(transcripts, "PULLS", 1)
    sent: list[int] = []
    monkeypatch.setattr(transcripts, "hear", lambda name, secret, mp3, n: sent.append(n) or [])
    monkeypatch.setenv("GROQ_API_KEY", "placeholder-key")
    folder = transcripts.folder_for(tmp_path / "out", "example-placeholdermaker")
    r = transcripts.run(PROFILE, transcripts.listing(PROFILE)["videos"], folder, lambda *a: None)
    assert (r["captions"], r["heard"], r["failed"], r["left"], r["usd"], sent) == (1, 0, [], 2, 0.0, [])
    assert r["wall"] == "Unable to download video subtitles for 'eng-US': HTTP Error 429: Too Many Requests"
    assert not [args for _, args in calls(bin_) if "-o" in args and args[args.index("-o") + 1] == "-"]     # no sound pulled
    assert not [args for _, args in calls(bin_) if args[-1] == VIDEO.format(n=3)]



# The standalone shape: the key from the environment, and the command's own lines in place of Yerk AI's room notes.
def test_the_engine_is_the_cheapest_whose_key_is_in_the_environment_deepinfra_then_groq_then_openai(monkeypatch):
    env = {var: f"placeholder-{e}-key\n" for e, var in transcripts.KEYS}
    assert transcripts.engine(env) == ("deepinfra", "placeholder-deepinfra-key")      # its first line, stripped
    env["DEEPINFRA_API_KEY"] = "\n"                      # an empty key is no key
    assert transcripts.engine(env) == ("groq", "placeholder-groq-key")
    del env["DEEPINFRA_API_KEY"]
    assert transcripts.engine(env) == ("groq", "placeholder-groq-key")
    del env["GROQ_API_KEY"]
    assert transcripts.engine(env) == ("openai", "placeholder-openai-key")
    del env["OPENAI_API_KEY"]
    assert transcripts.engine(env) == ("", "")
    assert transcripts.engine() == ("", "")              # the environment itself, which conftest empties of keys
    monkeypatch.setenv("GROQ_API_KEY", "placeholder-groq-key")
    assert transcripts.engine() == ("groq", "placeholder-groq-key")
    passes = transcripts.transcribe.PASSES               # the order is the price's: Groq's model, a third of its price, no least
    assert sorted(("openai", "groq", "deepinfra"), key=lambda e: passes[e][2]) == ["deepinfra", "groq", "openai"]
    assert [e for e, _ in transcripts.KEYS] == ["deepinfra", "groq", "openai"]
    assert passes["deepinfra"][1] == f"openai/{passes['groq'][1]}" and passes["deepinfra"][2] * 3 < passes["groq"][2] and passes["deepinfra"][3] == 0


def test_youtube_is_paced_and_the_command_says_its_run_takes_at_least_its_pace(tmp_path, monkeypatch, capsys):
    tube = [{"id": str(i), "url": f"https://www.youtube.com/watch?v=example-{i}", "title": "", "seconds": 60.0} for i in range(13)]
    short = {"id": "s", "url": "https://youtu.be/example-s", "title": "", "seconds": 60.0}
    assert transcripts.PACED["youtube"] is transcripts.PACED["youtu"] and transcripts.PACED["youtube"].most < transcripts.PULLS
    assert transcripts.paced(tube) == 12 * transcripts.YOUTUBE.apart and transcripts.paced([*tube, short]) == 13 * transcripts.YOUTUBE.apart
    assert transcripts.paced([{"id": "1", "url": VIDEO.format(n=1), "title": "", "seconds": 1.0}] * 9) == 0.0      # example.com: unpaced
    few = [{"id": str(n), "url": VIDEO.format(n=n), "title": "", "seconds": 1.0} for n in range(5)]
    monkeypatch.setattr(transcripts, "run", lambda *a, **k: {"ok": False, "error": "placeholder"})
    lines = []
    for url, videos in (("https://www.youtube.com/playlist?list=EXAMPLE", tube), (PROFILE, few)):
        monkeypatch.setattr(transcripts, "listing", lambda url, most, videos=videos: {"ok": True, "name": "example-placeholder", "videos": videos[:most]})
        assert main([url, "--out", str(tmp_path / "out")]) == 1          # the run stood in says it broke
        lines.append(capsys.readouterr().out)
    assert "; it takes at least 3 min, since the site is paced to stay under its bot check. The files go in " in lines[0]   # 12 starts 15 s apart
    assert "since the site is paced" not in lines[1] and ": up to US$0.00 on " + words.TRANSCRIPTS_NO_ENGINE in lines[1]


def test_the_command_says_the_count_and_the_most_it_can_cost_then_runs_under_its_cap_and_a_second_run_takes_only_whats_new(tmp_path, monkeypatch, capsys):
    bin_ = fake_ytdlp(tmp_path, monkeypatch, n=3, captioned=("1",))
    monkeypatch.setenv("GROQ_API_KEY", "placeholder-groq-key")
    monkeypatch.setattr(transcripts, "hear", lambda name, secret, mp3, n: [{"start": 0.2, "end": 0.8, "text": "first said"}])
    monkeypatch.setattr(transcripts, "sound", lambda exe, info: b"\xff" * transcripts.BYTES)      # a second of sound, no ffmpeg
    monkeypatch.setattr(transcripts, "pause", lambda: b"\x00" * transcripts.BYTES)
    out = tmp_path / "out"
    assert main([PROFILE, "--out", str(out), "--max-usd", "0.5"]) == 0
    said = capsys.readouterr()
    first = said.out.splitlines()[0]
    assert first.startswith("3 videos of example-placeholdermaker (0 done before), 3 to read, up to 0 min of sound: up to US$")
    assert "on groq/whisper-large-v3-turbo if none has captions, and this run stops paying at US$0.50 (--max-usd)" in first
    assert f"The files go in {out / 'example-placeholdermaker'}" in first
    assert "3 of 3 videos have a file (1 from captions, 2 heard, 0 done before), 0 failed; heard at 1x;" in said.out
    assert "paid about US$0.0001 on groq/whisper-large-v3-turbo: transcripts chunk 1 at 1x" in said.err
    assert "placeholder-groq-key" not in said.out + said.err
    assert sorted(p.name for p in (out / "example-placeholdermaker").iterdir()) == ["1.txt", "2.txt", "3.txt", transcripts.ALL]
    assert main([PROFILE, "--out", str(out)]) == 0
    again = capsys.readouterr()
    assert "3 videos of example-placeholdermaker (3 done before), 0 to read" in again.out and "paid" not in again.err
    pulls = sum(1 for r in map(json.loads, (bin_ / "runs.jsonl").read_text().splitlines()) if "--no-playlist" in r["args"])
    assert pulls == 3                                    # the second run pulled nothing


def test_the_command_refuses_a_cap_that_is_no_cap_a_word_that_is_no_link_and_an_instagram_profile(tmp_path, monkeypatch, capsys):
    bin_ = fake_ytdlp(tmp_path, monkeypatch)
    for cap in ("-1", "inf", "nan", "lots"):
        with pytest.raises(SystemExit) as e:
            main([PROFILE, "--out", str(tmp_path / "out"), "--max-usd", cap])
        assert e.value.code == 2
    with pytest.raises(SystemExit) as e:
        main(["not a link", "--out", str(tmp_path / "out")])
    assert e.value.code == 2 and "is not a web address" in capsys.readouterr().err
    assert main(["https://www.instagram.com/example-profile/", "--out", str(tmp_path / "out")]) == 1
    assert capsys.readouterr().err.strip() == words.TRANSCRIPTS_INSTAGRAM
    assert not (bin_ / "runs.jsonl").exists() and not (tmp_path / "out").exists()      # nothing was run, nothing was made


def test_the_closing_line_names_the_most_common_failure_and_an_age_check_is_no_bot_check(tmp_path, monkeypatch, capsys):
    said = {"1": "ERROR: [example] 1: Sign in to confirm your age. This video may be inappropriate for some users.",
            **{n: f"ERROR: [example] {n}: This video is private" for n in ("3", "4")}}
    fake_ytdlp(tmp_path, monkeypatch, n=4, captioned=("2",), said=said)
    assert main([PROFILE, "--out", str(tmp_path / "out")]) == 0
    got = capsys.readouterr()
    assert "1 of 4 videos have a file (1 from captions, 0 heard, 0 done before), 3 failed (most common, 2 of them: This video is private); heard at" in got.out
    assert "bot check" not in got.out and f"  {VIDEO.format(n=3)}: [example] 3: This video is private" in got.err
    assert transcripts.most_failed([("a", "[site] a: x"), ("b", "y"), ("c", "[site] c: x"), ("d", "y")]) == ("x", 2)     # a tie: the first met
    assert transcripts.most_failed([]) == ("", 0)


def test_a_bot_check_in_the_closing_line_says_how_many_were_left_and_the_way_to_them(tmp_path, monkeypatch, capsys):
    few = [{"id": str(i), "url": VIDEO.format(n=i), "title": "", "seconds": 1.0} for i in range(9)]
    monkeypatch.setattr(transcripts, "listing", lambda url, most: {"ok": True, "name": "example-placeholder", "videos": few})
    monkeypatch.setattr(transcripts, "run", lambda *a, **k: {
        "ok": True, "folder": "f", "all": "a", "videos": 9, "before": 0, "captions": 2, "heard": 0, "failed": [(VIDEO.format(n=8), "w")],
        "speed": 1.0, "check": "", "usd": 0.0, "engine": "", "left": 6, "wall": "Sign in to confirm you're not a bot."})
    assert main([PROFILE, "--out", str(tmp_path / "out")]) == 0
    assert ("2 of 9 videos have a file (2 from captions, 0 heard, 0 done before), 1 failed (w); then the site's "
            "bot check came (Sign in to confirm you're not a bot.), so the run stopped there and left 6 videos unpulled: the same command "
            "takes up only those, best an hour or more from now, and while the check is up it stops again at its first video; heard at 1x") in capsys.readouterr().out


FAKE_FFMPEG = '''
import json, os, sys
from pathlib import Path

here = Path(__file__).parent
args = sys.argv[1:]
with (here / "ffmpeg.jsonl").open("a") as f:
    f.write(json.dumps({"cwd": os.getcwd(), "args": args, "env": sorted(os.environ)}) + "\\n")
if "lavfi" in args:             # a tone or a silence made from nothing: a second of it, 4,000 bytes as the module counts them
    sys.stdout.buffer.write(b"\\x00" * 4000)
else:                           # a sound read from its standard input, written out as it came
    sys.stdout.buffer.write(sys.stdin.buffer.read())
'''


class Answer:
    """The speech-to-text service's answer to one request, as urllib hands it back."""

    def __init__(self, data):
        self.data = json.dumps(data).encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self.data


def test_end_to_end_the_command_hears_a_profile_with_yt_dlp_ffmpeg_and_the_service_stood_in(tmp_path, monkeypatch, capsys):
    bin_ = fake_ytdlp(tmp_path, monkeypatch, n=3, captioned=())
    (ff := bin_ / "ffmpeg").write_text(f"#!{sys.executable}\n{FAKE_FFMPEG}")
    ff.chmod(0o755)
    transcripts.pause.cache_clear()                      # the silence is made by this test's ffmpeg, and forgotten after it
    monkeypatch.setattr(transcripts, "pause", transcripts.pause.__wrapped__)
    sent = []

    def service(req, timeout):                           # three one-second clips with a second of silence after each: 0-1, 2-3, 4-5
        sent.append((req.full_url, dict(req.header_items()), req.data))
        return Answer({"text": "", "segments": [{"start": 0.2, "end": 0.8, "text": " the first video speaks"},
                                                {"start": 2.2, "end": 2.8, "text": " the second video speaks"},
                                                {"start": 4.2, "end": 4.8, "text": " the third video speaks"}]})
    monkeypatch.setattr(urllib.request, "urlopen", service)
    monkeypatch.setenv("GROQ_API_KEY", "placeholder-groq-secret")
    assert main([PROFILE, "--out", str(tmp_path / "out"), "--max-usd", "0.01"]) == 0
    said = capsys.readouterr()
    folder = tmp_path / "out" / "example-placeholdermaker"
    [(url, head, body)] = sent                           # the three clips glued into one chunk, heard in one request
    assert url == transcripts.transcribe.PASSES["groq"][0] and head["Authorization"] == "Bearer placeholder-groq-secret"
    assert b'name="model"\r\n\r\nwhisper-large-v3-turbo\r\n' in body and body.count(b"\x00" * 4000) == 6     # 3 clips, 3 silences
    for n, which in (("1", "first"), ("2", "second"), ("3", "third")):
        text = (folder / f"{n}.txt").read_text()
        assert text.startswith(f"clip {n} | {VIDEO.format(n=n)} | 1 s | its sound heard in one pass at 1x speed\n")
        assert f"the {which} video speaks" in text and sum(f"video speaks" in x for x in text.splitlines()) == 1
    every = (folder / transcripts.ALL).read_text()
    assert every.startswith(f"Every video of {PROFILE} with words: 3 of 3") and every.index("first video") < every.index("third video")
    assert sorted(p.name for p in folder.iterdir()) == ["1.txt", "2.txt", "3.txt", transcripts.ALL]     # text alone: no sound on the disk
    assert "3 of 3 videos have a file (0 from captions, 3 heard, 0 done before), 0 failed; heard at 1x; about US$0.0001 on groq." in said.out
    assert "placeholder-groq-secret" not in said.out + said.err
    children = [json.loads(x) for f in ("runs.jsonl", "ffmpeg.jsonl") for x in (bin_ / f).read_text().splitlines()]
    assert len(children) >= 9 and all(not {var for _, var in transcripts.KEYS} & set(c["env"]) for c in children)   # no key reaches them
    assert any("-af" not in c["args"] and "pipe:0" in c["args"] for c in children)        # the module's own ffmpeg read the sound
