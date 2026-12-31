"""profmute - mute profanity in a video's main audio track.

Usage:  uv run python profmute.py "C:\\path\\movie.mkv" [--dry] [--srt subs.srt | --no-srt] [--model large-v3]
                                 [--out clean.mkv] [--out-srt clean.srt] [--log-dir folder] [--words words.txt]
                                 [--pad-before 0.02] [--pad-after 0.30] [--device auto|cuda|cpu]
                                 [--confirm] [--conflicts ask|auto] [--unresolved ask|leave]
                                 [--no-fade] [--all-channels] [--no-front-check] [--no-separate] [--voice-model NAME]
Output: "<name> {edition-ProfMute}.mkv" (or --out), in the movie editions library when one is set in the window's
        "Plex libraries...", else next to the original; a TV episode goes in "<show> {edition-ProfMute}\\Season N\\"
        under its own name, in the TV editions library or else next to the show's folder (see clean_names).
        Also a log of the muted words,
        <name>.profmute.txt, in a "log" folder next to this program (or --log-dir).
        The original file is never modified.
        When subtitles are available, also <edition name>.en.srt next to the ProfMute Edition (or --out-srt):
        the same subtitles with the profanity deleted.
For a window instead of a command line, run profmute_gui.py (or double-click ProfMute.exe).

The words to mute come from words.txt next to this program (or --words); the models offered in the
window come from models.txt. Both are plain text and meant to be edited.

Subtitles only double-check Whisper, they are never a mute source: a subtitle line with profanity
that Whisper did not hear gets re-listened to, and is listed as UNRESOLVED if it is still not found.
A word Whisper heard that the subtitles do not contain is a conflict: --conflicts ask lets you
decide, --conflicts auto lets three listens decide. --confirm double-checks where every word is.
Subtitle lookup order: --srt, then <name>.en.srt / <name>.srt next to the movie, then an English
text subtitle track inside the file.
"""
import argparse, bisect, difflib, gc, hashlib, json, os, re, secrets, shutil, subprocess, sys, tempfile, time
from collections import Counter
from pathlib import Path

import downloads, logins

__version__ = "2.0.4"
HERE = Path(__file__).resolve().parent
# Programs (ffmpeg and the like) are only run from where they are installed: without this, Windows looks in the current
# folder first. The programs started from here inherit it.
os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"

# --- make the pip-installed CUDA DLLs visible (Windows) ---
site = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
for sub in ("cublas", "cudnn", "cuda_nvrtc"):
    d = site / sub / "bin"
    if d.is_dir():
        os.add_dll_directory(str(d))
        os.environ["PATH"] = str(d) + os.pathsep + os.environ["PATH"]

# ---- The word list people edit is words.txt. This copy is what a fresh words.txt contains, and what
# ---- is used when that file is missing.
DEFAULT_WORDS = r"""# ProfMute word list - edit freely, then run ProfMute again.
# Lines starting with # are notes. Capital letters do not matter.

[words]
# One word per line. A * stands for "any letters":
#   hell      only the word hell (not hello, not shell)
#   bitch*    bitch, bitches, bitching ...
#   *fuck*    any word with fuck in it
*fuck*
*shit*
bitch*
asshole*
cunt*
pussy
pussies
cock
cocks
cocksucker*
dickhead*
whore*
slut*
bastard*
wank*
twat*
jackass*
dumbass*
badass
goddam*
damn*
hell
ass
asses
piss*
dick
dicks
douche*
blowjob*
handjob*
rimjob*
cum
cums
cumming
cummed
cumshot*
jizz*
cuck
cucks
cucked
cucking
cuckold*
tits
titties
titty
boner
boners
dildo*
hardon*
deepthroat*
buttsex

[phrases]
# Several words on a line: muted from the first word to the last, when said together.
blow job*
son of a bitch*
sons of bitches
god damn*
jesus christ
mother fuck*
hand job*
rim job*
jerk off
jerks off
jerked off
jerking off
jack off
jacks off
jacked off
jacking off
deep throat*
butt sex

[censored]
# Advanced. Speech-to-text sometimes writes a swear word bleeped, like f*** or s**t.
# Each line is a regular expression for one such spelling. Leave these alone if unsure.
f\*+\w*
\w*s\*+t\w*
b\*+tch\w*
mother\W*f\w*
\w*f\W?\*{2,}\w*

[cut-off]
# Word beginnings that subtitles cut off, as in "Oh, sh..." or "What the f-".
# These never mute anything by themselves; they only make ProfMute listen to that line again.
f
fu
fuc
sh
shi
bullsh
horsesh
bitc
assh

[replacements]
# Your own choice of clean word, used instead of the AI's choice: in the clean subtitles, and with
# "Speak a clean word" in the sound too.
#   swear = clean word       (a * stands for "any letters", as above)
# For example (remove the # to use a line):
#   motherfucker* = son of a gun
#   son of a bitch* = son of a gun
"""

# ---- Likewise for models.txt: the Whisper models the window offers. No download locations or sizes
# ---- here on purpose - faster-whisper knows where each name lives, and sizes are looked up online.
DEFAULT_MODELS = """# ProfMute model list. One model per line:   name | note
# The first line is the default.
# name is a faster-whisper model name (large-v3, small.en ...), or a Hugging Face
# repository (someone/some-model), or a folder on this PC that holds a model.
large-v3 | biggest, most accurate, slowest
large-v2 | the previous big model, same speed
large-v3-turbo | much faster, a little less accurate
distil-large-v3 | much faster, a little less accurate
medium.en | faster, less accurate
small.en | fast, misses more words
base.en | very fast, misses many words
tiny.en | fastest, least accurate
"""

# ---- Likewise for voice-models.txt: the AI models that take the voice out of a muted stretch while the
# ---- music and effects keep playing. Download locations are listed here only as defaults; edit the file.
DEFAULT_VOICE_MODELS = """# ProfMute voice model list: AI models that remove the voice but keep the music and sound effects.
# One model per line:   name | architecture | weights address | settings address
# The first line is the default. A model downloads itself into the "voice-models" folder next to
# ProfMute the first time it is used. architecture is mel_band_roformer or bs_roformer.
# The two models below are checked against their SHA-256 checksums before they are used (downloads.py). A model you
# add yourself cannot be checked, so add only ones you trust; its addresses must start with https.
Kim MelBand RoFormer | mel_band_roformer | https://huggingface.co/KimberleyJSN/melbandroformer/resolve/ac9b0614ab3cd7f77219e18ba494dfd93956c348/MelBandRoformer.ckpt | https://raw.githubusercontent.com/ZFTurbo/Music-Source-Separation-Training/5a3e16d1f7e6ac489bddbeb25069595527e170ce/configs/KimberleyJensen/config_vocals_mel_band_roformer_kj.yaml
viperx BS RoFormer | bs_roformer | https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/model_bs_roformer_ep_317_sdr_12.9755.ckpt | https://raw.githubusercontent.com/ZFTurbo/Music-Source-Separation-Training/5a3e16d1f7e6ac489bddbeb25069595527e170ce/configs/viperx/model_bs_roformer_ep_317_sdr_12.9755.yaml
"""
VOICE_DIR = HERE / "voice-models"
CONTEXT = 3.0   # seconds of sound around a muted word that the voice model hears, so it can tell voice from music

MAX_GAP = 1.0  # seconds; phrase words further apart than this are not treated as a phrase

# ---- EDIT HERE: seconds of extra silence around each word (also --pad-before / --pad-after) ----
# Whisper tends to mark a word's start about right and its end too early, so most of the padding goes after.
PAD_BEFORE = 0.02
PAD_AFTER = 0.30
FADE = 0.03   # seconds the sound takes to fade out before a mute and back in after it (--no-fade: none)

SR = 16000           # sample rate Whisper wants
SRT_TOL = 1.5        # seconds; a subtitle hit counts as heard if Whisper has a hit this close to the line
RESCAN_PAD = 2.0     # seconds of audio added on each side of a subtitle line when re-listening
OFFSET_SEARCH = 30.0 # seconds; how far out of sync a subtitle file may be and still get lined up
OFFSET_SEARCH_WIDE = 120.0  # tried when that fails (e.g. Saving Private Ryan's subtitles: 40 s late throughout)
OFFSET_BIN = 0.2
MIN_AGREEMENT = 0.3  # share of subtitle lines that must agree on the sync, else the file is ignored
LISTENS = ((2.0, 2.0), (4.0, 3.0))   # seconds of audio before/after a word for its second and third listen
VOICE_BAND = "highpass=f=100,lowpass=f=4000"   # the filtered copy of the sound used as a last try for a missed word
ASK = "@@PROFMUTE-ASK "              # a line starting with this asks the window to settle a conflict
FFMPEG_HELP = ("ffmpeg was not found. Install it with:   winget install --id Gyan.FFmpeg -e\n"
               "then start ProfMute again. Or put ffmpeg.exe and ffprobe.exe in a folder named ffmpeg next to ProfMute.")
FFMPEG, FFPROBE = "ffmpeg", "ffprobe"   # replaced by full paths in need_ffmpeg()

STRIP = ".,!?;:\"'()[]-…“”‘’♪ "
TAGS = re.compile(r"<[^>]+>|\{[^}]*\}")
PIECE = re.compile(r"(?:<[^>]+>|\{[^}]*\}|\S)+")   # one subtitle word, with any tags stuck to it
SPLIT_TAGS = re.compile(r"^((?:<[^>]+>|\{[^}]*\})*)(.*?)((?:<[^>]+>|\{[^}]*\})*)$", re.S)
TERMINAL = ".?!…"
QUOTES = "\"“”"
TEXT_SUBS = ("subrip", "ass", "ssa", "mov_text", "webvtt", "text")


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        lines = [ln for ln in r.stderr.splitlines() if ln.strip() and not re.match(r"\s*(lib\w+\s+\d|configuration:|built with|ffmpeg version|ffprobe version)", ln)]
        print("\n".join(lines[-3:]))            # the reason; not ffmpeg's version and build details before it
        sys.exit(f"{Path(cmd[0]).stem} failed")
    return r


def read_text(path):
    data = Path(path).read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def find_tool(name):
    """ffmpeg / ffprobe: a copy in an "ffmpeg" folder next to the program wins, then whatever is installed."""
    for folder in (HERE / "ffmpeg", HERE / "ffmpeg" / "bin"):
        if (folder / f"{name}.exe").is_file():
            return str(folder / f"{name}.exe")
    found = shutil.which(name)
    if not found and os.name == "nt":  # installed a moment ago? this process still has the old PATH
        import winreg
        paths = []
        for root, key in ((winreg.HKEY_CURRENT_USER, "Environment"),
                          (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")):
            try:
                with winreg.OpenKey(root, key) as k:
                    paths.append(os.path.expandvars(winreg.QueryValueEx(k, "Path")[0]))
            except OSError:
                pass
        found = shutil.which(name, path=os.pathsep.join(paths))
    return found


def need_ffmpeg():
    global FFMPEG, FFPROBE
    FFMPEG, FFPROBE = find_tool("ffmpeg"), find_tool("ffprobe")
    if not FFMPEG or not FFPROBE:
        sys.exit(FFMPEG_HELP)


def load_audio(src, audio_index, filters=""):
    """One audio track of the movie as Whisper wants it: 16 kHz mono samples, on the movie's own clock."""
    import wave
    import numpy as np
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "audio.wav"
        # first_pts=0 pads the start when the audio track begins late, so times in the WAV are the
        # movie's own clock - the one the subtitles and the mute filter use
        run([FFMPEG, "-y", "-i", str(src), "-map", f"0:a:{audio_index}", "-ac", "1", "-ar", str(SR),
             "-af", (filters + "," if filters else "") + "aresample=async=1:first_pts=0", str(wav)])
        with wave.open(str(wav), "rb") as wf:
            return np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


# ---------------------------------------------------------------- voice models

def load_voice_models():
    """The voice models offered, from voice-models.txt next to the program: [(name, architecture, weights, settings)]"""
    def read(text):
        rows = [[part.strip() for part in line.split("|")] for line in map(str.strip, text.splitlines())
                if line and not line.startswith("#")]
        return [tuple(r) for r in rows if len(r) == 4 and all(r)]
    p = HERE / "voice-models.txt"
    return (read(read_text(p)) if p.is_file() else []) or read(DEFAULT_VOICE_MODELS)


def voice_model_files(name):
    folder = VOICE_DIR / re.sub(r"[^\w.-]+", "_", name)
    return folder / "model.ckpt", folder / "settings.yaml"


def download_progress(label):
    """For downloads.py's tell(): the progress line of a big download (the window shows it too)."""
    def tell(done, total):
        if total > 5e6:
            print(f"\r    downloading {label}: {done * 100 // total:3d}% of {total / 1e9:.1f} GB", end="", flush=True)
            if done >= total:
                print()
    return tell


def fetch_voice_file(url, dest, label):
    """One of a voice model's files: the ones ProfMute knows are checked (also when they are here already)."""
    pin = downloads.FILES.get(url)
    if downloads.right(dest, pin) if pin else dest.is_file():
        return
    if not pin:
        print(f"    Note: {label} is not one of ProfMute's own models, so its download cannot be checked.")
    downloads.get(url, dest, pin, download_progress(label))


def download_size(url):
    """How big a download is, without downloading it (None when unknown or offline)."""
    import urllib.request
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "ProfMute", "Range": "bytes=0-0"})
        with urllib.request.urlopen(request, timeout=6) as r:
            whole = (r.headers.get("Content-Range") or "").rpartition("/")[2]
            return int(whole) if whole.isdigit() else int(r.headers.get("Content-Length") or 0) or None
    except Exception:
        return None


def list_voice_models():
    out = []
    for name, _, weights, _ in load_voice_models():
        out.append({"name": name, "downloaded": voice_model_files(name)[0].is_file(), "size": download_size(weights)})
    return out


class VoiceRemover:
    """A voice model, downloaded on first use, that takes the voice out of a sound and keeps the rest."""

    def __init__(self, name):
        import torch, yaml
        entry = next((m for m in load_voice_models() if m[0] == name), None)
        if entry is None:
            raise ValueError(f"no voice model called {name!r} in voice-models.txt")
        _, architecture, weights_url, settings_url = entry
        weights, settings = voice_model_files(name)
        fetch_voice_file(settings_url, settings, f"{name} settings")
        fetch_voice_file(weights_url, weights, name)

        class Settings(yaml.SafeLoader):
            """Plain values only, and the tuples these settings files have."""
        Settings.add_constructor("tag:yaml.org,2002:python/tuple",
                                 lambda loader, node: tuple(loader.construct_sequence(node)))
        with open(settings, encoding="utf-8") as f:
            cfg = yaml.load(f, Loader=Settings)
        from voice_separation import build_model
        self.model = build_model(architecture, dict(cfg["model"]))
        state = torch.load(weights, map_location="cpu", weights_only=True)
        for key in ("state", "state_dict", "model_state_dict"):
            if isinstance(state, dict) and key in state:
                state = state[key]
        self.model.load_state_dict(state)
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model.to(self.device).eval()
        audio, inference = cfg["audio"], cfg.get("inference", {})
        self.rate = int(audio["sample_rate"])
        self.chunk = int(inference.get("chunk_size", audio["chunk_size"]))
        self.overlap = int(inference.get("num_overlap", 2))
        self.amp = bool(cfg.get("training", {}).get("use_amp", True))
        self.name = name

    def voice_free(self, audio, rate):
        """audio = samples x channels (1 or 2) at `rate` -> the same sound with the voice taken out."""
        import numpy as np, torch, torchaudio
        from voice_separation import separate
        mix = torch.from_numpy(np.ascontiguousarray(audio.T, dtype=np.float32)).to(self.device)
        if mix.shape[0] == 1:
            mix = mix.repeat(2, 1)                       # the models are trained on stereo
        mix = torchaudio.functional.resample(mix, rate, self.rate)
        voice = separate(self.model, mix, self.chunk, self.overlap, self.amp)
        free = torchaudio.functional.resample(mix - voice, self.rate, rate)
        free = free[:, :len(audio)]
        if free.shape[1] < len(audio):
            free = torch.nn.functional.pad(free, (0, len(audio) - free.shape[1]))
        if audio.shape[1] == 1:
            free = free.mean(dim=0, keepdim=True)
        return free.T.cpu().numpy()


# ---------------------------------------------------------------- writing the clean audio

LOSSLESS = ("truehd", "mlp", "flac", "alac", "wavpack", "tta") # decoded at 32 bits so nothing is lost
_layouts = None


def channel_names(layout, channels):
    """The channels of an audio track in the order ffmpeg decodes them, e.g. ['FL', 'FR', 'FC', ...], or None."""
    global _layouts
    if "+" in layout:
        names = layout.split("+")
    else:
        if _layouts is None:
            listing = run([FFMPEG, "-hide_banner", "-layouts"]).stdout
            table = listing.split("Standard channel layouts:")[-1].splitlines()
            _layouts = dict(line.split()[:2] for line in table if len(line.split()) >= 2 and line.split()[0] != "NAME")
        names = _layouts.get(layout, "").split("+")
    return names if len(names) == channels and all(names) else None


def first_line(e):
    """An error's message, short enough for a log line."""
    return (str(e).strip().splitlines() or [type(e).__name__])[0][:300]


def plain_reason(e):
    """Why something failed, in plain words where the cause is a common one (memory, disk, a locked file)."""
    text = f"{type(e).__name__}: {e}"
    low = text.lower()
    if isinstance(e, MemoryError) or "1455" in text or "paging file" in low or "unable to allocate" in low or "bad_alloc" in low:
        return ("the PC ran out of memory. Close other programs, or run it when the PC is not busy, then make it "
                "again.")
    if "cuda out of memory" in low or "cudaerrormemoryallocation" in low or "out of memory" in low:
        return ("the graphics card ran out of memory. Close other programs that use it (games, video editors), then "
                "make it again.")
    if getattr(e, "errno", None) == 28 or "no space left" in low or "not enough space on the disk" in low:
        return "the disk is full. Make room, then make it again."
    if isinstance(e, PermissionError):
        return (f"a file could not be used ({e.filename or first_line(e)}): another program may have it open. Close "
                "it, then make it again.")
    return first_line(e)


def mute_samples(data, rate, spans, ramp, fills=None):
    """Take the words out of data (frames x channels), in place.

    spans = [(start, end, channels), ...] in seconds. Inside a span those channels are replaced by
    fills[i] (frames of that span's region x those channels: the same sound with the voice removed),
    or by silence when there is no fill. With ramp > 0 the change fades in over `ramp` samples just
    before each span and back out just after it (raised cosine), so the span itself is fully replaced.
    Nothing else is touched.
    """
    import numpy as np
    frames = len(data)
    top = float(np.iinfo(data.dtype).max)
    down = 0.5 + 0.5 * np.cos(np.pi * np.arange(1, ramp + 1) / ramp) if ramp else None   # just under 1 ... 0
    for i, (s, e, targets) in enumerate(spans):
        a, b = region(s, e, rate, ramp, frames)
        if b <= a:
            continue
        gain = np.zeros(b - a, dtype=np.float64)
        if ramp:
            head = min(ramp, int(round(s * rate)) - a)          # fade samples that fit before the span
            tail = min(ramp, b - int(round(e * rate)))          # fade samples that fit after it
            gain[:head] = down[ramp - head:] if head < ramp else down
            if tail > 0:
                gain[len(gain) - tail:] = down[::-1][:tail]
        block = data[a:b, targets].astype(np.float64) * gain[:, None]
        if fills is not None and fills[i] is not None:
            block += fills[i] * top * (1 - gain[:, None])
        data[a:b, targets] = np.clip(np.round(block), -top - 1, top).astype(data.dtype)


def region(s, e, rate, ramp, frames):
    """The samples a span changes, fades included."""
    return max(0, int(round(s * rate)) - ramp), min(frames, int(round(e * rate)) + ramp)


def track_info(src, audio_index):
    """(all streams, the audio track, its channel names or None) of a movie."""
    streams = json.loads(run([FFPROBE, "-v", "error", "-show_entries",
                              "stream=index,codec_type,codec_name,channels,channel_layout,sample_rate,bits_per_raw_sample:"
                              "stream_disposition:stream_tags=language", "-of", "json", str(src)]).stdout)["streams"]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    if audio_index >= len(audio):
        sys.exit(f"the movie has no audio track number {audio_index}")
    track = audio[audio_index]
    layout = track.get("channel_layout", "")
    return streams, track, channel_names(layout, int(track["channels"])) if layout else None


def english_subtitles(stream):
    """A subtitle track inside the movie that is English, or says no language (most often English)."""
    lang = ((stream.get("tags") or {}).get("language") or "").lower()
    return stream["codec_type"] == "subtitle" and lang in ("", "und", "eng", "en")


def forced_tracks(src, streams):
    """The movie's forced English subtitle tracks in text: only the lines for scenes in another language.
    -> {stream index: cues}. A forced track in pictures cannot be read (or cleaned), so it is not here."""
    tracks = {}
    with tempfile.TemporaryDirectory(prefix="profmute-forced-") as tmp:
        for s in streams:
            if not english_subtitles(s) or not (s.get("disposition") or {}).get("forced") or \
                    s.get("codec_name") not in TEXT_SUBS:
                continue
            raw = os.path.join(tmp, f"forced-{s['index']}.srt")
            done = subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(src), "-map", f"0:{s['index']}", "-f", "srt",
                                   raw], capture_output=True)
            if not done.returncode and os.path.isfile(raw):
                tracks[s["index"]] = parse_srt(raw)
    return tracks


def swear_lines(cues, changes=None):
    """The subtitle lines with a word on the list, for choosing the clean word written in its place, which keeps the
    line making sense ("Get the hell out" -> "Get the heck out"). changes: the transcript review's (picks_in_cues): a
    word you kept needs none, and one in or right beside words you muted goes with them, so that a line muted whole
    does not leave a lone "heck". -> [(cue number, [hit number, ...], line with those swears in [brackets], [swear, ...])]
    A cut-off word ("What the f...") is not given one: it is deleted, as in the subtitle file."""
    out = []
    for k, (_, _, text) in enumerate(cues):
        pieces, hits = cue_scan(text)
        keep, delete = (changes or {}).get(k, ((), ()))
        toks, gone = [norm(TAGS.sub("", p))[1] for _, p in pieces], set()
        for phrase in delete:
            if not isinstance(phrase, tuple):
                gone |= {j for i in range(len(toks) - len(phrase) + 1) if toks[i:i + len(phrase)] == list(phrase)
                         for j in range(i - 1, i + len(phrase) + 1)}
        full = {i: (h, n) for h, (i, n, label) in enumerate(hits) if not label.endswith("...") and h not in keep
                and not gone & set(range(i, i + n))}
        if not full:
            continue
        words, numbers, swears, skip = [], [], [], set()
        for i, (_, piece) in enumerate(pieces):
            if i in skip:
                continue
            word = TAGS.sub("", piece)
            if i in full:
                h, n = full[i]
                skip.update(range(i, i + n))
                for j in range(i + 1, i + n):
                    word += ("" if isinstance(pieces[j][1], Glued) else " ") + TAGS.sub("", pieces[j][1])
                core = re.sub(r"[^\w']+$", "", word)
                lead = re.match(r"^[^\w']*", core).group(0)
                swears.append(core[len(lead):])
                numbers.append(h)
                word = f"{lead}[{core[len(lead):]}]{word[len(core):]}"
            if words and isinstance(piece, Glued):
                words[-1] += word
            else:
                words.append(word)
        out.append((k, numbers, " ".join(words), swears))
    return out


def written_words(tracks, gemma, changes=None, chosen=None):
    """Clean words for the swears in subtitles: those chosen already (the ones to be said in the sound), the word
    list's [replacements], then Gemma's (gemma: may it be used; it needs the graphics card to itself), else a plain
    word ("hell" -> "heck"), or none: that word is deleted.
    tracks: {name: cues}, the forced tracks by their stream index and the clean subtitle file as "file", which the
    transcript's changes (picks_in_cues) and chosen {(cue number, hit number): word} are about.
    -> ({name: {(cue number, hit number): clean word}}, {name: lines for the log})"""
    import speak
    swaps, log, todo = {}, {}, []
    for index, cues in tracks.items():
        for k, numbers, line, swears in swear_lines(cues, changes if index == "file" else None):
            mine = [(chosen or {}).get((k, h)) if index == "file" else None for h in numbers]
            if all(mine):
                swaps.setdefault(index, {}).update({(k, h): w for h, w in zip(numbers, mine)})
            else:
                todo.append((index, k, numbers, line, swears, mine))
    if not todo:
        return swaps, log
    found = speak.choose_for_lines([(line, swears) for *_, line, swears, _ in todo], sys.modules[__name__], gemma)
    for (index, k, numbers, line, swears, mine), (picks, by) in zip(todo, found):
        picks = [m or p for m, p in zip(mine, picks)]
        swaps.setdefault(index, {}).update({(k, h): p for h, p in zip(numbers, picks) if p})
        said = ", ".join(f"{sw} -> {p or 'deleted'} ({'as in the sound' if m else b})"
                         for sw, p, b, m in zip(swears, picks, by, mine))
        log.setdefault(index, []).append(f"{stamp(tracks[index][k][0])}  {said}  |  {line}")
    return swaps, log


def forced_subtitles(tracks, swaps, streams, tmp):
    """The forced English subtitle tracks cleaned: each swear swapped for its clean word (see written_words), a
    cut-off one deleted. -> ({stream index: (cleaned .srt, words swapped, words deleted)}, the streams that stay:
    all but the English subtitle tracks, plus those cleaned ones). A track left with no lines goes too."""
    forced = {}
    for index, cues in tracks.items():
        spoken = swaps.get(index, {})
        text, deleted, _ = clean_srt(cues, spoken)
        if not text.strip():
            continue
        path = os.path.join(tmp, f"forced-{index}-clean.srt")
        Path(path).write_text(text + "\n", encoding="utf-8")
        forced[index] = (path, len(spoken), deleted)
    kept = [s for s in streams if not english_subtitles(s) or s["index"] in forced]
    return forced, kept


FRONT = ("FL", "FR", "FLC", "FRC")   # where some mixes leak dialogue besides the centre
PAIRS = (("FL", "FR"), ("FLC", "FRC"), ("BL", "BR"), ("SL", "SR"), ("TFL", "TFR"), ("TBL", "TBR"))


def plan_channels(names, channels, dialogue_only):
    """Which channels a mute changes.

    -> (channels for every word, extra front channels for the words also heard there, words for the log)
    """
    if dialogue_only and names and "FC" in names and channels > 2:
        front = [names.index(n) for n in FRONT if n in names]
        return [names.index("FC")], front, "only the dialogue (centre) channel"
    return list(range(channels)), [], "all channels"


def groups(targets, names):
    """Split channels into stereo pairs (left/right of one pair of speakers) and single channels, for the voice model."""
    targets, out = list(targets), []
    if names:
        for left, right in PAIRS:
            if left in names and right in names and names.index(left) in targets and names.index(right) in targets:
                out.append([names.index(left), names.index(right)])
                targets = [t for t in targets if t not in out[-1]]
    elif len(targets) == 2:
        return [targets]
    return out + [[t] for t in targets]


def work_folder(parent):
    """A new, uniquely named folder for temporary files in `parent`. Made with the folder's normal permissions:
    tempfile.mkdtemp (Python 3.12.4 and later, on Windows) locks a new folder to its owner, and on a network share
    (a NAS) that can lock you out of it, so nothing can be written into it or deleted."""
    for _ in range(100):
        path = Path(parent) / f".profmute-{secrets.token_hex(4)}"
        try:
            path.mkdir()
            return str(path)
        except FileExistsError:
            continue
    raise OSError(f"could not make a temporary folder in {parent}")


def write_clean_audio(src, out, audio_index, spans, fade, dialogue_only, also_front=(), voice=None, speaking=None,
                      sound_only=False, forced=None):
    """Write the ProfMute Edition: every stream of the movie copied as it is, except the cleaned audio track (and
    the movie's own English subtitle tracks, left out: the clean subtitles are a file next to the edition; a forced
    one in text is kept, cleaned with clean words: forced = (forced_tracks(), written_words()'s swaps), chosen before
    the writing, or here with plain words when None).
    sound_only: only the cleaned track instead, lossless (FLAC), sample 0 = the track's first sample (--sound-only:
    FamilyCut cuts its scenes from it and encodes the sound once, itself).

    The track is decoded once to a temporary file on the output drive. Only the muted stretches are
    changed, in place; everything else stays sample for sample as decoded.
    dialogue_only: a surround track is changed in its centre (dialogue) channel only, plus its front
    left/right for the spans whose index is in also_front (the word was heard there too).
    voice: a VoiceRemover; the changed channels then keep their music and effects and lose only the voice.
    fade: each change fades in just before its stretch and out just after it.
    speaking: with --speak, {"sentences", "words", "model", "device"} for speak.speak(): the chosen clean
    words are then said in the actor's voice, laid over the muted track.
    No spans (nothing to mute, not sound_only): an unchanged copy, the sound copied too (only the subtitle tracks
    follow the rules above), so the clean library has the movie or episode as well.
    -> a sentence for the log saying how it was done
    """
    import numpy as np
    streams, track, names = track_info(src, audio_index)
    unchanged = not spans and not sound_only
    channels, rate = int(track["channels"]), int(track["sample_rate"])
    layout = track.get("channel_layout", "")
    wide = track["codec_name"] in LOSSLESS or int(track.get("bits_per_raw_sample") or 0) > 16
    fmt, dtype = ("s32le", np.int32) if wide else ("s16le", np.int16)

    base, front, where = plan_channels(names, channels, dialogue_only)
    plan = [(s, e, base + (front if i in also_front else [])) for i, (s, e) in enumerate(spans)]
    if dialogue_only and base == list(range(channels)):
        where += f" (a {layout or str(channels) + '-channel'} track has no separate dialogue channel)"
    else:
        where += f" of the {layout} track" if base != list(range(channels)) else ""
    if front and also_front:
        where += f", plus front left/right at {len(set(also_front))} spot(s) where the word was heard there too"
    how = f"Muting: {where}" + (f"; the voice removed by {voice.name}, music and effects kept" if voice else ", silenced") + \
          (f", with {FADE * 1000:.0f} ms fades." if fade else ", without fades.")
    if unchanged:
        how = "Nothing to mute: copied as it is, the picture and the sound unchanged."

    duration = float(json.loads(run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "json",
                                     str(src)]).stdout)["format"]["duration"])
    need = duration * rate * channels * np.dtype(dtype).itemsize
    free = shutil.disk_usage(out.parent).free
    if unchanged and free < Path(src).stat().st_size * 1.05 + 200e6:
        sys.exit(f"Not enough free space on the drive of {out.parent}: the copy needs about "
                 f"{Path(src).stat().st_size / 1e9:.1f} GB, and only {free / 1e9:.1f} GB is free.")
    if not unchanged and free < need * 1.1 + 200e6:
        sys.exit(f"Not enough free space on the drive of {out.parent}: writing the clean audio needs a temporary "
                 f"file of about {need / 1e9:.1f} GB plus the ProfMute Edition itself, and only {free / 1e9:.1f} GB is free.")

    tmp = work_folder(out.parent)
    # written beside it as "<name>.part" and put in its place only once complete: a ProfMute Edition being written
    # again (Change and write again, or made again) stays as it was if the writing stops or fails
    part = out.with_name(out.name + ".part")
    try:
        raw = os.path.join(tmp, "audio.raw")
        if unchanged:
            return copy_edition(src, out, part, streams, forced, tmp, how)
        run([FFMPEG, "-y", "-i", str(src), "-map", f"0:a:{audio_index}", "-af", "aresample=async=1:first_pts=0",
             "-f", fmt, "-c:a", "pcm_" + fmt, raw])
        data = np.memmap(raw, dtype=dtype, mode="r+")
        data = data[:data.size - data.size % channels].reshape(-1, channels)
        end = len(data) / rate        # a stretch past the end of the sound (a subtitle line after it): cut short or dropped
        plan = [(s, min(e, end), targets) for s, e, targets in plan if s < end - 0.01]
        ramp, top = int(FADE * rate) if fade else 0, float(np.iinfo(dtype).max)
        fills = None
        if voice:
            fills = []
            for n, (s, e, targets) in enumerate(plan, 1):
                print(f"\r    removing the voice {n}/{len(plan)}", end="", flush=True)
                a, b = region(s, e, rate, ramp, len(data))
                w0, w1 = max(0, a - int(CONTEXT * rate)), min(len(data), b + int(CONTEXT * rate))
                fill = np.zeros((b - a, len(targets)), dtype=np.float64)
                for group in groups(targets, names):
                    sound = data[w0:w1, group].astype(np.float32) / top
                    clean = voice.voice_free(sound, rate)[a - w0:b - w0]
                    for k, c in enumerate(group):
                        fill[:, targets.index(c)] = clean[:, k]
                fills.append(fill)
            print()
        pieces, dialogue = [], None
        if speaking and voice:
            import speak
            dialogue = [names.index("FC")] if names and "FC" in names else list(range(min(2, channels)))
            try:
                pieces = speak.speak(data, rate, top, dialogue, speaking["sentences"], [p[:2] for p in plan], voice,
                                     speaking["model"], speaking["device"], speaking["words"], sys.modules[__name__])
            except Exception as e:   # the ProfMute Edition must still be written: those words stay muted
                speaking["trouble"] = f"Speaking the clean words failed ({plain_reason(e)}); those words were muted instead."
                print("    " + speaking["trouble"])
        mute_samples(data, rate, plan, ramp, fills)
        for first, frames, sound, blend in pieces:     # the spoken words, over the muted track
            now = data[first:first + frames, dialogue].astype(np.float64) / top
            mixed = now * (1 - blend[:, None]) + sound * blend[:, None]
            data[first:first + frames, dialogue] = np.clip(np.round(mixed * top), -top - 1, top).astype(data.dtype)
        data.flush()
        del data

        if sound_only:
            cmd = [FFMPEG, "-y", "-f", fmt, "-ar", str(rate)] + (["-ch_layout", layout] if names else ["-ac", str(channels)])
            run(cmd + ["-i", raw, "-map", "0:a:0", "-c:a", "flac", "-f", "matroska", str(part)])
            os.replace(part, out)
            return how
        # every stream of the movie in its own order, the cleaned track taken from the edited file instead. The
        # movie's own English subtitle tracks still show the words: a forced one in text (the lines for scenes in
        # another language) is kept, each swear swapped for a clean word (chosen before, see written_words); the others are left out (the clean
        # subtitles are written next to the edition instead; a picture track cannot be cleaned)
        tracks, swaps = forced if forced is not None else (forced_tracks(src, streams), None)
        if swaps is None:
            swaps = written_words(tracks, False)[0]
        forced, kept = forced_subtitles(tracks, swaps, streams, tmp)
        dropped = sum(1 for s in streams if english_subtitles(s)) - len(forced)
        if dropped:
            how += f" The movie's own English subtitle track(s) left out ({dropped}), as they would still show the words."
        if forced:
            swapped, deleted = sum(f[1] for f in forced.values()), sum(f[2] for f in forced.values())
            how += " Its forced English subtitles (the lines for scenes in another language) kept, cleaned: " + \
                   (f"{swapped} word(s) replaced with clean ones" + (f", {deleted} word(s) deleted" if deleted else "")
                    if swapped or deleted else "nothing to change") + "."
        streams = [s for s in streams if s in kept]
        position = next(i for i, s in enumerate(streams) if s is track)
        cmd = [FFMPEG, "-y", "-i", str(src), "-f", fmt, "-ar", str(rate)]
        cmd += ["-ch_layout", layout] if names else ["-ac", str(channels)]
        cmd += ["-i", raw]
        cleaned = {}                                  # stream index -> input number of its cleaned copy
        for index, (path, *_) in forced.items():
            cleaned[index] = 2 + len(cleaned)
            cmd += ["-i", path]
        subs_in, more = subtitle_input(src, streams, cleaned, 2 + len(cleaned))
        cmd += more
        for i, s in enumerate(streams):
            cmd += ["-map", "1:a:0" if i == position else f"{cleaned[s['index']]}:s:0" if s["index"] in cleaned
                    else f"{subs_in}:{s['index']}" if s["codec_type"] == "subtitle" else f"0:{s['index']}"]
        # naming any stream's metadata switches off ffmpeg's automatic copy for all of them, so name each one
        for i, s in enumerate(streams):
            cmd += [f"-map_metadata:s:{i}", f"0:s:{s['index']}"]
        flags = "+".join(k for k, v in (track.get("disposition") or {}).items() if v == 1) or "0"
        cmd += ["-map_metadata", "0", "-map_chapters", "0", "-c", "copy", f"-disposition:a:{audio_index}", flags,
                f"-c:a:{audio_index}", "aac", f"-b:a:{audio_index}", "384k"]
        subs = [s for s in streams if s["codec_type"] == "subtitle"]
        for k, s in enumerate(subs):                  # a cleaned copy: the original's forced/default flags
            if s["index"] in cleaned:
                cmd += [f"-c:s:{k}", "srt", f"-disposition:s:{k}", "+".join(
                    f for f, v in (s.get("disposition") or {}).items() if v == 1) or "0"]
        cmd += ["-f", "matroska", str(part)]
        run(cmd)
        os.replace(part, out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        part.unlink(missing_ok=True)          # stopped or failed: the half-written file goes, the edition stays
    return how


def subtitle_input(src, streams, cleaned, number):
    """The movie's own subtitle tracks that are copied into the edition, read from a second opening of the movie: input
    `number`. Taken from the same opening as the picture, their long silences throw ffmpeg's pacing off, and the sound
    ends up stored minutes away from the picture it goes with (a player that has Plex convert the movie as it plays
    then stalls looking for it). Read on their own, every track is stored beside the moment it plays, as in the movie.
    -> (input number, the arguments that open it), or (0, []) with no such track."""
    if not any(s["codec_type"] == "subtitle" and s["index"] not in cleaned for s in streams):
        return 0, []
    return number, ["-i", str(src)]


def copy_edition(src, out, part, streams, forced, tmp, how):
    """write_clean_audio with nothing to mute: every stream copied as it is into part, then put in place as out, with
    the subtitle tracks as in an edition with mutes (the English ones left out, a forced one in text kept and cleaned).
    -> how, with what was done to the subtitle tracks."""
    tracks, swaps = forced if forced is not None else (forced_tracks(src, streams), None)
    if swaps is None:
        swaps = written_words(tracks, False)[0]
    forced, kept = forced_subtitles(tracks, swaps, streams, tmp)
    dropped = sum(1 for s in streams if english_subtitles(s)) - len(forced)
    if dropped:
        how += f" The movie's own English subtitle track(s) left out ({dropped}), as they could still show swear words."
    if forced:
        swapped, deleted = sum(f[1] for f in forced.values()), sum(f[2] for f in forced.values())
        how += " Its forced English subtitles (the lines for scenes in another language) kept" + \
               (f", cleaned: {swapped} word(s) replaced with clean ones" + (f", {deleted} word(s) deleted" if deleted else "")
                if swapped or deleted else "") + "."
    streams = [s for s in streams if s in kept]
    cmd = [FFMPEG, "-y", "-i", str(src)]
    cleaned = {}                                  # stream index -> input number of its cleaned copy
    for index, (path, *_) in forced.items():
        cleaned[index] = 1 + len(cleaned)
        cmd += ["-i", path]
    subs_in, more = subtitle_input(src, streams, cleaned, 1 + len(cleaned))
    cmd += more
    for s in streams:
        cmd += ["-map", f"{cleaned[s['index']]}:s:0" if s["index"] in cleaned else f"{subs_in}:{s['index']}"
                if s["codec_type"] == "subtitle" else f"0:{s['index']}"]
    for i, s in enumerate(streams):
        cmd += [f"-map_metadata:s:{i}", f"0:s:{s['index']}"]
    cmd += ["-map_metadata", "0", "-map_chapters", "0", "-c", "copy"]
    # every track's flags (default, forced...) as in the movie: given none, ffmpeg marks the first track of a kind
    # as the default itself, and a player then turns on, say, the French subtitles
    for i, s in enumerate(streams):
        cmd += [f"-disposition:{i}", "+".join(f for f, v in (s.get("disposition") or {}).items() if v == 1) or "0"]
    subs = [s for s in streams if s["codec_type"] == "subtitle"]
    for k, s in enumerate(subs):
        if s["index"] in cleaned:
            cmd += [f"-c:s:{k}", "srt"]
    cmd += ["-f", "matroska", str(part)]
    run(cmd)
    os.replace(part, out)
    return how


def front_heard(model, src, audio_index, spans, names):
    """Indexes of the spans whose word Whisper also hears in the front left/right speakers (centre left out)."""
    if not names or "FC" not in names or "FL" not in names or "FR" not in names:
        return set()
    sides = load_audio(src, audio_index, "pan=mono|c0=0.5*FL+0.5*FR")
    heard = set()
    for i, (s, e, *_) in enumerate(spans):
        print(f"\r    listening to the front left/right speakers {i + 1}/{len(spans)}", end="", flush=True)
        a = max(0.0, s - 2)
        found = find_hits(transcribe(model, sides[int(a * SR):int((e + 2) * SR)], a))
        if any(overlaps(h, (s, e), 0) for h in found):
            heard.add(i)
    print()
    return heard


def stamp(t):
    t = round(t, 2)
    return f"{int(t // 3600):02d}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


CONTRACTION = re.compile(r"(he|she|we|they|you|i|it|who|that|there|what)['’](ll|d|s|re|ve|m)")


def norm(word):
    """(raw, tok): lowercased with the outer punctuation stripped, and the letters only. A pronoun's
    contraction keeps its apostrophe ("he'll"), so it is never read as a word on the list ("hell")."""
    raw = word.lower().strip(STRIP)
    if CONTRACTION.fullmatch(raw):
        return raw, raw.replace("’", "'")
    return raw, re.sub(r"[^a-z]", "", raw)


# ---------------------------------------------------------------- word list

class WordListError(ValueError):
    pass


class Rules:
    """A loaded word list. words/censored/cutoff are single regexes, phrases a list of regex lists."""
    def __init__(self, words, phrases, censored, cutoff, source, replacements=()):
        star = lambda entry: "[a-z]*".join(re.escape(part) for part in entry.split("*"))
        either = lambda patterns: re.compile("|".join(f"(?:{p})" for p in patterns) or "(?!)")
        self.words = either(star(w) for w in words)
        self.phrases = [[re.compile(star(w)) for w in phrase] for phrase in phrases]
        self.censored = either(censored)
        self.cutoff = either(re.escape(c) for c in cutoff)
        # [replacements]: (pattern for the swear's words, space-separated letters only, its clean word)
        self.replacements = [(re.compile(" ".join(star(w) for w in pattern)), clean) for pattern, clean in replacements]
        self.source = source
        self.summary = f"{len(words)} words, {len(phrases)} phrases" + \
                       (f", {len(replacements)} replacements" if replacements else "")

    def replacement(self, swear):
        """The word list's own clean word for a swear (its words as heard), or None."""
        tok = " ".join(norm(w)[1] for w in swear.split())
        return next((clean for pattern, clean in self.replacements if pattern.fullmatch(tok)), None)


def parse_words(text, source):
    """Read a word list (see DEFAULT_WORDS for the format). Raises WordListError naming every bad line."""
    sections = {"words": "words", "word": "words", "phrases": "words", "phrase": "words",
                "censored": "censored", "cutoff": "cutoff", "replacements": "replacements", "replacement": "replacements"}
    section, words, phrases, censored, cutoff, replacements, problems = "words", [], [], [], [], [], []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        header = re.fullmatch(r"\[(.+)\]", line)
        if header:
            section = sections.get(re.sub(r"[^a-z]", "", header.group(1).lower()))
            if section is None:
                problems.append(f"line {n}: unknown section {line} "
                                "(use [words], [phrases], [censored], [cut-off] or [replacements])")
            continue
        if section is None:
            continue
        if section == "replacements":
            swear, eq, clean = line.partition("=")
            pattern = [re.sub(r"[^a-z*]", "", w) for w in swear.lower().split()]
            clean = " ".join(clean.split())
            if not eq or not pattern or any(not p.replace("*", "") for p in pattern) or not re.search(r"[A-Za-z]", clean):
                problems.append(f"line {n}: a replacement is written as  swear = clean word  : {line}")
            else:
                replacements.append((pattern, clean))
            continue
        if section == "censored":
            try:
                re.compile(line)
                censored.append(line)
            except re.error as e:
                problems.append(f"line {n}: not a valid regular expression ({e}): {line}")
            continue
        entries = [re.sub(r"[^a-z*]", "", w) for w in line.lower().split()]
        entries = [e for e in entries if e]
        if not entries or any(not e.replace("*", "") for e in entries):
            problems.append(f"line {n}: every word needs at least one letter: {line}")
        elif section == "cutoff":
            cutoff += [e.replace("*", "") for e in entries]
        elif len(entries) == 1:
            words.append(entries[0])
        else:
            phrases.append(entries)
    if not problems and not words and not phrases:
        problems.append("the list has no words in it")
    rules = None if problems else Rules(words, phrases, censored, cutoff, source, replacements)
    if rules and replacements:   # a clean word that is itself on the list would put a swear back
        global RULES
        saved, RULES = globals().get("RULES"), rules       # find_hits reads the list in force
        try:
            for pattern, clean in replacements:
                if find_hits([(i, i + 0.5, w, *norm(w)) for i, w in enumerate(clean.split())]):
                    problems.append(f"the replacement for {' '.join(pattern)} is itself on the list: {clean}")
        finally:
            RULES = saved
    if problems:
        raise WordListError("\n".join(problems))
    return rules


RULES = parse_words(DEFAULT_WORDS, "built-in list")


def use_words(path=None):
    """Load the word list: the given file, else words.txt next to the program, else the built-in list."""
    global RULES
    p = Path(path) if path else HERE / "words.txt"
    if path and not p.is_file():
        sys.exit(f"word list not found: {p}")
    try:
        RULES = parse_words(read_text(p), str(p)) if p.is_file() else parse_words(DEFAULT_WORDS, "built-in list")
    except WordListError as e:
        sys.exit(f"Problem in the word list {p}:\n{e}")
    return RULES


INNOCENT_BEFORE = {"cum": ("laude",), "cock": ("a doodle",)}   # innocent before these: "summa cum laude", "cock-a-doodle-doo"


def match_len(toks, i, gap_ok=None):
    """How many tokens starting at i make up one profanity hit (0 = none). toks = [(raw, tok), ...]"""
    for ph in RULES.phrases:
        n = len(ph)
        chunk = toks[i:i + n]
        if len(chunk) == n and all(p.fullmatch(c[1]) for p, c in zip(ph, chunk)) \
           and (gap_ok is None or all(gap_ok(i + k) for k in range(n - 1))):
            return n
    raw, tok = toks[i]
    after = [t[1] for t in toks[i + 1:i + 4]]
    if tok in INNOCENT_BEFORE and any(after[:len(s.split())] == s.split() for s in INNOCENT_BEFORE[tok]):
        return 0
    return 1 if RULES.words.fullmatch(tok) or RULES.censored.fullmatch(raw) else 0


def find_hits(words, tag=""):
    """words = [(start, end, text, raw, tok), ...]  ->  hits = [(start, end, text, tag), ...]"""
    toks = [w[3:] for w in words]
    gap_ok = lambda k: words[k + 1][0] - words[k][1] <= MAX_GAP
    hits, i = [], 0
    while i < len(words):
        n = match_len(toks, i, gap_ok)
        if n:
            hits.append((words[i][0], words[i + n - 1][1], " ".join(w[2] for w in words[i:i + n]), tag))
        i += n or 1
    return hits


# ---------------------------------------------------------------- models

def load_models():
    """The models the window offers, from models.txt next to the program: [(name, note), ...]"""
    def read(text):
        rows = [line.partition("|") for line in map(str.strip, text.splitlines()) if line and not line.startswith("#")]
        return [(name.strip(), note.strip()) for name, _, note in rows if name.strip()]
    p = HERE / "models.txt"
    return (read(read_text(p)) if p.is_file() else []) or read(DEFAULT_MODELS)


def list_models():
    """What the window shows for each model: is it on this PC already, and how big is the download.

    Where a model lives is faster-whisper's business, and its size Hugging Face's: both are asked
    here, nothing is hard-coded, so a moved or new model needs no change to ProfMute.
    """
    from faster_whisper import utils
    known = getattr(utils, "_MODELS", {})
    out = []
    for name, note in load_models():
        info = {"name": name, "note": note, "downloaded": False, "size": None, "problem": None}
        if os.path.isdir(name):
            info["downloaded"] = True
            info["size"] = sum(f.stat().st_size for f in Path(name).rglob("*") if f.is_file())
        else:
            repo = name if "/" in name else known.get(name)
            if repo is None:
                info["problem"] = "unknown model name"
            else:
                info["downloaded"] = downloads.whisper_here(name)
                try:
                    from huggingface_hub import HfApi
                    files = HfApi().model_info(repo, files_metadata=True, timeout=6).siblings
                    info["size"] = sum(f.size or 0 for f in files) or None
                except Exception:
                    pass  # offline, or the repository has moved: the size is simply unknown
        out.append(info)
    return out


def load_model(name, want):
    """Load a Whisper model on the NVIDIA GPU when there is a usable one, else on the CPU.

    -> (model, words describing where it runs)
    """
    import ctranslate2
    import numpy as np
    from faster_whisper import WhisperModel
    try:
        gpu = want != "cpu" and ctranslate2.get_cuda_device_count() > 0
    except Exception:
        gpu = False
    if want == "cuda" and not gpu:
        sys.exit("--device cuda: no NVIDIA GPU was found")
    try:
        files = downloads.whisper(name)
    except Exception as e:
        sys.exit(f"could not load the model '{name}': {first_line(e)}")
    why = "no NVIDIA GPU found"
    if gpu:
        try:
            kind = "float16" if "float16" in ctranslate2.get_supported_compute_types("cuda") else "default"
            model = WhisperModel(files, device="cuda", compute_type=kind)
            # the GPU libraries are only loaded on first use, so use it once before trusting it
            list(model.transcribe(np.zeros(SR, dtype=np.float32), language="en")[0])
            return model, "the NVIDIA GPU"
        except Exception as e:
            if want == "cuda":
                sys.exit(f"the NVIDIA GPU could not be used: {first_line(e)}")
            print(f"    The NVIDIA GPU could not be used: {first_line(e)}")
            why = "the NVIDIA GPU could not be used"
    try:
        model = WhisperModel(files, device="cpu", compute_type="int8", cpu_threads=max(2, (os.cpu_count() or 4) // 2))
    except Exception as e:
        sys.exit(f"could not load the model '{name}': {first_line(e)}")
    return model, f"the CPU ({why}). This is much slower; a smaller model such as small.en will help"


def transcribe(model, samples, offset=0.0, progress=False, **kw):
    segs, info = model.transcribe(samples, language="en", word_timestamps=True,
                                  condition_on_previous_text=False, **kw)
    words = []
    for seg in segs:
        for w in seg.words:
            words.append((w.start + offset, w.end + offset, w.word.strip(), *norm(w.word)))
        if progress:
            print(f"\r    {min(100.0, seg.end / info.duration * 100):3.0f}%", end="", flush=True)
    if progress:
        print()
    return words


# ---------------------------------------------------------------- subtitles

def sidecar_srt(src):
    """The subtitle file sitting next to a movie (<name>.en.srt, .eng.srt or .srt), or None."""
    for suffix in (".en.srt", ".eng.srt", ".srt"):
        p = src.with_name(src.stem + suffix)
        if p.is_file():
            return p
    return None


# ---------------------------------------------------------------- where a ProfMute Edition goes (Plex-friendly)
# A clean movie is a Plex edition of the movie: "Iron Man (2008) {edition-ProfMute}.mkv". Plex then lists it as a
# movie of its own with its own watch progress, instead of a second copy of the original that shows up twice in
# Continue Watching. Plex has no editions for single episodes, only for a whole show, set on the show's folder:
# a clean episode goes in "<Show> {edition-ProfMute}\Season N\", under its own name.
# With the Plex libraries set (in the window: "Plex libraries..."), ProfMute Editions go to the editions libraries.

EDITION = "ProfMute"
FAMILYCUT = "FamilyCut"      # the edition's name when the FamilyCut check (talk about sex) was run on the movie too
EPISODE = re.compile(r"(?i)\bs(\d{1,3})[ ._-]?e\d{1,4}\b|\b(\d{1,2})x\d{2,3}\b")   # S01E02, s01.e02, 1x02
SEASON = re.compile(r"(?i)^(season[ ._-]*\d+|specials?|s\d{1,3})$")              # a season folder's name
LIBRARIES = ("movies", "clean_movies", "tv", "clean_tv")                         # keys of the saved setting


def load_libraries():
    """The Plex library folders chosen in the window: {"movies", "clean_movies", "tv", "clean_tv"} (missing = not set)."""
    try:
        saved = logins.read(HERE / "profmute_gui.json").get("libraries") or {}
    except Exception:
        return {}
    return {k: str(saved[k]).strip() for k in LIBRARIES if isinstance(saved.get(k), str) and saved[k].strip()}


def load_plex():
    """The Plex server set in the window ("Plex libraries..."): {"url", "token"}, or {} when not set."""
    try:
        plex = logins.read(HERE / "profmute_gui.json").get("plex") or {}
    except Exception:
        return {}
    ok = isinstance(plex, dict) and all(isinstance(plex.get(k), str) and plex[k].strip() for k in ("url", "token"))
    return {"url": plex["url"].strip(), "token": plex["token"].strip()} if ok else {}


def tell_plex(out, edition=EDITION):
    """A ProfMute Edition was written: ask the Plex server, when one is set, to scan its folder so it shows up at once.
    Never fails the job: the copy is made either way."""
    plex = load_plex()
    if not plex:
        return
    import plexscan
    try:
        said = plexscan.scan(plex["url"], plex["token"], Path(out).parent, "ProfMute")
        print(said or f"Plex: the {edition} Edition is not in one of the server's libraries, so Plex was not asked to scan.")
    except plexscan.PlexError as e:
        print(f"Plex could not be told about the {edition} Edition: {e}")


def _key(p):
    return os.path.normcase(os.path.abspath(str(p))).rstrip("\\/")


def inside(path, root):
    """path is root or somewhere below it (no resolving: a mapped network drive stays a drive letter)."""
    if not root:
        return False
    p, r = _key(path), _key(root)
    return p == r or p.startswith(r + os.sep)


def _parts(path, root):
    """The folder names from root down to path."""
    return list(Path(os.path.relpath(os.path.abspath(str(path)), os.path.abspath(str(root)))).parts) \
        if _key(path) != _key(root) else []


def with_edition(name, edition=EDITION):
    """name with ProfMute's edition tag (or FamilyCut's): an edition it has already keeps it ({edition-Extended ProfMute})."""
    m = re.search(r"\{edition-([^}]*)\}", name, re.IGNORECASE)
    if m:
        if edition.lower() in m.group(1).lower():
            return name
        return f"{name[:m.start()]}{{edition-{m.group(1).strip()} {edition}}}{name[m.end():]}"
    return f"{name} {{edition-{edition}}}"


def clean_stem(stem):
    """The ProfMute Edition's file name (no extension) beside the original: a movie's edition name, or <episode>.clean
    for an episode with no show folder to put it in."""
    return stem + ".clean" if EPISODE.search(stem) else with_edition(stem)


def _title(name):
    """A name cut down for comparing: the part before a year or tag, letters and digits only."""
    return re.sub(r"[^a-z0-9]", "", re.split(r"[([{]", name.lower())[0])


def is_episode(src, libraries=None):
    """A TV episode (else a movie): inside the TV library, or (outside both libraries) S01E02 / 1x02 in its name."""
    libs = libraries or {}
    if inside(src, libs.get("tv")):
        return True
    if inside(src, libs.get("movies")):
        return False
    return EPISODE.search(Path(src).stem) is not None


def _show(src, libs):
    """An episode's show: (its show folder or None, the show's name, the folders below the show: season...)."""
    src = Path(src)
    m = EPISODE.search(src.stem)
    season = int(m.group(1) or m.group(2)) if m else None
    if inside(src, libs.get("tv")) and _parts(src.parent, libs["tv"]):
        parts = _parts(src.parent, libs["tv"])
        show, below = Path(libs["tv"]) / parts[0], parts[1:]
    elif SEASON.match(src.parent.name) and src.parent.parent != src.parent.parent.parent:
        show, below = src.parent.parent, [src.parent.name]
    elif _title(src.parent.name) and _title(src.stem).startswith(_title(src.parent.name)) \
            and src.parent != src.parent.parent:
        show, below = src.parent, []
    else:
        show, below = None, []
    name = show.name if show else (re.sub(r"[ ._-]+$", "", src.stem[:m.start()]).replace(".", " ").strip() if m else "")
    if not below and season is not None:                  # Plex wants each episode in a season folder
        below = [f"Season {season}"]
    return show, name, below


def _movie_folders(src, libs):
    """The folder(s) a clean movie goes in, inside an editions library: those it is in inside the Movies library, else its
    own folder (one named like it), else a new one named after it."""
    src = Path(src)
    if inside(src, libs.get("movies")) and _parts(src.parent, libs["movies"]):
        return _parts(src.parent, libs["movies"])
    if _title(src.parent.name) and _title(src.stem).startswith(_title(src.parent.name)):
        return [src.parent.name]
    return [src.stem.rstrip(". ") or src.stem]


def clean_names(src, libraries=None, out_dir=None, keep_layout=False, root=None, edition=EDITION):
    """Where the ProfMute Edition of src goes (first), then the other places a ProfMute Edition of it may already be (for
    "skip movies that already have a ProfMute Edition"); edition=FAMILYCUT: the same for a FamilyCut Edition, named and
    placed as FamilyCut does it. out_dir: the batch's output folder (keep_layout: the folders
    below root, the folder that was added, are made again inside it); else the editions library, else beside it."""
    src, libs = Path(src), libraries or {}
    loose = src.stem + (".clean.mkv" if edition == EDITION else f" {{edition-{edition}}}.mkv")    # an episode with no show folder
    if is_episode(src, libs):
        show, name, below = _show(src, libs)
        file = src.stem + ".mkv"
        if out_dir and not keep_layout:
            first = Path(out_dir) / loose       # all in one folder: no show folder to mark
        elif out_dir and name:
            base = Path(out_dir)
            if root and show and inside(show, root) and _key(show) != _key(root):
                base = base.joinpath(*_parts(show.parent, root))
            first = base.joinpath(with_edition(name, edition), *below, file)
        elif out_dir:
            first = Path(out_dir) / loose
        elif libs.get("clean_tv") and name:
            first = Path(libs["clean_tv"]).joinpath(with_edition(name, edition), *below, file)
        elif show:
            first = show.parent.joinpath(with_edition(show.name, edition), *below, file)
        else:
            first = src.with_name(loose)
        others = [show.parent.joinpath(with_edition(show.name, edition), *below, file)] if show else []
        if libs.get("clean_tv") and name:
            others.append(Path(libs["clean_tv"]).joinpath(with_edition(name, edition), *below, file))
    else:
        file = with_edition(src.stem, edition) + ".mkv"
        if out_dir and keep_layout and root and inside(src.parent, root) and _key(src.parent) != _key(root):
            first = Path(out_dir).joinpath(*_parts(src.parent, root), file)
        elif out_dir and keep_layout:
            first = Path(out_dir) / (src.stem.rstrip(". ") or src.stem) / file
        elif out_dir:
            first = Path(out_dir) / file
        elif libs.get("clean_movies"):
            first = Path(libs["clean_movies"]).joinpath(*_movie_folders(src, libs), file)
        else:
            first = src.with_name(file)
        others = [src.with_name(file)]
        if libs.get("clean_movies"):
            others.append(Path(libs["clean_movies"]).joinpath(*_movie_folders(src, libs), file))
    if edition == EDITION:
        others.append(src.with_name(src.stem + ".clean.mkv"))          # the name before 1.6.0
    seen, out = set(), []
    for p in [first] + others:
        if _key(p) not in seen:
            seen.add(_key(p))
            out.append(p)
    return out


def is_clean_copy(path, libraries=None):
    """A file ProfMute wrote (never input): named <name>.clean.*, carrying ProfMute's edition tag in its name or a
    folder name above it, or inside an editions library."""
    path, libs = Path(path), libraries or {}
    name = path.name.lower()
    if name.endswith(".clean" + path.suffix.lower()) or ".clean." in name:
        return True
    tag = re.compile(r"\{edition-[^}]*" + EDITION.lower() + r"[^}]*\}")
    if any(tag.search(part.lower()) for part in path.parts):
        return True
    return inside(path, libs.get("clean_movies")) or inside(path, libs.get("clean_tv"))


def find_subtitle(src, tmp):
    """Sidecar .srt next to the movie, else an English text subtitle track inside it. (path, description)"""
    p = sidecar_srt(src)
    if p:
        return p, p.name
    r = run([FFPROBE, "-v", "error", "-select_streams", "s",
             "-show_entries", "stream=codec_name:stream_tags=language", "-of", "json", str(src)])
    streams = json.loads(r.stdout or "{}").get("streams", [])
    text = [k for k, s in enumerate(streams) if s.get("codec_name") in TEXT_SUBS]
    eng = [k for k in text if streams[k].get("tags", {}).get("language", "").lower() in ("en", "eng")]
    if not text:
        return None, None
    k = (eng or text)[0]
    p = Path(tmp) / "embedded.srt"
    run([FFMPEG, "-y", "-i", str(src), "-map", f"0:s:{k}", "-f", "srt", str(p)])
    return p, f"subtitle track {k} inside the file"


def has_subtitles(src):
    """There are English subtitles the checks can read: a .srt next to the movie, or a text track inside it (not one
    with only the forced lines)."""
    if sidecar_srt(Path(src)):
        return True
    r = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "s", "-show_entries",
                        "stream=codec_type,codec_name:stream_disposition=forced:stream_tags=language", "-of", "json", str(src)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        streams = json.loads(r.stdout or "{}").get("streams", [])
    except ValueError:
        return False
    return any(s.get("codec_name") in TEXT_SUBS and english_subtitles(s) and not (s.get("disposition") or {}).get("forced")
               for s in streams)


def find_subsync():
    """SubSync (it puts subtitles in step with their movie; it comes with ProfMute): (its Python, subsync.py), from
    SUBSYNC_DIR, where its installer puts it, or next to this program's folder. None when it is not there."""
    for d in (os.environ.get("SUBSYNC_DIR"), Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "SubSync",
              HERE.parent / "SubSync"):
        if not d or not (Path(d) / "subsync.py").exists():
            continue
        for py in (Path(d) / ".venv" / "Scripts" / "python.exe", Path(d) / ".venv" / "bin" / "python"):
            if py.exists():
                return py, Path(d) / "subsync.py"
    return None


def subsync(src, srt, words):
    """SubSync puts the subtitle file in step with the movie by the words Whisper has just heard (no second listen),
    so the double-check lines up line by line, also for subtitles made for another cut of the movie. SubSync's own
    setting decides whether the original is kept. -> (what it said, or None when it is not on this PC; True when it
    rewrote the file)"""
    found = find_subsync()
    if not found:
        return None, False
    py, script = found
    with tempfile.TemporaryDirectory() as tmp:
        heard, out = Path(tmp) / "heard.json", Path(tmp) / "result.json"
        heard.write_text(json.dumps([[round(w[0], 3), round(w[1], 3), w[2]] for w in words]), encoding="utf-8")
        r = subprocess.run([str(py), "-u", str(script), str(src), "--srt", str(srt), "--method", "thorough",
                            "--heard", str(heard), "--keep-as-set", "--json", str(out)], cwd=str(script.parent),
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            res = json.loads(out.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            res = {"error": f"it stopped with code {r.returncode}"}
    if res.get("error"):
        return f"could not check them ({res['error']}); they are used as they are", False
    return res["text"], bool(res.get("written"))


def parse_srt(path):
    """-> cues = [(start, end, text), ...]; text keeps its line breaks"""
    text = read_text(path)
    t = r"(\d+):(\d\d):(\d\d)[,.](\d{1,3})"
    cues = []
    for block in re.split(r"\n\s*\n", text.replace("\r", "")):
        m = re.search(t + r"\s*-->\s*" + t + r"[^\n]*\n(.*)", block, re.S)
        if m:
            g = m.groups()
            secs = lambda h, mi, s, ms: int(h) * 3600 + int(mi) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000
            lines = [ln.strip() for ln in g[8].split("\n")]
            cues.append((secs(*g[0:4]), secs(*g[4:8]), "\n".join(ln for ln in lines if ln)))
    return cues


def flat(text):
    """A cue on one line, for messages and the log."""
    return " ".join(TAGS.sub("", text).split())


class Glued(str):
    """A piece of a hyphenated subtitle word, after the first: written straight after the piece before it."""


HYPHEN = re.compile(r"(?<=[A-Za-z*])-(?=[A-Za-z*])")


def split_hyphens(n, piece):
    """A hyphenated word that is not on the list as a whole but has a word on the list as one of its parts, as
    pieces of their own: "fat-ass," -> "fat-", "ass," (the hyphen stays with the part before it), as Whisper
    hears it ("fat", "-ass"). A word on the list as a whole ("fucked-up", "dumb-ass") stays one piece, so it
    goes as a whole, and so does a bleeped spelling ("f**k-ing")."""
    lead, body, trail = SPLIT_TAGS.match(piece).groups()
    parts = HYPHEN.split(body)
    hit = lambda w: bool(RULES.words.fullmatch(norm(w)[1]) or RULES.censored.fullmatch(norm(w)[0]))
    if len(parts) < 2 or hit(body) or not any(RULES.words.fullmatch(norm(x)[1]) for x in parts):
        return [(n, piece)]
    parts = [x + "-" for x in parts[:-1]] + [parts[-1]]
    parts[0], parts[-1] = lead + parts[0], parts[-1] + trail
    return [(n, parts[0])] + [(n, Glued(x)) for x in parts[1:]]


class Whole(list):
    """A muted line's words in a subtitle: all of them go, also around a swear that is deleted by itself."""


def cue_scan(text):
    """Split one subtitle cue into words and find its profanity.

    -> (pieces = [(line number, word as written), ...],
        hits   = [(index of first piece, number of pieces, label), ...]; cut-off words get a '...' label)
    A hyphenated word with a word on the list inside ("fat-ass") is split into pieces (see split_hyphens).
    """
    pieces = [x for n, line in enumerate(text.split("\n")) for p in PIECE.findall(line) for x in split_hyphens(n, p)]
    toks = [norm(TAGS.sub("", p)) for _, p in pieces]
    hits, i = [], 0
    while i < len(toks):
        n = match_len(toks, i)
        if n:
            hits.append((i, n, " ".join(t[0] for t in toks[i:i + n])))
        elif RULES.cutoff.fullmatch(toks[i][1]) and re.search(r"(\.\.\.|…|-|—)\W*$", TAGS.sub("", pieces[i][1])):
            hits.append((i, 1, toks[i][0] + "..."))
        i += n or 1
    return pieces, hits


def cue_hits(text):
    """Profanity in one subtitle cue -> list of labels."""
    return [label for _, _, label in cue_scan(text)[1]]


def clean_cue(text, spoken=None, keep=(), delete=()):
    """One subtitle cue with its profanity deleted. -> (new text, '' if nothing is left; words deleted)

    The words are simply removed. A deleted word hands its sentence-ending punctuation to the word
    before it ("Oh, shit." -> "Oh."), and the next word is capitalized when the sentence now starts
    there ("Damn it." -> "It."). Lines and cues with no words left are dropped.
    spoken = {hit number in this cue: clean word said in its place}: those are swapped, not deleted
    ("Fuck no." -> "Heck no.").
    From the transcript review: keep = hit numbers left as they are; delete = phrases ([tok, ...]) deleted too, or
    swapped for a word said in their place: ([tok, ...], word).
    """
    pieces, hits = cue_scan(text)
    hits = [(h, x) for h, x in enumerate(hits) if h not in keep]       # numbered by their place in cue_scan
    toks = [norm(TAGS.sub("", p))[1] for _, p in pieces]
    taken = {x[0] + k for _, x in hits for k in range(x[1])}
    spoken = dict(spoken or {})
    for j, phrase in enumerate(delete):
        phrase, word = phrase if isinstance(phrase, tuple) else (phrase, None)
        n = len(phrase)
        i = next((i for i in range(len(toks) - n + 1) if toks[i:i + n] == list(phrase)
                  and (isinstance(phrase, Whole) or not taken & set(range(i, i + n)))), None)
        if i is not None:
            hits.append((("said", j), (i, n, " ".join(phrase))))
            if word:
                spoken[("said", j)] = word
            taken |= set(range(i, i + n))
    if not hits:
        return text, 0
    swap = {i: (n, spoken[h]) for h, (i, n, _) in hits if h in spoken}
    absorbed = {i + k for i, (n, _) in swap.items() for k in range(1, n)}     # the rest of a swapped phrase
    drop = {i + k for h, (i, n, _) in hits if h not in spoken for k in range(n)}
    head = []                # the first piece of the hyphenated word each piece belongs to (itself, mostly)
    for i, (_, piece) in enumerate(pieces):
        head.append(head[-1] if isinstance(piece, Glued) and head else i)
    kept = []                # [line number, lead tags, body, trail tags, piece number] of the words that stay
    carry, capitalize = "", False   # tags/quotes owed to the next kept word; capitalize it?
    for i, (line, piece) in enumerate(pieces):
        lead, body, trail = SPLIT_TAGS.match(piece).groups()
        if i in absorbed:
            continue
        if i in drop and isinstance(piece, Glued) and kept and head[kept[-1][4]] == head[i] and \
                not (i + 1 < len(pieces) and isinstance(pieces[i + 1][1], Glued)):
            kept[-1][2] = kept[-1][2].rstrip("-")         # "fat-ass" -> "fat": the hyphen goes with the last part
        if i in swap:
            n, clean = swap[i]
            opening = re.match(r"[^\w*]*", body).group()
            closing = re.search(r"[^\w*]*$", SPLIT_TAGS.match(pieces[i + n - 1][1]).group(2)).group()
            said = body[len(opening):]
            if said[:2].isupper() and said[:2].isalpha():
                clean = clean.upper()
            elif said[:1].isupper():
                clean = clean[:1].upper() + clean[1:]
            body, trail = opening + clean + closing, SPLIT_TAGS.match(pieces[i + n - 1][1]).group(3)
            before = re.fullmatch(r"(\W*)(an?)", kept[-1][2], re.I) if kept and kept[-1][4] == i - 1 and not opening else None
            if before:                                    # "an asshole" -> "a jerk", "a fucking" -> "an ugly"
                a = before.group(2)[0]
                kept[-1][2] = before.group(1) + a + (("N" if a == "A" and said[:2].isupper() else "n") if clean[:1].lower() in "aeiou" else "")
        if i not in drop:
            if capitalize and body[:1].islower():
                body = body[:1].upper() + body[1:]
            if any(c.isalnum() for c in body):
                capitalize = False
            kept.append([line, carry + lead, body, trail, i])
            carry = ""
            continue
        prev = next((k for k in reversed(kept) if any(c.isalnum() for c in k[2])), None)
        after_dash = bool(kept) and not any(c.isalnum() for c in kept[-1][2])   # "- Shit!" opens a speaker's line
        starts_sentence = prev is None or after_dash or prev[2].rstrip(QUOTES)[-1:] in TERMINAL
        tail = re.search(r"[^\w*]*$", body).group()
        if starts_sentence:
            if body.lstrip(QUOTES + "-")[:1].isupper():
                capitalize = True
            carry += lead + body[:len(body) - len(body.lstrip(QUOTES))] + trail   # tags and an opening quote move on
        else:
            if any(c in TERMINAL for c in tail):
                prev[2] = prev[2].rstrip(",;:") + "".join(c for c in tail if c in TERMINAL + QUOTES)
            else:
                if tail[:1] in tuple(",;:") and prev[2][-1:] not in tuple(",;:-"):
                    prev[2] += tail[0]
                prev[2] += "".join(c for c in tail if c in QUOTES)
            prev[3] += lead + trail
    if carry and kept:
        kept[-1][3] += carry
    lines, last = {}, None
    for line, lead, body, trail, i in kept:
        words = lines.setdefault(line, [])
        if isinstance(pieces[i][1], Glued) and last is not None and head[last] == head[i] and words:
            words[-1] += lead + body + trail          # the rest of a hyphenated word ("Un-" + "believable")
        else:
            words.append(lead + body + trail)
        last = i
    out = [" ".join(words) for _, words in sorted(lines.items())]
    out = [ln for ln in out if any(c.isalnum() for c in TAGS.sub("", ln))]
    return "\n".join(out), len(hits) - len(swap)


def spoken_in_cues(cues, said):
    """Which subtitle swear each spoken clean word replaced.
    said = [(time, swear as Whisper heard it, clean word), ...] -> {(cue number, hit number in the cue): clean word}

    The cue nearest the time (subtitle times are loose, so up to 1.5 s off) whose next unclaimed swear is
    like the one heard ("fuckin'" / "fucking", "god damn" / "goddamn", "fucked" / "chest-fucked")."""
    out = {}
    key = lambda x: re.sub(r"[^a-z]", "", x.lower())
    for t, swear, clean in sorted(said):
        heard = key(swear)
        near = sorted((max(cs - t, t - ce, 0), k) for k, (cs, ce, _) in enumerate(cues) if cs - 1.5 <= t <= ce + 1.5)
        for _, k in near:
            found = next(((k, h) for h, (_, _, label) in enumerate(cue_scan(cues[k][2])[1])
                          if (k, h) not in out and key(label) and heard
                          and (heard[:4] in key(label) or key(label)[:4] in heard)), None)
            if found:
                out[found] = clean
                break
    return out


def picks_in_cues(cues, picks, timed=True):
    """The transcript review's changes, as they apply to the subtitles: a kept word stays in its line, a muted
    phrase is deleted from it, or swapped for the word said in its place (a fourth item). The line is the one
    nearest the time (up to 1.5 s off, as in spoken_in_cues).
    -> {cue number: ({hit numbers kept}, [[tok, ...] deleted, or ([tok, ...], word said), ...])}"""
    out = {}
    key = lambda x: re.sub(r"[^a-z]", "", x.lower())
    near = lambda t: [k for _, k in sorted((max(cs - t, t - ce, 0), k) for k, (cs, ce, _) in enumerate(cues)
                                           if cs - 1.5 <= t <= ce + 1.5)]
    for s, e, word in picks.get("keep", []):
        heard = key(word)
        for k in near(s):
            kept = out.setdefault(k, (set(), []))[0]
            h = next((h for h, (_, _, label) in enumerate(cue_scan(cues[k][2])[1]) if h not in kept and heard and key(label)
                      and (heard[:4] in key(label) or key(label)[:4] in heard)), None)
            if h is not None:
                kept.add(h)
                break
    for s, e, words, *said in picks.get("mute", []):
        phrase = [tok for tok in (norm(w)[1] for w in words.split()) if tok]
        for k in near(s):
            toks = [norm(TAGS.sub("", p))[1] for _, p in cue_scan(cues[k][2])[0]]
            if phrase and any(toks[i:i + len(phrase)] == phrase for i in range(len(toks))):
                out.setdefault(k, (set(), []))[1].append((phrase, said[0]) if said and said[0] else phrase)
                break
    for s, e, text in picks.get("lines", []):
        for k, phrase in line_in_cues(cues, s, e, text, timed):
            out.setdefault(k, (set(), []))[1].append(Whole(phrase))
    return out


def line_in_cues(cues, start, end, text, timed=True):
    """A whole line muted: what goes from the subtitles -> [(cue number, [tok, ...]), ...]. A heard line and the
    subtitles rarely agree word for word or begin and end together, so in every cue near it goes the stretch from the
    first to the last word they share; a cue said while the line is muted goes whole (timed: the cues' times can be
    trusted). Rather a word too many than a word left to read."""
    heard = [t for t in (norm(w)[1] for w in text.split()) if t]
    out, best = [], (0.0, None)
    for k, (cs, ce, cue) in enumerate(cues):
        if cs > end + 1.5 or ce < start - 1.5:
            continue
        toks = [norm(TAGS.sub("", p))[1] for _, p in cue_scan(cue)[0]]
        if not toks:
            continue
        inside = min(ce, end) - max(cs, start)
        if timed and inside > 0 and cs >= start - 0.5 and ce <= end + 0.5:
            out.append((k, toks))
            continue
        blocks = [b for b in difflib.SequenceMatcher(None, toks, heard, False).get_matching_blocks()
                  if b.size >= min(2, len(heard))]
        if blocks:
            found = toks[blocks[0].a:blocks[-1].a + blocks[-1].size]
            out.append((k, toks if len(found) >= 0.7 * len(toks) else found))
        elif inside > best[0]:
            best = (inside, (k, toks))
    return out or ([best[1]] if timed and best[1] and best[0] >= 0.3 * (end - start) else [])


def clean_srt(cues, spoken=None, picks=None, timed=True):
    """-> (text of a subtitle file without the profanity, words deleted, cues dropped as empty)
    spoken = {(cue number, hit number): clean word} from written_words() and spoken_in_cues(): written in its place;
    a swear without one is deleted.
    picks = the transcript review's changes (see apply_picks): kept words stay, muted phrases and lines go
    too. timed: the cues' times fit the movie."""
    def t(x):
        ms = max(0, round(x * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    blocks, deleted, dropped = [], 0, 0
    changes = picks_in_cues(cues, picks, timed) if picks else {}
    for k, (cs, ce, text) in enumerate(cues):
        keep, delete = changes.get(k, ((), ()))
        new, n = clean_cue(text, {h: w for (c, h), w in (spoken or {}).items() if c == k}, keep, delete)
        deleted += n
        if new:
            blocks.append(f"{len(blocks) + 1}\n{t(cs)} --> {t(ce)}\n{new}\n")
        else:
            dropped += 1
    return "\n".join(blocks), deleted, dropped


def estimate_offset(cues, words, search=OFFSET_SEARCH):
    """Guess how far the subtitles are shifted from the audio (looking up to `search` seconds either way).

    Each line votes with (when Whisper heard the line's first word) - (line start); the most popular
    shift wins. Returns (seconds to add to subtitle times, share of lines agreeing), or (0.0, None)
    when there are too few lines to tell.
    """
    starts = [w[0] for w in words]
    votes, voters = Counter(), 0
    for cs, _, text in cues:
        pieces = TAGS.sub("", text).split()
        tok = norm(pieces[0])[1] if pieces else ""
        if len(tok) < 3:
            continue
        lo = bisect.bisect_left(starts, cs - search)
        hi = bisect.bisect_right(starts, cs + search)
        bins = {round((w[0] - cs) / OFFSET_BIN) for w in words[lo:hi] if w[4] == tok}
        if bins:
            voters += 1
            votes.update(bins)
    if voters < 20:
        return 0.0, None
    best = max(votes, key=lambda b: votes[b - 1] + votes[b] + votes[b + 1])
    near = [(b, votes[b]) for b in (best - 1, best, best + 1)]
    support = sum(n for _, n in near)
    return sum(b * n for b, n in near) * OFFSET_BIN / support, support / voters


def match_subs(expected, hits):
    """Pair subtitle hits with Whisper hits (each Whisper hit is used once, closest lines first).

    expected = [(line_start, line_end, label, cue_index), ...]; hits must be sorted by time.
    -> (subtitle hits no Whisper hit accounts for, indexes of the Whisper hits the subtitles back up)
    """
    used, left = set(), expected
    for tol in (0.3, SRT_TOL):
        still = []
        for ex in left:
            j = next((j for j, h in enumerate(hits) if j not in used
                      and ex[0] - tol <= (h[0] + h[1]) / 2 <= ex[1] + tol), None)
            if j is None:
                still.append(ex)
            else:
                used.add(j)
        left = still
    return left, used


def missing(expected, hits):
    """Subtitle hits with no Whisper hit of their own."""
    return match_subs(expected, hits)[0]


def subtitle_hits(cues):
    return [(cs, ce, label, k) for k, (cs, ce, text) in enumerate(cues) for label in cue_hits(text)]


def subtitle_pass(model, samples, cues, hits, voice_band=None):
    """Re-listen around subtitle lines whose profanity Whisper missed.

    Up to three tries per line: a plain second listen, one where Whisper is shown the subtitle
    line, and one on a filtered copy of the sound (voice_band() returns it; it is only asked for
    when the first two tries fail somewhere). Different preparations of the same sound make Whisper
    miss different words, so the third try finds some the first two cannot.
    Returns (all hits, subtitle hits still not found, how many lines were re-listened to).
    """
    expected = subtitle_hits(cues)
    todo = sorted({ex[3] for ex in missing(expected, hits)})
    filtered = None
    for n, k in enumerate(todo, 1):
        cs, ce, text = cues[k]
        print(f"\r    re-listening {n}/{len(todo)}", end="", flush=True)
        s = max(0.0, cs - RESCAN_PAD)
        window = slice(int(s * SR), int((ce + RESCAN_PAD) * SR))
        for kind, prompt, tag in (("plain", None, "pass 2"), ("plain", flat(text), "pass 2, subtitle hint"),
                                  ("filtered", None, "pass 2, filtered audio")):
            if kind == "filtered":
                if voice_band is None:
                    break
                if filtered is None:
                    filtered = voice_band()
            found = find_hits(transcribe(model, (samples if kind == "plain" else filtered)[window], s,
                                         initial_prompt=prompt), tag)
            new = [h for h in found if not any(overlaps(h, x) for x in hits)]
            hits = sorted(hits + new)
            if not any(ex[3] == k for ex in missing(expected, hits)):
                break
    if todo:
        print()
    return hits, missing(expected, hits), len(todo)


# ---------------------------------------------------------------- second listens and conflicts

def overlaps(a, b, slack=0.15):
    return a[0] < b[1] + slack and b[0] < a[1] + slack


def same_word(a, b):
    """bullshit / shit, goddamn / God damn: the same word as far as a second listen is concerned."""
    a, b = (re.sub(r"[^a-z]", "", x.lower()) for x in (a, b))
    return bool(a and b) and (a in b or b in a)


def agrees(a, b):
    """Two placements of a word agree when they share at least half of the shorter one."""
    la, lb = max(a[1] - a[0], 0.1), max(b[1] - b[0], 0.1)
    return min(a[0] + la, b[0] + lb) - max(a[0], b[0]) >= 0.5 * min(la, lb)


def vote(model, samples, hit, others):
    """Listen to one hit a second and, if the two disagree, a third time.

    -> (verdict, spans, heard)
       'confirmed': two listens put the word where the hit is; spans = the hit, unchanged
       'moved':     two listens agree it is somewhere else nearby; spans = that place
       'unsure':    no two listens agree; spans = every place it was heard
       heard = how many listens heard it at all, e.g. "1 of 3"
    """
    elsewhere, heard, listens = [], 1, 1
    for before, after in LISTENS:
        listens += 1
        s = max(0.0, hit[0] - before)
        clip = samples[int(s * SR):int((hit[1] + after) * SR)]
        found = find_hits(transcribe(model, clip, s))
        free = [p for p in found if not any(overlaps(p, o, 0) for o in others)]   # not some other known word
        here = [p for p in found if agrees(p, hit) and same_word(p[2], hit[2])] or [p for p in free if agrees(p, hit)]
        there = [p for p in free if not agrees(p, hit) and same_word(p[2], hit[2])]
        heard += bool(here or there)
        if here:
            return "confirmed", [hit[:2]], f"{heard} of {listens}"
        agree = [(a, t) for a in elsewhere for t in there if agrees(a, t)]
        if agree:
            a, t = agree[0]
            return "moved", [(min(a[0], t[0]), max(a[1], t[1]))], f"{heard} of {listens}"
        elsewhere += there
    return "unsure", [hit[:2]] + [p[:2] for p in elsewhere], f"{heard} of {listens}"


def ask_user(info):
    """Put one question to the user, in the terminal or (as one line of JSON) to the window.

    A conflict (info['kind'] == 'conflict'): -> 'mute', 'leave', or 'auto' (three listens decide this and the rest)
    An unresolved word ('unresolved'):       -> 'line', 'spot', 'leave', or 'auto' (leave this and the rest)
    And, when info['can_go_back']: 'back' (to the question before, to answer it again)
    """
    unresolved = info.get("kind") == "unresolved"
    back = bool(info.get("can_go_back"))
    if sys.stdin is not None and sys.stdin.isatty():
        if unresolved:
            print(f"\nUNRESOLVED {info['n']} of {info['of']} at {info['time']}: the subtitles have \"{info['word']}\", "
                  f"Whisper did not hear it.")
            print(f"    Subtitle line: {info['line']}  ({info['line_seconds']:.1f} s)")
            print(f"    Whisper heard: {info['heard'] or '(nothing)'}")
            print(f"    Best guess at the spot: {info['spot']}  ({info['spot_seconds']:.1f} s)")
            keys, question = {"w": "line", "s": "spot", "l": "leave", "r": "auto"}, \
                "    mute the [w]hole line, only the estimated [s]pot, on[l]y clean the subtitles, or only that for the [r]est too"
        else:
            print(f"\nCONFLICT {info['n']} of {info['of']} at {info['time']}: Whisper heard \"{info['word']}\", "
                  f"the subtitles do not have it.")
            print(f"    Whisper:   {info['before']} >>{info['word']}<< {info['after']}")
            print(f"    Subtitles: {info['subtitles'] or '(nothing at that moment)'}")
            keys, question = {"m": "mute", "l": "leave", "r": "auto"}, \
                "    [m]ute it, [l]eave it, or let three listens decide this and the [r]est"
        if info.get("previous"):
            print(f"    You answered before: {info['previous']}")
        if back:
            keys["b"], question = "back", question + ", or go [b]ack to the one before"
        question += "? "
        while True:
            answer = input(question).strip().lower()[:1]
            if answer in keys:
                return keys[answer]
    print(ASK + json.dumps(info), flush=True)
    answer = sys.stdin.readline().strip() if sys.stdin is not None else ""
    allowed = (("line", "spot", "leave") if unresolved else ("mute", "leave")) + (("back",) if back else ())
    return answer if answer in allowed else "auto"


def ask_all(questions):
    """Ask the questions one after another, with a way back: questions = [("conflicts" | "unresolved", info), ...].
    'auto' answers the rest of its kind too; 'back' reopens the question answered before (showing that answer).
    -> {"conflicts": {n: answer}, "unresolved": {n: answer}}"""
    answers, asked, i = {"conflicts": {}, "unresolved": {}}, [], 0
    while i < len(questions):
        part, info = questions[i]
        answer = ask_user(dict(info, can_go_back=bool(asked), previous=answers[part].get(info["n"])))
        if answer == "back" and asked:
            i = asked.pop()
            continue
        answers[part][info["n"]] = answer
        asked.append(i)
        i += 1
        if answer == "auto":   # the rest of this kind is decided too: on to the other kind, if any
            while i < len(questions) and questions[i][0] == part:
                answers[part].pop(questions[i][1]["n"], None)
                i += 1
    return answers


def save_clip(path, samples, start, end):
    """A stretch of the sound as a WAV file, for the window's Play buttons."""
    import wave
    import numpy as np
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        part = samples[max(0, int(start * SR)):int(end * SR)]
        wf.writeframes((np.clip(part, -1, 1) * 32767).astype(np.int16).tobytes())
    return path


def estimate_spot(cue, first, count, words):
    """Guess when, inside a subtitle line, a word Whisper did not hear was said. -> (start, end)

    cue = (start, end, text); the word is pieces first .. first+count-1 of the line (see cue_scan).
    The words of the line Whisper did hear are the landmarks: the missing one lies between the
    heard word before it and the heard word after it. With no landmarks, its place in the line's
    text is used as its place in the line's time, which is rougher.
    """
    cs, ce, text = cue
    toks = [norm(TAGS.sub("", p))[1] for _, p in cue_scan(text)[0]]
    near = [w for w in words if w[0] >= cs - 1.0 and w[1] <= ce + 1.0]
    landmarks, j = {}, 0
    for i, tok in enumerate(toks):
        if tok and not first <= i < first + count:
            k = next((k for k in range(j, len(near)) if near[k][4] == tok), None)
            if k is not None:
                landmarks[i], j = near[k], k + 1
    before = max((i for i in landmarks if i < first), default=None)
    after = min((i for i in landmarks if i >= first + count), default=None)
    size = lambda a, b: sum(len(t) + 1 for t in toks[a:b])        # letters, a stand-in for speaking time
    length = min(1.5, 0.3 + 0.07 * size(first, first + count))    # how long saying the word probably takes
    if before is not None and after is not None:
        lo, hi = landmarks[before][1], landmarks[after][0]
        if after - before - 1 == count and hi - lo >= 0.15:       # the word has the gap to itself: the gap is the spot
            return max(0.0, lo - 0.1), hi + 0.1
        # other unheard words share the gap (or Whisper left none): place it by its share of the letters
        middle = lo + (hi - lo) * (size(before + 1, first) + size(first, first + count) / 2) / (size(before + 1, after) or 1)
    elif before is not None:
        middle = landmarks[before][1] + 0.07 * size(before + 1, first) + length / 2
    elif after is not None:
        middle = landmarks[after][0] - 0.07 * size(first + count, after) - length / 2
    else:
        middle = cs + (ce - cs) * (size(0, first) + size(first, first + count) / 2) / (size(0, len(toks)) or 1)
    middle = min(max(middle, cs - 0.5), ce + 0.5)
    return max(0.0, middle - length / 2 - 0.25), middle + length / 2 + 0.25   # a quarter second of margin: it is a guess


def unresolved_questions(samples, words, cues, unresolved, clips=None):
    """One question per word that is in the subtitles but was never heard, with the estimated spot.
    unresolved = [(line_start, line_end, label, cue_index), ...]; clips = a folder for the Play clips, or None.
    -> [{"info": the question, "line": (start, end), "spot": (start, end), "label": the word}, ...]"""
    out, used = [], set()
    for n, (cs, ce, label, k) in enumerate(unresolved):
        scan = cue_scan(cues[k][2])[1]
        at = next((x for x in range(len(scan)) if scan[x][2] == label and (k, x) not in used), 0)
        used.add((k, at))
        first, count = scan[at][:2] if scan else (0, 1)
        s, e = estimate_spot(cues[k], first, count, words)
        info = {"kind": "unresolved", "n": n + 1, "of": len(unresolved), "time": stamp(cs), "word": label,
                "line": flat(cues[k][2]), "line_seconds": ce - cs,
                "heard": " ".join(w[2] for w in words if w[0] >= cs - 0.5 and w[1] <= ce + 0.5),
                "spot": f"{stamp(s)} to {stamp(e)}", "spot_seconds": e - s, "clip": None, "clip_spot": None}
        if clips:   # the window can play both stretches
            info["clip"] = save_clip(os.path.join(clips, f"line{n + 1}.wav"), samples, cs - 0.75, ce + 0.75)
            info["clip_spot"] = save_clip(os.path.join(clips, f"spot{n + 1}.wav"), samples, s, e)
        out.append({"info": info, "line": [cs, ce], "spot": [s, e], "label": label})
    return out


def apply_unresolved(questions, answers):
    """answers = {question number: 'line' / 'spot' / 'leave' / 'auto' (leave this and the rest)}; a question
    left unanswered is left in. -> (spans to mute [(start, end, text, tag), ...], {index: what was decided})"""
    mute, decided, rest = [], {}, False
    for n, q in enumerate(questions):
        answer = answers.get(q["info"]["n"])
        (cs, ce), (s, e), label = q["line"], q["spot"], q["label"]
        if rest:
            decided[n] = "left in (your choice: leave the rest)"
        elif answer == "line":
            mute.append((cs, ce, label, "unresolved: you muted the whole subtitle line"))
            decided[n] = "whole line muted (your choice)"
        elif answer == "spot":
            mute.append((s, e, label, "unresolved: you muted an estimated spot"))
            decided[n] = f"estimated spot {stamp(s)} muted (your choice)"
        elif answer in ("leave", "auto"):
            decided[n] = "left in (your choice)"
            rest = answer == "auto"
        else:
            decided[n] = "left in (not answered)"
    return mute, decided


def decide_unresolved(samples, words, cues, unresolved):
    """Ask the user now about each word that is in the subtitles but was never heard.
    -> (spans to mute [(start, end, text, tag), ...], {index in unresolved: what was decided, for the log})
    """
    window = sys.stdin is None or not sys.stdin.isatty()
    clips = tempfile.mkdtemp(prefix="profmute-") if window else None
    try:
        questions = unresolved_questions(samples, words, cues, unresolved, clips)
        return apply_unresolved(questions, ask_all([("unresolved", q["info"]) for q in questions])["unresolved"])
    finally:
        if clips:
            shutil.rmtree(clips, ignore_errors=True)


def conflict_outcome(answer, where, s, e, text, get_vote):
    """What one conflict comes to, given the answer ('mute', 'leave', or anything else: the listens decide).
    -> (spans to mute [(start, end, text, tag)], the line for the log). get_vote() -> (verdict, spans, heard)."""
    line = f"{stamp(where[0])}  {text}"
    if answer == "mute":
        return [(where[0], where[1], text, "conflict: you chose to mute")], line + "  ->  muted (your choice)"
    if answer == "leave":
        return [], line + "  ->  left in (your choice)"
    verdict, spans, heard = get_vote()
    if verdict == "unsure":
        times, of = heard.split(" of ")
        why = "heard in a different place on every listen" if times == of else \
              f"heard in {heard} listens, but never twice in the same place" if int(times) > 1 else \
              f"heard in only {heard} listens"
        return [], f"{stamp(s)}  {text}  ->  left in ({why})"
    return [(a, b, text, f"conflict: heard in {heard} listens") for a, b in spans], \
        f"{stamp(spans[0][0])}  {text}  ->  muted (heard in {heard} listens)"


def resolve_conflicts(pending, answers):
    """The conflicts saved for later (settle(..., conflicts='later')), with the answers given since.
    answers = {question number: 'mute' / 'leave' / 'auto'}; 'auto' lets the listens decide this one and the
    rest, as does a question left unanswered. -> (spans to mute, lines for the log)"""
    mute, report, auto = [], [], False
    for p in pending:
        answer = "auto" if auto else answers.get(p["info"]["n"], "auto")
        auto = auto or answer == "auto"
        spans, line = conflict_outcome(answer, p["where"], p["s"], p["e"], p["text"], lambda p=p: p["vote"])
        mute += [tuple(x) for x in spans]
        report.append(line)
    return mute, report


def settle(model, samples, hits, words, cues, backed, confirm, conflicts, dry, clips_dir=None):
    """Decide what is muted: optional second listens for every hit, then the conflicts.

    hits    = [(start, end, text, tag), ...] sorted by time
    backed  = indexes of the hits the subtitles back up, or None when no subtitles are in use
    conflicts = 'ask' (now), 'auto' (the listens decide) or 'later': each conflict becomes a question saved for
              later (see resolve_conflicts), its Play clip kept in clips_dir
    -> (hits to mute, conflict lines for the log, Counter of what happened, the questions saved for later)
    """
    is_conflict = lambda i: backed is not None and i not in backed
    later = conflicts == "later" and not dry
    asking = conflicts == "ask" and not dry
    votes, stats, mute, report, pending = {}, Counter(), [], [], []   # stats: how many votes ended confirmed/moved/unsure

    def get_vote(i):
        if i not in votes:
            votes[i] = vote(model, samples, hits[i], hits[:i] + hits[i + 1:])
        return votes[i]

    need = [i for i in range(len(hits)) if confirm or (is_conflict(i) and conflicts in ("auto", "later", "ask"))]
    for n, i in enumerate(need, 1):
        print(f"\r    listening again {n}/{len(need)}", end="", flush=True)
        get_vote(i)
    if need:
        print()

    todo = [i for i in range(len(hits)) if is_conflict(i)]
    clips = None
    for i, (s, e, text, tag) in enumerate(hits):
        verdict, spans, heard = votes.get(i, ("confirmed", [(s, e)], None))
        if not is_conflict(i):
            if verdict == "moved":
                tag = (tag + ", " if tag else "") + f"moved from {stamp(s)} by a second listen"
            elif verdict == "unsure":
                tag = (tag + ", " if tag else "") + ("position uncertain, every place heard is muted" if len(spans) > 1
                                                    else "not heard again on a second listen")
            mute += [(a, b, text, tag) for a, b in spans]
            continue

        # a hit the subtitles do not have
        where = spans[0] if verdict != "unsure" else (s, e)
        line = f"{stamp(where[0])}  {text}"
        if dry and conflicts == "ask":
            report.append(line + "  ->  would ask you (preview)")
            mute.append((where[0], where[1], text, "conflict: you would be asked"))
            stats["conflict"] += 1
            continue
        answer = "auto"
        if asking or later:
            near = [w for w in words if s - 4 <= w[0] <= e + 4]
            before = " ".join(w[2] for w in near if w[1] <= s + 0.01)
            after = " ".join(w[2] for w in near if w[0] >= e - 0.01)
            info = {"kind": "conflict", "n": todo.index(i) + 1, "of": len(todo), "time": stamp(where[0]), "word": text,
                    "before": before if len(before) <= 80 else "... " + before[-80:].partition(" ")[2],
                    "after": after if len(after) <= 80 else after[:80].rpartition(" ")[0] + " ...",
                    "subtitles": "  /  ".join(flat(c[2]) for c in cues if c[0] < e + 3 and c[1] > s - 3),
                    "listens": f"heard in {heard} listens" if heard else None, "clip": None}
            if clips_dir if later else sys.stdin is None or not sys.stdin.isatty():   # the window can play a few seconds
                clips = clips_dir if later else clips or tempfile.mkdtemp(prefix="profmute-")
                info["clip"] = save_clip(os.path.join(clips, f"conflict{info['n']}.wav"), samples,
                                         where[0] - 3, where[1] + 3)
            pending.append({"info": info, "where": list(where), "s": s, "e": e, "text": text, "vote": get_vote(i)})
            stats["conflict"] += 1
            continue
        spans, line = conflict_outcome(answer, where, s, e, text, lambda i=i: get_vote(i))
        mute += spans
        report.append(line)
        stats["conflict"] += 1
    if asking and pending:   # asked now, all of them, with a way back: the answers count once all are given
        more, lines = resolve_conflicts(pending, ask_all([("conflicts", p["info"]) for p in pending])["conflicts"])
        mute, report, pending = mute + more, report + lines, []
    if clips and not later:
        shutil.rmtree(clips, ignore_errors=True)
    stats.update(v[0] for v in votes.values())
    return sorted(mute), report, stats, pending


# ---------------------------------------------------------------- analysing now, writing later

REVIEW_VERSION = 1   # of the saved analysis: one saved by another version is analysed again


def movie_identity(src):
    st = Path(src).stat()
    return {"path": os.path.normcase(str(Path(src).resolve())), "size": st.st_size, "mtime": int(st.st_mtime)}


def analysis_settings(a, src, rules, model_name):
    """Everything an analysis depends on: a saved analysis is reused only when all of it is still the same."""
    words = Path(rules.source)
    text = words.read_bytes() if words.is_file() else DEFAULT_WORDS.encode()
    return {"version": REVIEW_VERSION, "movie": movie_identity(src), "model": model_name,
            "words": hashlib.sha1(text).hexdigest(), "confirm": a.confirm, "conflicts": a.conflicts,
            "unresolved": a.unresolved, "srt": a.srt, "no_srt": a.no_srt, "audio_index": a.audio_index}


def review_clips(path):
    """The folder for a saved analysis's Play clips, next to it."""
    return str(Path(path).with_suffix("")) + "-clips"


def review_is_current(path, settings, src=None):
    """A saved analysis made with these settings (and of this very movie file, given src) can be used again."""
    try:
        state = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return state.get("settings") == settings and (src is None or state.get("movie") == movie_identity(src))


def save_review(path, state):
    """Written whole or not at all: the window adds the answers to the same file later."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(state), encoding="utf-8")
    os.replace(tmp, p)


def load_review(path, src):
    try:
        state = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"The saved analysis {path} cannot be read ({first_line(e)}). Analyse the movie again.")
    if state.get("movie") != movie_identity(src):
        sys.exit("The movie file has changed since it was analysed. Analyse it again.")
    return state


def review_mutes(state):
    """What a saved analysis mutes, with the answers given since (before any changes made in the transcript).
    -> (hits [(start, end, text, tag)], conflict lines for the log, {unresolved index: what was decided})"""
    answers = state.get("answers", {})
    more, resolved = resolve_conflicts(state["pending"], {int(k): v for k, v in answers.get("conflicts", {}).items()})
    unmute, decided = apply_unresolved(state["questions"], {int(k): v for k, v in answers.get("unresolved", {}).items()})
    return sorted([tuple(h) for h in state["hits"]] + more + unmute), sorted(state["conflict_lines"] + resolved), decided


PICKED = "you picked it in the transcript"   # the tag of a spot muted from the transcript review
LINE = "you picked the line in the transcript"   # ... a whole line
SAID = "you chose a word to say for it in the transcript"   # ... muted, with your word said in its place


def apply_picks(hits, picks, speak=False):
    """The changes made in the transcript: picks = {"mute": [[start, end, words(, word to say)], ...],
    "keep": [[start, end, word], ...], "lines": [[start, end, text], ...]}. A kept word un-mutes every spot it overlaps; a picked one is muted where
    Whisper heard it, and with speak, your word for it is said there (the speaking step takes it from picks).
    A line (one the FamilyCut check flagged) is muted whole: no clean word is said inside it.
    -> (hits, lines for the log)"""
    keep, mute = [tuple(k) for k in picks.get("keep", [])], [tuple(m) for m in picks.get("mute", [])]
    said = lambda m: speak and len(m) > 3 and m[3]
    out = [h for h in hits if not any(h[0] < k[1] and k[0] < h[1] for k in keep)]
    out += [(m[0], m[1], m[2], SAID if said(m) else PICKED) for m in mute]
    whole = [tuple(x) for x in picks.get("lines", [])]
    out = [h for h in out if not any(x[0] <= (h[0] + h[1]) / 2 <= x[1] for x in whole)] + [(*x[:3], LINE) for x in whole]
    lines = sorted([f'{stamp(m[0])}  {m[2]}  ->  say "{m[3]}" (your word; muted if it does not come out right)' if said(m)
                    else f"{stamp(m[0])}  {m[2]}  ->  muted (you picked it)" for m in mute] +
                   [f"{stamp(s)}  {text}  ->  kept (you un-muted it)" for s, e, text in keep] +
                   [f"{stamp(s)}  {text}  ->  muted (you picked the line)" for s, e, text in whole])
    return sorted(out), lines


def find_phrase(words, text, start, end, near=None):
    """Where Whisper heard `text` (compared by letters only, like the word list) between start and end (seconds,
    with 1.5 s to spare either side): the run nearest `near` (default: the middle). words = [[start, end, text,
    ...], ...]. -> (first index, last index) or None. FamilyCut uses it to put its word swaps on the words heard."""
    want = [t for t in (norm(w)[1] for w in text.split()) if t]
    if not want:
        return None
    near = (start + end) / 2 if near is None else near
    first = bisect.bisect_left([w[0] for w in words], start - 1.5)
    best = None
    for i in range(first, len(words) - len(want) + 1):
        if words[i][0] > end + 1.5:
            break
        if [norm(words[i + k][2])[1] for k in range(len(want))] == want and                 (best is None or abs(words[i][0] - near) < abs(words[best][0] - near)):
            best = i
    return None if best is None else (best, best + len(want) - 1)


def finish_analysis(a, src, settings, out, fresh):
    """The ProfMute Edition is written. With --keep-analysis the analysis is kept with it, marked as written (its Play
    clips dropped): the edition can be made again without listening, and changed in the review screen. fresh: the
    analysis of a run that listened just now (no saved one). Otherwise a batch's saved analysis is not needed now."""
    if not a.keep_analysis:
        if a.from_review and not a.keep_review:
            drop_review(a.from_review)
        return
    if a.from_review:
        try:
            state = json.loads(Path(a.from_review).read_text(encoding="utf-8"))   # as saved: answers and changes in it
        except (OSError, ValueError):
            return
    elif fresh is not None:
        state = dict(fresh, settings=settings, movie=movie_identity(src), answers={"conflicts": {}, "unresolved": {}})
    else:
        return
    state["written"] = {"out": str(out), "when": time.strftime("%Y-%m-%d %H:%M"),
                        "size": os.path.getsize(out) if os.path.exists(out) else None}
    save_review(a.keep_analysis, state)
    shutil.rmtree(review_clips(a.keep_analysis), ignore_errors=True)
    if a.from_review and os.path.normcase(os.path.abspath(a.from_review)) != \
            os.path.normcase(os.path.abspath(a.keep_analysis)) and not a.keep_review:
        drop_review(a.from_review)


def keep_unwritten(a, src, settings, fresh, out):
    """The analysis just made, kept (--keep-analysis) before anything is written, so that a write that fails (the PC
    out of memory, say) does not cost the listening: made again, the edition is only written. One kept with an edition
    that is still there keeps saying so, as the edition is not touched until the new one is written."""
    old = {}
    try:
        old = json.loads(Path(a.keep_analysis).read_text(encoding="utf-8")).get("written") or {}
    except (OSError, ValueError):
        pass
    state = dict(fresh, settings=settings, movie=movie_identity(src), answers={"conflicts": {}, "unresolved": {}})
    if old and os.path.exists(old.get("out", "")) and os.path.normcase(old["out"]) == os.path.normcase(str(out)):
        state["written"] = old
    save_review(a.keep_analysis, state)


def drop_review(path):
    """After the ProfMute Edition is written, its saved analysis and clips are no longer needed."""
    shutil.rmtree(review_clips(path), ignore_errors=True)
    try:
        os.remove(path)
    except OSError:
        pass


def analyse(a, src, out, out_srt, model_name, rules, later, clips):
    """Steps 1-3: listen, check against the subtitles, settle each word. later = save the questions instead of
    asking them now (their Play clips go in `clips`). -> (state, the Whisper model). The state is plain data
    (it can be saved as JSON): words, cues, usable, notes, hits, conflict_lines, unresolved, decided,
    pending (conflict questions), questions (unresolved-word questions), out_srt, model."""
    print("1/4 Extracting audio...")
    samples = load_audio(src, a.audio_index)
    cues, srt_name, usable_cues, own_srt = [], None, [], None
    with tempfile.TemporaryDirectory() as tmp:
        if not a.no_srt:
            srt, srt_name = (Path(a.srt), a.srt) if a.srt else find_subtitle(src, tmp)
            if srt:
                cues = parse_srt(srt)
                if Path(tmp) not in srt.parents:        # a subtitle file of its own (not a track inside the movie)
                    own_srt = srt
                if out_srt.resolve() == srt.resolve():  # never write over the subtitle file we read
                    if a.out_srt:
                        sys.exit("the clean subtitle file is the subtitle file being read; pick a different name")
                    out_srt = out.with_name(out.stem + ".clean.en.srt")

    print(f"2/4 Transcribing with {model_name} (its first use downloads the model)...")
    model, where = load_model(model_name, a.device)
    print(f"    Running on {where}.")
    words = transcribe(model, samples, progress=True)
    hits = find_hits(words)

    notes, unresolved, backed = [f"Word list: {rules.source} ({rules.summary}). Model: {model_name}."], [], None
    if a.subsync and own_srt and cues:
        said, fixed = subsync(src, own_srt, words)
        if said is not None:
            print(f"    SubSync: {said}" + (" The subtitle file was put in step." if fixed else ""))
            notes.append(f"SubSync: {said}" + (" The subtitle file was put in step." if fixed else ""))
        if fixed:
            cues = parse_srt(own_srt)
    if not cues:
        print("3/4 No subtitles found, skipping the double-check.")
        notes.append("Subtitles: none found, Whisper only.")
    else:
        print(f"3/4 Double-checking against subtitles ({srt_name})...")
        offset, agree = estimate_offset(cues, words)
        if agree is not None and agree < MIN_AGREEMENT:     # made for a release that starts a little differently?
            wide = estimate_offset(cues, words, OFFSET_SEARCH_WIDE)
            if wide[1] is not None and wide[1] >= MIN_AGREEMENT:
                offset, agree = wide
        if agree is not None and agree < MIN_AGREEMENT:
            print(f"    These subtitles do not line up with the audio (only {agree:.0%} of lines agree). Ignoring them.")
            notes.append(f"Subtitles: {srt_name} does NOT match this audio, ignored. Whisper only.")
        else:
            if abs(offset) < 0.5:
                offset = 0.0
            else:
                print(f"    Subtitles are {abs(offset):.1f}s {'early' if offset > 0 else 'late'}, shifting them to match.")
                cues = [(max(0.0, cs + offset), ce + offset, text) for cs, ce, text in cues
                        if ce + offset > 0]     # a line shifted to before the start can't be heard: dropped
            usable_cues = cues
            before = len(hits)
            hits, unresolved, relistened = subtitle_pass(model, samples, cues, hits,
                                                         lambda: load_audio(src, a.audio_index, VOICE_BAND))
            backed = match_subs(subtitle_hits(cues), hits)[1]
            print(f"    {relistened} line(s) re-listened to, {len(hits) - before} more hit(s) found, "
                  f"{len(unresolved)} unresolved.")
            sync = f"shifted {offset:+.1f}s" if offset else "in sync"
            notes.append(f"Subtitles: {srt_name}, {sync}. {relistened} line(s) re-listened to, "
                         f"{len(hits) - before} more hit(s) found, {len(unresolved)} unresolved.")

    # questions to ask now (not later) are collected first and asked together, conflicts then unresolved words,
    # with a way back through all of them; their answers count once every one is given
    now = not later and not a.dry
    window = sys.stdin is None or not sys.stdin.isatty()
    ask_conflicts = a.conflicts == "ask" and not a.dry
    ask_unresolved = bool(unresolved) and a.unresolved == "ask" and not a.dry
    if now and (ask_conflicts or ask_unresolved) and window:
        clips = tempfile.mkdtemp(prefix="profmute-")
    conflicts = "later" if ask_conflicts else a.conflicts
    hits, conflict_lines, stats, pending = settle(model, samples, hits, words, cues, backed, a.confirm, conflicts,
                                                  a.dry, clips)
    if a.confirm:
        print(f"    Second listens: {stats['confirmed']} confirmed, {stats['moved']} moved, {stats['unsure']} uncertain.")
        notes.append(f"Second listens: {stats['confirmed']} confirmed, {stats['moved']} moved, "
                     f"{stats['unsure']} uncertain.")
    if conflict_lines or pending:
        print(f"    {len(conflict_lines) + len(pending)} conflict(s): heard by Whisper, not in the subtitles.")
    decided, questions = {}, []
    if unresolved and a.unresolved == "ask" and a.dry:
        decided = {n: "would ask you (preview)" for n in range(len(unresolved))}
    elif ask_unresolved:
        questions = unresolved_questions(samples, words, cues, unresolved, clips)
    if now and (pending or questions):
        try:
            answers = ask_all([("conflicts", p["info"]) for p in pending] + [("unresolved", q["info"]) for q in questions])
        finally:
            if clips:
                shutil.rmtree(clips, ignore_errors=True)
        more, resolved = resolve_conflicts(pending, answers["conflicts"])
        unmute, decided = apply_unresolved(questions, answers["unresolved"])
        hits, conflict_lines = sorted(hits + more + unmute), sorted(conflict_lines + resolved)
        pending, questions = [], []
    state = dict(words=[list(w) for w in words], cues=[list(c) for c in cues], usable=bool(usable_cues), notes=notes,
                 hits=[list(h) for h in hits], conflict_lines=conflict_lines, unresolved=[list(u) for u in unresolved],
                 decided=decided, pending=pending, questions=questions, out_srt=str(out_srt), model=model_name, say=[])
    if later and a.speak and not a.no_separate:
        model = None                  # Whisper is done: the graphics card is for Gemma now
        gc.collect()
        state["say"] = choose_clean_words(state, usable_cues)
    return state, model


def choose_clean_words(state, usable_cues):
    """With "Speak a clean word", while listening for later: Gemma's clean word for every swear that could be
    spoken (the conflicts as if muted), so the transcript review can show them and you can change them.
    -> [[start, end, swear, clean word, chosen by], ...]; [] when they cannot be chosen now (then: when writing)."""
    import torch
    if not torch.cuda.is_available():
        return []
    torch.cuda.empty_cache()
    import speak
    spots = sorted([tuple(h[:3]) for h in state["hits"]] + [(p["where"][0], p["where"][1], p["text"]) for p in state["pending"]])
    sentences = speak.plan_sentences([(s, e, w, n) for n, (s, e, w) in enumerate(spots)], state["words"], usable_cues)
    try:
        speak.choose_words(sentences, sys.modules[__name__])
    except Exception as e:
        print(f"    The clean words could not be chosen now ({first_line(e)}); they will be when the ProfMute Edition is written.")
        return []
    return [[s["hit"][j][0], s["hit"][j][1], " ".join(w[2] for w in s["words"][f:l + 1]), s["picks"][j], s["chosen_by"][j]]
            for s in sentences if not s["muted"] and s.get("picks") for j, (f, l) in enumerate(s["swears"])]


# ---------------------------------------------------------------- the FamilyCut check: talk about sex

CHECKS = {"both": ("sexual_talk", "orientation_talk"), "sex": ("sexual_talk",), "orientation": ("orientation_talk",)}


NO_SUBTITLES = ("No subtitles that fit this movie: the FamilyCut check only goes by what ProfMute hears, and misses far more "
                "that way. With an accurate English subtitle file it finds much more.")


def transcript_lines(words):
    """Whisper's words grouped into lines to read: a new line after a pause, after a sentence of six words or
    more, or after sixteen words. -> [[word index, ...], ...]"""
    lines, line = [], []
    for i, (s, e, text, *_) in enumerate(words):
        if line and (s - words[line[-1]][1] > 1.0 or len(line) >= 16 or
                     (len(line) >= 6 and words[line[-1]][2].rstrip('"\')').endswith((".", "?", "!")))):
            lines.append(line)
            line = []
        line.append(i)
    if line:
        lines.append(line)
    return lines


def heard_where(words, text, start, end):
    """The words heard where a subtitle line was said: those that match its text (a subtitle is rarely word for word),
    with whatever was heard at its edges in place of words that do not match; else whatever was heard in its time.
    -> (first, last word) or None: nothing was heard there."""
    toks = [t for t in (norm(w)[1] for w in text.split()) if t]
    near = [i for i, w in enumerate(words) if start - 1.5 <= w[0] <= end + 1.5]
    if not near:
        return None
    inside = [i for i in near if start <= (words[i][0] + words[i][1]) / 2 <= end]
    blocks = [b for b in difflib.SequenceMatcher(None, [norm(words[i][2])[1] for i in near], toks, False).get_matching_blocks()
              if b.size]
    if sum(b.size for b in blocks) * 2 >= max(1, len(toks)):
        a, b = near[blocks[0].a], near[blocks[-1].a + blocks[-1].size - 1]
        before, after = blocks[0].b, len(toks) - blocks[-1].b - blocks[-1].size
        if inside:                  # its first or last words were heard as something else: as many as are missing
            a, b = min(a, max(inside[0], a - before)), max(b, min(inside[-1], b + after))
        return a, b
    inside = inside or [i for i in near if words[i][1] > start and words[i][0] < end]
    return (inside[0], inside[-1]) if inside else None


def join_flags(words, heard, read):
    """The lines flagged in what was heard and in the subtitles (dialogue.read_lines' flags; a heard one's "cue" is the
    number of its transcript line), as one list: a line both flagged is there once. A line from the subtitles lasts as
    long as the subtitle does, up to the next word heard: a word ProfMute did not hear at its edge is in it too.
    -> [{"start", "end", "text", "read": [what the subtitles say], "why": {kind: reason}, "by": ["heard", "subtitles"],
    "words": [first, last] or None}]"""
    lines = transcript_lines(words)
    out = [dict(f, by=["heard"], read=[], words=[lines[f["cue"]][0], lines[f["cue"]][-1]]) for f in heard]
    for f in read:
        at = heard_where(words, f["text"], f["start"], f["end"])
        start, end = f["start"], f["end"]
        if at:
            start = min(words[at[0]][0], max(start, words[at[0] - 1][1] if at[0] else 0.0))
            end = max(words[at[1]][1], min(end, words[at[1] + 1][0] if at[1] + 1 < len(words) else end))
        out.append({"start": start, "end": end, "text": f["text"], "read": [f["text"]], "why": f["why"],
                    "by": ["subtitles"], "words": list(at) if at else None})
    joined = []                                  # those that share a word are one
    for f in sorted(out, key=lambda f: (f["words"][0] if f["words"] else bisect.bisect([w[0] for w in words], f["start"]), f["start"])):
        f = {k: f[k] for k in ("start", "end", "text", "read", "why", "by", "words")}
        last = next((o for o in reversed(joined) if o["words"]), None)
        if last and f["words"] and f["words"][0] <= last["words"][1]:
            a, b = last["words"][0], max(last["words"][1], f["words"][1])
            last.update(words=[a, b], start=min(last["start"], f["start"]), end=max(last["end"], f["end"]),
                        text=" ".join(w[2] for w in words[a:b + 1]), read=last["read"] + [x for x in f["read"] if x not in last["read"]],
                        why={**f["why"], **last["why"]}, by=sorted(set(last["by"] + f["by"])))
            if last["by"] == ["subtitles"]:
                last["text"] = " ".join(last["read"])
        else:
            joined.append(dict(f, why=dict(f["why"])))
    return sorted(joined, key=lambda f: f["start"])


def check_dialogue(src, state):
    """FamilyCut's check of what is said (dialogue.py): Gemma reads what Whisper heard, and the subtitles when they fit
    the movie, and points out talk about sex and about sexual orientation. Both kinds are always looked for; which ones
    you see is decided later. Nothing is muted by it. Whisper must be off the graphics card. -> state["dialogue"].
    Raises when any line could not be read: a movie only half checked must not pass for a checked one."""
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError("it needs an NVIDIA graphics card")
    torch.cuda.empty_cache()
    import dialogue, plexscan, speak
    speak.PM = sys.modules[__name__]          # (it downloads with this module's progress)
    words = state["words"]
    lines = [(words[l[0]][0], words[l[-1]][1], " ".join(words[i][2] for i in l)) for l in transcript_lines(words)]
    cues = [(s, e, flat(text)) for s, e, text in state["cues"]] if state["usable"] else []
    if not cues:
        print("    " + NO_SUBTITLES)
    print("3/4 FamilyCut check: looking for talk about sex and sexual orientation...")

    def say(text, progress=None):
        if progress is None:
            print("    " + text.strip())
        else:
            print(f"\r    {text.strip()} ({progress:.0%})", end="\n" if progress >= 1 else "", flush=True)
    cast = dialogue.plex_cast(src, load_plex(), plexscan, "ProfMute", say)
    with speak.Chooser() as gemma:
        if cast:
            cast = dialogue.cast_sexes(gemma.ask, cast)
        heard = dialogue.read_lines(gemma.ask, lines, cast, say, what="lines that were heard") if lines else {"flags": []}
        read = dialogue.read_lines(gemma.ask, cues, cast, say, what="subtitle lines") if cues else {"flags": []}
    flags = join_flags(words, heard["flags"], read["flags"])
    print(f"FamilyCut check: {len(flags)} line(s) flagged.")
    return {"q": dialogue.DIALOGUE_ID, "flags": flags, "subtitles": bool(cues), "when": time.strftime("%Y-%m-%d %H:%M")}


def dialogue_checked(state):
    """This analysis has the FamilyCut check, made with the questions as they are now."""
    import dialogue
    return (state.get("dialogue") or {}).get("q") == dialogue.DIALOGUE_ID


def dialogue_flags(state, kinds=CHECKS["both"]):
    """The lines the check flagged, for these kinds only (CHECKS) -> the flags, each with only those reasons."""
    import dialogue
    out = []
    for f in (state.get("dialogue") or {}).get("flags") or []:
        why = {k: v for k, v in f["why"].items() if dialogue.DIALOGUE_OPTION.get(k) in kinds}
        if why:
            out.append(dict(f, why=why))
    return out


def flag_words(flag):
    """Why a line was flagged, in plain words: "sexual talk: about ..."."""
    import dialogue
    return "; ".join(f"{dialogue.KIND_WORDS.get(k, k)}: {v}" for k, v in flag["why"].items())


def check_saved(path, src):
    """The FamilyCut check added to a saved analysis that does not have it: nothing is listened to again. Its transcript
    is then shown (again)."""
    state = load_review(path, src)
    if dialogue_checked(state):
        return
    try:
        state["dialogue"] = check_dialogue(src, state)
    except Exception as e:
        sys.exit(f"The FamilyCut check could not be done ({first_line(e)}), so no FamilyCut Edition is made of this movie. "
                 "What was heard is kept: start it again to try the check again, or turn the check off to make a "
                 "ProfMute Edition.")
    state["transcript_done"] = False
    save_review(path, state)


def made_here(analysis, out):
    """This very edition was written by ProfMute, as the analysis kept with it says: not by FamilyCut, which may have
    cut scenes out of it."""
    try:
        written = json.loads(Path(analysis).read_text(encoding="utf-8"))["written"]
        return _key(written["out"]) == _key(out) and written["size"] == os.path.getsize(out)
    except (OSError, ValueError, KeyError, TypeError):
        return False


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description="Mute profanity in a video's main audio track.")
    ap.add_argument("file", nargs="?", help="the movie")
    ap.add_argument("--dry", action="store_true", help="only list hits, write no video")
    ap.add_argument("--model", help="Whisper model (default: the first line of models.txt)")
    ap.add_argument("--device", choices=("auto", "cuda", "cpu"), default="auto",
                    help="auto = the NVIDIA GPU when there is one, else the CPU")
    ap.add_argument("--audio-index", type=int, default=0, help="which audio stream to clean (0 = first)")
    ap.add_argument("--srt", help="subtitle file to double-check against (default: auto-detect)")
    ap.add_argument("--no-srt", action="store_true", help="skip the subtitle double-check")
    ap.add_argument("--subsync", action="store_true",
                    help="have SubSync (when it is on this PC) put the subtitle file in step with the movie first, by "
                         "the words Whisper heard")
    ap.add_argument("--words", help="word list file (default: words.txt next to this program)")
    ap.add_argument("--out", help="where to write the ProfMute Edition (default: \"<name> {edition-ProfMute}.mkv\", so Plex "
                                     "lists it as an edition of its own, in the movie editions library set in the window, "
                                     "else next to the movie; an episode: \"<show> {edition-ProfMute}\\Season N\\<name>.mkv\" "
                                     "in the TV editions library, else next to the show's folder)")
    ap.add_argument("--out-srt", help="where to write the clean subtitles (default: <edition name>.en.srt next to it)")
    ap.add_argument("--log-dir", help='folder for the log (default: a "log" folder next to this program)')
    ap.add_argument("--pad-before", type=float, default=PAD_BEFORE, help="seconds muted before each word")
    ap.add_argument("--pad-after", type=float, default=PAD_AFTER, help="seconds muted after each word")
    ap.add_argument("--no-fade", action="store_true",
                    help=f"switch each mute on and off instantly, instead of fading over {FADE * 1000:.0f} ms just around it")
    ap.add_argument("--all-channels", action="store_true",
                    help="mute every channel of a surround track, not just its centre (dialogue) channel")
    ap.add_argument("--no-front-check", action="store_true",
                    help="do not listen for the words in the front left/right speakers of a surround track")
    ap.add_argument("--no-separate", action="store_true",
                    help="silence the words instead of removing only the voice with an AI voice model")
    ap.add_argument("--speak", action="store_true",
                    help="say a clean word in the actor's own voice instead of muting a swear in normal speech "
                         "(shouts stay muted). Needs an NVIDIA graphics card; downloads about 14 GB on first use")
    ap.add_argument("--voice-model", help="voice model to use (default: the first line of voice-models.txt)")
    ap.add_argument("--list-voice-models", action="store_true", help="print the models of voice-models.txt as JSON and exit")
    ap.add_argument("--confirm", action="store_true", help="listen to every word a second time to check where it is")
    ap.add_argument("--conflicts", choices=("ask", "auto"), default="auto",
                    help="a word the subtitles do not have: ask = you decide, auto = three listens decide")
    ap.add_argument("--unresolved", choices=("ask", "leave"), default="leave",
                    help="a subtitle word that was never heard: ask = you decide (mute the line, an estimated "
                         "spot, or nothing), leave = list it in the log and mute nothing")
    ap.add_argument("--review-file", help="analyse only: save the questions (conflicts, unresolved words) to this "
                                          "file, to be answered later, and write nothing else")
    ap.add_argument("--from-review", help="write the ProfMute Edition from an analysis saved with --review-file, with the "
                                          "answers added to it since; unanswered questions are decided as without asking")
    ap.add_argument("--sound-only", action="store_true", help="write only the cleaned audio track, lossless (FLAC), "
                                                              "instead of a ProfMute Edition of the movie (for FamilyCut)")
    ap.add_argument("--keep-analysis", metavar="FILE", help="keep the analysis in FILE with the ProfMute Edition: made "
                    "again with the same FILE (and settings), it is used instead of listening again")
    ap.add_argument("--keep-review", action="store_true", help="with --from-review: keep the saved analysis after "
                                                               "writing (FamilyCut writes again from the same one)")
    ap.add_argument("--dialogue-check", nargs="?", const="both", choices=tuple(CHECKS), help="the FamilyCut check: also "
                    "point out talk about sex and sexual orientation (or one of them). The lines are listed, not muted; "
                    "mute them in the window's transcript. The result is a FamilyCut Edition. Needs an NVIDIA graphics "
                    "card; downloads about 7 GB on first use")
    ap.add_argument("--heard-before", metavar="FILE", help="with --review-file: an analysis of this movie kept with "
                    "another edition of it, used (with its answers and changes) instead of listening again")
    ap.add_argument("--replace", action="store_true", help="with --dialogue-check: write over a FamilyCut Edition that "
                    "ProfMute did not make (FamilyCut may have cut scenes out of it)")
    ap.add_argument("--no-copy-unchanged", action="store_true", help="with nothing to mute, write no edition (by default "
                    "it is copied unchanged as one, so the clean library has every movie and episode)")
    ap.add_argument("--list-models", action="store_true", help="print the models of models.txt as JSON and exit")
    ap.add_argument("--version", action="version", version=f"ProfMute {__version__}")
    a = ap.parse_args()
    sys.stdout.reconfigure(errors="replace")
    if a.list_models:
        return print(json.dumps(list_models()))
    if a.list_voice_models:
        return print(json.dumps(list_voice_models()))
    if not a.file:
        ap.error("which movie?")
    if a.pad_before < 0 or a.pad_after < 0:
        sys.exit("padding cannot be negative")

    src = Path(a.file)
    if not src.is_file():
        sys.exit(f"file not found: {src}")
    if a.srt and not Path(a.srt).is_file():
        sys.exit(f"subtitle file not found: {a.srt}")
    edition = FAMILYCUT if a.dialogue_check else EDITION
    out = Path(a.out) if a.out else clean_names(src, load_libraries(), edition=edition)[0]
    log = (Path(a.log_dir) if a.log_dir else HERE / "log") / (src.stem + ".profmute.txt")
    global LOG
    if out.suffix.lower() != ".mkv":
        sys.exit(f"the output file must end in .mkv: {out}")
    if out.resolve() == src.resolve():
        sys.exit("the output file is the movie itself; pick a different name so the original stays untouched")
    out_srt = Path(a.out_srt) if a.out_srt else out.with_name(out.stem + ".en.srt")
    if out_srt.suffix.lower() != ".srt":
        sys.exit(f"the clean subtitle file must end in .srt: {out_srt}")
    if a.srt and out_srt.resolve() == Path(a.srt).resolve():
        sys.exit("the clean subtitle file is the subtitle file being read; pick a different name")
    if a.dialogue_check and not a.dry and not a.sound_only and not a.replace and out.exists() and \
            not made_here(a.keep_analysis or "", out):
        sys.exit(f"{out} is already there and was not made by ProfMute: FamilyCut may have cut scenes out of it, and "
                 "ProfMute cuts nothing. It is left as it is.")
    rules = use_words(a.words)
    model_name = a.model or load_models()[0][0]
    need_ffmpeg()
    log.parent.mkdir(parents=True, exist_ok=True)
    LOG = log
    if not a.dry:
        out.parent.mkdir(parents=True, exist_ok=True)

    # with --review-file: analyse only, and save the questions for later; with --from-review: write, with the answers
    later = bool(a.review_file) and not a.dry
    settings = analysis_settings(a, src, rules, model_name)
    if later and a.heard_before and not review_is_current(a.review_file, settings, src) and \
            review_is_current(a.heard_before, settings, src):
        state = load_review(a.heard_before, src)
        for k in ("written", "transcript_done", "familycut_seeded"):
            state.pop(k, None)
        save_review(a.review_file, state)
    if later and review_is_current(a.review_file, settings, src):
        print("Already analysed in an earlier batch: using that, and any answers you gave.")
        if a.dialogue_check:
            check_saved(a.review_file, src)
        return
    if a.keep_analysis and not a.from_review and not later and not a.dry and \
            review_is_current(a.keep_analysis, settings, src):
        print("Using what ProfMute heard when it last made this ProfMute Edition, with your answers and changes then: "
              "no listening.")
        a.from_review = a.keep_analysis
        if a.dialogue_check:
            check_saved(a.from_review, src)
    picked_lines, picks, fresh = [], {}, None
    if a.from_review:
        state, model = load_review(a.from_review, src), None
        if a.dialogue_check and not state.get("dialogue"):
            sys.exit("The FamilyCut check has not been done for this movie, so no FamilyCut Edition is made of it.")
        hits, conflict_lines, decided = review_mutes(state)
        picks = state.get("picks") or {}
        hits, picked_lines = apply_picks(hits, picks, a.speak and not a.no_separate)
        if state["questions"]:
            state["decided"] = decided
        state.update(hits=hits, conflict_lines=conflict_lines)
    else:
        clips = None
        if later:
            clips = review_clips(a.review_file)
            shutil.rmtree(clips, ignore_errors=True)
            Path(clips).mkdir(parents=True, exist_ok=True)
        state, model = analyse(a, src, out, out_srt, model_name, rules, later, clips)
        if a.dialogue_check and not later:
            model = None              # Whisper is done: the graphics card is for Gemma now
            gc.collect()
            try:
                state["dialogue"] = check_dialogue(src, state)
            except Exception as e:
                sys.exit(f"The FamilyCut check could not be done ({plain_reason(e)}), so no FamilyCut Edition is made of this "
                         "movie. Try again, or leave the check out to make a ProfMute Edition.")
        fresh = json.loads(json.dumps(state)) if a.keep_analysis and not later else None   # before padding notes
        if fresh is not None and not a.dry:       # kept now: if writing fails, making it again does not listen again
            keep_unwritten(a, src, settings, fresh, out)
        if later:
            save_review(a.review_file, dict(state, settings=settings, movie=movie_identity(src),
                                            answers={"conflicts": {}, "unresolved": {}}))
            asks = len(state["pending"]) + len(state["questions"])
            print(f"Analysed: {len(state['hits'])} spot(s) to mute so far, {asks} question(s) saved for later.")
            if a.dialogue_check:          # (saved first: what was heard is not lost if the check fails)
                model = state = None
                gc.collect()
                check_saved(a.review_file, src)
            return
    words, cues, notes = state["words"], [tuple(c) for c in state["cues"]], state["notes"]
    usable_cues = cues if state["usable"] else []
    hits, conflict_lines, unresolved = [tuple(h) for h in state["hits"]], state["conflict_lines"], state["unresolved"]
    decided = {int(k): v for k, v in state["decided"].items()}
    model_name = state["model"]
    if not (a.from_review and not a.out_srt and Path(state["out_srt"]).parent.resolve() != out.parent.resolve()):
        out_srt = Path(state["out_srt"])     # as settled when listening (it may be "<edition>.clean.en.srt")
    # else: written from a review into another place (FamilyCut's language-only edition): the clean subtitles go next
    # to this edition, not where the listening first meant to put them
    unresolved_lines = [f"{stamp(cs)}  {label}  <-  {flat(cues[k][2])}" + (f"  ->  {decided[n]}" if n in decided else "")
                        for n, (cs, _, label, k) in enumerate(unresolved)]

    # pad and merge overlaps
    spans = sorted((max(0.0, s - a.pad_before), e + a.pad_after, w, tag) for s, e, w, tag in hits)
    notes.append(f"Padding: {a.pad_before:.2f}s before each word, {a.pad_after:.2f}s after.")
    merged = []
    for s, e, w, tag in spans:
        if merged and s <= merged[-1][1]:
            m = merged[-1]
            merged[-1] = (m[0], max(e, m[1]), m[2] if w == m[2] else m[2] + " " + w, m[3] or tag)
        else:
            merged.append((s, e, w, tag))

    # some surround mixes put a little dialogue in the front left/right too: listen there for each word
    also_front = set()
    if merged and not a.all_channels and not a.no_front_check:
        names = track_info(src, a.audio_index)[2]
        if names and "FC" in names and len(names) > 2:
            if model is None:     # writing from a saved analysis: Whisper is needed again for this
                model = load_model(model_name, a.device)[0]
            also_front = front_heard(model, src, a.audio_index, merged, names)
            print(f"    {len(also_front)} word(s) also heard in the front left/right speakers; changed there too.")
            notes.append(f"Front left/right check: the word was heard there too at {len(also_front)} of {len(merged)} spots.")
            merged = [(s, e, w, ", ".join(filter(None, [tag, "also front left/right"])) if i in also_front else tag)
                      for i, (s, e, w, tag) in enumerate(merged)]

    flagged_lines = []
    if a.dialogue_check:
        flags = dialogue_flags(state, CHECKS[a.dialogue_check])
        quiet = lambda f: sum(max(0.0, min(f["end"], e) - max(f["start"], s)) for s, e, *_ in merged) / max(0.01, f["end"] - f["start"])
        gone = [quiet(f) for f in flags]
        flagged_lines = [f"{stamp(f['start'])}  {f['text']}  ->  " + ("muted" if q > 0.9 else "partly muted" if q > 0.02
                         else "left in") + f" ({flag_words(f)})" for f, q in zip(flags, gone)]
        notes.append(f"FamilyCut check: what was heard{' and the subtitles were' if state['dialogue'].get('subtitles') else ' was'} "
                     f"read; {len(flags)} line(s) flagged, {sum(q > 0.9 for q in gone)} muted. The pictures are not checked.")
        if not state["dialogue"].get("subtitles"):
            notes.append(NO_SUBTITLES)

    # the subtitles with a clean word in place of each swear (forced ones too), written next to the edition once that
    # exists. Chosen here: Gemma (when on this PC) has the graphics card between Whisper and the voice model
    # nothing to mute: still an edition, the movie copied unchanged (the clean subtitles cleaned all the same)
    copying = not merged and not a.dry and not a.sound_only and not a.no_copy_unchanged
    srt_text, written, written_log, forced = None, {}, {}, None
    if (merged or copying) and not a.dry:
        tracks = {} if a.sound_only else forced_tracks(src, track_info(src, a.audio_index)[0])
        every = dict(tracks, **({"file": cues} if cues else {}))
        changes = picks_in_cues(cues, picks, state["usable"]) if cues and picks else {}
        # words chosen for the sound: the subtitles say the same (yours first)
        said = {(round(s, 2), round(e, 2)): (s, swear, word) for s, e, swear, word, _ in state.get("say", []) if word}
        said.update({(round(s, 2), round(e, 2)): (s, swear, word) for s, e, swear, word in picks.get("say", []) if word})
        chosen = spoken_in_cues(usable_cues, list(said.values())) if a.speak else {}
        swears = [(sw, (k, h) in chosen and name == "file") for name, c in every.items()
                  for k, numbers, _, sws in swear_lines(c, changes if name == "file" else None) for h, sw in zip(numbers, sws)]
        gemma = False
        if any(not (done or RULES.replacement(sw)) for sw, done in swears):
            import speak, torch
            gemma = torch.cuda.is_available() and speak.gemma_here()
            if gemma:
                model = None          # Whisper is done
                gc.collect()
                torch.cuda.empty_cache()
        if swears:
            print("    Choosing the clean words for the subtitles...")
        written, written_log = written_words(every, gemma, changes, chosen)
        forced = (tracks, written)
        if cues:
            srt_text, deleted, dropped = clean_srt(cues, written.get("file"), picks, state["usable"])
            notes.append(f"Clean subtitles: {out_srt} ({len(written.get('file', {}))} word(s) replaced with clean ones, {deleted} "
                         f"word(s) deleted, {dropped} line(s) dropped as empty).")

    with open(log, "w", encoding="utf-8") as f:
        for s, e, w, tag in merged:
            f.write(f"{stamp(s)}  {e - s:.2f}s  {w}" + (f"  [{tag}]" if tag else "") + "\n")
        if conflict_lines:
            f.write("\nCONFLICTS - heard by Whisper, not in the subtitles:\n" + "\n".join(conflict_lines) + "\n")
        if unresolved:
            f.write("\nUNRESOLVED - in the subtitles but not heard in the audio. "
                    + ("Not muted unless the line says so; check by ear:\n" if decided else "NOT muted, check by ear:\n")
                    + "\n".join(unresolved_lines) + "\n")
        if picked_lines:
            f.write("\nTRANSCRIPT - your changes in the transcript review:\n" + "\n".join(picked_lines) + "\n")
        if flagged_lines:
            f.write("\nFLAGGED - talk about sex or sexual orientation, found by the FamilyCut check:\n"
                    + "\n".join(flagged_lines) + "\n")
        f.write("\n" + "\n".join(notes) + "\n")
    print(f"Found {len(merged)} spots to mute. Log: {log}")
    if picked_lines:
        print(f"    {len(picked_lines)} change(s) from your transcript review.")
    for line in conflict_lines:
        print(f"    CONFLICT   {line}")
    for line in unresolved_lines:
        print(f"    UNRESOLVED {line}")
    for line in flagged_lines:
        print(f"    FLAGGED    {line}")
    if not merged and not a.dry and not copying and not a.sound_only:
        print(f"Nothing is muted, so no {edition} Edition is written: it would be the same as the movie "
              "(\"Make an edition even when nothing needs changing\" is off).")
    if a.dry or not (merged or copying):
        if a.from_review and not a.dry and not a.keep_review and not a.keep_analysis:
            drop_review(a.from_review)
        return

    print(f"4/4 Nothing to mute: copying it as the {edition} Edition, unchanged..." if copying else
          "4/4 Writing the clean sound (lossless, for FamilyCut)..." if a.sound_only else
          f"4/4 Writing the {edition} Edition (video copied, only the audio is re-encoded)...")
    voice, trouble, speaking = None, None, None
    if a.speak and merged:
        import torch
        if a.no_separate:
            trouble = "Speaking a clean word needs the voice removal; the words were muted instead."
        elif not torch.cuda.is_available():
            trouble = "Speaking a clean word needs an NVIDIA graphics card; the words were muted instead."
        if trouble:
            print("    " + trouble)
    if not a.no_separate and merged:
        del model                     # Whisper is done: make room on the graphics card for the voice model
        gc.collect()
        if a.speak and not trouble:
            import speak
            span_of = lambda s, e: next(i for i, m in enumerate(merged) if m[0] <= s + 1e-6 and e <= m[1] + 1e-6)
            sentences = speak.plan_sentences([(s, e, w, span_of(s, e)) for s, e, w, tag in hits if tag not in (PICKED, LINE)],
                                             words, usable_cues)   # a word you only muted in the transcript stays muted
            # chosen before: Gemma's while listening, yours in the transcript review (only the rest are asked now)
            chosen = [(s, e, w, by) for s, e, _, w, by in state.get("say", [])] +                      [(s, e, w, "you") for s, e, _, w in picks.get("say", [])] +                      [(m[0], m[1], m[3], "you") for m in picks.get("mute", []) if len(m) > 3 and m[3]]
            try:   # Gemma has the graphics card to itself here, between Whisper and the voice model
                speak.choose_words(sentences, sys.modules[__name__], chosen)
                speaking = dict(sentences=sentences, words=words, model=model_name, device=a.device)
            except Exception as e:
                trouble = f"The clean words could not be chosen ({first_line(e)}); the words were muted instead."
                print("    " + trouble)
        name = a.voice_model or load_voice_models()[0][0]
        try:
            print(f"    Loading the voice model {name} (its first use downloads it)...")
            voice = VoiceRemover(name)
        except Exception as e:
            trouble = f"The voice model {name} could not be used ({(str(e).strip().splitlines() or [type(e).__name__])[0][:200]}); " \
                      f"the words were silenced instead."
            print("    " + trouble)
    how = write_clean_audio(src, out, a.audio_index, [m[:2] for m in merged], not a.no_fade, not a.all_channels,
                            also_front, voice, speaking, a.sound_only, forced)
    print("    " + how)
    spoken_lines = []
    if speaking:
        if speaking.get("trouble"):
            trouble = " ".join(filter(None, [trouble, speaking["trouble"]]))
        import speak
        said = 0
        for s in speaking["sentences"]:
            result = s.get("result") or ("muted: " + s["muted"] if s["muted"] else "muted")
            said += result.startswith("spoken")
            line = speak.marked(s, s.get("picks")) if result.startswith("spoken") else speak.marked(s)
            yours = " (your word)" if result.startswith("spoken") and "you" in (s.get("chosen_by") or []) else ""
            spoken_lines.append(f"{stamp(s['hit'][0][0])}  {result}{yours}  |  {line}")
        how += f" Spoken clean words: {said} of {len(speaking['sentences'])} sentence(s); the rest stay muted."
        print(f"    Spoke the clean word(s) in {said} of {len(speaking['sentences'])} sentence(s).")
        if srt_text is not None and usable_cues:     # the subtitles have the very word that was spoken
            done = [(s["hit"][j], " ".join(w[2] for w in s["words"][f:l + 1]), s["picks"][j]) for s in speaking["sentences"]
                    if (s.get("result") or "").startswith("spoken") for j, (f, l) in enumerate(s["swears"])]
            yours = [m for m in picks.get("mute", []) if len(m) > 3 and m[3]]
            swapped = spoken_in_cues(usable_cues, [(h[0], swear, clean) for h, swear, clean in done      # swears; your
                                                   if not any(h[0] < m[1] and m[0] < h[1] for m in yours)])  # words: below
            srt_text = clean_srt(usable_cues, {**written.get("file", {}), **swapped}, picks)[0]
            how += f" Clean subtitles: {len(swapped)} of the clean words are the ones spoken."
    with open(log, "a", encoding="utf-8") as f:
        f.write((trouble + "\n" if trouble else "") + how + "\n")
        if spoken_lines:
            f.write("\nSPOKEN - the clean word said in the actor's voice, or why the word stayed muted:\n"
                    + "\n".join(spoken_lines) + "\n")
        if written_log.get("file"):
            f.write("\nSUBTITLES - the clean words written in the clean subtitles:\n" + "\n".join(written_log["file"]) + "\n")
        forced_log = [line for name, part in written_log.items() if name != "file" for line in part]
        if forced_log:
            f.write("\nFORCED SUBTITLES - the clean words written in the movie's forced English subtitles (the lines "
                    "for scenes in another language):\n" + "\n".join(forced_log) + "\n")
    print("Done:", out)
    if srt_text is None:
        print("No subtitles to clean, so no clean subtitle file was written.")
    else:
        out_srt.parent.mkdir(parents=True, exist_ok=True)
        out_srt.write_text(srt_text, encoding="utf-8")
        print("Clean subtitles:", out_srt)
    if not a.sound_only:          # the sound alone is FamilyCut's work file, not a copy for Plex
        tell_plex(out, edition)
    finish_analysis(a, src, settings, out, fresh)


LOG = None              # this run's log, once main has worked out where it goes


def run_main():
    """main(), and when it fails, why, in plain words: "FAILED: ..." (the window shows it in the list) and in the log."""
    global LOG
    try:
        main()
    except SystemExit as e:
        if not isinstance(e.code, str):
            raise
        reason = e.code
    except KeyboardInterrupt:
        raise
    except Exception as e:
        import traceback
        traceback.print_exc()                       # the details, for a bug report
        reason = plain_reason(e)
    else:
        return
    reason = reason[:1].upper() + reason[1:]
    print(f"FAILED: {reason}", flush=True)
    if LOG is not None:
        try:
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(f"\nFAILED - nothing was written: {reason}\n")
        except OSError:
            pass
    sys.exit(1)


if __name__ == "__main__":
    run_main()
