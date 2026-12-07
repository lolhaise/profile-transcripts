"""Every sentence the tool says, in one place; lifted from Yerk AI's words.py (only the strings this tool uses, reworded where
Yerk's named its rooms, its owner or its private folder)."""
from __future__ import annotations

import re

PATH = re.compile(r"(?<![\w:/.])(?:~|\.{1,2})?(?:/[\w.@+-]+){2,}/?")


def no_paths(text: str) -> str:
    """Every file path in `text` as its last name: what a person reads quoted back, never a path."""
    return PATH.sub(lambda m: m.group().rstrip("/").rsplit("/", 1)[-1], text)


def span(seconds: float) -> str:
    """'18 s', '3 min', '1 h 5 min'."""
    if (s := max(0, int(round(seconds)))) < 60:
        return f"{s} s"
    m = round(s / 60)
    return f"{m} min" if m < 90 else f"{m // 60} h {m % 60} min"


KEYS = "DEEPINFRA_API_KEY, GROQ_API_KEY or OPENAI_API_KEY"
NO_WORDS = "(no words)"
NO_SPEECH_KEY = f"it has no captions and no speech-to-text key is set ({KEYS}), so its sound was not heard"
WATCH_NO_WHY = "it gave no reason"
WATCH_SLOW = "it took past {seconds} s"
WATCH_NO_YTDLP = "yt-dlp is not on this machine, so no video could be pulled"
WATCH_NO_FFMPEG = "ffmpeg is not on this machine, so the video's sound could not be read"
WATCH_LINKED = "{name} is a symbolic link, and this tool never writes through one, so nothing was pulled"
WATCH_NO_SOUND = "it has no sound, so there is no transcript"
TRANSCRIPTS_NOT_LINK = "{given} is not a web address (http:// or https://)"
TRANSCRIPTS_INSTAGRAM = ("Instagram shows a profile's list of posts to a signed-in reader only, and this tool reads every site signed "
                         "out, so it cannot list an Instagram profile")
TRANSCRIPTS_NOT_LISTED = "the profile's videos could not be listed: {why}"
TRANSCRIPTS_ONE_VIDEO = "that link is one video, not a profile, a channel or a playlist"
TRANSCRIPTS_NONE = "the profile lists no video, so there is nothing to transcribe"
TRANSCRIPTS_HEAD = "{title} | {url} | {seconds} s | {source}"
TRANSCRIPTS_CAPTIONS = "the video's own captions, read free"
TRANSCRIPTS_HEARD = "its sound heard in one pass at {speed}x speed"
TRANSCRIPTS_PAID = "transcripts chunk {n} at {speed}x"
TRANSCRIPTS_CHECK = "the first chunk heard at 1x and {speed}x shared {share}% of its words"
TRANSCRIPTS_CHECK_FAILED = "the first chunk's {speed}x check was not heard ({why})"
TRANSCRIPTS_CHECK_THEN = ", then "     # between two speeds' checks of the first chunk, the faster first
TRANSCRIPTS_NOT_HEARD = "its chunk was not heard: {why}"
TRANSCRIPTS_PIECES = "the site serves this video's sound in pieces this tool does not read, since it never keeps sound on the disk"
TRANSCRIPTS_TOO_BIG = "its sound alone is more than one request to the engine may carry (past {mb} MB), so it was not heard"
TRANSCRIPTS_AT_LINE = ("not heard: hearing it would pass the run's cost cap (--max-usd); the files written stay, and the same command "
                       "with a higher cap hears only the rest")
TRANSCRIPTS_STOPPED = "the run was stopped before it was read; the same command again takes it up"
TRANSCRIPTS_NO_ENGINE = f"no engine (no {KEYS} is set: a video with no captions gets no file)"
TRANSCRIPTS_ALL_HEAD = "Every video of {url} with words: {n} of {of}, each with its own head line, in the profile's order"
# the command's own lines (__main__): before the run, each paid request, a stop asked for, and its end
TRANSCRIPTS_STARTED = ("{n} videos of {name} ({before} done before), {todo} to read, up to {minutes} min of sound: up to US${usd:.2f} "
                       "on {engine} if none has captions, and this run stops paying at US${cap:.2f} (--max-usd){paced}. The files go "
                       "in {folder}")
TRANSCRIPTS_PACED = "; it takes at least {took}, since the site is paced to stay under its bot check"
TRANSCRIPTS_BOOKED = "paid about US${usd:.4f} on {engine}: {note}"
TRANSCRIPTS_STOPPING = "stopping: the pulls under way end, nothing new starts (Ctrl-C again to quit at once)"
TRANSCRIPTS_ONLY, TRANSCRIPTS_MOST, TRANSCRIPTS_SINCE = " ({why})", " (most common, {n} of them: {why})", ", since {check}"
TRANSCRIPTS_WALL = ("; then the site's bot check came ({why}), so the run stopped there and left {left} video{s} unpulled: the same "
                    "command takes up only those, best an hour or more from now, and while the check is up it stops again at its first video")
TRANSCRIPTS_DONE = ("{got} of {n} videos have a file ({captions} from captions, {heard} heard, {before} done before), {failed} "
                    "failed{why}{wall}; heard at {speed}x{check}; about US${usd:.4f} on {engine}. One file a video and the one file "
                    "of them all, {all}, are in {folder}")
TRANSCRIPTS_FAILED_ONE = "  {url}: {why}"
TRANSCRIPTS_BROKE = "the run stopped: {why}"
