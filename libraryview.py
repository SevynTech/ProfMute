"""libraryview - the movie and TV show list that FamilyCut's and ProfMute's main windows are built around, so both
look and work the same. The same file is in ProfMute, FamilyCut and SubSync: change all three.

    view = LibraryView(top_frame, list_frame, app="FamilyCut", libraries=load_libraries,
                       settings=(load_settings, save_settings), columns=[("status", "Status", 200), ...],
                       status=lambda kind, path: {"status": ...}, filters={"All movies": None, ...})

The top bar (the program's name, Movies / TV shows, Find, Show, Add files..., Add folder...) goes in top_frame, with
room on its right (view.buttons) for the program's own buttons; the list goes in list_frame. The list is read from
the Plex library folders (no Plex server is asked): each folder in the movie library is a movie, each in the TV
library a show with its seasons and episodes. Movies from elsewhere are added with Add files... / Add folder... and
are kept at the top of the list (in the program's settings: "extra_files", "extra_folders"). After the program's own
columns come "<program> Edition" and "<other program> Edition": the date each edition was made, found by
editions.Finder in the background, and looked for again (recheck) on F5 and whenever the window is switched back to,
so an edition deleted, or made by the other program, shows without starting again. A program that makes no
editions (SubSync) has no edition columns.

A row's kind: movie (a folder in the movie library), show, season, episode, file (a movie or episode added by
itself), folder (an added folder, or a folder inside one).

The Show box (filters) works on episodes too: picked in TV shows, every show's episodes are read in the background
(once per load), and only the shows and seasons with an episode it lets through are listed, with only those
episodes in them; picking a show or a season then picks only those.
"""
import ctypes
import json
import os
import queue
import re
import subprocess
import threading
import time
import tkinter as tk
from ctypes import wintypes
from pathlib import Path
from tkinter import filedialog, ttk

import editions
import fitscreen as fs

VIDEO = editions.VIDEO
OTHER = {"FamilyCut": "ProfMute", "ProfMute": "FamilyCut"}
KEEP = 30                       # added files and folders kept in the list


def video_in(folder):
    """The movie file in a movie's folder: the biggest video that is not an edition, a sample or a trailer."""
    best = None
    try:
        for p in Path(folder).iterdir():
            name = p.name.lower()
            if p.suffix.lower() not in VIDEO or editions.tags(p.name) or re.search(r"\b(sample|trailer)\b", name):
                continue
            size = p.stat().st_size
            if best is None or size > best[0]:
                best = (size, p)
    except OSError:
        return None
    return best[1] if best else None


def is_movie_file(p):
    """A video that is a movie or an episode to work on: not an edition, a sample or a trailer."""
    p = Path(p)
    return (p.suffix.lower() in VIDEO and not editions.tags(p.name)
            and not re.search(r"\b(sample|trailer)\b", p.name.lower()))


def episode_name(p, show):
    """A short name for an episode row: "1883 S01E02 Behind Us, a Cliff Bluray-1080p.mkv" in "1883" -> "S01E02 Behind
    Us, a Cliff"."""
    name = p.stem
    if name.lower().startswith(show.lower() + " "):
        name = name[len(show) + 1:]
    name = re.sub(r"\s+\S*-(480|576|720|1080|2160)p\b.*$", "", name, flags=re.I)
    return name.strip(" -") or p.stem


def day(found, edition):
    """The date an edition was made, for its column ("" when there is none)."""
    hit = found.get(edition) if found else None
    return time.strftime("%Y-%m-%d", time.localtime(hit[1])) if hit else ""


def ask_buttons(parent, title, message, buttons, keep, dress=None):
    """A small question window centred on the program's: message, and a row of buttons [(text, answer)]. -> the
    answer of the button pressed, or None (closed, Escape). keep: the answer of the button that has the focus (Enter).
    dress(window): the program's own touches (title bar). Used by ask_stop and ask_reminder."""
    win = tk.Toplevel(parent)
    win.title(title)
    win.transient(parent)
    win.resizable(False, False)
    bg = ttk.Style(win).lookup("TFrame", "background")
    if bg:
        win.configure(bg=bg)
    box = ttk.Frame(win, padding=16)
    box.pack(fill="both")
    ttk.Label(box, text=message, wraplength=460, justify="left").pack(anchor="w")
    row = ttk.Frame(box)
    row.pack(anchor="e", pady=(14, 0))
    answer, focus = [], None

    def pick(a):
        answer.append(a)
        win.destroy()
    for n, (text, a) in enumerate(buttons):
        b = ttk.Button(row, text=text, command=lambda a=a: pick(a))
        b.pack(side="left", padx=(6 if n else 0, 0))
        if a == keep:
            focus = b
    win.bind("<Escape>", lambda e: win.destroy())
    win.update_idletasks()
    top = parent.winfo_toplevel()
    x = top.winfo_rootx() + max(0, (top.winfo_width() - win.winfo_reqwidth()) // 2)
    y = top.winfo_rooty() + max(0, (top.winfo_height() - win.winfo_reqheight()) // 3)
    win.geometry(f"+{x}+{y}")
    if dress:
        dress(win)
    if focus:
        focus.focus_set()
    win.grab_set()
    parent.wait_window(win)
    return answer[0] if answer else None


def ask_stop(parent, title, message, waiting=0, dress=None):
    """"Stop the running job" (under the queue, the same in ProfMute, FamilyCut and SubSync): -> "job" (only that job
    stops; the queue goes on with the next), "all" (it and every job still waiting), or None (keep going). With
    nothing waiting, only Stop and Keep going are offered. Enter keeps going: stopping takes a deliberate click."""
    buttons = [("Stop this job" if waiting else "Stop it", "job")]
    if waiting:
        buttons.append((f"Stop the whole queue ({waiting} more waiting)", "all"))
    answer = ask_buttons(parent, title, message, buttons + [("Keep going", "keep")], "keep", dress)
    return None if answer == "keep" else answer


# ---------------------------------------------------------------- shutting the PC down when the queue is done
SHUTDOWN_WAIT = 120             # seconds of notice: "shutdown -a" in a command prompt stops it


def shut_down(app):
    """Shut the PC down in two minutes (Windows shows the notice; "shutdown -a" stops it)."""
    subprocess.run(["shutdown", "-s", "-t", str(SHUTDOWN_WAIT), "-c", f"{app} is done for now and shuts the PC down."],
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def ask_reminder(parent, title, message, dress=None):
    """At the start after the PC was shut down with work waiting for you (Shut down the PC... in ProfMute or
    FamilyCut): -> "now" (carry on with it), "later" (ask again next start) or "forget" (no more reminders; nothing
    saved is deleted)."""
    return ask_buttons(parent, title, message, [("Carry on now", "now"), ("Remind me next time", "later"),
                                                ("Don't remind me", "forget")], "now", dress) or "later"


# ---------------------------------------------------------------- the messages, and each job's own
def follow(text):
    """Is this messages pane at its bottom? Asked before a line is added: only then is it scrolled down to the new
    line. Scrolled up to read something, it stays where it is until it is scrolled back down."""
    return text.yview()[1] >= 0.9999


def free_memory():
    """How much memory (GB) Windows can still give out, the page file included; None if it cannot be asked."""
    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong) for n in ("ram", "ram_free", "all", "all_free", "own", "own_free", "more")]
    try:
        s = Status(length=ctypes.sizeof(Status))
        return s.all_free / 2 ** 30 if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)) else None
    except Exception:
        return None


class JobLog:
    """What one job of the queue wrote, kept for its own window (JobWindow), and the least memory that was free while
    it ran: a program that Windows ends for want of memory says nothing itself."""
    MOST = 5000                     # lines kept

    def __init__(self):
        self.lines, self.line, self.back, self.progress = [], "", False, False
        self.least, self.looked = None, 0.0

    def write(self, text):
        """Output as it comes; after a \\r the line is written over (progress counters)."""
        for part in re.split(r"([\r\n])", text):
            if part == "\r":
                self.back = True
            elif part == "\n":
                self.lines.append(self.line)
                self.line, self.back = "", False
            elif part:
                self.line = part if self.back else self.line + part
                self.back = False
        del self.lines[:-self.MOST]

    def add(self, line, progress=False):
        """A whole line; a progress line takes the place of the one before it."""
        if progress and self.progress and self.lines:
            self.lines.pop()
        self.progress = progress
        self.write(line + "\n")

    def text(self):
        return "\n".join(self.lines + ([self.line] if self.line else [])).strip("\n")

    def watch_memory(self):
        """Called often while the job runs."""
        if time.monotonic() - self.looked >= 0.5:
            self.looked, free = time.monotonic(), free_memory()
            if free is not None:
                self.least = free if self.least is None else min(self.least, free)

    def why_ended(self, code):
        """Why a program that gave no reason ended, by its exit code."""
        code &= 0xFFFFFFFF
        last = next((x.strip() for x in reversed(self.lines + [self.line]) if x.strip()), "")
        if code < 0xC0000000:
            return f"it stopped with error code {code}. The last thing it wrote: {last or 'nothing'}"
        low = self.least is not None and self.least < 5
        return (("it crashed because the PC was almost out of memory" if low else
                 "it crashed, most often because the PC ran out of memory") +
                ". Close other programs, then make it again. "
                + (f"(The least memory free while it ran: {self.least:.1f} GB, page file included. " if self.least is not None
                   else "(") + f"Windows error 0x{code:08X}.)")


class JobWindow:
    """One queue job's own messages, and why it failed: opened by double-clicking it in the queue. One window, used
    for whichever job was double-clicked last; it follows a job that is still running. Its size and place are kept
    in the program's settings ("job_window").
    settings: (load, save); look: the messages pane, whose colours and font it takes; dress(window): the title bar."""
    def __init__(self, parent, app, settings, look, dress=None):
        self.parent, self.app, self.settings, self.look, self.dress = parent, app, settings, look, dress
        self.win = self.get = self.shown = self.timer = self.saving = None

    def show(self, get):
        """get() -> {"title", "state", "error" (or ""), "log" (a JobLog, or None)} as it is now, or None when the job
        is no longer there (what was shown then stays)."""
        self.get, self.shown = get, None
        if self.win is None:
            self.build()
        self.fill()
        self.text.see("end")
        if self.win.state() == "iconic":
            self.win.deiconify()
        self.win.lift()
        self.win.focus_force()

    def build(self):
        win = self.win = tk.Toplevel(self.parent)
        win.withdraw()
        bg = ttk.Style(win).lookup("TFrame", "background")
        if bg:
            win.configure(bg=bg)
        box = ttk.Frame(win, padding=14)
        box.pack(fill="both", expand=True)
        self.title = ttk.Label(box, style="Head.TLabel", justify="left")
        self.title.pack(anchor="w", fill="x")
        self.state = ttk.Label(box, justify="left")
        self.state.pack(anchor="w", fill="x", pady=(4, 8))
        row = ttk.Frame(box)
        row.pack(side="bottom", anchor="e", pady=(10, 0))
        ttk.Button(row, text="Copy", command=self.copy).pack(side="left")
        ttk.Button(row, text="Close", command=self.close).pack(side="left", padx=(6, 0))
        pane = ttk.Frame(box)
        pane.pack(fill="both", expand=True)
        keys = ("font", "background", "foreground", "insertbackground", "selectbackground", "selectforeground", "relief",
                "highlightthickness", "highlightbackground", "highlightcolor")
        self.text = tk.Text(pane, width=20, height=4, wrap="word", state="disabled", **{k: self.look.cget(k) for k in keys})
        scroll = ttk.Scrollbar(pane, command=self.text.yview)
        scroll.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.configure(yscrollcommand=scroll.set)
        fs.fit(win, 900, 560, 420, 260, over=self.parent)
        self.restore()
        win.deiconify()
        win.update_idletasks()
        if self.dress:
            self.dress(win)
        win.bind("<Configure>", self.moved)
        win.bind("<Escape>", lambda e: self.close())
        win.protocol("WM_DELETE_WINDOW", self.close)

    def fill(self):
        """The job as it is now, twice a second while the window is open."""
        self.timer = self.timer and self.win.after_cancel(self.timer)
        now = self.get()
        if now:
            log = now["log"].text() if now["log"] else ""
            shown = (now["title"], now["state"], now["error"], log)
            if shown != self.shown:
                self.shown = shown
                self.win.title(f"{self.app} - {now['title']}")
                self.title.configure(text=now["title"])
                self.state.configure(text=f"Failed: {now['error']}" if now["error"] else now["state"],
                                     foreground="#ef4444" if now["error"] else "")
                t, end = self.text, follow(self.text)
                t.configure(state="normal")
                before, log = t.get("1.0", "end-1c"), log or "(No messages yet.)"
                same = len(os.path.commonprefix((before, log)))      # only what changed: the place and a selection stay
                t.delete(f"1.0 + {same} chars", "end-1c")
                t.insert("end", log[same:])
                t.configure(state="disabled")
                if end:
                    t.see("end")
        self.timer = self.win.after(500, self.fill)

    def copy(self):
        self.win.clipboard_clear()
        self.win.clipboard_append("\n".join(filter(None, (self.title.cget("text"), self.state.cget("text"), "",
                                                             self.text.get("1.0", "end-1c")))))

    def restore(self):
        saved = self.settings[0]().get("job_window")
        saved = saved if isinstance(saved, dict) else {}
        m = re.fullmatch(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", str(saved.get("geometry")))
        if m and on_a_screen(*(int(v) for v in m.groups())):
            self.win.geometry(saved["geometry"])
        if saved.get("zoomed"):
            self.win.state("zoomed")

    def moved(self, event):
        width = self.win.winfo_width() - 40
        for label in (self.title, self.state):
            if int(str(label.cget("wraplength")) or 0) != width:
                label.configure(wraplength=width)
        if self.saving:
            self.win.after_cancel(self.saving)
        self.saving = self.win.after(400, self.save)

    def save(self):
        """Its size and place, as soon as it is moved, resized or maximized."""
        self.saving = None
        state = self.win.state()
        if state not in ("normal", "zoomed"):
            return
        old = self.settings[0]().get("job_window")
        new = dict(old if isinstance(old, dict) else {}, zoomed=state == "zoomed")
        if state == "normal":
            new["geometry"] = self.win.geometry()
        if new != old:
            self.settings[1](job_window=new)

    def close(self):
        for timer in (self.timer, self.saving):
            if timer:
                self.win.after_cancel(timer)
        try:
            self.save()
        except OSError:
            pass
        self.win.destroy()
        self.win = self.get = self.timer = None


def on_a_screen(w, h, x, y):
    """Would a window of this size and place have the top of it (where it is dragged by) on a screen there is now?"""
    try:
        user32 = ctypes.WinDLL("user32")
        user32.MonitorFromRect.restype = ctypes.c_void_p
        bar = wintypes.RECT(x + 60, y + 5, x + max(61, w - 60), y + 30)
        return bool(user32.MonitorFromRect(ctypes.byref(bar), 0))
    except Exception:
        return False


class Tooltip:
    """A short explanation that appears while the mouse rests on a widget (the same yellow note in all three
    programs). Placed below the widget, or above it when there is no room below."""
    def __init__(self, widget, text):
        self.widget, self.text, self.tip, self.timer = widget, text, None, None
        widget.tooltip = self
        widget.bind("<Enter>", lambda e: self.schedule(), add="+")
        widget.bind("<Leave>", lambda e: self.hide(), add="+")
        widget.bind("<ButtonPress>", lambda e: self.hide(), add="+")
        widget.bind("<Destroy>", lambda e: self.hide(), add="+")

    def schedule(self):
        self.hide()
        self.timer = self.widget.after(500, self.show)

    def show(self):
        w = self.widget
        self.tip = tk.Toplevel(w)
        self.tip.wm_overrideredirect(True)
        tk.Label(self.tip, text=self.text, justify="left", wraplength=380, padx=10, pady=8, relief="solid",
                 borderwidth=1, background="#fffbe6", foreground="#1e1e1e").pack()
        self.tip.update_idletasks()
        x, y = w.winfo_rootx() + 20, w.winfo_rooty() + w.winfo_height() + 6
        if y + self.tip.winfo_reqheight() > w.winfo_screenheight() - 40:      # no room below: above it
            y = max(0, w.winfo_rooty() - self.tip.winfo_reqheight() - 6)
        x = max(0, min(x, w.winfo_screenwidth() - self.tip.winfo_reqwidth() - 8))
        self.tip.wm_geometry(f"+{x}+{y}")

    def hide(self):
        try:
            if self.timer:
                self.widget.after_cancel(self.timer)
            if self.tip:
                self.tip.destroy()
        except tk.TclError:
            pass  # the widget went away with its window
        self.timer = self.tip = None


class SubSyncRecords:
    """What SubSync last did to each subtitle file, from its own record (work\\status.json, where SubSync's
    installer puts it, or next to this program's folder), for ProfMute's and FamilyCut's "SubSync" column. A record
    counts only while the subtitle file is as SubSync left it (same size and time)."""
    WORDS = {"ok": "In sync", "fixed": "Fixed", "off": "Out of sync", "unsure": "Not sure"}

    def __init__(self):
        self.places = list(dict.fromkeys(
            d / "SubSync" / "work" / "status.json" for d in (Path(os.environ.get("LOCALAPPDATA", "")) / "Programs",
                                                             Path(__file__).resolve().parent.parent)))
        self.seen, self.by_srt, self.by_folder, self.checked = None, {}, {}, 0.0

    def read(self):
        """Read the records again when one of the files has changed (looked at once a second at most)."""
        if time.time() - self.checked < 1.0:
            return
        self.checked = time.time()
        stamps = []
        for p in self.places:
            try:
                stamps.append(p.stat().st_mtime)
            except OSError:
                stamps.append(None)
        if stamps == self.seen:
            return
        self.seen, self.by_srt, self.by_folder = stamps, {}, {}
        for p in self.places:
            try:
                table = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            for srt, rec in table.items():
                if not isinstance(rec, dict) or rec.get("kind") not in self.WORDS:
                    continue
                if srt not in self.by_srt or rec.get("when", "") > self.by_srt[srt].get("when", ""):
                    self.by_srt[srt] = rec
        for srt, rec in self.by_srt.items():
            self.by_folder.setdefault(os.path.dirname(srt), []).append((srt, rec))

    def words(self, kind, path, listing=None):
        """The column's words for a row (kind movie: the subtitle files in its folder; a file: the ones named after
        it), or "" when SubSync has not looked at them, or they changed since. listing: the folder's files as
        editions.Finder lists them ([(name, path, time)]): their times are compared instead of asking the disk."""
        self.read()
        folder = os.path.normcase(str(path)) if kind == "movie" else os.path.dirname(os.path.normcase(str(path)))
        stem = None if kind == "movie" else os.path.splitext(os.path.basename(os.path.normcase(str(path))))[0]
        best = None
        for srt, rec in self.by_folder.get(folder, ()):
            if stem and not os.path.basename(srt).startswith(stem + "."):
                continue
            sig = rec.get("sig") or [None, None]
            if listing is not None:
                same = any(os.path.normcase(str(p)) == srt and int(t) == sig[1] for _, p, t in listing)
            else:
                try:
                    st = os.stat(srt)
                except OSError:
                    continue
                same = sig == [st.st_size, int(st.st_mtime)]
            if same and (best is None or rec.get("when", "") > best.get("when", "")):
                best = rec
        return self.WORDS[best["kind"]] if best else ""


class LibraryView:
    HEAD, MUTED = "Head.TLabel", "Muted.TLabel"      # ttk styles the program defines

    def __init__(self, top, holder, app, libraries, settings, columns, status, filters, on_select=None,
                 on_open=None, on_change=None):
        self.app, self.other = app, OTHER.get(app)
        self.with_editions = self.other is not None     # SubSync makes no editions: no edition columns
        self.libraries, (self.load_settings, self.save_settings) = libraries, settings
        self.columns, self.status, self.filters = list(columns), status, dict(filters)
        self.on_select, self.on_open, self.on_change = on_select, on_open, on_change
        self.rows = {}                  # tree item -> {"path": Path, "kind": ...}
        self.values = {}                # tree item -> {column: value} (the program's columns and the editions)
        self.entries = []               # the library's folders (movies or shows)
        self.found = {}                 # normcase(movie folder or file) -> editions.Finder answer
        self.finder = editions.Finder({})
        self.msgs = queue.Queue()
        self.loading = 0                # which load the background answers belong to
        self.tv = {}                    # normcase(show folder) -> [(season folder or None, episode file)] (Show box)
        self.tv_read = self.tv_reading = None   # the load whose shows have been / are being read
        self.checking, self.rechecked = False, time.time()

        bar = ttk.Frame(top)
        bar.pack(fill="x")
        ttk.Label(bar, text=app, style=self.HEAD).pack(side="left")
        self.library = tk.StringVar(value="Movies")
        for name in ("Movies", "TV shows"):
            ttk.Radiobutton(bar, text=name, value=name, variable=self.library,
                            command=self.load).pack(side="left", padx=(18 if name == "Movies" else 6, 0))
        ttk.Label(bar, text="Find").pack(side="left", padx=(24, 4))
        self.find = tk.StringVar()
        self.find.trace_add("write", lambda *_: self.fill())
        ttk.Entry(bar, textvariable=self.find, width=24).pack(side="left")
        ttk.Label(bar, text="Show").pack(side="left", padx=(18, 4))
        self.only = tk.StringVar(value=next(iter(self.filters)))
        self.only_box = ttk.Combobox(bar, textvariable=self.only, values=list(self.filters), state="readonly", width=22)
        self.only_box.pack(side="left")
        self.only_box.bind("<<ComboboxSelected>>", lambda e: self.fill())
        self.buttons = ttk.Frame(bar)               # the program's own buttons (Settings...), rightmost
        self.buttons.pack(side="right")
        ttk.Button(bar, text="Add folder...", command=self.add_folder).pack(side="right", padx=(0, 6))
        ttk.Button(bar, text="Add files...", command=self.add_files).pack(side="right", padx=(0, 6))

        cols = self.columns + ([("ed_own", f"{app} Edition", 120), ("ed_other", f"{self.other} Edition", 120)]
                               if self.with_editions else [])
        self.keys = [c[0] for c in cols]
        self.tree = ttk.Treeview(holder, columns=self.keys, selectmode="extended")
        self.tree.heading("#0", text="Movie")
        self.tree.column("#0", width=300, stretch=True)
        for key, text, w in cols:
            self.tree.heading(key, text=text)
            self.tree.column(key, width=w, anchor="w", stretch=False)
        scroll = ttk.Scrollbar(holder, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewOpen>>", lambda e: self.opened(self.tree.focus()))
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.on_select and self.on_select())
        self.tree.bind("<Double-1>", lambda e: self.on_open and self.on_open())
        self.tree.bind("<Control-a>", self.pick_all)
        self.tree.bind("<Control-A>", self.pick_all)
        self.tree.bind("<Delete>", lambda e: self.remove_added())
        window = self.tree.winfo_toplevel()
        window.bind("<F5>", lambda e: self.recheck(force=True), add="+")
        window.bind("<FocusIn>", lambda e: e.widget is window and self.recheck(), add="+")
        self.tree.after(200, self.poll)

    # ------------------------------------------------------------------ reading the library
    def kind(self):
        return "movie" if self.library.get() == "Movies" else "show"

    def load(self):
        """Read the library folder again (and the editions) in the background; the list fills when it is read."""
        libs = self.libraries() or {}
        self.finder = editions.Finder(libs)
        self.found = {}
        self.loading += 1
        self.tv, self.tv_read, self.tv_reading = {}, None, None
        token, kind = self.loading, self.kind()
        root = libs.get("movies" if kind == "movie" else "tv")
        self.entries = []
        self.fill()
        if not root:
            return self.note(f"Set your Plex {'movie' if kind == 'movie' else 'TV'} library in Settings to see it "
                             "here, or add files.")
        self.note("Reading the library...")

        def read():
            try:
                names = sorted((p for p in Path(root).iterdir() if p.is_dir() and not editions.tags(p.name)),
                               key=lambda p: p.name.lower())
            except OSError as e:
                self.msgs.put(("note", token, f"The library {root} could not be read: {e}"))
                names = []
            self.msgs.put(("entries", token, names))
            if kind == "movie" and self.with_editions:      # then which have editions (a second or two on a network drive)
                batch = {}
                for p in names:
                    batch[os.path.normcase(str(p))] = self.finder.movie(p)
                    if len(batch) >= 150:
                        self.msgs.put(("found", token, batch))
                        batch = {}
                self.msgs.put(("found", token, batch))
            self.msgs.put(("note", token, ""))
        threading.Thread(target=read, daemon=True).start()

    def note(self, text):
        if self.on_change:
            self.on_change("note", text)

    def poll(self):
        try:
            while True:
                kind, token, data = self.msgs.get_nowait()
                if token != self.loading:
                    continue
                if kind == "entries":
                    self.entries = data
                    self.fill()
                elif kind == "found":
                    self.found.update(data)
                    for item, row in list(self.rows.items()):
                        if os.path.normcase(str(row["path"])) in data:
                            self.show(item)
                    if self.only.get() in self.filters and self.filters[self.only.get()] and \
                            "Edition" in self.only.get():
                        self.fill()
                elif kind == "episodes":
                    if data is None:                      # every show read: the Show box can work now
                        self.tv_read = token
                        self.note("")
                        if self.filters.get(self.only.get()) and self.kind() == "show":
                            self.fill()
                    else:
                        show, eps, found, n, of = data
                        self.tv[os.path.normcase(str(show))] = eps
                        self.found.update(found)
                        self.note(f"Reading the episodes for the Show box... ({n} of {of} shows)")
                elif kind == "note":
                    self.note(data)
        except queue.Empty:
            pass
        self.tree.after(200, self.poll)

    def read_shows(self):
        """Every show's episodes (and their editions), read in the background for the Show box: see poll."""
        token, shows, finder = self.loading, list(self.entries), self.finder
        self.tv_reading = token
        self.note("Reading the episodes for the Show box...")

        def work():
            for n, show in enumerate(shows, 1):
                if token != self.loading:
                    return
                eps = []
                try:
                    for p in sorted(Path(show).iterdir(), key=lambda p: p.name.lower()):
                        if p.is_dir() and not editions.tags(p.name):
                            try:
                                eps += [(p, f) for f in sorted(p.iterdir(), key=lambda f: f.name.lower()) if is_movie_file(f)]
                            except OSError:
                                pass
                        elif is_movie_file(p):
                            eps.append((None, p))
                except OSError:
                    pass
                for folder in {f.parent for _, f in eps}:
                    finder.files(folder)                  # (the programs' columns read these listings)
                found = {os.path.normcase(str(f)): finder.episode(f) for _, f in eps} if self.with_editions else {}
                self.msgs.put(("episodes", token, (show, eps, found, n, len(shows))))
            self.msgs.put(("episodes", token, None))
        threading.Thread(target=work, daemon=True).start()

    def let_through(self, kind, path):
        """Does the Show box let this episode or file through (always, with nothing picked in it)?"""
        only = self.filters.get(self.only.get())
        return not only or bool(only(self.row_values(kind, path)))

    def filtering_tv(self):
        """The Show box has something picked, in TV shows, and every show has been read."""
        return bool(self.filters.get(self.only.get())) and self.kind() == "show" and self.tv_read == self.loading

    def recheck(self, force=False):
        """Look for every edition again, in the background, and change the rows in place (the list is not filled
        again, so what is picked and opened stays). force=False: at most every 15 seconds."""
        if not self.with_editions or self.checking or (not force and time.time() - self.rechecked < 15):
            return
        self.checking, self.rechecked = True, time.time()
        finder, token = editions.Finder(self.libraries() or {}), self.loading
        movies = list(self.entries) if self.kind() == "movie" else []
        files = [(r["kind"], r["path"]) for r in self.rows.values() if r["kind"] in ("episode", "file")]
        files += [("movie", r["path"]) for r in self.rows.values() if r["kind"] == "movie" and r["path"] not in movies]

        def work():
            try:
                data = {os.path.normcase(str(p)): finder.movie(p) for p in movies}
                for kind, p in files:
                    data[os.path.normcase(str(p))] = (
                        finder.movie(p) if kind == "movie" else
                        finder.episode(p) if kind == "episode" or self.looks_like_episode(p) else
                        finder.movie(p.parent, p.stem))
                self.finder = finder
                self.msgs.put(("found", token, data))
            finally:
                self.checking = False
        threading.Thread(target=work, daemon=True).start()

    def editions_of(self, kind, path):
        k = os.path.normcase(str(path))
        if k not in self.found:
            if kind == "movie":
                return None                         # still being looked up
            self.found[k] = (self.finder.episode(path) if kind == "episode" or self.looks_like_episode(path)
                             else self.finder.movie(Path(path).parent, Path(path).stem))
        return self.found[k]

    def looks_like_episode(self, path):
        libs = self.finder.libs
        if editions.inside(path, libs.get("tv")):
            return True
        if editions.inside(path, libs.get("movies")):
            return False
        return bool(re.search(r"(?i)\bs\d{1,3}[ ._-]?e\d{1,4}\b|\b\d{1,2}x\d{2,3}\b", Path(path).stem))

    def row_values(self, kind, path):
        """{column: value} for a row: the program's columns, then the editions."""
        vals = dict(self.status(kind, path) or {}) if kind in ("movie", "episode", "file") else {}
        if kind in ("movie", "episode", "file") and self.with_editions:
            found = self.editions_of(kind, path)
            vals["ed_own"] = day(found, self.app) if found is not None else "..."
            vals["ed_other"] = day(found, self.other) if found is not None else "..."
        return vals

    def show(self, item):
        """Show a row's values again."""
        row = self.rows.get(item)
        if not row:
            return
        self.values[item] = self.row_values(row["kind"], row["path"])
        self.tree.item(item, values=[self.values[item].get(k, "") for k in self.keys])

    def insert(self, parent, index, text, path, kind, lazy=False):
        item = self.tree.insert(parent, index, text=text)
        self.rows[item] = {"path": Path(path), "kind": kind}
        self.show(item)
        if lazy:
            self.tree.insert(item, "end", text="...")       # filled in when opened
        return item

    def fill(self):
        self.tree.delete(*self.tree.get_children())
        self.rows, self.values = {}, {}
        words = self.find.get().strip().lower()
        kind = self.kind()
        self.tree.heading("#0", text="Movie" if kind == "movie" else "Show / episode")
        only = self.filters.get(self.only.get())
        if only and kind == "show" and self.entries and self.tv_reading != self.loading:
            self.read_shows()                       # the shows are listed as they are until that is done
        for p in self.added_folders():
            if not words or words in p.name.lower():
                self.insert("", "end", f"{p.name}   ({p.parent})", p, "folder", lazy=True)
        for p in self.added_files():
            if words and words not in p.name.lower():
                continue
            item = self.insert("", "end", f"{p.name}   ({p.parent})", p, "file")
            if only and not only(self.values[item]):
                self.forget(item)
        for p in self.entries:
            if words and words not in p.name.lower():
                continue
            if kind == "show":
                if not self.filtering_tv() or any(self.let_through("episode", f) for _, f in self.tv.get(os.path.normcase(str(p)), [])):
                    self.insert("", "end", p.name, p, "show", lazy=True)
                continue
            vals = self.row_values("movie", p)
            if only and not only(vals):
                continue
            item = self.tree.insert("", "end", text=p.name, values=[vals.get(k, "") for k in self.keys])
            self.rows[item], self.values[item] = {"path": p, "kind": "movie"}, vals

    def forget(self, item):
        self.tree.delete(item)
        self.rows.pop(item, None)
        self.values.pop(item, None)

    def opened(self, item):
        row = self.rows.get(item)
        if not row or row["kind"] not in ("show", "season", "folder"):
            return
        kids = self.tree.get_children(item)
        if len(kids) != 1 or self.tree.item(kids[0], "text") != "...":
            return
        self.tree.delete(kids[0])
        try:
            entries = sorted(Path(row["path"]).iterdir(), key=lambda p: p.name.lower())
        except OSError:
            return
        only = self.filters.get(self.only.get())
        tv = self.tv.get(os.path.normcase(str(row["path"]))) if row["kind"] == "show" and self.filtering_tv() else None
        for p in entries:
            if p.is_dir() and not editions.tags(p.name):
                if tv is not None and not any(s == p and self.let_through("episode", f) for s, f in tv):
                    continue                        # (no episode in that season the Show box lets through)
                if row["kind"] in ("show", "folder"):
                    self.insert(item, "end", p.name, p, "season" if row["kind"] == "show" else "folder", lazy=True)
            elif is_movie_file(p):
                if only and not self.let_through("file" if row["kind"] == "folder" else "episode", p):
                    continue
                if row["kind"] == "folder":
                    self.insert(item, "end", p.name, p, "file")
                else:
                    show = row["path"].name if row["kind"] == "show" else row["path"].parent.name
                    self.insert(item, "end", episode_name(p, show), p, "episode")

    def pick_all(self, _event=None):
        """Ctrl+A: pick every row in the list (with Show set to "Not scanned", a whole night's work)."""
        self.tree.selection_set(self.tree.get_children())
        return "break"

    # ------------------------------------------------------------------ what is picked
    def movie_of(self, item):
        """The movie or episode file of a row (a movie's folder is looked into). -> Path or None."""
        row = self.rows.get(item)
        if not row:
            return None
        if row["kind"] == "movie":
            return video_in(row["path"])
        if row["kind"] in ("episode", "file"):
            return row["path"]
        return None

    def selected(self):
        """The picked movies and episodes: [(tree item, file)]. A picked show, season or folder counts as everything
        in it (opened in the list to show it)."""
        out = []

        def take(item):
            row = self.rows.get(item)
            if row and row["kind"] in ("show", "season", "folder"):
                self.tree.item(item, open=True)
                self.opened(item)
                for kid in self.tree.get_children(item):
                    take(kid)
            elif row:
                out.append((item, self.movie_of(item)))
        for item in self.tree.selection():
            take(item)
        seen, picked = set(), []
        for item, m in out:
            if m and os.path.normcase(str(m)) not in seen:
                seen.add(os.path.normcase(str(m)))
                picked.append((item, m))
        return picked

    def items_of(self, movie):
        """The rows showing this movie or episode file (or its folder)."""
        m = os.path.normcase(str(movie))
        return [item for item, row in self.rows.items()
                if os.path.normcase(str(row["path"])) == m
                or (row["kind"] == "movie" and os.path.normcase(str(row["path"])) == os.path.dirname(m))]

    def refresh(self, movie, editions_too=True):
        """Show a movie's status again after a job (editions_too: look for its editions again)."""
        editions_too = editions_too and self.with_editions
        if editions_too:
            self.finder = editions.Finder(self.finder.libs)     # every folder listed afresh
            for k in (os.path.normcase(str(movie)), os.path.normcase(str(Path(movie).parent))):
                self.found.pop(k, None)
        for item in self.items_of(movie):
            row = self.rows[item]
            if row["kind"] == "movie" and editions_too:
                self.found[os.path.normcase(str(row["path"]))] = self.finder.movie(row["path"])
            self.show(item)

    def set(self, item, key, value):
        """Change one column of one row (a job's state)."""
        if item in self.rows and key in self.keys:
            self.values.setdefault(item, {})[key] = value
            self.tree.set(item, key, value)

    # ------------------------------------------------------------------ movies from elsewhere
    def added_files(self):
        return [Path(p) for p in self.load_settings().get("extra_files", []) if Path(p).exists()]

    def added_folders(self):
        return [Path(p) for p in self.load_settings().get("extra_folders", []) if Path(p).is_dir()]

    def add_files(self):
        picked = filedialog.askopenfilenames(parent=self.tree, title="Add movies or episodes",
                                             filetypes=[("Videos", " ".join(f"*{e}" for e in VIDEO)),
                                                        ("All files", "*.*")])
        if not picked:
            return
        new = [str(Path(p)) for p in picked]
        keep = [x for x in self.load_settings().get("extra_files", [])
                if os.path.normcase(x) not in {os.path.normcase(n) for n in new}]
        self.save_settings(extra_files=(new + keep)[:KEEP])
        self.fill()

    def add_folder(self):
        folder = filedialog.askdirectory(parent=self.tree, title="Add a folder of movies or episodes")
        if not folder:
            return
        folder = str(Path(folder))
        keep = [x for x in self.load_settings().get("extra_folders", []) if os.path.normcase(x) != os.path.normcase(folder)]
        self.save_settings(extra_folders=([folder] + keep)[:KEEP])
        self.fill()

    def remove_added(self):
        """Delete key: take added files and folders off the list (nothing is deleted from the disk)."""
        files, folders = self.load_settings().get("extra_files", []), self.load_settings().get("extra_folders", [])
        gone = {os.path.normcase(str(self.rows[i]["path"])) for i in self.tree.selection()
                if i in self.rows and self.tree.parent(i) == "" and self.rows[i]["kind"] in ("file", "folder")}
        if gone:
            self.save_settings(extra_files=[x for x in files if os.path.normcase(x) not in gone],
                               extra_folders=[x for x in folders if os.path.normcase(x) not in gone])
            self.fill()
