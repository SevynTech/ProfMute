"""editions - find a movie's or an episode's ProfMute Edition and FamilyCut Edition, so each program can show what the
other one has made. The same file is in ProfMute and in FamilyCut: change both.

Both programs name their editions the same way, for the media server chosen in Settings. As Plex editions:
    Movies\\Iron Man (2008)\\Iron Man (2008).mkv
      ->  <movie editions library>\\Iron Man (2008)\\Iron Man (2008) {edition-ProfMute}.mkv
      ->  <movie editions library>\\Iron Man (2008)\\Iron Man (2008) {edition-FamilyCut}.mkv
    TV Shows\\1883\\Season 1\\1883 S01E01.mkv
      ->  <TV editions library>\\1883 {edition-ProfMute}\\Season 1\\1883 S01E01.mkv
Without an editions library, the edition is next to the original (an episode: next to the show's folder).
Jellyfin has no {edition-...}: it lists the files in a movie's folder named "<the folder's name> - <label>" as
versions of that movie, showing the label ("Iron Man (2008) - ProfMute.mkv" -> "ProfMute"), and an episode's versions
the same way, next to it in its season folder:
      ->  <movie editions library>\\Iron Man (2008)\\Iron Man (2008) - ProfMute.mkv
      ->  <TV editions library>\\1883\\Season 1\\1883 S01E01 - ProfMute.mkv    (no TV editions library: next to it)
Editions are found in either naming, so changing the media server loses none. ProfMute wrote "<name>.clean.mkv"
before 1.6.0; that counts as a ProfMute Edition too.

    finder = Finder(libraries)       # {"movies", "clean_movies", "tv", "clean_tv"}: the library folders
    finder.movie(folder)             # -> {"ProfMute": (path, mtime), "FamilyCut": (path, mtime)}, what exists
    finder.episode(video)            # the same for one episode file

Only folder listings are used (no media server), and each folder is listed once.
"""
import os
import re
import threading
from pathlib import Path

NAMES = ("ProfMute", "FamilyCut")
VIDEO = (".mkv", ".mp4", ".m4v", ".avi", ".mov", ".wmv", ".ts", ".m2ts", ".webm")
TAG = re.compile(r"\{edition-([^}]*)\}", re.IGNORECASE)
OLD_PROFMUTE = re.compile(r"\.clean\.[a-z0-9]+$", re.IGNORECASE)      # ProfMute before 1.6.0
LABEL = re.compile(r"^(?P<base>.*\S)\s+-\s+(?P<label>[^-]*?)\s*$")    # Jellyfin: "<name> - <label>"
STYLES = ("plex", "jellyfin")                                         # how editions are named (the media server)


def _stem(name):
    """A file name without its extension when it is a video's; else as it is (a folder's name)."""
    root, ext = os.path.splitext(name)
    return root if ext.lower() in VIDEO else name


def _ours(label):
    """The editions named in a Jellyfin version label ("ProfMute", "FamilyCut", "ProfMute FamilyCut")."""
    return {n for n in NAMES if re.search(rf"\b{n}\b", label, re.IGNORECASE)}


def tags(name):
    """The editions a file or folder name marks: {"ProfMute"}, {"FamilyCut"}, both ({edition-ProfMute FamilyCut},
    " - ProfMute FamilyCut"), or none."""
    out = set()
    m = TAG.search(name)
    if m:
        out.update(n for n in NAMES if n.lower() in m.group(1).lower())
    m = LABEL.match(_stem(name))
    if m:
        out |= _ours(m.group("label"))
    if OLD_PROFMUTE.search(name):
        out.add("ProfMute")
    return out


def bare(name):
    """A name without its edition marks: "Iron Man (2008) {edition-ProfMute}" and "Iron Man (2008) - ProfMute" ->
    "Iron Man (2008)"."""
    name = TAG.sub("", name).strip()
    m = LABEL.match(name)
    return m.group("base") if m and _ours(m.group("label")) else name


def with_edition(name, edition, style="plex"):
    """name with an edition mark added: Plex's tag ({edition-ProfMute}; one there already is kept: {edition-Extended
    ProfMute}), or for Jellyfin a version label (" - ProfMute"; ours already there: " - ProfMute FamilyCut")."""
    if style == "jellyfin":
        return f"{bare(name)} - {' '.join(n for n in NAMES if n in tags(name) or n == edition)}"
    m = TAG.search(name)
    if m:
        if edition.lower() in m.group(1).lower():
            return name
        return f"{name[:m.start()]}{{edition-{m.group(1).strip()} {edition}}}{name[m.end():]}"
    return f"{name} {{edition-{edition}}}"


def movie_stem(stem, folder, edition, style="plex"):
    """The file name (no extension) of a movie's edition that goes in a folder named `folder`. Plex: the movie's own
    name with the tag. Jellyfin: the folder's name with the label when it is the movie's own folder, as Jellyfin needs
    for versions ("Logan (2017) Bluray-1080p" in "Logan (2017)" -> "Logan (2017) - ProfMute"), else the movie's name."""
    if style != "jellyfin":
        return with_edition(stem, edition)
    have = " ".join(n for n in NAMES if n in tags(stem) or n == edition)    # made from one of ours: ProfMute FamilyCut
    base = bare(stem)
    if folder and _title(folder) and _title(base).startswith(_title(folder)):
        base = folder
    return f"{base} - {have}"


def _title(name):
    """A movie's title and year for comparing: "Iron Man (2008) Bluray-1080p" -> "ironman2008"."""
    m = re.match(r"(.*?)\(((?:19|20)\d\d)\)", name)
    head = (m.group(1) + m.group(2)) if m else name
    return re.sub(r"[^a-z0-9]", "", head.lower())


def _key(p):
    return os.path.normcase(os.path.abspath(str(p))).rstrip("\\/")


def inside(path, root):
    """path is root or below it; a mapped drive (Z:\\...) and its network name (\\\\server\\share\\...) are the same."""
    if not root:
        return False
    p, r = _key(path), _key(root)
    if p == r or p.startswith(r + os.sep):
        return True
    p, r = _key(os.path.realpath(path)), _key(os.path.realpath(root))
    return p == r or p.startswith(r + os.sep)


def parts(path, root):
    """The folder names from root down to path ([] for root itself)."""
    path, root = str(path), str(root)
    if os.path.splitdrive(_key(path))[0] != os.path.splitdrive(_key(root))[0]:
        path, root = os.path.realpath(path), os.path.realpath(root)
    if _key(path) == _key(root):
        return []
    return list(Path(os.path.relpath(os.path.abspath(path), os.path.abspath(root))).parts)


class Finder:
    def __init__(self, libraries):
        self.libs = dict(libraries or {})
        self.lists = {}                         # normcase(folder) -> [(name, path, mtime)] of its files
        self.lock = threading.Lock()

    def files(self, folder):
        """The files in a folder (listed once; a missing folder has none)."""
        k = _key(folder)
        with self.lock:
            if k in self.lists:
                return self.lists[k]
        out = []
        try:
            with os.scandir(folder) as it:
                for e in it:
                    try:
                        if e.is_file():
                            out.append((e.name, Path(e.path), e.stat().st_mtime))
                    except OSError:
                        pass
        except OSError:
            pass
        with self.lock:
            self.lists[k] = out
        return out

    def forget(self, folder):
        """List a folder again next time (an edition was just written there)."""
        with self.lock:
            self.lists.pop(_key(folder), None)

    @staticmethod
    def _pick(found, entries, stem=None):
        """The editions among a folder's files (stem: only those of the video with this name, "<stem> {edition-X}" or
        ProfMute's old "<stem>.clean")."""
        for name, p, t in entries:
            if p.suffix.lower() not in VIDEO:
                continue
            if stem is not None and not (name.lower().startswith(stem.lower()) and
                                         name[len(stem):].lstrip().lower().startswith(("{edition", ".clean", "-"))):
                continue
            for e in tags(name):
                if e not in found or t > found[e][1]:
                    found[e] = (p, t)
        return found

    def movie(self, folder, stem=None):
        """The editions of the movie in this folder: next to it, and in the movie editions library (in the folder of
        the same name, or the same folders below the movie library). stem: the movie file's name, for a folder that
        holds other movies too (a file added by itself). -> {edition: (path, mtime)}"""
        folder = Path(folder)
        found = self._pick({}, self.files(folder), stem)
        clean, movies = self.libs.get("clean_movies"), self.libs.get("movies")
        if clean:
            below = parts(folder, movies) if movies and inside(folder, movies) else [folder.name]
            if below:
                self._pick(found, self.files(Path(clean).joinpath(*below)), stem)
            for e, hit in self.by_title().get(_title(stem or folder.name), {}).items():   # a folder renamed or mistyped
                found.setdefault(e, hit)
        return found

    def by_title(self):
        """Every movie edition in the movie editions library by its title ("Iron Man (2008) {edition-ProfMute}.mkv"
        -> "ironman2008"), listed once."""
        with self.lock:
            if getattr(self, "_titles", None) is not None:
                return self._titles
        titles = {}
        clean = self.libs.get("clean_movies")
        if clean:
            try:
                subs = [e.path for e in os.scandir(clean) if e.is_dir()]
            except OSError:
                subs = []
            for sub in subs:
                for name, p, t in self.files(sub):
                    if p.suffix.lower() in VIDEO:
                        for e in tags(name):
                            got = titles.setdefault(_title(bare(p.stem)), {})
                            if e not in got or t > got[e][1]:
                                got[e] = (p, t)
        with self.lock:
            self._titles = titles
        return titles

    def episode(self, video):
        """The editions of one episode: next to it (ProfMute's old .clean name, or a tagged file), and in the show's
        edition folder ("<show> {edition-X}\\Season N\\<episode>.mkv") next to the show and in the TV editions
        library. -> {edition: (path, mtime)}"""
        video = Path(video)
        found = self._pick({}, self.files(video.parent), stem=video.stem)
        tv, clean = self.libs.get("tv"), self.libs.get("clean_tv")
        if tv and inside(video.parent, tv) and parts(video.parent, tv):
            show, *below = parts(video.parent, tv)
            show_dir = Path(tv) / show
        else:                                   # outside the TV library: the show is worked out as both programs do
            m = re.search(r"(?i)\bs(\d{1,3})[ ._-]?e\d{1,4}\b|\b(\d{1,2})x\d{2,3}\b", video.stem)
            show_dir, below = video.parent, []
            if re.match(r"(?i)^(season[ ._-]*\d+|specials?|s\d{1,3})$", video.parent.name):
                show_dir, below = video.parent.parent, [video.parent.name]
            elif not (_title(show_dir.name) and _title(video.stem).startswith(_title(show_dir.name))):
                show_dir = None                 # a loose episode: named after the words before S01E02
            show = show_dir.name if show_dir else \
                (re.sub(r"[ ._-]+$", "", video.stem[:m.start()]).replace(".", " ").strip() if m else "")
        m = re.search(r"(?i)\bs(\d{1,3})[ ._-]?e\d{1,4}\b|\b(\d{1,2})x\d{2,3}\b", video.stem)
        if not below and m:                    # both programs put an episode in a season folder
            below = [f"Season {int(m.group(1) or m.group(2))}"]
        if not show:
            return found
        for e in NAMES:
            places = [show_dir.parent.joinpath(with_edition(show, e), *below)] if show_dir else []
            if clean:
                places.append(Path(clean).joinpath(with_edition(show, e), *below))
            for place in places:
                for name, p, t in self.files(place):
                    if p.suffix.lower() in VIDEO and p.stem.lower() == video.stem.lower() \
                            and (e not in found or t > found[e][1]):
                        found[e] = (p, t)
        if clean:                               # named for Jellyfin: "<show>\\Season N\\<episode> - ProfMute.mkv"
            self._pick(found, self.files(Path(clean).joinpath(show, *below)), stem=video.stem)
        return found
