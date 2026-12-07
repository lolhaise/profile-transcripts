# profile-transcripts

Give it the link to a profile, a channel or a playlist, and it writes every video's words as text: one file a video and one file of them all.
Each video is read the cheapest way: its own captions when the page has them (free), else its sound alone, sent to a speech-to-text service.
Before the run it says how many videos there are and the most they can cost, and the run never pays past the cap you set (US$1 unless you say otherwise).

```
python -m profile_transcripts "https://www.example.com/playlist?list=EXAMPLE" --out ./transcripts --max-usd 2
```

## Install

Python 3.12 or newer, then from this folder:

```
python -m venv venv
venv/bin/pip install .
```

It needs two programs:

- **yt-dlp**, which lists the profile and reads each video. pip installs it with the package; a `yt-dlp` on your PATH is used first.
- **ffmpeg**, which turns a video's sound into a small mp3 in memory. It is a system program: `apt install ffmpeg`, `brew install ffmpeg`, or ffmpeg.org. Only videos without captions need it.

## The key

A video without captions is heard by a speech-to-text service, and the tool reads that service's key from the environment only:

| Variable | Service and model | Price per hour of sound |
| --- | --- | --- |
| `DEEPINFRA_API_KEY` | DeepInfra, whisper-large-v3-turbo | US$0.012 |
| `GROQ_API_KEY` | Groq, whisper-large-v3-turbo (bills at least 10 s a request) | US$0.04 |
| `OPENAI_API_KEY` | OpenAI, whisper-1 | US$0.36 |

When more than one is set, the cheapest is used, in that order. With none set, only captions are read: the run costs nothing, and a video without captions gets no file and is named in the failures.

The prices are the list prices the tool was written against; check each service's own page before a large run.

## Example

```
export GROQ_API_KEY=...        # or DEEPINFRA_API_KEY, or OPENAI_API_KEY, or none for captions only
python -m profile_transcripts "https://www.example.com/playlist?list=EXAMPLE" --out ./transcripts --max-usd 2 --most 100
```

It prints one line before it starts (the count, the most it can cost, the cap), one line for each request it pays for, a closing line with what it did, and one line for each video that got no file, with why. The files go in a folder of the profile's own:

```
transcripts/example-EXAMPLE/
  vid00000001.txt
  vid00000002.txt
  all.txt
```

Each video's file starts with a head line (its title, its link, its length and where the words came from), then its lines:

```
Example title | https://www.example.com/watch?v=vid00000001 | 42 s | the video's own captions, read free
[00:00:00 -> 00:00:07] the first words said in the video
```

`all.txt` holds every video's file in the profile's order. Run the same command again later and it takes only the videos that have no file yet, so a stopped run, or a profile with new videos, costs only what is new.

Options:

- `--out DIR`: where the files go (required).
- `--max-usd N`: the most the run may pay, in US dollars (default 1). With `0` it pays for nothing, so only videos with captions get a file.
- `--most N`: the most videos one run takes (default 5000).

## What it costs, and how the cap works

Captions cost nothing. A video without captions is paid for by the length of its sound: its sound is cut to a 16 kHz mono mp3, videos are glued together with a second of silence between two, into chunks of up to 28 minutes of sound, and each chunk is one request. On a run of more than one chunk, the first chunk is heard at 1x, then again at 2x, and at 1.5x if 2x lost words; the fastest that keeps 90% of the 1x reading's words is used for the rest of the run, which then costs half or two thirds as much, and if neither does, the run stays at 1x.

The most it can cost, said before the run, counts every video as having no captions, at 1x, plus that check; a video whose length the listing does not give counts as a minute. The cap is checked before each request is sent, at the list prices above: once a request would take the run past it, that request and every one after it are not sent, and those videos are named in the failures. The files already written stay, and the same command with a higher `--max-usd` hears only the rest.

## What it never does

- It never writes a video or its sound to the disk: yt-dlp streams the sound into ffmpeg and the mp3 stays in memory. A site that only serves a video's sound in pieces yt-dlp would have to save first fails for that video, in words.
- It never runs without a cap.
- It never prints the key, never writes it to a file, and never hands it to yt-dlp or ffmpeg: they run with PATH, LANG and HOME alone.
- It never signs in to a site: it hands yt-dlp no cookies and no account, so every site is read signed out. (yt-dlp's `--cookies` writes the cookie file back after each call, and this tool runs up to 12 calls at once, so one file passed through would be rewritten under itself; sign-in is left out instead.)

## Limits

- It reads what yt-dlp can list as a playlist. An Instagram profile lists its posts to a signed-in reader only, so it is refused; a link to one video is refused too.
- Sites meet a burst of reads with a bot check. YouTube is read two videos at a time, 15 s apart (about 240 videos an hour). The first bot check or rate limit stops the run: nothing new starts, what was already pulled is still heard, and the closing line says how many were left. Run the same command an hour or more later and it takes only those.
- Sound is heard as English: each request names English. Captions are read in the video's own language.
- The pulls run 12 at once, under `nice` and `ionice` so they wait for the rest of the machine; one video may take up to 5 minutes before it is given up, and the listing up to 10.
- yt-dlp's own needs apply. Without a JavaScript runtime, yt-dlp warns that reading YouTube is deprecated and some formats may be missing (captions still came through without one); it uses deno by default, so install deno, or name another runtime with `--js-runtimes` in yt-dlp's own config file.
- The first Ctrl-C stops the run cleanly (the reads under way end, the files written stay); a second quits at once.

## Tests

```
venv/bin/pip install ".[test]"
venv/bin/python -m pytest -q
```

The tests stand in a fake yt-dlp and a fake speech-to-text service, never touch the network and send nothing anywhere. Most of them use ffmpeg to make a second of test sound and are skipped where it is not installed; the end-to-end test stands in ffmpeg too.

## Where it comes from

Cut from Yerk AI's `transcripts` tool: `yerk_ai/transcripts.py`, with the parts it uses of `captions.py`, `transcribe.py`, `watch.py`, `words.py` and `config.py`, and its tests from `tests/test_transcripts.py`, at commit a1dab798348b40965fc2577973e67592cac4b272. Left out: everything that only makes sense inside Yerk AI (its rooms, its spend records, its saved sign-in accounts and the Instagram listing they allow). MIT licence, as Yerk AI's.
