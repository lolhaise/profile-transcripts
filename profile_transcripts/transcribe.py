"""The speech-to-text side, lifted from Yerk AI's transcribe.py: the engines and their prices, one request sent with its tries
(the key never in an error), the near-silence segments whisper makes up left out, and the word list two readings are compared by."""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

DROP = (0.9, -1.0)           # no_speech_prob over the first and avg_logprob under the second: both, or the segment stays
GATE_USD = 1.0               # the cost cap a run takes unless --max-usd names another
PARALLEL = 8
BUSY, QUICK = (429, 500, 502, 503, 504), 30    # QUICK seconds: a busy answer inside it is a refusal worth another try (Groq answers a chunk in about 2 s)
PASSES = {                   # engine: (url, model, list price a second, least seconds billed a request), read 2026-10-21
    "openai": ("https://api.openai.com/v1/audio/transcriptions", "whisper-1", 0.006 / 60, 0),       # its pricing page
    "groq": ("https://api.groq.com/openai/v1/audio/transcriptions", "whisper-large-v3-turbo", 0.04 / 3600, 10),   # its docs
    # Groq's model on DeepInfra's OpenAI-compatible endpoint: US$0.0002 a minute, no least, on its model page, read 2026-12-06.
    "deepinfra": ("https://api.deepinfra.com/v1/openai/audio/transcriptions", "openai/whisper-large-v3-turbo", 0.0002 / 60, 0),
}
WORD = re.compile(r"[a-z0-9']+")
FILLERS = frozenset("um umm uh uhh uhm hmm mm erm".split())    # whisper-1 writes them, Groq's model leaves them out
Book = Callable[[str, float, str], None]     # (engine, usd, note): one spend row


class Failed(Exception):
    """A step that stops the call, in words a person can read."""


def send(url: str, model: str, secret: str, edge: str, body: bytes, timeout: float, head: dict[str, str] | None = None) -> dict[str, Any]:
    """A multipart body to one provider (or a body with its own `head`), the key never in the error: three tries on a busy
    answer inside QUICK seconds, one on a request that ran long (a timeout, or an error after QUICK), and the error says
    its code and seconds, never HTML."""
    last = ""
    for attempt in range(1, 4):
        req = urllib.request.Request(url, data=body, headers=head or {"Authorization": f"Bearer {secret}", "User-Agent": "profile-transcripts",
                                                                      "Content-Type": f"multipart/form-data; boundary={edge}"})
        began = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return dict(json.loads(r.read()))
        except urllib.error.HTTPError as e:
            text = e.read()[:160].decode(errors="replace").strip()
            what, said, again = f"HTTP {e.code}", "" if "<" in text else text, e.code in BUSY
        except (urllib.error.URLError, OSError, ValueError) as e:
            cause = getattr(e, "reason", e)
            what, said, again = type(e).__name__, str(cause), not isinstance(cause, TimeoutError)
        took = time.monotonic() - began
        last = f"{what} after {took:.0f} s" + (f": {said}" if said else "")
        if not again or took > QUICK:
            break
        if attempt < 3:
            time.sleep(5 * attempt)
    raise Failed(f"{model} did not answer: {' '.join(last.replace(secret, '<key>').split())}")



def kept(data: dict[str, Any], offset: float) -> list[dict[str, Any]]:
    """A pass's segments, the chunk's offset added, less the near-silence ones whisper makes up (both DROP marks)."""
    return [{"start": float(s["start"]) + offset, "end": float(s["end"]) + offset, "text": str(s.get("text") or "").strip()}
            for s in data.get("segments") or []
            if not (float(s.get("no_speech_prob") or 0) > DROP[0] and float(s.get("avg_logprob") or 0) < DROP[1])]


def tokens(text: str) -> list[tuple[str, str]]:
    """(as written, as compared) per word: compared in lower case, by its letters, digits and apostrophes, a filler never."""
    return [(raw, n) for raw in text.split() if (n := "".join(WORD.findall(raw.lower().replace("\u2019", "'")))) and n not in FILLERS]


def hhmmss(t: float) -> str:
    s = max(0, int(t))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"
