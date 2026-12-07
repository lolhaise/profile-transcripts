"""The command: `python -m profile_transcripts LINK --out DIR [--max-usd N] [--most N]`. It lists the profile, says the count of
videos and the most the run can cost, then runs under the cost cap, saying each request it pays for, and ends on what it did.
The first Ctrl-C stops it cleanly (the pulls under way end, nothing new starts, the files written stay); a second quits."""
from __future__ import annotations

import argparse
import math
import signal
import sys
import threading
from pathlib import Path

from . import __version__, transcribe, transcripts, watch, words


def main(argv: list[str] | None = None) -> int:
    try:
        return command(argv)
    except KeyboardInterrupt:
        print(words.TRANSCRIPTS_BROKE.format(why="Ctrl-C"), file=sys.stderr)
        return 130


def command(argv: list[str] | None) -> int:
    p = argparse.ArgumentParser(prog="profile-transcripts", description="Every video on a profile, a channel or a playlist as text: "
                                "one file a video and one file of them all.")
    p.add_argument("link", help="a profile's, a channel's or a playlist's web address (anything yt-dlp lists as a playlist)")
    p.add_argument("--out", required=True, type=Path, metavar="DIR", help="the folder the files go in, each profile in a folder of its own")
    p.add_argument("--max-usd", type=float, default=transcribe.GATE_USD, metavar="N", help="the most the run may pay the speech-to-text "
                   f"service, in US dollars (default {transcribe.GATE_USD:g}); captions are free")
    p.add_argument("--most", type=int, default=transcripts.MOST, metavar="N", help=f"the most videos one run takes (default {transcripts.MOST})")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    a = p.parse_args(argv)
    if not (math.isfinite(a.max_usd) and a.max_usd >= 0):
        p.error("--max-usd takes a number of US dollars, 0 or more")
    if not watch.is_link(url := a.link.strip()):
        p.error(words.TRANSCRIPTS_NOT_LINK.format(given=url[:120]))
    got = transcripts.listing(url, max(1, min(transcripts.MOST, a.most)))
    if not got["ok"]:
        print(got["error"], file=sys.stderr)
        return 1
    try:
        folder = transcripts.folder_for(a.out.expanduser(), got["name"])
    except (watch.Failed, OSError) as e:
        print(e, file=sys.stderr)
        return 1
    name = transcripts.engine()[0]
    todo = [v for v in got["videos"] if not (folder / f"{v['id']}.txt").is_file()]
    usd, minutes = transcripts.estimate(todo, name), round(sum(v["seconds"] or transcripts.GUESS for v in todo) / 60)
    took = transcripts.paced(todo)
    print(words.TRANSCRIPTS_STARTED.format(
        n=len(got["videos"]), name=got["name"], before=len(got["videos"]) - len(todo), todo=len(todo), minutes=minutes, usd=usd,
        engine=f"{name}/{transcribe.PASSES[name][1]}" if name else words.TRANSCRIPTS_NO_ENGINE, cap=a.max_usd, folder=folder,
        paced=words.TRANSCRIPTS_PACED.format(took=words.span(took)) if took else ""), flush=True)
    stop = threading.Event()

    def stopping(*_: object) -> None:                    # the first Ctrl-C: a clean stop; the next one quits
        print(words.TRANSCRIPTS_STOPPING, file=sys.stderr, flush=True)
        stop.set()
        signal.signal(signal.SIGINT, signal.default_int_handler)

    def booked(engine: str, usd: float, note: str) -> None:     # each request paid for, as it is
        print(words.TRANSCRIPTS_BOOKED.format(usd=usd, engine=engine, note=note), file=sys.stderr, flush=True)

    main_thread = threading.current_thread() is threading.main_thread()
    before = signal.signal(signal.SIGINT, stopping) if main_thread else None
    try:
        r = transcripts.run(url, got["videos"], folder, booked, stop, a.max_usd)
    finally:
        if main_thread:
            signal.signal(signal.SIGINT, before)
    if not r["ok"]:
        print(words.TRANSCRIPTS_BROKE.format(why=r["error"]), file=sys.stderr)
        return 1
    fails, (why, n) = r["failed"], transcripts.most_failed(r["failed"])
    print(words.TRANSCRIPTS_DONE.format(
        got=r["captions"] + r["heard"] + r["before"], n=r["videos"], captions=r["captions"], heard=r["heard"], before=r["before"],
        failed=len(fails), why=(words.TRANSCRIPTS_MOST if len(fails) > 1 else words.TRANSCRIPTS_ONLY).format(n=n, why=why) if fails else "",
        wall=words.TRANSCRIPTS_WALL.format(why=r["wall"], left=r["left"], s="" if r["left"] == 1 else "s") if r["wall"] else "",
        speed=f"{r['speed']:g}", check=words.TRANSCRIPTS_SINCE.format(check=r["check"]) if r["check"] else "", usd=r["usd"],
        engine=r["engine"] or words.TRANSCRIPTS_NO_ENGINE, all=transcripts.ALL, folder=r["folder"]))
    for link, why in fails:
        print(words.TRANSCRIPTS_FAILED_ONE.format(url=link, why=why), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
