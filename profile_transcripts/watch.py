"""Link helpers, lifted from Yerk AI's watch.py: what counts as a web address, a site's label, yt-dlp's last line, and the
one error a step raises in words a person can read."""
from __future__ import annotations

import re
from urllib.parse import SplitResult, urlsplit

__all__ = ["Failed", "INSTAGRAM", "POST", "SLUG", "is_link", "last", "site", "urlsplit"]

SLUG = 48                    # the most characters of a post's own id its folder's name keeps
INSTAGRAM = re.compile(r"(?:(?:www|m)\.)?instagram\.com|instagr\.am", re.I)    # a host, and a path that is one post, reel or tv
POST = re.compile(r"/(?:[A-Za-z0-9._]{1,30}/)?(?:p|reels?|tv)/[A-Za-z0-9_-]{5,80}(?:/|$)")   # video, never a profile


class Failed(Exception):
    """A step that stops the call, in words a person can read."""


def is_link(url: str) -> bool:
    """An http or https address with a host."""
    try:
        u = urlsplit(url.strip())
        return u.scheme in ("http", "https") and bool(u.hostname)
    except ValueError:
        return False


def site(u: SplitResult) -> str:
    """The host's second-level label: instagram, tiktok, x, youtube."""
    labels = (u.hostname or "").split(".")
    return re.sub(r"[^A-Za-z0-9_-]", "", labels[-2] if len(labels) > 1 else labels[0])


def last(text: str) -> str:
    return next((x.strip() for x in reversed(text.splitlines()) if x.strip()), "")
