"""A video's own captions read as its transcript, for free, before anything pays to turn its sound into text; lifted from Yerk
AI's captions.py. The track is the video's own language, an uploaded one over an auto-generated one and the untranslated auto
track (<lang>-orig) over its plain one, never live chat and never a translation; YouTube's json3 is read into lines of at most
LINE_SPAN seconds and LINE_CHARS characters."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from . import transcribe, watch, words

LINE_SPAN, LINE_CHARS = 15, 240      # a transcript line gathers cues for at most this many seconds and characters
KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")      # a caption key --sub-langs can take as itself, never a pattern or a list


def said(err: str) -> str:
    """Its last line as watch.pull says one: no "ERROR: ", none of its advice on its flags, no path."""
    why = re.split(r"\s+Use --|; please report this issue", watch.last(err).removeprefix("ERROR: "), maxsplit=1)[0]
    return words.no_paths(why)[:300] or words.WATCH_NO_WHY


def offered(tracks: Any) -> dict[str, list[str]]:
    """A page's caption dict (a key to its formats) as each key's file types; anything else as none."""
    return {str(k): [str(f.get("ext")) for f in v if isinstance(f, dict)] for k, v in tracks.items()
            if isinstance(v, list)} if isinstance(tracks, dict) else {}


def primary(lang: str) -> str:
    return lang.split("-")[0].lower()


def track(info: dict[str, Any]) -> tuple[str | None, str | None]:
    """The one track to read, (kind, key) with kind "manual" or "auto", else (None, None). The language is the page's,
    else the one whose auto track ends -orig when there is exactly one, else en; then its primary subtag (en-US gives en).
    An uploaded track under one of those, else one whose primary subtag is the language's (never live chat), then the
    untranslated auto track, then the plain one. Only a key that offers json3 and is a key, never a pattern or a list."""
    ok = {kind: {k for k, exts in info.get(name, {}).items() if KEY.fullmatch(k) and "json3" in exts and k != "live_chat"}
          for kind, name in (("manual", "subtitles"), ("auto", "automatic_captions"))}
    origs = [k[:-5] for k in info.get("automatic_captions", {}) if k.endswith("-orig")]
    lang = str(info.get("language") or (origs[0] if len(origs) == 1 else "en"))
    cands = [lang] + ([primary(lang)] if primary(lang) != lang else [])
    for kind, keys in (("manual", [*cands, *(k for k in info.get("subtitles", {}) if primary(k) == primary(lang))]),
                       ("auto", [*(f"{c}-orig" for c in cands), *cands])):
        if key := next((k for k in keys if k in ok[kind]), None):
            return kind, key
    return None, None


def lines(path: Path) -> list[str]:
    """The json3 file's cues as transcript lines, `[HH:MM:SS -> HH:MM:SS] text`, the file deleted once read. A cue's
    pieces are joined and split at its line breaks; a line among the last two said is dropped, a cue that only grew keeps
    its new words and one said again is dropped (YouTube's rolling captions repeat the line before). Cues then gather into
    lines of at most LINE_SPAN seconds and LINE_CHARS characters, each from its first cue's start to its last cue's end."""
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    finally:
        path.unlink(missing_ok=True)
    cues: list[tuple[float, float, str]] = []
    recent: list[str] = []
    events = data.get("events") if isinstance(data, dict) else None
    for e in events if isinstance(events, list) else []:
        if not isinstance(e, dict) or not isinstance(segs := e.get("segs"), list):
            continue
        new = [re.sub(r"\s+", " ", x).strip() for x in "".join(str(s.get("utf8") or "") for s in segs if isinstance(s, dict)).split("\n")]
        if not (new := [x for x in new if x and x not in recent]):
            continue
        text = " ".join(new)
        if cues and text.startswith(cues[-1][2] + " "):
            text = text[len(cues[-1][2]):].strip()            # a cue that grew by a few words
        if not text or (cues and text == cues[-1][2]):
            continue
        t, d = (e[k] / 1000 if isinstance(e.get(k), (int, float)) else 0.0 for k in ("tStartMs", "dDurationMs"))
        cues.append((t, t + d, text))
        recent = (recent + new)[-2:]
    out: list[list[tuple[float, float, str]]] = []
    for c in cues:
        if not out or c[1] - out[-1][0][0] > LINE_SPAN or len(" ".join(x[2] for x in out[-1])) + 1 + len(c[2]) > LINE_CHARS:
            out.append([])
        out[-1].append(c)
    return [f"[{transcribe.hhmmss(g[0][0])} -> {transcribe.hhmmss(g[-1][1])}] {' '.join(x[2] for x in g)}" for g in out]
