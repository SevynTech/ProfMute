"""profmute_gui - a small window for profmute.py.

Start it by double-clicking ProfMute.exe (a small launcher, see launcher\\ProfMute.cs), or:
uv run python profmute_gui.py
It runs profmute.py as a separate process (one per movie) and shows its output, so everything the
command line version does applies here too. The word list (words.txt) and the model list
(models.txt) sit next to this file and are meant to be edited.
"""
import bisect, codecs, hashlib, json, os, queue, re, shutil, subprocess, sys, tempfile, threading, time
import tkinter as tk
from collections import Counter
from pathlib import Path
from tkinter import filedialog, font, messagebox, ttk

try:
    import winsound
except ImportError:  # not on Windows: no sounds
    winsound = None

import logins  # the settings file, its logins encrypted (the same in all three programs)
import profmute  # for its defaults and file lookups; the work itself runs in a separate process
import plexscan  # the Plex server: asked to scan each new ProfMute Edition's folder
import jellyfin  # the Jellyfin server: told about each new ProfMute Edition (shared with FamilyCut)
import editions  # both programs' editions (shared with FamilyCut)
import fitscreen as fs  # windows that fit the screen at any Windows scaling (shared with FamilyCut and SubSync)
import libraryview  # the list of movies and shows (shared with FamilyCut)
import notify  # notifications on your phone through ntfy (shared with FamilyCut)

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "profmute.py"
SETTINGS = HERE / "profmute_gui.json"   # remembers the choices made in the window
ICON = HERE / "profmute.ico"
WORDS = HERE / "words.txt"
MODELS = HERE / "models.txt"
VOICE_MODELS = HERE / "voice-models.txt"
WAITING = HERE / "waiting.json"   # movies left waiting for you when ProfMute shut the PC down (the reminder)
SHUT_DOWN_AFTER = 75      # exit code for FamilyCut: shut the PC down (after your queue); ProfMute stopped for that
REVIEW = HERE / "review"   # a batch's saved analyses and their questions, between listening and writing
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
SUBS = [("Subtitle files", "*.srt"), ("All files", "*.*")]
DARK = dict(bg="#1e1e1e", field="#2b2b2b", fg="#e6e6e6", muted="#9a9a9a", border="#3c3c3c",
            button="#333333", hover="#404040", accent="#3b82f6", disabled="#6b6b6b")
CONFIRM_TIP = ("Whisper sometimes puts a word in the wrong spot.\n\n"
               "With this on, every word it finds is listened to a second time on its own. If the two "
               "listens disagree, a third one settles it, and only the place two of them agree on is muted.\n\n"
               "Takes a little longer.")
ASK_TIP = ("A conflict is a word Whisper heard that the subtitles do not have.\n\n"
           "On: you decide each one, hearing it first.\n"
           "Off: you are never asked. Three listens decide, and the word is muted only if "
           "two of them hear it in the same place.")
TRANSCRIPT_TIP = ("On: before a ProfMute Edition is written, you get the movie's whole transcript to check, as the "
                  "edition will have it: every muted word shows as f*****, so a swear you can still read was missed.\n\n"
                  "Click a word to mute it (or drag across several and press Mute selected), click a muted word to "
                  "keep it in this movie, search for any word, and click a time to hear that line. With \"Speak a "
                  "clean word\", right-click a word to choose what is said in its place.\n\n"
                  "With several movies the transcripts come after the questions, before the editions are written, so "
                  "the run can still go on while you are away.")
LATER_TIP = ("For several movies. On: they run in three rounds, so it can run while you are away:\n"
             "1. Every movie is listened to and checked, without asking anything.\n"
             "2. All the questions about all the movies (conflicts and unresolved words, if you chose to be asked) "
             "come together, one after another, each with its movie's name and Play buttons.\n"
             "3. Every ProfMute Edition is written with your answers, without asking anything.\n\n"
             "Your answers are saved as you give them: if you stop halfway, start the same movies again and only the "
             "questions you have not answered come back (the movies are not listened to again).\n\n"
             "Off: each movie is listened to, asked about and written before the next one starts, so the run "
             "waits for you at each movie with questions.")
UNRESOLVED_TIP = ("An unresolved word is one the subtitles have but Whisper never heard, even after "
                  "listening to that line again. ProfMute knows which subtitle line it is in, but not exactly when it is said.\n\n"
                  "On: ProfMute plays a sound and shows you each one. You can play the line, then mute the whole "
                  "line, mute only its best guess at the spot, or leave it. With several movies, this pauses the run.\n"
                  "Off: nothing is muted. The lines are listed in the log under UNRESOLVED for you to check by ear.")
OWN_FOLDER_TIP = ("On: the ProfMute Editions keep the folders they were in, below the library or the folder you "
                  "added, so a library stays a library:\n\n"
                  "     TV\\Show\\Season 1\\Show S01E01.mkv\n"
                  "     -> Output folder\\Show {edition-ProfMute}\\Season 1\\Show S01E01.mkv\n\n"
                  "(A show's folder carries the edition tag: Plex keeps editions per show, not per episode. With "
                  "Jellyfin chosen in Libraries..., the show's folder keeps its name and the episode is named "
                  "\"Show S01E01 - ProfMute.mkv\".)\n"
                  "A movie with no folder of its own (added with Add files, or lying loose in the added folder) "
                  "gets one named after it:\n\n"
                  "     Output folder\\Iron Man\\Iron Man {edition-ProfMute}.mkv\n\n"
                  "The clean subtitles go next to each ProfMute Edition.\n"
                  "Off: every ProfMute Edition goes straight into the output folder.\n\n"
                  "Only used with an output folder. Without one, ProfMute Editions go to your editions libraries "
                  "(Libraries...).")
LOG_BESIDE_TIP = ("The log lists every spot that was muted, with its time, plus the conflicts and unresolved words.\n\n"
                  "On: each movie's log is saved in the same folder as its ProfMute Edition.\n"
                  "Off: all logs go into the Log folder below, which starts as a \"log\" folder next to ProfMute.")
SHOW_ONLY = {                   # the "Show" box: which movies the list shows, by a row's values
    "All movies": None,
    "No ProfMute Edition": lambda v: v.get("ed_own") == "",
    "Has a ProfMute Edition": lambda v: v.get("ed_own") not in ("", "...", None),
    "Has a FamilyCut Edition": lambda v: v.get("ed_other") not in ("", "...", None),
}
TIPS = {
    "list": "Your movies and TV shows (Settings... > Libraries...), and anything added with Add files... "
            "or Add folder.... Pick the movies to clean (Ctrl or Shift for several, Ctrl+A for all); a show, a "
            "season or a folder counts as everything in it.\n\n"
            "\"Status\" shows how each movie's run went, \"Subtitles\" which subtitles it will use, and the last two "
            "columns the day its ProfMute Edition and its FamilyCut Edition were made.\n\n"
            "Added files and folders stay at the top of the list; select one and press Delete to take it off "
            "(nothing is deleted from your disk).",
    "settings": "The word list, the models and how words are muted, the libraries, where the ProfMute Editions "
                "and logs go, and dark mode.",
    "set_subtitle": "Choose a subtitle file by hand for the picked movies.\n\n"
                    "Subtitles double-check what Whisper hears, and the clean subtitle file is made from them. Use an "
                    "accurate one, ideally from the disc or the official release: machine-made subtitles often leave "
                    "out swears, and every swear Whisper hears that they leave out becomes a conflict to decide.",
    "clear_subtitle": "Forget the subtitle file chosen by hand: ProfMute uses a .srt next to the movie with the same "
                      "name, or else the English subtitles inside the movie file.",
    "batch_out": "Where the ProfMute Editions are saved. Leave empty to send each one to your movie or TV editions "
                 "library (Libraries...), or, without those, next to its own movie.",
    "log_dir": "The folder for logs when they are not put next to the ProfMute Editions (untick the box above).\n\n"
               "Starts as a \"log\" folder next to ProfMute.",
    "words": "The list of words and phrases to mute. It is a plain text file you can change.\n\n"
             "Browse picks a different list; Edit opens this one.",
    "words_edit": "Open the word list in your text editor. Changes apply to the next run.",
    "model": "The speech recognition model that listens to the movie. Bigger models hear more accurately but are "
             "slower and a bigger download. A model downloads itself the first time it is used.\n\n"
             "On a PC without an NVIDIA graphics card, pick a small one.",
    "voice_model": "The AI model that takes the voice out of a muted moment while keeping the music and effects, "
                   "when \"Remove only the voice with AI\" is on.\n\nThe recommended one sounded best in testing; "
                   "the other is a second choice. A model downloads itself the first time it is used. The list "
                   "comes from voice-models.txt next to ProfMute.",
    "padding": "Extra silence added around each muted word, because speech recognition marks where a word "
               "starts and ends only roughly.",
    "pad_before": "Seconds of extra silence before each muted word.\n\nRaise it if you can hear the start of a "
                  "word; lower it if the end of the word before gets cut off.",
    "pad_after": "Seconds of extra silence after each muted word.\n\nRaise it if you can hear the end of a "
                 "word; lower it if the start of the next word gets cut off.",
    "start": "Make a ProfMute Edition of every picked movie, one after another: ProfMute listens to each, checks what "
             "it hears against the subtitles, and writes the movie with the words on your list muted, as \"<movie> "
             "{edition-ProfMute}.mkv\", so Plex lists it as an edition of the movie with its own watch progress (for "
             "Jellyfin, chosen in Libraries...: \"<movie> - ProfMute.mkv\", a version of the movie). The "
             "original is only read, never changed.\n\nWhile a run is going, this button "
             "reads Add to this run: pick more movies and press it, and they join the run.",
    "queue": "Every movie in this run and how far it is. Movies added with Add to this run show up here too.",
    "remove": "Take the picked movies out of the run, if they have not started yet (a movie being worked on now, or "
              "one already listened to and waiting for your answers, stays: Stop the running job can stop the whole "
              "run). A movie "
              "that is finished is only taken off this list.",
    "cancel": "Stop the movie being worked on: the run goes on with the next one, or stop the whole run (you are "
              "asked which). During the questions or the transcripts it stops those; your answers so far are kept. A "
              "ProfMute Edition that was only half written is deleted (one being written again stays as it was). Your "
              "original movie is never touched.",
    "shutdown": "Ticked, ProfMute shuts the PC down once it has done everything it can without you. Windows gives "
                "two minutes' notice first (type shutdown -a in the Start menu's Run box, or a command prompt, to stop "
                "it).\n\n"
                "With \"Listen to every movie first\" on: every movie is listened to, and then the PC shuts down "
                "instead of waiting for your answers or the transcripts. Each movie's analysis is saved the moment it "
                "has been listened to, so nothing is lost. If nothing needs you (no questions, and no transcripts "
                "to check), the ProfMute Editions are written first and the PC shuts down when the run is done. If you are there, stop the shutdown and "
                "just answer: the questions are on the screen as usual.\n\n"
                "The next time you start ProfMute, it reminds you of the movies waiting for you:\n"
                "\u2022 Carry on now: those movies start again. They are not listened to again: only the questions "
                "not answered yet are asked, then the transcripts, and then the ProfMute Editions are written.\n"
                "\u2022 Remind me next time: nothing changes, you are asked again at the next start.\n"
                "\u2022 Don't remind me: only the reminder goes. The saved analyses stay: pick the same movies and "
                "press Start whenever you like, and ProfMute carries on where it stopped.\n\n"
                "A saved analysis that is never used is removed after a month, and one made with other settings than "
                "you have then is listened to again.\n\n"
                "With \"Listen to every movie first\" off, the questions are asked while each movie is listened to, "
                "and a question keeps the PC on until you answer it.\n\n"
                "You can tick or untick this while ProfMute is working. It unticks itself once used.",
    "shutdown_familycut": "Ticked, ProfMute stops once it has done everything it can without you: every movie "
                "listened to, and each one's analysis saved the moment it was. Then it closes and FamilyCut shuts the "
                "PC down, after anything waiting in its own queue. Windows gives two minutes' notice first (type "
                "shutdown -a in the Start menu's Run box, or a command prompt, to stop it). With nothing to ask, the "
                "transcripts still need you, so it stops before them.\n\n"
                "The next time you start FamilyCut, it reminds you of the movies whose language is not checked yet:\n"
                "\u2022 Carry on now: ProfMute opens with them; press Start. They are not listened to again: only the "
                "questions not answered yet are asked, then the transcripts.\n"
                "\u2022 Remind me next time: nothing changes, you are asked again at the next start.\n"
                "\u2022 Don't remind me: only the reminder goes. Nothing heard or answered is lost: pick the movies "
                "and press Clean the language whenever you like, and ProfMute carries on where it stopped.\n\n"
                "You can tick or untick this while ProfMute is working.",
    "review": "Look over your choices in the picked movie's ProfMute Edition (as FamilyCut's review screen): every "
              "word muted or said differently, and every one left in, with why, and hear each spot in the ProfMute "
              "Edition or the original. Double-clicking a movie does the same.",
    "review_fc": "Look over what ProfMute muted in this movie's FamilyCut Edition, the last one made with the language "
                 "cleaned: every word muted or said differently, and every one left in, with why, and hear each spot "
                 "in the FamilyCut Edition or the original. With several movies, pick one in the queue list first.",
    "forget": "Delete what ProfMute heard in the picked movies, with your answers (as FamilyCut's Forget the scan): "
              "making the ProfMute Edition again then listens again and asks you again. Use it to start a movie over. "
              "The movies and their ProfMute Editions are not touched, and Review... still shows the choices in an "
              "edition, but Change and write again needs what it heard.",
    "dark": "Switch the windows between dark and light colours.",
    "libraries": "Your media server (Plex or Jellyfin: editions are named for it), where your movies and TV shows "
                 "are, and where their editions should go. Once set, the list "
                 "shows your libraries, and every ProfMute Edition goes to the right editions library by itself: a "
                 "movie into its own folder there, an episode into its show's folder and season folder. FamilyCut "
                 "uses the same libraries. Remembered when ProfMute is closed.",
}
FADE_TIP = ("On: the sound fades out over a few hundredths of a second just before each muted word and fades "
            "back in just after it, so the mute starts and ends smoothly instead of with a click. The word itself "
            "stays fully silent.\n\nOff: the sound switches off and on instantly.")
DIALOGUE_TIP = ("For movies with surround sound (5.1, 7.1 and similar), where the dialogue has a channel of its own.\n\n"
                "On: only that dialogue (centre) channel is silenced for each word, so music and sound effects in "
                "the other speakers keep playing.\n"
                "Off: every channel is silenced, so music and effects drop out with the word too.\n\n"
                "Stereo movies have no separate dialogue channel, so all of their sound is changed. If you can still "
                "faintly hear a word in some movie, its mix puts some dialogue in the other speakers too: turn this off.")
SUBSYNC_TIP = ("On: when the subtitle file is out of step with the movie (late, early, or made for another cut of it, "
               "like an extended edition), SubSync fixes the file first, by the words Whisper has just heard, so "
               "nothing is listened to twice. The double-check then lines up line by line, and the clean subtitles "
               "come out in step too. Whether SubSync keeps the original is set in SubSync's window.\n\n"
               "Only for a subtitle file next to the movie (not a track inside it). Not used for FamilyCut: it puts "
               "the subtitles in step when it scans.")
FRONT_TIP = ("Some surround mixes put a little of the dialogue in the front left and right speakers too, so a "
             "word silenced in the centre channel can still be faintly heard.\n\n"
             "On: for every word, ProfMute also listens to the front left and right speakers on their own. Where "
             "it hears the word there too, it changes those speakers as well for that word.\n"
             "Off: only the centre channel is changed.\n\n"
             "Only used with \"Mute only the dialogue channel\" on a surround movie. Takes a little longer.")
SPEAK_TIP = ("On: instead of leaving a gap, a clean word is said in its place in the actor's own voice, inside "
             "their own sentence: \"get the heck out of my bar\", \"you're a freaking joke\". An AI picks the word "
             "to fit the sentence (your own choices in the word list's [replacements] section come first), another "
             "AI says it, and each one is checked by listening to it again.\n"
             "The clean subtitles say the spoken word. A word that comes out yelled (the AI copies a scream "
             "badly) is tried again calmer; if it still yells, or does not pass the check, it stays muted as usual.\n\n"
             "Needs an NVIDIA graphics card and \"Remove only the voice with AI\". The first time, it downloads "
             "about 14 GB of AI models. It adds roughly 10 seconds per sentence with a swear, so 5 to 10 minutes "
             "for a typical movie and up to about 40 minutes for one full of swearing.")
SEPARATE_TIP = ("On: instead of silencing a word, an AI voice model takes only the voice out of those moments, "
                "so the music and sound effects underneath keep playing. It works on stereo movies too, and on a "
                "surround movie it works on whichever speakers are being changed.\n"
                "Off: the words are silenced.\n\n"
                "The voice model downloads itself the first time it is used (about 1 GB). With an NVIDIA graphics "
                "card it adds about half a minute to a movie; on the processor alone it takes much longer.")
PREVIEW_TIP = ("A trial run. ProfMute does all the listening and writes the log, so you can see what it would "
               "mute, but it writes no video and no subtitle file, and it never stops to ask you anything.")
SKIP_TIP = ("On: a movie that already has a ProfMute Edition is left alone, so a run that was interrupted can "
            "simply be started again.\nOff: every movie is done again and its ProfMute Edition replaced.")
BUTTON_TIPS = {
    "play": "Hear the few seconds around the word, as they are in the original movie.",
    "mute": "Silence this word in the ProfMute Edition, at the place Whisper heard it.",
    "leave": "Change nothing here. The word stays audible in the ProfMute Edition.",
    "auto": "Stop asking for this movie. Three listens decide this conflict and the remaining ones: "
            "a word is muted only if two of them hear it in the same place.",
    "play_line": "Hear the whole subtitle line, as it is in the original movie.",
    "play_spot": "Hear only the stretch that 'Mute the estimated spot' would silence, to judge whether the guess is right.",
    "line": "Silence the whole subtitle line in the ProfMute Edition. Certain to cover the word, "
            "but the other words of the line go silent too.",
    "spot": "Silence only ProfMute's best guess at where the word is, worked out from the words around it "
            "that Whisper did hear. Cuts much less, but can miss the word. Use 'Play the spot' first.",
    "leave_unresolved": "Mute nothing for this line: the sound stays as it is. The word is still taken out of the "
                        "clean subtitles, and the line stays listed under UNRESOLVED in the log.",
    "leave_rest": "Stop asking for this movie. This line and the remaining unresolved ones are left as they are.",
    "back": "Go back to the question before and answer it again. Nothing is decided until the last question is "
            "answered, so any answer can still be changed.",
}
NOTIFY_EVENTS = [("waiting", "When it is waiting for me (questions, or a transcript to check)", True),
                 ("each", "When each movie is done or fails", False),
                 ("done", "When a run is done", True)]
WAIT_QUIET = 120          # seconds since you last did something before "waiting for you" is worth a notification
ANSWER_WORDS = {"mute": "Mute it", "leave": "Leave it", "auto": "Decide the rest automatically", "line": "Mute the whole line",
                "spot": "Mute the estimated spot"}   # an earlier answer, as shown when going back to it


def load_settings():
    try:
        return logins.read(SETTINGS)
    except Exception:
        return {}


def save_settings(**changes):
    try:
        logins.write(SETTINGS, {**load_settings(), **changes})      # the Plex token and ntfy login encrypted
    except OSError:
        pass  # not being able to remember a choice is no reason to complain


def server_rows(box, row, server, saved, product):
    """The media server rows of a settings window (grid rows row .. row+5, 3 columns): address, token or API key
    (hidden unless "Show"), and a Test button, for the server chosen in `server` ("plex" / "jellyfin"); each keeps its
    own while the other is shown. saved: {"plex": {"url", "token"}, "jellyfin": {"url", "key"}}. The same in
    FamilyCut's Settings. -> a function giving what to save, {"plex": {...}, "jellyfin": {...}} ({} for one left
    empty); it raises PlexError / JellyfinError / ValueError for what cannot be saved."""
    secret = {"plex": "token", "jellyfin": "key"}
    values = {k: (tk.StringVar(value=saved[k].get("url", "")), tk.StringVar(value=saved[k].get(secret[k], "")))
              for k in secret}
    head, about, secret_name, help_text, status = (tk.StringVar() for _ in range(5))
    ttk.Label(box, textvariable=head, style="Big.TLabel").grid(row=row, column=0, columnspan=3, sticky="w",
                                                               pady=(18, 4))
    ttk.Label(box, wraplength=640, justify="left", textvariable=about).grid(row=row + 1, column=0, columnspan=3,
                                                                          sticky="w")
    ttk.Label(box, text="Address").grid(row=row + 2, column=0, sticky="w", pady=(8, 4))
    url_entry = ttk.Entry(box, width=60)
    url_entry.grid(row=row + 2, column=1, sticky="ew", padx=8, pady=(8, 4))
    ttk.Label(box, textvariable=secret_name).grid(row=row + 3, column=0, sticky="w", pady=4)
    entry = ttk.Entry(box, width=60, show="•")
    entry.grid(row=row + 3, column=1, sticky="ew", padx=8)
    shown = tk.BooleanVar(value=False)
    ttk.Checkbutton(box, text="Show", variable=shown,
                    command=lambda: entry.configure(show="" if shown.get() else "•")).grid(row=row + 3, column=2,
                                                                                               sticky="w")
    ttk.Label(box, style="Hint.TLabel", wraplength=560, justify="left", textvariable=help_text).grid(
        row=row + 4, column=1, columnspan=2, sticky="w", padx=8, pady=(4, 0))

    def show(*_):
        kind = server.get()
        url_entry.configure(textvariable=values[kind][0])
        entry.configure(textvariable=values[kind][1])
        name = "Jellyfin" if kind == "jellyfin" else "Plex"
        head.set(f"{name} server (optional)")
        secret_name.set("API key" if kind == "jellyfin" else "Token")
        about.set(
            f"{name} often does not notice new files on a network drive by itself. Give {product} your {name} server's "
            "address and " + ("API key, and after each new edition it tells Jellyfin about the new file"
                              if kind == "jellyfin" else
                              "token, and after each new edition it asks Plex to scan just that edition's folder")
            + ", so it shows up within seconds. Only your own server is contacted.")
        help_text.set(
            "The address is like 192.168.1.20; Jellyfin's usual port, 8096, is added. If your server uses another "
            "port, add it after a colon: 192.168.1.20:8920. " + jellyfin.KEY_HELP.format(product=product)
            if kind == "jellyfin" else
            "The address is like 192.168.1.20; Plex's usual port, 32400, is added. If your server uses another port, "
            "add it after a colon: 192.168.1.20:32401. " + plexscan.TOKEN_HELP)
        status.set("")
    show()
    server.trace_add("write", show)

    def test():
        kind = server.get()
        module = jellyfin if kind == "jellyfin" else plexscan
        try:
            address, key = module.server_url(values[kind][0].get()), values[kind][1].get().strip()
        except (plexscan.PlexError, jellyfin.JellyfinError) as e:
            return status.set(str(e))
        if not address or not key:
            return status.set(f"Fill in both the address and the {secret_name.get().lower()} first.")
        status.set(f"Asking {'Jellyfin' if kind == 'jellyfin' else 'Plex'}...")
        button.state(["disabled"])
        answer = []

        def work():
            try:
                name, titles = module.check(address, key, product)
                answer.append(f"Connected to \"{name}\". Its libraries: " + (", ".join(titles) or "none") + ".")
            except (plexscan.PlexError, jellyfin.JellyfinError) as e:
                answer.append(str(e))
        threading.Thread(target=work, daemon=True).start()

        def wait():
            if not box.winfo_exists():
                return
            if not answer:
                return box.after(100, wait)
            status.set(answer[0])
            button.state(["!disabled"])
        box.after(100, wait)

    button = ttk.Button(box, text="Test", command=test)
    button.grid(row=row + 5, column=0, sticky="w", pady=(8, 0))
    ttk.Label(box, textvariable=status, wraplength=560, justify="left").grid(row=row + 5, column=1, columnspan=2,
                                                                            sticky="w", padx=8, pady=(8, 0))

    def logins_now():
        out = {}
        for kind, module in (("plex", plexscan), ("jellyfin", jellyfin)):
            url, key = module.server_url(values[kind][0].get()), values[kind][1].get().strip()
            if bool(url) != bool(key):
                raise ValueError(f"For the {'Jellyfin' if kind == 'jellyfin' else 'Plex'} server, fill in both the "
                                 f"address and the {'API key' if kind == 'jellyfin' else 'token'}, or leave both empty.")
            out[kind] = {"url": url, secret[kind]: key} if url else {}
        return out
    return logins_now


def saved_dark():
    settings = load_settings()
    if "dark" in settings:
        return bool(settings["dark"])
    try:  # first launch: follow the Windows light/dark app setting
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
    except Exception:
        return False


def size_text(size):
    if not size:
        return "size unknown"
    return f"{size / 1e9:.1f} GB" if size >= 950e6 else f"{round(size / 1e6, -1 if size >= 95e6 else 0):.0f} MB"


def model_label(row):
    flag = "   (unknown model name)" if row.get("problem") else \
           "   (downloads on first use)" if row.get("downloaded") is False else ""
    return f"{row['name']}   -   {size_text(row.get('size'))}   -   {row['note']}{flag}"


def voice_label(row, recommended):
    flag = "   (downloads on first use)" if row.get("downloaded") is False else ""
    return f"{row['name']}   -   {size_text(row.get('size'))}" + ("   -   recommended" if recommended else "") + flag


def review_file(movie, out):
    """Where a batch keeps one movie's analysis until its ProfMute Edition is written: one file per movie and ProfMute Edition."""
    key = hashlib.sha1(f"{os.path.normcase(str(movie))}|{os.path.normcase(str(out))}".encode()).hexdigest()[:16]
    return REVIEW / f"{key}.json"


def prune_reviews(days=30):
    """Analyses left over from batches never finished: removed after a month, with their clips. One kept with its
    ProfMute Edition (Review..., making it again without listening) stays as long as that edition is there."""
    if not REVIEW.is_dir():
        return
    for f in REVIEW.glob("*.json"):
        try:
            if time.time() - f.stat().st_mtime > days * 86400:
                written = (read_review(f) or {}).get("written")
                if written and os.path.exists(written.get("out", "")):
                    continue
                profmute.drop_review(str(f))
        except OSError:
            pass


def load_familycut(path):
    """FamilyCut's request (App.enter_familycut): {"movies": [...]}; one written for a single movie before batches
    ({"movie", ...}) becomes a list of one."""
    req = json.loads(Path(path).read_text(encoding="utf-8"))
    return req if "movies" in req else {"movies": [req]}


def movie_title(m):
    """A movie of FamilyCut's request, by name."""
    return m.get("title") or Path(m["movie"]).name


def read_review(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def read_waiting():
    """The reminder: {"when", "movies": [{"movie", "srt", "root", "title"}]}, or None."""
    try:
        data = json.loads(WAITING.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and data.get("movies") else None
    except (OSError, ValueError):
        return None


def remember_waiting(jobs):
    """The PC is shut down with these movies waiting for you (answers, transcripts): reminded at the next start."""
    old = (read_waiting() or {}).get("movies", [])
    new = [{"movie": j["movie"], "srt": j.get("srt") or "", "root": j.get("root") or "", "title": j["title"]}
           for j in jobs]
    keys = {os.path.normcase(m["movie"]) for m in new}
    movies = [m for m in old if os.path.normcase(m["movie"]) not in keys] + new
    try:
        WAITING.write_text(json.dumps({"when": time.strftime("%Y-%m-%d %H:%M"), "movies": movies}, indent=1),
                           encoding="utf-8")
    except OSError:
        pass


def forget_waiting(movies=None):
    """These movies (all: None) are not waiting any more: started again, or written."""
    data = read_waiting()
    if not data:
        return
    keys = None if movies is None else {os.path.normcase(str(m)) for m in movies}
    left = [] if keys is None else [m for m in data["movies"] if os.path.normcase(m["movie"]) not in keys]
    try:
        if left:
            if len(left) < len(data["movies"]):
                WAITING.write_text(json.dumps(dict(data, movies=left), indent=1), encoding="utf-8")
        else:
            WAITING.unlink(missing_ok=True)
    except OSError:
        pass


STAMP = re.compile(r"^(\d+):(\d\d):(\d\d(?:\.\d+)?)\s+(.*)$")
LOG_NOTES = {"pass 2": "found when the line was listened to again",
             "subtitle hint": "the subtitles have the word here",
             "also front left/right": "also muted in the front left and right speakers",
             "conflict: you chose to mute": "heard, not in the subtitles: you chose to mute it",
             "you picked it in the transcript": "you picked it in the transcript"}


def seconds(h, m, sec):
    return int(h) * 3600 + int(m) * 60 + float(sec)


def read_log(path):
    """A ProfMute Edition's log (<movie>.profmute.txt), as the review screen shows it -> (rows, facts). rows, by time:
    {"t", "length", "words", "result" (Muted / Said "x" / Left in), "why", "mine" (you chose it)}; facts: the lines at
    the end (word list, model, subtitles, padding...). Every log ProfMute has written can be read."""
    rows, facts, section = [], [], "muted"
    spoken = {}
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.rstrip()
        if not line:
            if section == "muted" and rows:
                section = None
            continue
        head = line.split(" - ")[0]
        if head in ("CONFLICTS", "UNRESOLVED", "TRANSCRIPT", "SPOKEN"):
            section = head
            continue
        m = STAMP.match(line)
        if not m:
            if section in (None, "muted") or not line.startswith(" "):
                facts.append(line)
                section = None if section == "muted" else section
            continue
        t, rest = seconds(*m.groups()[:3]), m.group(4)
        if section == "muted":
            m2 = re.match(r"^([\d.]+)s\s+(.*?)(?:\s+\[(.*)\])?$", rest)
            if not m2:
                continue
            notes = [n.strip() for n in (m2.group(3) or "").split(",") if n.strip()]
            mine = any("you chose" in n or "you picked" in n for n in notes)
            why = "; ".join(LOG_NOTES.get(n, n) for n in notes) or "on your word list"
            rows.append({"t": t, "length": float(m2.group(1)), "words": m2.group(2), "result": "Muted",
                         "why": why, "mine": mine})
        elif section in ("CONFLICTS", "UNRESOLVED", "TRANSCRIPT"):
            parts = [x.strip() for x in rest.split("  ->  ")]
            words, result = parts[0], (parts[-1] if len(parts) > 1 else "")
            line_said = ""
            if section == "UNRESOLVED" and "  <-  " in words:
                words, line_said = [x.strip() for x in words.split("  <-  ", 1)]
            muted = result.startswith("muted")
            mine = "your choice" in result or "you picked" in result or "you kept" in result
            near = next((r for r in rows if abs(r["t"] - t) < 0.3 and r["result"] == "Muted"), None)
            if near and muted:
                continue                       # already listed with the muted words (its note says why)
            if near:                           # left in at first, muted after all (in the transcript)
                near["why"] += "; you had left it in as a question" if section != "TRANSCRIPT" else ""
                continue
            why = {"CONFLICTS": "heard, but not in the subtitles",
                   "UNRESOLVED": "in the subtitles" + (f" (\"{line_said}\")" if line_said else "") + ", not heard",
                   "TRANSCRIPT": "your change in the transcript"}[section]
            if "(" in result:
                why += "; " + result[result.index("(") + 1:].rstrip(")")
            rows.append({"t": t, "length": 0.8, "words": words, "result": "Muted" if muted else "Left in",
                         "why": why, "mine": mine})
        elif section == "SPOKEN":
            what = rest.split("  |  ")[0].strip()
            spoken[round(t, 1)] = what
    for r in rows:                             # "Speak a clean word": what was said in the muted word's place
        what = next((w for k, w in spoken.items() if abs(k - r["t"]) < 0.3), None)
        if what and r["result"] == "Muted":
            if what.startswith("spoken "):
                r["result"] = "Said " + what[len("spoken "):]
            else:
                r["why"] += "; no clean word said: " + what.removeprefix("muted: ")
    rows.sort(key=lambda r: r["t"])
    return rows, facts


def open_questions(data):
    """The questions in a saved analysis still waiting for an answer: [("conflicts" | "unresolved", info), ...].
    An answer of "auto" (decide the rest by yourself) answers the ones after it too."""
    out = []
    for part, items in (("conflicts", data.get("pending", [])), ("unresolved", data.get("questions", []))):
        answers = data.get("answers", {}).get(part, {})
        if "auto" not in answers.values():
            out += [(part, q["info"]) for q in items if str(q["info"]["n"]) not in answers]
    return out


def fits_screen(widget, geometry):
    """A remembered window size and place ("WxH+X+Y") is still on the screens there are now (one may be unplugged)."""
    m = re.fullmatch(r"(\d+)x(\d+)([+-]+\d+)([+-]+\d+)", geometry or "")
    if not m:
        return False
    w, h, x, y = (int(v.replace("+", "")) for v in m.groups())
    try:   # all monitors together
        import ctypes
        metric = ctypes.windll.user32.GetSystemMetrics
        left, top, width, height = metric(76), metric(77), metric(78), metric(79)
    except Exception:
        left, top, width, height = 0, 0, widget.winfo_screenwidth(), widget.winfo_screenheight()
    return (w <= width and h <= height and left - 20 <= x and x + 100 <= left + width
            and top - 20 <= y and y + 50 <= top + height)


Tooltip = libraryview.Tooltip   # the same yellow note in all three programs


HIDDEN = "\u200b"   # zero width: keeps the place of a word the transcript does not show


def mask(word):
    """A muted word as the transcript shows it: its first letter, the rest as stars ("f******,"). Same length."""
    out, first = [], True
    for ch in word:
        if ch.isalnum():
            out.append(ch if first else "*")
            first = False
        else:
            out.append(ch)
    return "".join(out)


def transcript_lines(words):
    """Whisper's words grouped into lines to read: a new line after a pause, after a sentence of six words or
    more, or after sixteen words. -> [[word index, ...], ...]"""
    lines, line = [], []
    for i, (s, e, text) in enumerate(words):
        if line and (s - words[line[-1]][1] > 1.0 or len(line) >= 16 or
                     (len(line) >= 6 and words[line[-1]][2].rstrip('"\')').endswith((".", "?", "!")))):
            lines.append(line)
            line = []
        line.append(i)
    if line:
        lines.append(line)
    return lines


class Transcript:
    """The last check before a ProfMute Edition is written: the movie's dialogue as Whisper heard it, as the ProfMute Edition
    will have it. A muted word shows masked ("f******"), so a swear that can be read plainly is one that was missed.
    Click a word to mute it, or a muted one to keep it; drag across several words and press "Mute selected" for a
    phrase; search; click a time to hear that line from the movie. With "Speak a clean word", right-click a word
    (or words dragged across) to choose what is said in its place. done(data) gets the saved analysis back with
    the changes ("picks") in it."""

    def __init__(self, app, job, data, done, done_text="Done"):
        self.app, self.job, self.data, self.done = app, job, data, done
        self.words = [tuple(w[:3]) for w in data["words"]]
        starts = [w[0] for w in self.words]

        def under(spans):   # the words each stretch of time covers
            out = set()
            for s, e, *_ in spans:
                k = max(0, bisect.bisect_right(starts, s) - 1)
                while k < len(self.words) and self.words[k][0] < e:
                    if self.words[k][1] > s:
                        out.add(k)
                    k += 1
            return out
        self.listed = under(profmute.review_mutes(data)[0])
        picks = data.get("picks") or {}
        self.kept = under(picks.get("keep", [])) & self.listed
        self.picked = under(picks.get("mute", []))
        # "Speak a clean word": what will be said instead of each swear, the AI's word or yours ("" = just mute it)
        yours = {(round(x[0], 2), round(x[1], 2)): x[3] for x in picks.get("say", [])}
        self.says = []        # [word indexes, swear, the AI's word, your word or None, start, end]
        for s, e, swear, word, by in data.get("say", []):
            covered = sorted(under([(s, e)]))
            if covered:
                self.says.append([covered, swear, word, yours.get((round(s, 2), round(e, 2))), s, e])
        self.say_of = {i: n for n, g in enumerate(self.says) for i in g[0]}
        # words that are not swears, muted by you with a word to say in their place: (word indexes) -> your word
        self.instead = {}
        for m in picks.get("mute", []):
            covered = tuple(sorted(under([m[:2]])))
            if len(m) > 3 and m[3] and covered:
                self.instead[covered] = m[3]
        self.speaking = bool(app.speak.get() and app.separate.get())
        self.lines = transcript_lines(self.words)
        self.first = {line[0] for line in self.lines}
        self.found, self.current, self.word_win = [], -1, None

        dark = app.dark.get()
        win = self.win = tk.Toplevel(app.root)
        win.title(f"ProfMute - transcript of {job['title']}")
        fs.fit(win, 1100, 760, 640, 400, over=app.root)
        if dark:
            win.configure(background=DARK["bg"])
        box = ttk.Frame(win, padding=12)
        box.pack(fill="both", expand=True)
        ttk.Label(box, text=job["title"], style="Big.TLabel").pack(anchor="w")
        ttk.Label(box, style="Hint.TLabel", wraplength=1000, justify="left", text=(
            "The dialogue as the ProfMute Edition will have it: muted words show as f*****, so a swear you can read "
            "plainly here was missed. Click a word to mute it, or click a muted word to keep it in this movie. "
            "For several words, drag across them and press Mute selected. Click a time to hear that line." +
            (" Purple words will be said in place of the words heard: right-click one to choose another word, or "
             "to just mute it. Right-click any other word, or words you dragged across, to say something else "
             "in their place." if self.speaking else ""))).pack(anchor="w", pady=(2, 8))

        find = ttk.Frame(box)
        find.pack(fill="x", pady=(0, 6))
        ttk.Label(find, text="Find").pack(side="left")
        self.query = tk.StringVar()
        entry = ttk.Entry(find, textvariable=self.query, width=34)
        entry.pack(side="left", padx=6)
        entry.bind("<Return>", lambda e: self.step(1))
        entry.bind("<Shift-Return>", lambda e: self.step(-1))
        self.query.trace_add("write", lambda *_: self.search())
        ttk.Button(find, text="Previous", command=lambda: self.step(-1)).pack(side="left")
        ttk.Button(find, text="Next", command=lambda: self.step(1)).pack(side="left", padx=6)
        self.count = tk.StringVar()
        ttk.Label(find, textvariable=self.count).pack(side="left", padx=6)
        self.find_muted = tk.BooleanVar(value=False)
        also = ttk.Checkbutton(find, text="Include muted words", variable=self.find_muted, command=self.search)
        also.pack(side="right")
        Tooltip(also, "Off: the search skips muted words, so it only finds what will still be heard in the clean "
                      "copy, which is where a missed word hides.\nOn: it finds muted words too, for one to keep.")

        middle = ttk.Frame(box)
        middle.pack(fill="both", expand=True)
        colors = dict(bg=DARK["field"], fg=DARK["fg"]) if dark else dict(bg="white", fg="black")
        text = self.text = tk.Text(middle, wrap="word", font=("Segoe UI", 11), cursor="arrow", padx=10, pady=8,
                                   background=colors["bg"], foreground=colors["fg"], insertbackground=colors["fg"],
                                   relief="flat", highlightthickness=0, spacing1=2, spacing3=2)
        scroll = ttk.Scrollbar(middle, command=text.yview)
        scroll.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        text.configure(yscrollcommand=scroll.set)
        pick = (lambda d, l: d if dark else l)
        text.tag_configure("time", foreground=pick("#8b949e", "#6b7280"), font=("Consolas", 10))
        text.tag_configure("listed", foreground=pick("#7aa2f7", "#1d4ed8"))
        text.tag_configure("picked", foreground=pick("#4ade80", "#15803d"), underline=True)
        text.tag_configure("kept", foreground=pick("#fbbf24", "#b45309"), underline=True)
        text.tag_configure("spoken", foreground=pick("#c084fc", "#7e22ce"))
        text.tag_configure("found", background=pick("#5b4a12", "#fde68a"))
        text.tag_configure("current", background=pick("#a16207", "#facc15"))
        text.tag_raise("current")
        text.tag_bind("time", "<Enter>", lambda e: text.configure(cursor="hand2"))
        text.tag_bind("time", "<Leave>", lambda e: text.configure(cursor="arrow"))
        text.bind("<ButtonRelease-1>", self.clicked)
        text.bind("<Button-3>", self.right_clicked)

        bottom = ttk.Frame(box)
        bottom.pack(side="bottom", fill="x", pady=(8, 0), before=middle)   # its room first: the transcript gets the rest
        legend = ttk.Frame(bottom)
        legend.pack(fill="x")
        for label, tag in (("muted by the word list or your answers", "listed"), ("muted by you", "picked"),
                           ("kept by you", "kept")) + ((("said instead (right-click to change)", "spoken"),)
                                                       if self.says or self.speaking else ()):
            sample = tk.Label(legend, text="■ " + label, foreground=text.tag_cget(tag, "foreground"),
                              background=DARK["bg"] if dark else app.light_bg)
            sample.pack(side="left", padx=(0, 14))
        actions = ttk.Frame(bottom)
        actions.pack(fill="x", pady=(6, 0))
        self.summary = tk.StringVar()
        ttk.Label(actions, textvariable=self.summary).pack(side="left")
        ttk.Button(actions, text=done_text, command=self.finish).pack(side="right")
        self.mute_btn = ttk.Button(actions, text="Mute selected", command=self.mute_selected)
        self.mute_btn.pack(side="right", padx=6)
        Tooltip(self.mute_btn, "Mute the words you dragged across, as one phrase.")
        win.protocol("WM_DELETE_WINDOW", self.finish)
        app.title_bar(win)
        self.render()
        entry.focus_set()

    # ---- what each word shows
    def muted(self, i):
        return (i in self.listed and i not in self.kept) or i in self.picked

    def spoken(self, g):
        """A swear will be said instead only while all its words are still muted as the list or your answers had it."""
        return all(k in self.listed and k not in self.kept and k not in self.picked for k in g[0])

    def mine(self, i):
        """The words of yours that word i is in (a word to say in place of words that are not swears), or None."""
        return next((k for k in self.instead if i in k), None)

    def look(self, i):
        tag = "picked" if i in self.picked else "kept" if i in self.kept else "listed" if i in self.listed else None
        word = self.words[i][2]
        shown = mask(word) if self.muted(i) else word
        k = self.mine(i)
        if k:
            if i != k[0]:
                return HIDDEN, "spoken"
            return self.instead[k] + re.search(r"[^\w']*$", self.words[k[-1]][2]).group(), "spoken"
        g = self.says[self.say_of[i]] if i in self.say_of else None
        if g and self.spoken(g) and (g[2] if g[3] is None else g[3]):
            if i != g[0][0]:
                return HIDDEN, "spoken"       # the clean word stands for the whole swear, shown once
            said = g[2] if g[3] is None else g[3]
            shown, tag = said + re.search(r"[^\w']*$", self.words[g[0][-1]][2]).group(), "spoken"
        return shown, tag

    def gap(self, i, shown):
        """The space before word i: none before a line's first word, or before one hidden in a clean word."""
        return HIDDEN if i in self.first or shown == HIDDEN else " "

    def render(self):
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        for n, line in enumerate(self.lines):
            t.insert("end", profmute.stamp(self.words[line[0]][0])[:8], ("time", f"line{n}"))
            t.tag_bind(f"line{n}", "<Button-1>", lambda e, n=n: self.play(n))
            t.insert("end", " ")
            for i in line:
                shown, tag = self.look(i)
                t.insert("end", self.gap(i, shown), (f"s{i}",))
                t.insert("end", shown, (f"w{i}",) + ((tag,) if tag else ()))
            t.insert("end", "\n")
        t.configure(state="disabled")
        self.tell()

    def redraw(self, i):
        t = self.text
        shown, tag = self.look(i)
        t.configure(state="normal")
        start, end = t.tag_ranges(f"w{i}")
        t.delete(start, end)
        t.insert(start, shown, (f"w{i}",) + ((tag,) if tag else ()))
        start, end = t.tag_ranges(f"s{i}")
        t.delete(start, end)
        t.insert(start, self.gap(i, shown), (f"s{i}",))
        t.configure(state="disabled")

    def refresh(self, i):
        """Show word i again, with the rest of its swear when a clean word stands for it."""
        for k in (self.says[self.say_of[i]][0] if i in self.say_of else self.mine(i) or [i]):
            self.redraw(k)

    def tell(self):
        muted = sum(self.muted(i) for i in range(len(self.words)))
        chosen = sum(g[3] is not None for g in self.says) + len(self.instead)
        self.summary.set(f"{muted} word(s) muted   ·   you: {len(self.picked)} muted, {len(self.kept)} kept"
                         + (f", {chosen} word(s) chosen" if self.says or self.speaking else ""))

    # ---- changing it
    def word_at(self, index):
        for tag in self.text.tag_names(index):
            if tag.startswith("w") and tag[1:].isdigit():
                return int(tag[1:])
        return None

    def clicked(self, event):
        if self.text.tag_ranges("sel"):   # dragged across words: "Mute selected" does those
            return
        i = self.word_at(f"@{event.x},{event.y}")
        if i is not None:
            self.toggle(i)

    def toggle(self, i):
        """One word: mute it, or keep it if it is muted; again to undo."""
        k = self.mine(i)
        if k:                             # a word you chose to say: back to the words as heard
            self.unsay(k)
            return self.tell()
        if i in self.picked:
            self.picked.discard(i)
        elif i in self.kept:
            self.kept.discard(i)
        elif i in self.listed:
            self.kept.add(i)
        else:
            self.picked.add(i)
        self.refresh(i)
        self.tell()

    def mute_selected(self):
        sel = self.text.tag_ranges("sel")
        if not sel:
            return
        start, end = sel
        chosen = {i for i in range(len(self.words)) if self.text.tag_ranges(f"w{i}")
                  and self.text.compare(self.text.tag_ranges(f"w{i}")[1], ">", start)
                  and self.text.compare(self.text.tag_ranges(f"w{i}")[0], "<", end)}
        for i in sorted(chosen):
            if i in self.listed:
                self.kept.discard(i)
            else:
                self.picked.add(i)
            self.refresh(i)
        self.text.tag_remove("sel", "1.0", "end")
        self.tell()

    def unsay(self, k):
        """Your word for words k goes: they are heard again."""
        del self.instead[k]
        self.picked.difference_update(k)
        for i in k:
            self.redraw(i)

    def selected(self):
        """The words dragged across, or []."""
        sel = self.text.tag_ranges("sel")
        if not sel:
            return []
        start, end = sel
        return [i for i in range(len(self.words)) if self.text.tag_ranges(f"w{i}")
                and self.text.compare(self.text.tag_ranges(f"w{i}")[1], ">", start)
                and self.text.compare(self.text.tag_ranges(f"w{i}")[0], "<", end)]

    def right_clicked(self, event):
        i = self.word_at(f"@{event.x},{event.y}")
        if i is None:
            return
        if i in self.say_of and self.spoken(self.says[self.say_of[i]]):
            return self.choose_word(self.says[self.say_of[i]])
        if self.mine(i):
            return self.say_instead(self.mine(i))
        chosen = self.selected()
        if i not in chosen:               # right-clicked outside the dragged words: just this word
            chosen = [i]
        chosen = [k for k in chosen if not (k in self.listed and k not in self.kept)]   # muted words stay as they are
        if not chosen or any(self.mine(k) or k in self.say_of for k in chosen):
            return
        if not self.speaking:
            return messagebox.showinfo("ProfMute", "To say another word here, tick \"Speak a clean word in the "
                                       "actor's voice\" before the ProfMute Edition is written.\n\nTo mute the word, "
                                       "left-click it.", parent=self.win)
        if chosen != list(range(chosen[0], chosen[-1] + 1)):
            return messagebox.showinfo("ProfMute", "Drag across words that follow each other.", parent=self.win)
        self.say_instead(tuple(chosen))

    def say_instead(self, k):
        """What to say in place of words k (not swears): your word, or nothing (just mute them)."""
        heard = " ".join(self.words[i][2] for i in k).strip(",.?!")
        before = self.instead.get(k)
        self.word_dialog(f"Instead of “{heard}”, say:", "Said in the actor's voice, in the actor's sentence. "
                         "If it does not come out right, the words are only muted.", before or "", [
                             ("Use this word", None, "It is said in the actor's voice in place of these words."),
                             ("Just mute it", "", "No word is said here: the words are only muted."),
                         ] + ([("Don't change it", False, "Back to the words as heard: nothing is muted.")] if before else []),
                         lambda choice: self.set_instead(k, choice))

    def set_instead(self, k, choice):
        if choice is False:
            self.unsay(k)
        else:
            if k in self.instead:
                del self.instead[k]
            if choice:
                self.instead[k] = choice
            self.picked.update(k)
            self.text.tag_remove("sel", "1.0", "end")
            for i in k:
                self.redraw(i)
        self.tell()

    def word_dialog(self, title, hint, start, buttons, done):
        """A small window to type a word. buttons = [(label, choice, tip)]; choice None = the typed word, which
        must not be on the word list. done(choice) on any button but Cancel."""
        dark = self.app.dark.get()
        win = tk.Toplevel(self.win)
        win.title("ProfMute - what to say instead")
        win.transient(self.win)
        win.resizable(False, False)
        if dark:
            win.configure(background=DARK["bg"])
        box = ttk.Frame(win, padding=16)
        box.pack(fill="both", expand=True)
        ttk.Label(box, text=title, style="Big.TLabel").grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(box, style="Hint.TLabel", text=hint, wraplength=420).grid(row=1, column=0, columnspan=4, sticky="w", pady=(2, 8))
        word = tk.StringVar(value=start)
        entry = ttk.Entry(box, textvariable=word, width=36)
        entry.grid(row=2, column=0, columnspan=4, sticky="ew")
        problem = tk.StringVar()
        ttk.Label(box, textvariable=problem, foreground="#dc2626").grid(row=3, column=0, columnspan=4, sticky="w", pady=(4, 0))

        def finish(choice):
            win.destroy()
            done(choice)

        def use():
            said = " ".join(word.get().split())
            if not said:
                return problem.set("Type a word, or press Just mute it.")
            try:
                profmute.use_words(self.app.path(self.app.words) or None)
            except SystemExit:    # the word list cannot be read: check against the built-in one
                profmute.RULES = profmute.parse_words(profmute.DEFAULT_WORDS, "built-in list")
            if profmute.find_hits([(n, n + 0.5, w, *profmute.norm(w)) for n, w in enumerate(said.split())]):
                return problem.set("That is on your word list: it would be muted again.")
            finish(said)
        row = ttk.Frame(box)
        row.grid(row=4, column=0, columnspan=4, sticky="w", pady=(10, 0))
        for text, choice, tip in buttons + [("Cancel", "cancel", "Change nothing.")]:
            command = use if choice is None else win.destroy if choice == "cancel" else lambda c=choice: finish(c)
            b = ttk.Button(row, text=text, command=command)
            b.pack(side="left", padx=(0, 6))
            Tooltip(b, tip)
        entry.bind("<Return>", lambda e: use())
        win.bind("<Escape>", lambda e: win.destroy())
        self.app.title_bar(win)
        fs.fit_dialog(win, over=self.win)        # over the transcript, on its screen
        entry.focus_set()
        entry.select_range(0, "end")
        self.word_win = win

    def choose_word(self, g):
        """What to say instead of one swear: your word, the AI's, or nothing (just mute it)."""
        def done(choice):
            g[3] = None if choice == g[2] else choice
            self.refresh(g[0][0])
            self.tell()
        self.word_dialog(f"Instead of “{g[1].strip(',.?!')}”, say:", f"The AI chose “{g[2]}”." if g[2] else "",
                         g[3] if g[3] else g[2], [
                             ("Use this word", None, "It is said in the actor's voice in place of the swear."),
                             ("Just mute it", "", "No word is said here: the swear is only muted."),
                         ] + ([("Use the AI's word", g[2], "Back to the word the AI chose.")] if g[2] else []), done)

    # ---- finding
    def search(self):
        t, q = self.text, self.query.get().strip().lower()
        t.tag_remove("found", "1.0", "end")
        t.tag_remove("current", "1.0", "end")
        self.found, self.current = [], -1
        if len(q) >= 2:
            flat, owner = [], []          # the words as heard, lower case, and the word each letter belongs to
            for line in self.lines:
                for i in line:
                    word = self.words[i][2].lower()
                    flat.append(word + " ")
                    owner += [i] * (len(word) + 1)
                flat.append("\n")
                owner.append(None)
            flat = "".join(flat)
            at = flat.find(q)
            while at >= 0:
                hit = sorted({owner[k] for k in range(at, at + len(q)) if owner[k] is not None})
                if hit and (self.find_muted.get() or not any(self.muted(i) for i in hit)):
                    self.found.append(hit)
                    for i in hit:
                        t.tag_add("found", *t.tag_ranges(f"w{i}"))
                at = flat.find(q, at + 1)
        self.count.set(f"{len(self.found)} found" if q else "")
        if self.found:
            self.step(1)

    def step(self, direction):
        if not self.found:
            return
        self.current = (self.current + direction) % len(self.found)
        t = self.text
        t.tag_remove("current", "1.0", "end")
        hit = self.found[self.current]
        for i in hit:
            t.tag_add("current", *t.tag_ranges(f"w{i}"))
        t.see(t.tag_ranges(f"w{hit[0]}")[0])
        self.count.set(f"{self.current + 1} of {len(self.found)}")

    # ---- hearing a line
    def play(self, n):
        if not winsound:
            return
        line = self.lines[n]
        start, end = max(0.0, self.words[line[0]][0] - 0.4), self.words[line[-1]][1] + 0.4

        def work():
            out = os.path.join(tempfile.gettempdir(), "profmute-transcript-line.wav")
            r = subprocess.run([profmute.FFMPEG, "-v", "error", "-y", "-ss", f"{start:.2f}", "-i", self.job["movie"], "-t",
                                f"{end - start:.2f}", "-map", "0:a:0", "-ac", "1", "-ar", "22050", out],
                               capture_output=True, creationflags=NO_WINDOW)
            if r.returncode == 0:
                winsound.PlaySound(out, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        threading.Thread(target=work, daemon=True).start()

    # ---- done
    def picks(self):
        """The changes, as times: picked words that follow each other become one phrase; words you chose a word to
        say for are their own phrase, with that word fourth."""
        mute, run = [], []
        said = {i for k in self.instead for i in k}
        for i in sorted(self.picked - said):
            if run and (i != run[-1] + 1 or self.words[i][0] - self.words[run[-1]][1] > 0.6):
                mute.append(run)
                run = []
            run.append(i)
        if run:
            mute.append(run)
        return {"mute": [[self.words[r[0]][0], self.words[r[-1]][1], " ".join(self.words[i][2] for i in r)] for r in mute]
                        + [[self.words[k[0]][0], self.words[k[-1]][1], " ".join(self.words[i][2] for i in k), w]
                           for k, w in sorted(self.instead.items())],
                "keep": [[self.words[i][0], self.words[i][1], self.words[i][2]] for i in sorted(self.kept)],
                "say": [[g[4], g[5], g[1], g[3]] for g in self.says if g[3] is not None]}

    def finish(self):
        if winsound:
            winsound.PlaySound(None, winsound.SND_PURGE)
        self.data["picks"], self.data["transcript_done"] = self.picks(), True
        self.close()
        self.done(self.data)

    def close(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass


class ChoicesReview:
    """Your choices in a ProfMute Edition already made, to look over (as FamilyCut's review screen): every word that was
    muted or said differently, and every one left in, with why, read from the edition's log. Hear each spot in the
    ProfMute Edition, to check how it turned out, or in the original.
    For FamilyCut (familycut = {"file", "cuts"} or None when no FamilyCut Edition is there): the same, heard in the
    FamilyCut Edition (a spot later by the scenes cut before it; one in a scene cut out is marked); changes are made
    as every FamilyCut change: Start again, then make the FamilyCut Edition again."""
    SHOW = {"Everything": lambda r: True, "Muted or said differently": lambda r: r["result"] != "Left in",
            "Said differently": lambda r: r["result"].startswith("Said"), "Left in": lambda r: r["result"] == "Left in",
            "Your own choices": lambda r: r["mine"]}

    def __init__(self, app, movie, edition, log, item=None, familycut=False):
        self.app, self.movie, self.log, self.item = app, Path(movie), Path(log), item
        self.fc = familycut is not False
        if self.fc:
            self.edition = Path(familycut["file"]) if familycut else None
            self.cuts = sorted((float(a), float(b)) for a, b in (familycut or {}).get("cuts") or [])
            self.kept, self.can_change, name = None, False, "FamilyCut Edition"
        else:
            self.edition, self.cuts, name = Path(edition), [], "ProfMute Edition"
            self.kept = review_file(self.movie, self.edition)
            kept = read_review(self.kept) or {}
            self.can_change = bool(kept.get("written") and kept.get("words"))
        self.rows, facts = read_log(log)
        for r in self.rows:
            r["cut"] = self.edition_time(r["t"]) is None
        win = self.win = tk.Toplevel(app.root)
        win.title(f"ProfMute - your choices: {self.movie.name}")
        fs.fit(win, 1280, 760, 640, 400, over=app.root)
        bg = ttk.Style(win).lookup("TFrame", "background")
        if bg:
            win.configure(bg=bg)
        box = ttk.Frame(win, padding=14)
        box.pack(fill="both", expand=True)
        ttk.Label(box, text=self.movie.stem, style="Big.TLabel").pack(anchor="w")
        muted = sum(r["result"] != "Left in" for r in self.rows)
        said = sum(r["result"].startswith("Said") for r in self.rows)
        left = sum(r["result"] == "Left in" for r in self.rows)
        mine = sum(r["mine"] for r in self.rows)
        cut = sum(r["cut"] for r in self.rows)
        if self.edition and self.edition.exists():
            made = "made " + time.strftime("%Y-%m-%d %H:%M", time.localtime(self.edition.stat().st_mtime))
        else:
            self.edition = None
            made = "is not there now (" + ("make it again in FamilyCut" if self.fc else "moved or deleted") + \
                   "), so only the original can be heard; the choices below are from the log of when it was made"
        ttk.Label(box, style="Hint.TLabel", wraplength=1230, justify="left", text=(
            f"The {name} {made}: {muted} spot(s) muted" + (f" ({said} with a clean word said)" if said
            else "") + f", {left} left in, {mine} of them your own choice" + (f"; {cut} of them in scenes cut out "
            "(grey)" if cut else "") + f". Pick a spot and press Hear (or Space, or double-click) to listen to it in "
            f"the {name} and check how it turned out; Hear the original plays the same moment from your movie."
            + ("\nTo change a choice: close this, press Start (ProfMute uses what it heard before, no listening), "
               "change it in the transcript, then make the FamilyCut Edition again in FamilyCut." if self.fc else ""))
            ).pack(anchor="w", pady=(2, 8))
        bar = ttk.Frame(box)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Label(bar, text="Show").pack(side="left")
        self.show = tk.StringVar(value="Everything")
        pick = ttk.Combobox(bar, textvariable=self.show, values=list(self.SHOW), state="readonly", width=26)
        pick.pack(side="left", padx=(6, 0))
        pick.bind("<<ComboboxSelected>>", lambda e: self.fill())
        self.count = ttk.Label(bar, style="Muted.TLabel")
        self.count.pack(side="left", padx=12)
        frame = ttk.Frame(box)
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, columns=("time", "words", "result", "why"), show="headings", selectmode="browse")
        for key, text, w in (("time", "Time", 100), ("words", "Word(s)", 200), ("result", f"In the {name}", 170),
                             ("why", "Why", 560)):
            self.tree.heading(key, text=text)
            self.tree.column(key, width=w, anchor="w", stretch=key == "why")
        self.tree.tag_configure("left", foreground="#e0a050")
        self.tree.tag_configure("mine", foreground="#7cc4ff")
        self.tree.tag_configure("cut", foreground="#8a8a8a")
        scroll = ttk.Scrollbar(frame, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self.hear(self.edition))
        self.tree.bind("<space>", lambda e: self.hear(self.edition))
        legend = ttk.Frame(box)
        legend.pack(anchor="w", pady=(4, 0))
        for text, colour in (("Left in: you hear it", "#e0a050"), ("Muted or said differently by your own choice",
                                                                     "#7cc4ff")) + ((("In a scene cut out", "#8a8a8a"),)
                                                                                    if cut else ()):
            tk.Label(legend, text="\u25a0 " + text, foreground=colour, background=bg or None).pack(side="left", padx=(0, 14))
        if facts:
            ttk.Label(box, style="Hint.TLabel", wraplength=1230, justify="left",
                      text="\n".join(f for f in facts if not f.startswith("Clean subtitles:"))).pack(anchor="w", pady=(8, 0))
        acts = ttk.Frame(box)
        acts.pack(fill="x", pady=(10, 0))
        hear = ttk.Button(acts, text=f"Hear it in the {name}", command=lambda: self.hear(self.edition))
        hear.pack(side="left")
        if not self.edition:
            hear.state(["disabled"])
        Tooltip(hear, f"A few seconds around the picked spot, from the {name}: what you will hear in the edition.")
        orig = ttk.Button(acts, text="Hear the original", command=lambda: self.hear(self.movie))
        orig.pack(side="left", padx=6)
        Tooltip(orig, "The same moment from your movie, as it was.")
        ttk.Button(acts, text="Close", command=win.destroy).pack(side="right")
        change = ttk.Button(acts, text="Change and write again...", command=self.change)
        if not self.fc:                       # (FamilyCut's: Start again, then make the FamilyCut Edition again)
            change.pack(side="right", padx=(6, 0))
        if not self.can_change:
            change.state(["disabled"])
        Tooltip(change, "Open the transcript as this ProfMute Edition has it: click a word to mute it or to keep it, "
                        "or right-click to say another word. Then ProfMute writes the edition again with your "
                        "changes, without listening to the movie again (a few minutes)." if self.can_change else
                "This ProfMute Edition was made before ProfMute kept what it heard. Make it again once (it listens "
                "again; untick \"Skip movies that already have a ProfMute Edition\"), and from then on its choices "
                "can be changed here without listening.")
        open_log = ttk.Button(acts, text="Open the log", command=lambda: os.startfile(self.log))
        open_log.pack(side="right", padx=6)
        Tooltip(open_log, f"The whole log ProfMute wrote for this edition:\n{self.log}")
        win.bind("<Escape>", lambda e: win.destroy())
        app.title_bar(win)
        self.fill()
        self.tree.focus_set()

    def fill(self):
        keep = self.SHOW[self.show.get()]
        self.tree.delete(*self.tree.get_children())
        shown = [r for r in self.rows if keep(r)]
        for n, r in enumerate(self.rows):
            if keep(r):
                self.tree.insert("", "end", iid=str(n), values=(profmute.stamp(r["t"])[:-3], r["words"], r["result"],
                                 r["why"]), tags=("cut",) if r["cut"] else ("left",) if r["result"] == "Left in" else
                                 ("mine",) if r["mine"] else ())
        self.count.configure(text=f"{len(shown)} of {len(self.rows)}" if len(shown) != len(self.rows)
                             else f"{len(self.rows)} spot(s)")
        first = self.tree.get_children()
        if first:
            self.tree.selection_set(first[0])
            self.tree.focus(first[0])

    def change(self):
        """The transcript as the ProfMute Edition has it, to change; then the edition written again from the kept
        analysis (no listening)."""
        if self.app.running:
            return messagebox.showinfo("ProfMute", "ProfMute is working on a run. Change this edition when it is done.",
                                       parent=self.win)
        data = read_review(self.kept)
        if not data:
            return messagebox.showerror("ProfMute", "What ProfMute heard for this edition is gone. Make it again (it "
                                        "listens again).", parent=self.win)
        job = {"title": self.movie.name, "movie": str(self.movie), "review": str(self.kept)}
        self.win.destroy()
        Transcript(self.app, job, data, self.write_again, done_text="Write it again")

    def write_again(self, data):
        profmute.save_review(str(self.kept), data)
        self.app.write_again(self.movie, self.edition, self.kept, self.item)

    def edition_time(self, t):
        """A moment of the movie in the edition: earlier by the scenes cut before it (FamilyCut's); None when it is
        in a scene cut out."""
        gone = 0.0
        for a, b in self.cuts:
            if t >= b:
                gone += b - a
            elif t >= a:
                return None
        return t - gone

    def hear(self, source):
        """A few seconds around the picked spot, from the edition or the original."""
        picked = self.tree.selection()
        if not picked or not winsound or not source:
            return
        r = self.rows[int(picked[0])]
        at = r["t"]
        if source == self.edition:
            at = self.edition_time(at)
            if at is None:
                return messagebox.showinfo("ProfMute", "This spot is in a scene cut out of the FamilyCut Edition, so "
                                           "it is not heard there. Hear the original plays it from your movie.",
                                           parent=self.win)
        start, length = max(0.0, at - 2.0), r["length"] + 4.0

        def work():
            out = os.path.join(tempfile.gettempdir(), "profmute-review-spot.wav")
            done = subprocess.run([profmute.FFMPEG, "-v", "error", "-y", "-ss", f"{start:.2f}", "-i", str(source), "-t",
                                   f"{length:.2f}", "-map", "0:a:0", "-ac", "2", "-ar", "44100", out],
                                  capture_output=True, creationflags=NO_WINDOW)
            if done.returncode == 0:
                winsound.PlaySound(out, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        threading.Thread(target=work, daemon=True).start()


class App(ttk.Frame):
    def __init__(self, root, familycut=None):
        super().__init__(root, padding=12)
        self.root = root
        self.fc = familycut      # FamilyCut's request when it opened this window (see enter_familycut), else None
        self.proc = None
        self.q = queue.Queue()   # from the worker threads: text, an exit code, or a ("kind", data) message
        self.pending_cr = False  # a "\r" arrived: the next text overwrites the current line
        self.linebuf = ""        # script output not yet known to be text or a question
        self.cancelled = False
        self.skip_job = False      # Stop the running job, this movie only: the run goes on with the next
        self.exit_code = 0         # SHUT_DOWN_AFTER: closed for FamilyCut to shut the PC down
        self.step = None           # the script's step now, (k, of): "2/4 ..." (the progress bar)
        self.jobs = []           # movies still to run; each {"cmd", "out", "title", "movie", "batch" (from the list)}
        self.job = None          # the one running now
        self.job_n = self.job_total = 0
        self.results = Counter()
        self.found = None        # "Found N spots" as reported by the current run
        self.writing = None      # the current output file, once the run has started writing it
        self.states = {}         # normcase(movie file or its folder) -> its Status in the list (how its run went)
        self.ask_win = None      # the conflict pop-up, while one is open
        self.ask_info = {}       # and the question it shows
        self.later = None        # a three-round batch (listen, ask, write): its jobs, each with its saved analysis
        self.questions = []      # its question round: (job, "conflicts" | "unresolved", question) still to ask
        self.reviewing = None    # and the one asked now
        self.later_transcript = False   # its transcript round: on or not, the movies still to review, the window open
        self.transcripts, self.transcript_win = [], None
        self.question_n = self.question_total = 0
        self.running = False     # a run is going (its buttons and options are locked; Start adds to it)
        self.last_seen = time.time()   # when you last did something (started a run, answered): see notify_waiting
        self.wait_told = False   # a "waiting for you" notification went out and you have not answered since
        self.queue_rows = {}     # the run's movies in the queue list: normcase(movie) -> its row
        self.queued = []         # movies added while a run was past its listening round: they run right after it
        self.model_rows = []

        settings = load_settings()
        self.libraries = profmute.load_libraries()        # the libraries: where ProfMute Editions go by default
        subs = settings.get("subtitles")
        self.subs = dict(subs) if isinstance(subs, dict) else {}   # normcase(movie) -> subtitle file chosen by hand
        for path, default in ((WORDS, profmute.DEFAULT_WORDS), (MODELS, profmute.DEFAULT_MODELS),
                              (VOICE_MODELS, profmute.DEFAULT_VOICE_MODELS)):
            if not path.exists():  # put the editable files where people will look for them
                try:
                    path.write_text(default, encoding="utf-8")
                except OSError:
                    pass

        self.log_dir = tk.StringVar(value=str(HERE / "log"))
        self.words = tk.StringVar(value=settings.get("words") if os.path.isfile(settings.get("words") or "") else str(WORDS))
        self.batch_out = tk.StringVar()
        self.skip_done = tk.BooleanVar(value=True)
        self.batch_ask = tk.BooleanVar(value=bool(settings.get("batch_ask", False)))
        self.batch_later = tk.BooleanVar(value=bool(settings.get("batch_later", True)))
        self.own_folder = tk.BooleanVar(value=bool(settings.get("batch_own_folder", True)))
        self.log_beside = tk.BooleanVar(value=bool(settings.get("log_beside", True)))
        self.confirm = tk.BooleanVar(value=bool(settings.get("confirm", True)))
        self.ask_unresolved = tk.BooleanVar(value=bool(settings.get("ask_unresolved", True)))
        self.review_transcript = tk.BooleanVar(value=bool(settings.get("review_transcript", False)))
        self.fade = tk.BooleanVar(value=bool(settings.get("fade", True)))
        self.dialogue_only = tk.BooleanVar(value=bool(settings.get("dialogue_only", True)))
        self.front_check = tk.BooleanVar(value=bool(settings.get("front_check", True)))
        self.separate = tk.BooleanVar(value=bool(settings.get("separate", True)))
        self.speak = tk.BooleanVar(value=bool(settings.get("speak", False)))
        self.have_subsync = profmute.find_subsync() is not None
        self.synced = libraryview.SubSyncRecords()   # the SubSync column: what SubSync last did to the subtitles
        self.subsync = tk.BooleanVar(value=bool(settings.get("subsync", True)) and self.have_subsync)
        self.dry = tk.BooleanVar()
        self.dark = tk.BooleanVar(value=saved_dark())
        self.pad_before = tk.StringVar(value=f"{profmute.PAD_BEFORE:.2f}")
        self.pad_after = tk.StringVar(value=f"{profmute.PAD_AFTER:.2f}")
        self.status = tk.StringVar(value="Ready.")
        self.inputs = []
        self.out_widgets = []
        self.fixed_for_familycut = []   # options FamilyCut decides (see familycut_lock)
        remember = lambda key, var: (lambda: save_settings(**{key: var.get()}))

        # the list of movies and shows (libraryview: the same as FamilyCut's) with what to do on its right, the
        # messages below, and a divider between them that can be dragged
        top = self.top = ttk.Frame(self, padding=(0, 0, 0, 6))
        top.pack(fill="x")
        self.split = ttk.PanedWindow(self, orient="vertical")
        self.split.pack(fill="both", expand=True)
        self.split.bind("<B1-Motion>", self.keep_divider, add="+")
        self.split.bind("<ButtonRelease-1>", self.keep_divider, add="+")
        body = self.body = ttk.Frame(self.split)
        wide = int(440 * fs.scale(self))                 # (as wide as at 100 %, for the bigger text)
        side = fs.ScrollArea(body, width=wide + 18)      # scrolled when the window is too short for all of it
        side.pack(side="right", fill="y")
        side.pack_propagate(False)
        side.grid_propagate(False)
        right = ttk.Frame(side.inner, padding=(14, 0, 0, 0))
        right.pack(fill="both", expand=True)
        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True)
        self.view = libraryview.LibraryView(
            top, left, app="ProfMute", libraries=lambda: self.libraries, settings=(load_settings, save_settings),
            columns=[("status", "Status", 150), ("subs", "Subtitles", 160), ("synced", "SubSync", 75)],
            status=self.row_status,
            filters=SHOW_ONLY, on_select=self.selection_changed, on_change=self.view_note,
            on_open=lambda: None if self.fc else self.review_choices())
        self.tree = self.view.tree
        Tooltip(self.tree, TIPS["list"])
        self.settings_btn = ttk.Button(self.view.buttons, text="Settings...", command=self.show_settings)
        self.settings_btn.pack(side="right")
        Tooltip(self.settings_btn, TIPS["settings"])

        self.picked = ttk.Label(right, style="Muted.TLabel", wraplength=wide - 30, justify="left")
        self.picked.pack(anchor="w")
        self.subs_note = ttk.Label(right, wraplength=wide - 30, justify="left")
        self.subs_note.pack(anchor="w", pady=(6, 0))
        subs_buttons = fs.Flow(right)                     # (rows that wrap when the panel is narrower than they are)
        subs_buttons.pack(anchor="w", fill="x", pady=(4, 0))
        self.subs_btn = subs_buttons.add(ttk.Button(subs_buttons, text="Set subtitle...", command=self.set_subtitle), 0)
        self.auto_subs_btn = subs_buttons.add(ttk.Button(subs_buttons, text="Find them myself",
                                                         command=self.clear_subtitle))
        Tooltip(self.subs_btn, TIPS["set_subtitle"])
        Tooltip(self.auto_subs_btn, TIPS["clear_subtitle"])
        self.inputs += [self.subs_btn, self.auto_subs_btn]

        acts = fs.Flow(right, row_gap=6)
        acts.pack(anchor="w", fill="x", pady=(16, 0))
        self.start_btn = acts.add(ttk.Button(acts, text="Make the ProfMute Edition", style="Big.TButton",
                                             command=self.start), 0)
        Tooltip(self.start_btn, TIPS["start"])
        self.review_btn = acts.add(ttk.Button(acts, text="Review...", command=self.review_choices), 8)
        Tooltip(self.review_btn, TIPS["review_fc"] if self.fc else TIPS["review"])
        acts2 = ttk.Frame(right)                          # a second row, as FamilyCut's Forget the scan
        self.forget_btn = ttk.Button(acts2, text="Forget what it heard...", command=self.forget_heard)
        if not self.fc:                                   # (FamilyCut's movies: FamilyCut's Forget the scan does it)
            acts2.pack(anchor="w", pady=(6, 0))
            self.forget_btn.pack(side="left")
        Tooltip(self.forget_btn, TIPS["forget"])

        ttk.Label(right, text="This run", style="Head.TLabel").pack(anchor="w", pady=(14, 4))
        run_options = [
            ("Skip movies that already have a ProfMute Edition", self.skip_done, None, SKIP_TIP),
            ("Ask me about conflicts", self.batch_ask, remember("batch_ask", self.batch_ask), ASK_TIP),
            ("Let me hear and decide unresolved words", self.ask_unresolved,
             remember("ask_unresolved", self.ask_unresolved), UNRESOLVED_TIP),
            ("Listen to every movie first, then ask me everything at once", self.batch_later,
             remember("batch_later", self.batch_later), LATER_TIP),
            ("Let me review the transcript before writing", self.review_transcript,
             remember("review_transcript", self.review_transcript), TRANSCRIPT_TIP),
            ("Preview only: write the log, no video", self.dry, self.dry_changed, PREVIEW_TIP),
        ]
        self.batch_only = []            # options that mean nothing for FamilyCut's one movie
        for text, var, command, tip in run_options:
            box = ttk.Checkbutton(right, text=text, variable=var, command=command)
            box.pack(anchor="w", pady=(0, 3))
            Tooltip(box, tip)
            self.inputs.append(box)
            if var in (self.review_transcript, self.dry):
                self.fixed_for_familycut.append(box)
            if var in (self.skip_done, self.batch_ask, self.batch_later):
                self.batch_only.append(box)
        self.bar = ttk.Progressbar(right, maximum=1.0)   # the movie being worked on (as in FamilyCut and SubSync)
        self.bar.pack(fill="x", pady=(14, 4))
        ttk.Label(right, textvariable=self.status, wraplength=wide - 30, justify="left").pack(anchor="w")

        ttk.Label(right, text="Queue", style="Head.TLabel").pack(anchor="w", pady=(12, 4))
        self.shutdown = tk.BooleanVar(value=False)    # not one of self.inputs: it can be ticked while working
        self.shutdown_box = ttk.Checkbutton(right, text="Shut down the PC when the queue is done",
                                            variable=self.shutdown)
        if not self.fc or self.fc.get("can_shut_down"):   # (not for FamilyCut's review screen: you are there)
            self.shutdown_box.pack(side="bottom", anchor="w", pady=(8, 0))
        Tooltip(self.shutdown_box, TIPS["shutdown_familycut" if self.fc else "shutdown"])
        qb = ttk.Frame(right)
        qb.pack(side="bottom", anchor="w", pady=(6, 0))
        self.remove_btn = ttk.Button(qb, text="Remove", command=self.remove_from_queue)
        self.remove_btn.pack(side="left")
        Tooltip(self.remove_btn, TIPS["remove"])
        self.cancel_btn = ttk.Button(qb, text="Stop the running job", command=self.cancel, state="disabled")
        self.cancel_btn.pack(side="left", padx=6)
        Tooltip(self.cancel_btn, TIPS["cancel"])
        qframe = ttk.Frame(right)
        qframe.pack(fill="both", expand=True)
        self.qtree = ttk.Treeview(qframe, columns=("what", "state"), show="headings", height=2,   # (it fills the
                                  selectmode="extended")                                       #  room there is)
        for key, text, w in (("what", "Job", int(240 * fs.scale(self))), ("state", "State", int(140 * fs.scale(self)))):
            self.qtree.heading(key, text=text)
            self.qtree.column(key, width=w, anchor="w")
        qscroll = ttk.Scrollbar(qframe, command=self.qtree.yview)
        self.qtree.configure(yscrollcommand=qscroll.set)
        qscroll.pack(side="right", fill="y")
        self.qtree.pack(side="left", fill="both", expand=True)
        Tooltip(self.qtree, TIPS["queue"])

        pane = ttk.Frame(self.split, padding=(0, 8, 0, 0))
        self.text = tk.Text(pane, height=6, wrap="word", state="disabled", font=("Consolas", 10))
        scroll = ttk.Scrollbar(pane, command=self.text.yview)
        scroll.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.configure(yscrollcommand=scroll.set)
        self.split.add(body, weight=3)
        self.split.add(pane, weight=1)

        self.build_settings(settings, remember)
        self.show_log_box()

        self.style = ttk.Style(root)
        self.light_theme = self.style.theme_use()
        self.light_text = {k: self.text.cget(k) for k in ("background", "foreground", "insertbackground",
                           "selectbackground", "selectforeground", "relief", "highlightthickness")}
        self.light_bg = root.cget("background")
        self.apply_theme()

        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(100, self.poll)
        threading.Thread(target=self.fetch_models, daemon=True).start()
        self.view.load()
        if self.fc:
            self.enter_familycut()
        self.selection_changed()

    # ------------------------------------------------------------ the Settings window
    def build_settings(self, settings, remember):
        """Everything that stays the same from run to run, in a window of its own: made once and hidden when
        closed, so its boxes keep their values (and the run reads them) while it is not showing."""
        win = self.settings_win = tk.Toplevel(self.root)
        win.withdraw()
        win.title("ProfMute - Settings")
        win.transient(self.root)
        win.protocol("WM_DELETE_WINDOW", self.close_settings)
        area = self.settings_area = fs.ScrollArea(win)     # scrolled when the screen is too small (Close stays in view)
        area.pack(fill="both", expand=True)
        outer = ttk.Frame(area.inner, padding=(14, 14, 14, 0))
        outer.pack(fill="both", expand=True)
        tabs = ttk.Notebook(outer)
        tabs.pack(fill="both", expand=True)
        clean = ttk.Frame(tabs, padding=12)
        files = ttk.Frame(tabs, padding=12)
        alerts = ttk.Frame(tabs, padding=12)
        tabs.add(clean, text="  Cleaning  ")
        tabs.add(files, text="  Where files go  ")
        tabs.add(alerts, text="  Notifications  ")
        alerts.columnconfigure(1, weight=1)
        self.ntfy_get = notify.rows(alerts, 0, settings.get("ntfy"), "ProfMute", NOTIFY_EVENTS)

        # --- cleaning: the word list, the models, padding and how the words are muted
        clean.columnconfigure(1, weight=1)
        words_label = ttk.Label(clean, text="Word list")
        words_label.grid(row=0, column=0, sticky="w", pady=4)
        words_entry = ttk.Entry(clean, textvariable=self.words, width=60)
        words_entry.grid(row=0, column=1, sticky="ew", padx=8)
        words_buttons = ttk.Frame(clean)
        words_buttons.grid(row=0, column=2, sticky="ew")
        words_browse = ttk.Button(words_buttons, text="Browse...", command=self.browse_words)
        words_browse.pack(side="left")
        words_edit = ttk.Button(words_buttons, text="Edit", width=6, command=self.edit_words)
        words_edit.pack(side="left", padx=(6, 0))
        for w in (words_label, words_entry, words_browse):
            Tooltip(w, TIPS["words"])
        Tooltip(words_edit, TIPS["words_edit"])
        self.inputs += [words_entry, words_browse, words_edit]

        model_label = ttk.Label(clean, text="Whisper model")
        model_label.grid(row=1, column=0, sticky="w", pady=4)
        self.model_box = ttk.Combobox(clean, state="readonly", width=70)
        self.model_box.bind("<<ComboboxSelected>>", self.model_changed)
        self.model_box.grid(row=1, column=1, columnspan=2, sticky="ew", padx=(8, 0))
        for w in (model_label, self.model_box):
            Tooltip(w, TIPS["model"])
        self.inputs.append(self.model_box)
        cached = settings.get("models") if isinstance(settings.get("models"), dict) else {}
        self.show_models([{"name": name, "note": note, **cached.get(name, {})} for name, note in profmute.load_models()],
                         settings.get("model"))

        voice_label = ttk.Label(clean, text="Voice model")
        voice_label.grid(row=2, column=0, sticky="w", pady=4)
        self.voice_box = ttk.Combobox(clean, state="readonly")
        self.voice_box.bind("<<ComboboxSelected>>", self.voice_changed)
        self.voice_box.grid(row=2, column=1, columnspan=2, sticky="ew", padx=(8, 0))
        for w in (voice_label, self.voice_box):
            Tooltip(w, TIPS["voice_model"])
        self.inputs.append(self.voice_box)
        self.voice_rows = []
        cached = settings.get("voice_models") if isinstance(settings.get("voice_models"), dict) else {}
        self.show_voice_models([{"name": m[0], **cached.get(m[0], {})} for m in profmute.load_voice_models()],
                               settings.get("voice_model"))
        if not self.separate.get():
            self.voice_box.configure(state="disabled")

        pad_label = ttk.Label(clean, text="Padding (seconds)")
        pad_label.grid(row=3, column=0, sticky="w", pady=4)
        Tooltip(pad_label, TIPS["padding"])
        pads = ttk.Frame(clean)
        pads.grid(row=3, column=1, columnspan=2, sticky="w", padx=8)
        for text, var, tip in (("before the word", self.pad_before, "pad_before"), ("after the word", self.pad_after, "pad_after")):
            spin = ttk.Spinbox(pads, textvariable=var, from_=0.0, to=2.0, increment=0.05, width=6, format="%.2f")
            spin.pack(side="left")
            label = ttk.Label(pads, text=text)
            label.pack(side="left", padx=(4, 16))
            for w in (spin, label):
                Tooltip(w, TIPS[tip])
            self.inputs.append(spin)

        boxes = ttk.Frame(clean)
        boxes.grid(row=4, column=1, columnspan=2, sticky="w", padx=8, pady=(8, 0))
        options = [
            (0, 0, "Confirm each word with a second listen", self.confirm, remember("confirm", self.confirm), CONFIRM_TIP),
            (1, 0, "Fade in and out at each mute", self.fade, remember("fade", self.fade), FADE_TIP),
            (2, 0, "Mute only the dialogue channel (surround)", self.dialogue_only,
             remember("dialogue_only", self.dialogue_only), DIALOGUE_TIP),
            (0, 1, "Check the front left/right speakers too", self.front_check,
             remember("front_check", self.front_check), FRONT_TIP),
            (1, 1, "Remove only the voice with AI (keeps music)", self.separate, self.separate_changed, SEPARATE_TIP),
            (2, 1, "Speak a clean word in the actor's voice (AI)", self.speak, remember("speak", self.speak), SPEAK_TIP),
            (3, 0, "Put the subtitles in step first (SubSync)", self.subsync, remember("subsync", self.subsync),
             SUBSYNC_TIP if self.have_subsync else
             "SubSync was not found. It comes with ProfMute: run ProfMute's installer again to put it back."),
        ]
        for r, c, text, var, command, tip in options:
            box = ttk.Checkbutton(boxes, text=text, variable=var, command=command)
            box.grid(row=r, column=c, sticky="w", padx=(0, 36), pady=(0 if r == 0 else 4, 0))
            if var is self.speak:
                self.speak_box = box
                if not self.separate.get():   # speaking needs the voice removal
                    box.configure(state="disabled")
            Tooltip(box, tip)
            if var is self.subsync:
                self.fixed_for_familycut.append(box)
                if not self.have_subsync:
                    box.configure(state="disabled")
                    continue                  # (not in self.inputs: those are turned back on after a run)
            self.inputs.append(box)

        # --- where files go: the libraries, an output folder instead, the logs, and the look
        files.columnconfigure(1, weight=1)
        ttk.Label(files, wraplength=620, justify="left", text=(
            "Each ProfMute Edition goes to your editions library for movies or TV shows (Libraries...), or next "
            "to its movie when those are not set. Choose an output folder to put them somewhere else instead.")).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
        self.libraries_btn = ttk.Button(files, text="Libraries...", command=self.edit_libraries)
        self.libraries_btn.grid(row=1, column=0, sticky="w", pady=(0, 10))
        Tooltip(self.libraries_btn, TIPS["libraries"])
        self.inputs.append(self.libraries_btn)
        self.out_widgets += self.row(files, 2, "Output folder", self.batch_out, self.browse_batch_out,
                                     "Leave empty to use your editions libraries, or else next to each movie.",
                                     tip=TIPS["batch_out"])
        own = ttk.Checkbutton(files, text="Keep the folder layout in the output folder", variable=self.own_folder,
                              command=lambda: save_settings(batch_own_folder=self.own_folder.get()))
        own.grid(row=4, column=1, columnspan=2, sticky="w", padx=8, pady=(4, 0))
        Tooltip(own, OWN_FOLDER_TIP)
        self.inputs.append(own)
        beside = ttk.Checkbutton(files, text="Put the log next to the ProfMute Edition", variable=self.log_beside,
                                 command=self.log_beside_changed)
        beside.grid(row=5, column=1, columnspan=2, sticky="w", padx=8, pady=(14, 2))
        Tooltip(beside, LOG_BESIDE_TIP)
        self.inputs.append(beside)
        self.log_widgets = self.row(files, 6, "Log folder", self.log_dir, self.browse_log_dir, tip=TIPS["log_dir"])

        bottom = ttk.Frame(win, padding=(14, 12, 14, 14))
        bottom.pack(side="bottom", fill="x", before=area)
        self.dark_box = ttk.Checkbutton(bottom, text="Dark mode", variable=self.dark, command=self.dark_changed)
        self.dark_box.pack(side="left")
        Tooltip(self.dark_box, TIPS["dark"])
        ttk.Button(bottom, text="Close", command=self.close_settings).pack(side="right")

    def close_settings(self):
        """Hide the Settings window, keeping the notification settings (the other boxes are kept as they change)."""
        try:
            save_settings(ntfy=self.ntfy_get())
        except notify.NotifyError as e:
            return messagebox.showerror("ProfMute", str(e), parent=self.settings_win)
        self.settings_win.withdraw()

    # ------------------------------------------------------------ notifications (notify: ntfy)
    def ntfy(self):
        """The notification settings as they are in the Settings window now (saved or not)."""
        try:
            return self.ntfy_get()
        except notify.NotifyError:
            return load_settings().get("ntfy") or {}

    def tell(self, event, title, message, priority=notify.NORMAL, tags=()):
        notify.send(self.ntfy(), event, title, message, priority, tags, "ProfMute",
                    said=lambda text: self.q.put(("note", text)))

    def notify_waiting(self, what):
        """You are wanted (a question, a transcript): a notification, unless you were here just now or have one
        already that you have not answered."""
        if not self.wait_told and time.time() - self.last_seen > WAIT_QUIET:
            self.wait_told = True
            self.tell("waiting", "ProfMute is waiting for you", what, notify.HIGH, ("hourglass",))

    def seen(self):
        self.last_seen, self.wait_told = time.time(), False

    def show_settings(self):
        win = self.settings_win
        if win.state() == "withdrawn":
            fs.fit_dialog(win, self.settings_area, over=self.root)    # over ProfMute's window, and on its screen
            win.deiconify()
            self.title_bar(win)
        win.lift()
        win.focus_set()

    # ------------------------------------------------------------ the list (libraryview.LibraryView)
    def view_note(self, kind, text):
        if kind == "note" and not self.fc and not self.proc and not self.reviewing and not self.transcript_win:
            self.status.set(text or "Ready.")

    def row_status(self, kind, path):
        """The Status, Subtitles and SubSync of a row (kind: movie = a movie's folder; episode or file = the file).
        Read from the folder listings the list has already made, so it never waits for the disk."""
        key = os.path.normcase(str(path))
        if kind == "movie":
            listing = self.view.finder.lists.get(editions._key(path))
            videos = [n for n, _, _ in listing or [] if libraryview.is_movie_file(Path(n))]
            chosen = next((s for m, s in self.subs.items() if os.path.dirname(m) == key), None)
        else:
            listing = self.view.finder.files(Path(path).parent)
            videos = [Path(path).name]
            chosen = self.subs.get(key)
        if chosen:
            subs = Path(chosen).name
        elif listing is None:
            subs = "..."
        else:
            names = {n.lower(): n for n, _, _ in listing}
            subs = next((names[s] for v in videos for s in (Path(v).stem.lower() + x for x in (".en.srt", ".eng.srt", ".srt"))
                         if s in names), "inside the movie, if any")
        synced = "" if listing is None else self.synced.words(kind, path, listing)
        return {"status": self.states.get(key, ""), "subs": subs, "synced": synced}

    def selection_changed(self):
        if self.fc:
            movies = self.fc["movies"]
            if len(movies) == 1:
                srt = movies[0].get("srt")
                self.picked.configure(text=f"For FamilyCut: {movie_title(movies[0])}")
                self.subs_note.configure(text="Subtitles: " + (Path(srt).name if srt else "next to the movie, or inside it"))
            else:
                self.picked.configure(text=f"For FamilyCut: {len(movies)} movies (in the queue list)")
                self.subs_note.configure(text="Subtitles: the ones FamilyCut read for each movie")
            return
        items = self.tree.selection()
        if not items:
            self.picked.configure(text="Pick a movie (Ctrl or Shift for several, Ctrl+A for all). A show or a "
                                       "season counts as all its episodes.")
        elif len(items) == 1:
            self.picked.configure(text=self.tree.item(items[0], "text"))
        else:
            self.picked.configure(text=f"{len(items)} picked")
        one = [i for i in items if self.view.rows.get(i, {}).get("kind") in ("movie", "episode", "file")]
        if len(items) == 1 and one:
            self.subs_note.configure(text="Subtitles: " + self.view.values.get(one[0], {}).get("subs", ""))
        else:
            self.subs_note.configure(text="")
        running = getattr(self, "running", False)
        for b in (self.subs_btn, self.auto_subs_btn):
            b.state(["!disabled"] if one and not running else ["disabled"])
        self.start_btn.state(["!disabled"] if items else ["disabled"])   # while running: adds to the run
        self.review_btn.state(["!disabled"] if len(items) == 1 and one else ["disabled"])
        self.forget_btn.state(["!disabled"] if items else ["disabled"])
        self.start_btn.configure(text="Add to this run" if running else "Make the ProfMute Edition")

    def review_choices(self):
        """The picked movie's ProfMute Edition and its log -> the review screen (ChoicesReview)."""
        if self.fc:
            return self.review_familycut()
        picked = [(item, movie) for item, movie in self.view.selected()]
        if len(picked) != 1:
            return messagebox.showinfo("ProfMute", "Pick one movie (or one episode) to review.")
        item, movie = picked[0]
        out, *before = profmute.clean_names(movie, self.libraries, self.path(self.batch_out), self.own_folder.get(),
                                            self.root_of(item))
        edition = next((p for p in [out] + before if p.exists()), None)
        if edition is None:
            return messagebox.showinfo("ProfMute", f"{movie.name} has no ProfMute Edition yet, so there are no choices "
                                       "to review. Make it first.")
        name = movie.stem + ".profmute.txt"
        places = [edition.parent / name, HERE / "log" / name, movie.parent / name]
        log = next((p for p in places if p.is_file()), None)
        if log is None:
            return messagebox.showinfo("ProfMute", "The ProfMute Edition is there, but its log is not, so its choices "
                                       "cannot be shown. ProfMute looked in:\n" + "\n".join(str(p.parent) for p in places))
        try:
            ChoicesReview(self, movie, edition, log, item)
        except OSError as e:
            messagebox.showerror("ProfMute", f"The log could not be read:\n{e}")

    def review_familycut(self):
        """For FamilyCut: what ProfMute muted in the movie's FamilyCut Edition (the log of the last write, in FamilyCut's
        work folder or the log folder) -> the review screen, heard in that edition."""
        movies = self.fc["movies"]
        if len(movies) > 1:
            rows = {row: key for key, row in self.queue_rows.items()}
            keys = [rows.get(r) for r in self.qtree.selection()]
            movies = [m for m in movies if os.path.normcase(str(m["movie"])) in keys]
            if len(movies) != 1:
                return messagebox.showinfo("ProfMute", "Pick one movie in the queue list on the right to review.")
        m = movies[0]
        movie = Path(m["movie"])
        name = movie.stem + ".profmute.txt"
        places = [Path(m["out"]).parent / name, Path(self.path(self.log_dir)) / name, HERE / "log" / name]
        log = next((p for p in places if p.is_file()), None)
        if log is None:
            return messagebox.showinfo("ProfMute", f"ProfMute has not cleaned {movie_title(m)} for a FamilyCut Edition "
                                       "yet, so there is nothing to review. Its choices can be looked over here once "
                                       "FamilyCut has made the FamilyCut Edition with the language cleaned.")
        try:
            ChoicesReview(self, movie, None, log, familycut=m.get("edition"))
        except OSError as e:
            messagebox.showerror("ProfMute", f"The log could not be read:\n{e}")

    def forget_heard(self):
        """The picked movies' saved analyses deleted (what ProfMute heard, with the answers and the question clips), so
        making the ProfMute Edition again listens again and asks again. The movies and their editions are not touched."""
        picked = self.view.selected()
        if not picked:
            return messagebox.showinfo("ProfMute", "Pick a movie in the list first.")
        heard = {}                                        # the movie file (as saved with it) -> its analyses
        for f in REVIEW.glob("*.json") if REVIEW.is_dir() else ():
            state = read_review(f) or {}
            movie = state.get("movie") or (state.get("settings") or {}).get("movie") or {}
            if movie.get("path"):
                heard.setdefault(movie["path"], []).append(f)
        busy = {os.path.normcase(str(j["movie"])) for j in self.run_movies() if j.get("movie")}
        notes, ok = [], []
        for _, m in picked:
            try:
                files = heard.get(os.path.normcase(str(Path(m).resolve())), [])
            except OSError:
                files = []
            if not files:
                continue
            if os.path.normcase(str(m)) in busy:
                notes.append(f"{m.name}: it is in this run")
            else:
                ok.append((m, files))
        if notes:
            messagebox.showinfo("ProfMute", "Left out:\n" + "\n".join(notes))
        if not ok:
            if not notes:
                messagebox.showinfo("ProfMute", "ProfMute has kept nothing it heard in the picked movies.")
            return
        one = len(ok) == 1
        names = "\n".join(f"   {m.stem}" for m, _ in ok[:12]) + (f"\n   and {len(ok) - 12} more" if len(ok) > 12 else "")
        if not messagebox.askyesno("ProfMute", f"Forget what ProfMute heard in {'this movie' if one else f'these {len(ok)} movies'}?"
                                   f"\n\n{names}\n\nWhat it heard and your answers are deleted, so making the ProfMute "
                                   "Edition again listens again and asks you again. The movies themselves and any "
                                   "ProfMute Edition already made are not touched.", icon="warning", default="no"):
            return
        for m, files in ok:
            for f in files:
                profmute.drop_review(str(f))
            self.write(f"What ProfMute heard is forgotten: {m.name}\n")
        forget_waiting(m for m, _ in ok)                  # no reminder about them either

    def write_again(self, movie, edition, kept, item=None):
        """Change and write again (the review screen): the ProfMute Edition written again from its kept analysis,
        with the changes made in the transcript; nothing is listened to."""
        if self.running:
            return messagebox.showinfo("ProfMute", "ProfMute is working on a run. Write it again when it is done.")
        shared = self.shared_args(log_box=not self.log_beside.get())
        if not shared:
            return
        srt = self.subs.get(os.path.normcase(str(movie)), "")
        cmd = self.command(movie) + shared + ["--conflicts", "auto"] + (["--srt", srt] if srt and os.path.isfile(srt)
              else []) + (["--log-dir", str(Path(edition).parent)] if self.log_beside.get() else []) + \
            ["--out", str(edition), "--from-review", str(kept), "--keep-analysis", str(kept)]
        self.later = None
        self.run_jobs([{"cmd": cmd, "out": str(edition), "title": Path(movie).name, "batch": True, "movie": str(movie),
                        "round": 3}])

    def set_subtitle(self):
        """Choose a subtitle file by hand for the picked movies."""
        picked = self.view.selected()
        if not picked:
            return messagebox.showinfo("ProfMute", "Pick a movie in the list first.")
        p = filedialog.askopenfilename(title="Choose the subtitle file for the picked movie", filetypes=SUBS,
                                       initialdir=str(picked[0][1].parent))
        if p:
            for _, movie in picked:
                self.subs[os.path.normcase(str(movie))] = os.path.normpath(p)
            self.save_subs([m for _, m in picked])

    def clear_subtitle(self):
        """Back to the subtitles ProfMute finds by itself (next to the movie, or inside it)."""
        picked = self.view.selected()
        for _, movie in picked:
            self.subs.pop(os.path.normcase(str(movie)), None)
        self.save_subs([m for _, m in picked])

    def save_subs(self, movies):
        self.subs = dict(list(self.subs.items())[-300:])          # the last 300 choices are kept
        save_settings(subtitles=self.subs)
        for movie in movies:
            self.view.refresh(movie, editions_too=False)
        self.selection_changed()

    def root_of(self, item):
        """The folder a picked row's folder layout counts from (for "Keep the folder layout"): the added folder it
        is in, or its library, or none (a file added by itself)."""
        while self.tree.parent(item):
            item = self.tree.parent(item)
        row = self.view.rows.get(item, {})
        if row.get("kind") == "folder":
            return row["path"]
        if row.get("kind") == "file":
            return None
        lib = self.libraries.get("movies" if row.get("kind") == "movie" else "tv")
        return Path(lib) if lib else None

    def mark(self, movie, status):
        """A movie's Status in the list (kept for when the list is filled again)."""
        movie = Path(movie)
        for key in (os.path.normcase(str(movie)), os.path.normcase(str(movie.parent))):
            self.states[key] = status
        for item in self.view.items_of(movie):
            self.view.set(item, "status", status)
        row = self.queue_rows.get(os.path.normcase(str(movie)))
        if row and self.qtree.exists(row):
            self.qtree.set(row, "state", status or "Waiting")

    def queue_add(self, jobs):
        """The run's movies in the queue list (each once)."""
        for j in jobs:
            key = os.path.normcase(str(j["movie"]))
            if key not in self.queue_rows:
                self.queue_rows[key] = self.qtree.insert("", "end", values=(j["title"], self.states.get(key) or "Waiting"))

    def remove_from_queue(self):
        """The picked movies out of the run, if they have not started (see TIPS["remove"])."""
        rows = {row: key for key, row in self.queue_rows.items()}
        kept = 0
        for row in self.qtree.selection():
            key = rows.get(row)
            job = next((j for j in self.jobs + self.queued if os.path.normcase(str(j["movie"])) == key), None)
            if job is None and self.running and any(os.path.normcase(str(j["movie"])) == key for j in self.run_movies()):
                kept += 1                       # running now, or listened to and waiting for its questions
                continue
            if job is not None:
                if any(j is job for j in self.jobs):
                    self.jobs = [j for j in self.jobs if j is not job]
                    self.job_total -= 1
                self.queued = [j for j in self.queued if j is not job]
                if self.later is not None and not job.get("listened"):
                    self.later = [j for j in self.later if j is not job]
                self.mark(job["movie"], "Removed from the run")
                self.write(f"    Removed from the run: {job['title']}\n")
            self.qtree.delete(row)
            self.queue_rows.pop(key, None)
        if kept:
            messagebox.showinfo("ProfMute", "A movie being worked on now, or one already listened to and waiting for "
                                "your answers, stays in the run. Stop the running job can stop the whole run.")

    # ------------------------------------------------------------ opened by FamilyCut

    def enter_familycut(self):
        """FamilyCut (the scene cutter) asked for the language of one movie or several to be cleaned: Start works on
        those movies (whatever is picked in the list), every setting as usual, in three rounds: listen to each, the
        questions together, then each transcript (always, with FamilyCut's own word swaps already in it). Instead
        of a ProfMute Edition, each movie's saved analysis and the command that writes from it go back to
        FamilyCut as soon as its transcript is checked; FamilyCut writes the sound into its FamilyCut Edition.
        The request (a JSON file, see load_familycut): {"movies": [{movie, srt, title, review (where the analysis
        is kept), out and out_srt (where the write goes later), seed (FamilyCut's word swaps: [{"start", "end",
        "words", "say", "near"}]) and result (where the answer goes)}]}."""
        movies = self.fc["movies"]
        self.root.title(f"ProfMute {profmute.__version__} - for FamilyCut")
        self.start_btn.configure(text="Start: clean the language for FamilyCut")
        self.review_transcript.set(True)     # (not saved: ProfMute on its own keeps the user's choice)
        self.dry.set(False)
        self.familycut_lock()
        swaps = sum(1 for m in movies for s in m.get("seed") or [] if s.get("say"))
        sent = movie_title(movies[0]) if len(movies) == 1 else f"{len(movies)} movies (in the queue list on the right)"
        note = ttk.Label(self, style="Hint.TLabel", wraplength=900, justify="left", text=(
            f"FamilyCut sent {sent}. Check the settings (Settings...) and press Start: it works on "
            + ("this movie" if len(movies) == 1 else "these movies") + ", whatever is picked in the list. ProfMute "
            "listens" + ("" if len(movies) == 1 else " to each one") + ", asks you about the words it is not sure of"
            + ("" if len(movies) == 1 else " (all together)") + ", and shows you the transcript"
            + ("" if len(movies) == 1 else "s one after another") + " to check; FamilyCut makes the FamilyCut "
            "Edition afterwards, with its scenes cut, so nothing is written here."
            + (f"\n\nFamilyCut has {swaps} word(s) to say instead (in the transcript in purple). They are said "
               "only with \"Speak a clean word in the actor's voice\" ticked; otherwise they are muted." if swaps else "")
        ))
        note.pack(after=self.top, fill="x", pady=(0, 8))
        note.bind("<Configure>", lambda e: note.configure(wraplength=max(300, e.width - 8)))   # as wide as the window
        self.queue_add([{"movie": m["movie"], "title": movie_title(m)} for m in movies])
        self.status.set("For FamilyCut: check the settings, then press Start.")

    def familycut_lock(self):
        """For FamilyCut, no movies and no output to choose: FamilyCut decides where the sound goes (and which
        subtitles are used)."""
        for w in self.out_widgets + self.fixed_for_familycut + self.batch_only + [self.subs_btn, self.auto_subs_btn]:
            w.configure(state="disabled")   # (the transcript always, no preview)

    def start_familycut(self):
        """Start for FamilyCut: its movies, each with the work places FamilyCut chose, in rounds."""
        jobs, missing = [], []
        shared = self.shared_args(log_box=not self.log_beside.get())
        if not shared:
            return
        for m in self.fc["movies"]:
            movie, srt = m["movie"], m.get("srt") or ""
            if not os.path.isfile(movie):
                missing.append(f"{movie_title(m)}: the movie file is missing")
                continue
            if srt and not os.path.isfile(srt):
                missing.append(f"{movie_title(m)}: its subtitle file is missing")
                continue
            log = ["--log-dir", os.path.dirname(m["out"])] if self.log_beside.get() else []
            cmd = self.command(movie) + shared + log + ["--conflicts", "ask"] + (["--srt", srt] if srt else []) + \
                ["--out", m["out"]] + (["--out-srt", m["out_srt"]] if m.get("out_srt") else [])
            jobs.append({"cmd": cmd, "out": m["out"], "title": movie_title(m), "movie": movie, "batch": True,
                         "fc": m})
        if missing:
            messagebox.showwarning("ProfMute", "Left out:\n" + "\n".join(missing))
        if not jobs:
            return
        self.later = None
        self.in_rounds(jobs)
        self.run_jobs(jobs)

    def seed_familycut(self, job):
        """FamilyCut's word swaps go into the saved analysis as transcript changes, on the words Whisper heard
        (profmute.find_phrase), once each: one taken out in the transcript does not come back next time."""
        data = read_review(job["review"])
        if not data:
            return
        picks = data.get("picks") or {}
        seeded = data.get("familycut_seeded") or []
        done = {(s["key"]) for s in seeded}
        added = 0
        for s in job["fc"].get("seed") or []:
            key = f"{s['start']:.2f}|{s['words'].lower()}|{s.get('say') or ''}"
            if key in done:
                continue
            hit = profmute.find_phrase(data["words"], s["words"], s["start"], s["end"], s.get("near"))
            if hit is None:
                self.write(f"    FamilyCut's change at {profmute.stamp(s['start'])[:8]} (\"{s['words']}\"): not heard "
                           "there, so it is not in the transcript. Find it there yourself if it is said.\n")
                continue
            a, b = hit
            ws, we = data["words"][a][0], data["words"][b][1]
            heard = " ".join(str(data["words"][k][2]).strip() for k in range(a, b + 1))
            if not any(m[0] < we and ws < m[1] for m in picks.get("mute", [])):
                picks.setdefault("mute", []).append([ws, we, heard] + ([s["say"]] if s.get("say") else []))
                added += 1
            seeded.append({"key": key, "start": ws, "end": we, "heard": heard, "say": s.get("say") or ""})
        data["picks"], data["familycut_seeded"] = picks, seeded
        profmute.save_review(job["review"], data)
        if added:
            self.write(f"    {added} change(s) from FamilyCut put in the transcript.\n")

    def familycut_result(self, job):
        """A movie's transcript is checked: its answer goes back to FamilyCut now (so the ones done stay done if the
        rest is stopped). -> the number of spots to clean, or None when its analysis is gone."""
        data = read_review(job["review"])
        if not data:
            return None
        speak = "--speak" in job["write_cmd"]
        hits, _ = profmute.apply_picks(profmute.review_mutes(data)[0], data.get("picks") or {}, speak)
        result = {"version": 1, "profmute": profmute.__version__, "review": job["review"],
                  "write_cmd": job["write_cmd"], "speak": speak, "spots": len(hits),
                  # with --speak every spot gets a clean word except one you only muted in the transcript (PICKED)
                  "said": sum(1 for h in hits if h[3] != profmute.PICKED) if speak else 0,
                  "seeded": data.get("familycut_seeded") or []}
        profmute.save_review(job["fc"]["result"], result)
        job["fc_spots"] = len(hits)
        self.job_row(job, f"Back to FamilyCut: {len(hits)} spot(s)")
        return len(hits)

    def familycut_done(self, jobs):
        """Every transcript is checked (each answer went back to FamilyCut with it): the window closes."""
        back = [j for j in jobs if "fc_spots" in j]
        if not back:
            self.status.set("Nothing was listened to (see the messages); press Start again.")
            self.write(f"\n===== {self.status.get()} =====\n")
            self.jobs, self.job, self.later = [], None, None
            return self.set_running(False)
        spots = sum(j["fc_spots"] for j in back)
        left = len(self.fc["movies"]) - len(back)
        self.write(f"\n===== Done: {len(back)} movie(s), {spots} spot(s) to clean. Back to FamilyCut. =====\n"
                   + (f"({left} movie(s) were not done: see the messages above.)\n" if left else ""))
        self.status.set("Done. Back to FamilyCut.")
        self.jobs, self.job, self.later = [], None, None
        self.set_running(False)
        if self.shutdown.get() and self.fc.get("can_shut_down"):
            self.exit_code = SHUT_DOWN_AFTER        # FamilyCut shuts the PC down (after its queue)
            self.root.after(1200, self.close)
        elif not left:
            self.root.after(1200, self.close)

    def row(self, parent, r, label, var, browse, hint=None, tip=None):
        name = ttk.Label(parent, text=label)
        name.grid(row=r, column=0, sticky="w", pady=4)
        entry = ttk.Entry(parent, textvariable=var)
        entry.grid(row=r, column=1, sticky="ew", padx=8)
        button = ttk.Button(parent, text="Browse...", command=browse)
        button.grid(row=r, column=2, sticky="ew")
        if tip:
            for w in (name, entry, button):
                Tooltip(w, tip)
        if hint:
            ttk.Label(parent, text=hint, style="Hint.TLabel").grid(row=r + 1, column=1, columnspan=2, sticky="w", padx=8)
        self.inputs += [entry, button]
        return [entry, button]

    @staticmethod
    def path(var):
        return var.get().strip().strip('"')

    @staticmethod
    def python():
        return str(Path(sys.executable).with_name("python.exe"))

    # ------------------------------------------------------------ light and dark

    def dark_changed(self):
        self.apply_theme()
        save_settings(dark=self.dark.get())

    def apply_theme(self):
        s, c = self.style, DARK
        if self.dark.get():
            s.theme_use("clam")  # the native Windows theme ignores colors; this one takes them
            s.configure(".", background=c["bg"], foreground=c["fg"], fieldbackground=c["field"],
                        bordercolor=c["border"], darkcolor=c["border"], lightcolor=c["border"],
                        troughcolor=c["bg"], insertcolor=c["fg"], arrowcolor=c["fg"],
                        selectbackground=c["accent"], selectforeground="#ffffff", focuscolor=c["accent"])
            s.map(".", foreground=[("disabled", c["disabled"])])
            s.configure("TButton", background=c["button"], padding=(10, 3))
            s.map("TButton", background=[("disabled", c["bg"]), ("pressed", c["border"]), ("active", c["hover"])])
            for w in ("TEntry", "TSpinbox"):
                s.map(w, fieldbackground=[("disabled", c["bg"])],
                      bordercolor=[("focus", c["accent"])], lightcolor=[("focus", c["accent"])])
            for w in ("TSpinbox", "TCombobox"):
                s.configure(w, background=c["button"])
                s.map(w, background=[("active", c["hover"])], arrowcolor=[("disabled", c["disabled"])])
            s.map("TCombobox", fieldbackground=[("disabled", c["bg"]), ("readonly", c["field"])],
                  selectbackground=[("readonly", c["field"])], selectforeground=[("readonly", c["fg"])])
            for w in ("TCheckbutton", "TRadiobutton"):
                s.configure(w, indicatorbackground=c["field"], indicatorforeground="#ffffff")
                s.map(w, background=[("active", c["bg"])],
                      indicatorbackground=[("selected", c["accent"]), ("disabled", c["bg"])])
            s.configure("TScrollbar", background=c["button"], bordercolor=c["bg"])
            s.map("TScrollbar", background=[("disabled", c["bg"]), ("active", c["hover"])])
            s.configure("TNotebook", background=c["bg"], tabmargins=(2, 4, 2, 0))
            s.configure("TNotebook.Tab", background=c["button"], padding=(14, 4))
            s.map("TNotebook.Tab", background=[("selected", c["bg"]), ("active", c["hover"])],
                  lightcolor=[("selected", c["bg"])])
            s.configure("Treeview", background=c["field"], fieldbackground=c["field"])
            s.map("Treeview", background=[("selected", c["accent"])], foreground=[("selected", "#ffffff")])
            s.configure("TProgressbar", background=c["accent"], troughcolor=c["field"])
            s.configure("Treeview.Heading", background=c["button"], relief="flat")
            s.map("Treeview.Heading", background=[("active", c["hover"])])
            s.configure("Hint.TLabel", foreground=c["muted"])
            self.text.configure(background=c["field"], foreground=c["fg"], insertbackground=c["fg"],
                                selectbackground=c["accent"], selectforeground="#ffffff",
                                relief="flat", highlightthickness=1,
                                highlightbackground=c["border"], highlightcolor=c["border"])
            self.root.configure(background=c["bg"])
            drop = dict(background=c["field"], foreground=c["fg"], selectbackground=c["accent"], selectforeground="#ffffff")
        else:
            s.theme_use(self.light_theme)
            s.configure("Hint.TLabel", foreground="gray40")
            self.text.configure(**self.light_text)
            self.root.configure(background=self.light_bg)
            drop = dict(background="SystemWindow", foreground="SystemWindowText",
                        selectbackground="SystemHighlight", selectforeground="SystemHighlightText")
        s.configure("Big.TLabel", font=("Segoe UI", 12, "bold"))
        # rows tall enough for the screen's scaling
        size = round(13 * self.root.winfo_fpixels("1i") / 96)
        s.configure("Treeview", rowheight=max(size + 8, font.nametofont("TkDefaultFont").metrics("linespace") + 6))
        s.configure("Big.TButton", font=("Segoe UI", 10, "bold"))
        s.configure("Head.TLabel", font=("Segoe UI", 14, "bold"))
        s.configure("Muted.TLabel", foreground=c["muted"] if self.dark.get() else "gray40")
        self.settings_win.configure(background=c["bg"] if self.dark.get() else self.light_bg)
        if self.settings_win.state() != "withdrawn":
            self.title_bar(self.settings_win)
        # the model list that drops down is a plain listbox the themes do not reach
        for box in (self.model_box, self.voice_box, self.view.only_box):
            popdown = self.tk.call("ttk::combobox::PopdownWindow", box)
            self.tk.call(f"{popdown}.f.l", "configure", *(x for k, v in drop.items() for x in ("-" + k, v)))
        self.title_bar(self.root)

    def title_bar(self, window):
        """Ask Windows for a dark (or normal) title bar; harmless where that is not supported."""
        try:
            import ctypes
            window.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
            value = ctypes.c_int(1 if self.dark.get() else 0)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
            ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0027)  # redraw the frame, nothing else
        except Exception:
            pass

    # ------------------------------------------------------------ models and word list

    def model(self):
        return self.model_rows[self.model_box.current()]["name"]

    def model_changed(self, _event=None):
        self.model_box.selection_clear()
        save_settings(model=self.model())

    def show_models(self, rows, selected=None):
        selected = selected or (self.model() if self.model_rows else None)
        names = [r["name"] for r in rows]
        self.model_rows = rows
        self.model_box.configure(values=[model_label(r) for r in rows])
        self.model_box.current(names.index(selected) if selected in names else 0)

    def fetch_models(self):
        """In a thread: ask the script which models are downloaded and how big they are (it knows; we do not)."""
        for option, kind, needed in (("--list-models", "models", ("name", "note")), ("--list-voice-models", "voice_models", ("name",))):
            try:
                r = subprocess.run([self.python(), str(SCRIPT), option], capture_output=True, text=True,
                                   cwd=HERE, creationflags=NO_WINDOW, timeout=120)
                rows = json.loads(r.stdout.strip().splitlines()[-1])
                if rows and all(all(k in row for k in needed) for row in rows):
                    self.q.put((kind, rows))
            except Exception:
                pass  # offline or anything else: the lists from the text files, with remembered sizes, stay

    def voice_model(self):
        return self.voice_rows[self.voice_box.current()]["name"] if self.voice_rows else None

    def voice_changed(self, _event=None):
        self.voice_box.selection_clear()
        save_settings(voice_model=self.voice_model())

    def show_voice_models(self, rows, selected=None):
        selected = selected or self.voice_model()
        names = [r["name"] for r in rows]
        self.voice_rows = rows
        self.voice_box.configure(values=[voice_label(r, i == 0) for i, r in enumerate(rows)])
        if rows:
            self.voice_box.current(names.index(selected) if selected in names else 0)

    def separate_changed(self):
        save_settings(separate=self.separate.get())
        self.voice_box.configure(state="readonly" if self.separate.get() and not self.proc else "disabled")
        self.speak_box.configure(state="normal" if self.separate.get() and not self.proc else "disabled")

    def browse_words(self):
        p = filedialog.askopenfilename(title="Choose the word list", filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
                                       initialdir=os.path.dirname(self.path(self.words)) or str(HERE))
        if p:
            self.words.set(os.path.normpath(p))

    def edit_words(self):
        p = self.path(self.words)
        if not os.path.isfile(p):
            return messagebox.showerror("ProfMute", f"This word list does not exist:\n{p}")
        os.startfile(p)

    # ------------------------------------------------------------ one movie: the boxes

    def browse_log_dir(self):
        current = self.path(self.log_dir)
        p = filedialog.askdirectory(title="Choose the folder for logs",
                                    initialdir=current if os.path.isdir(current) else str(HERE))
        if p:
            self.log_dir.set(os.path.normpath(p))

    def dry_changed(self):
        for w in self.out_widgets:
            w.configure(state="disabled" if self.dry.get() else "normal")

    def log_beside_changed(self):
        save_settings(log_beside=self.log_beside.get())
        self.show_log_box()

    def show_log_box(self):
        """The Log folder box is not used while each log goes next to its ProfMute Edition."""
        for w in self.log_widgets:
            w.configure(state="disabled" if self.log_beside.get() or self.proc else "normal")

    # ------------------------------------------------------------ the divider and the libraries

    def keep_divider(self, _event=None):
        """The divider can be dragged, but not so high that the list disappears, nor so low that no messages show."""
        top, low = self.split.sashpos(0), 260
        want = min(max(top, low), max(low, self.split.winfo_height() - 80))
        if want != top:
            self.split.sashpos(0, want)

    def edit_libraries(self):
        """The Libraries window: the media server (Plex or Jellyfin: how editions are named, and the server told about
        them) and the four folders, saved in the settings (profmute.load_libraries and media_server read them)."""
        parent = self.settings_win if self.settings_win.state() != "withdrawn" else self.root
        win = tk.Toplevel(parent)
        win.title("ProfMute - Libraries")
        win.transient(parent)
        win.resizable(True, False)
        if self.dark.get():
            win.configure(background=DARK["bg"])
        box = ttk.Frame(win, padding=18)
        box.pack(fill="both", expand=True)
        box.columnconfigure(1, weight=1)
        server = tk.StringVar(value=profmute.media_server())
        ttk.Label(box, text="Media server", style="Big.TLabel").grid(row=0, column=0, columnspan=3, sticky="w",
                                                                    pady=(0, 4))
        choice = ttk.Frame(box)
        choice.grid(row=1, column=0, columnspan=3, sticky="w")
        ttk.Radiobutton(choice, variable=server, value="plex", text="Plex").pack(side="left")
        ttk.Radiobutton(choice, variable=server, value="jellyfin", text="Jellyfin (new, not tested yet)").pack(
            side="left", padx=(18, 0))
        ttk.Label(box, style="Hint.TLabel", wraplength=640, justify="left", text=(
            "Each server lists a clean copy best when it is named its own way, so ProfMute and FamilyCut name their "
            "editions for the one chosen here. Editions already made keep their names, and both programs still find "
            "them.")).grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))
        naming = tk.StringVar()

        def show_naming(*_):
            naming.set(
                "Tell ProfMute where your libraries are: the list shows them, and every ProfMute Edition goes to the "
                "right editions library by itself, unless you choose an output folder (FamilyCut Editions go there "
                "too).\n\n" + (
                    "A movie goes into its own folder in the movie editions library, as \"Movie (Year) - ProfMute.mkv\", "
                    "which Jellyfin lists as a version of the movie. An episode goes into the same show and season "
                    "folders in the TV editions library, as \"<episode> - ProfMute.mkv\"; without a TV editions "
                    "library, next to the episode.\n\n" if server.get() == "jellyfin" else
                    "A movie goes into its own folder in the movie editions library, as \"Movie (Year) "
                    "{edition-ProfMute}.mkv\". An episode goes into its show's folder and season folder in the TV "
                    "editions library, as \"Show {edition-ProfMute}\\Season 1\\<episode>.mkv\".\n\n") +
                "Anything in the TV library counts as an episode and anything in the movie library as a movie; a file "
                "from anywhere else is an episode when its name has an episode number (S01E02 or 1x02).")
        show_naming()
        server.trace_add("write", show_naming)
        ttk.Label(box, wraplength=640, justify="left", textvariable=naming).grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(16, 12))
        rows = (("movies", "Movies"), ("clean_movies", "Movie editions"), ("tv", "TV shows"), ("clean_tv", "TV editions"))
        vars_ = {}
        for r, (key, label) in enumerate(rows, 4):
            var = vars_[key] = tk.StringVar(value=self.libraries.get(key, ""))
            ttk.Label(box, text=label).grid(row=r, column=0, sticky="w", pady=4)
            ttk.Entry(box, textvariable=var, width=60).grid(row=r, column=1, sticky="ew", padx=8)

            def browse(var=var, label=label):
                p = filedialog.askdirectory(parent=win, title=f"Choose the {label.lower()} library folder",
                                            initialdir=self.path(var) or None)
                if p:
                    var.set(os.path.normpath(p))
            ttk.Button(box, text="Browse...", command=browse).grid(row=r, column=2, sticky="ew")
        ttk.Label(box, style="Hint.TLabel", text="Leave an editions library empty and those editions go next to "
                                                 "their originals.").grid(row=8, column=1, columnspan=2,
                                                                                     sticky="w", padx=8, pady=(4, 0))
        logins_of = server_rows(box, 9, server, {"plex": profmute.load_plex(), "jellyfin": profmute.load_jellyfin()},
                                "ProfMute")

        def save():
            try:
                servers = logins_of()
            except (plexscan.PlexError, jellyfin.JellyfinError, ValueError) as e:
                return messagebox.showerror("ProfMute", str(e), parent=win)
            libs = {k: os.path.normpath(self.path(v)) for k, v in vars_.items() if self.path(v)}
            missing = [label for key, label in rows if key in libs and not os.path.isdir(libs[key])]
            if missing and not messagebox.askyesno("ProfMute", "These folders were not found: " + ", ".join(missing)
                                                   + ".\n\nSave them anyway (a network drive that is offline)?", parent=win):
                return
            for a, b in (("movies", "clean_movies"), ("tv", "clean_tv")):
                if a in libs and b in libs and profmute.inside(libs[b], libs[a]) or \
                        a in libs and b in libs and profmute.inside(libs[a], libs[b]):
                    return messagebox.showerror("ProfMute", "An editions library cannot be inside its original library "
                                                "(or the other way round).", parent=win)
            save_settings(libraries=libs, media_server=server.get(), **servers)
            self.libraries = profmute.load_libraries()
            self.view.load()
            win.destroy()

        buttons = ttk.Frame(box)
        buttons.grid(row=15, column=0, columnspan=3, sticky="e", pady=(16, 0))
        ttk.Button(buttons, text="Save", command=save).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=win.destroy).pack(side="left", padx=(8, 0))
        fs.fit_dialog(win, over=parent)            # over the window it came from, on its screen
        win.grab_set()

    def browse_batch_out(self):
        p = filedialog.askdirectory(title="Choose the folder for the ProfMute Editions", initialdir=self.path(self.batch_out) or str(HERE))
        if p:
            self.batch_out.set(os.path.normpath(p))

    # ------------------------------------------------------------ starting

    def ffmpeg_ready(self):
        """ffmpeg is a separate program. True when it is there; otherwise offer to install it and return False."""
        if profmute.find_tool("ffmpeg") and profmute.find_tool("ffprobe"):
            return True
        winget = shutil.which("winget")
        if winget and messagebox.askyesno("ProfMute", "ProfMute needs ffmpeg, a free video tool, and it is not installed "
                                          "on this PC.\n\nInstall it now with winget, the installer built into Windows?"):
            self.status.set("Installing ffmpeg... a console window shows the progress.")
            self.start_btn.configure(state="disabled")
            threading.Thread(target=self.install_ffmpeg, args=(winget,), daemon=True).start()
        elif not winget:
            messagebox.showinfo("ProfMute", profmute.FFMPEG_HELP)
        return False

    def install_ffmpeg(self, winget):
        try:
            subprocess.run([winget, "install", "--id", "Gyan.FFmpeg", "-e", "--accept-source-agreements",
                            "--accept-package-agreements"], creationflags=NEW_CONSOLE)
        except OSError:
            pass
        self.q.put(("ffmpeg", bool(profmute.find_tool("ffmpeg") and profmute.find_tool("ffprobe"))))

    def shared_args(self, log_box=True):
        """The script arguments both tabs share, or None after telling the user what is wrong.

        log_box=False leaves the log folder out: the batch then gives each movie its own.
        """
        log_dir, words = self.path(self.log_dir), self.path(self.words)
        if log_box and not log_dir:
            return messagebox.showerror("ProfMute", "Choose a folder for the logs.")
        if not os.path.isfile(words):
            return messagebox.showerror("ProfMute", f"This word list does not exist:\n{words}")
        try:
            pads = [float(v.get().replace(",", ".")) for v in (self.pad_before, self.pad_after)]
            if min(pads) < 0 or max(pads) > 2:
                raise ValueError
        except ValueError:
            return messagebox.showerror("ProfMute", "Padding must be a number of seconds between 0 and 2, like 0.30")
        if not self.ffmpeg_ready():
            return None
        save_settings(words=words)
        return (["--log-dir", log_dir] if log_box else []) + \
               ["--words", words, "--model", self.model(), "--pad-before", str(pads[0]),
                "--pad-after", str(pads[1])] + (["--confirm"] if self.confirm.get() else []) + \
               (["--unresolved", "ask"] if self.ask_unresolved.get() else []) + (["--dry"] if self.dry.get() else []) + \
               ([] if self.fade.get() else ["--no-fade"]) + ([] if self.dialogue_only.get() else ["--all-channels"]) + \
               ([] if self.front_check.get() else ["--no-front-check"]) + \
               (["--voice-model", self.voice_model()] if self.separate.get() and self.voice_model() else ["--no-separate"]) + \
               (["--speak"] if self.speak.get() and self.separate.get() else []) + \
               (["--subsync"] if self.subsync.get() and self.have_subsync and not self.fc else [])

    def command(self, movie):
        return [self.python(), "-u", str(SCRIPT), str(movie)]

    def start(self):
        return self.start_familycut() if self.fc else self.start_batch()

    def start_batch(self):
        """The movies picked in the list, one after another (a show or a season: all its episodes); while a run is
        going, they are added to it."""
        if not self.tree.selection():
            return messagebox.showerror("ProfMute", "Pick a movie in the list first (Ctrl or Shift for several, "
                                        "Ctrl+A for all).")
        self.root.configure(cursor="watch")
        self.root.update_idletasks()
        try:
            picked = [(movie, self.subs.get(os.path.normcase(str(movie)), ""), self.root_of(item))
                      for item, movie in self.view.selected()]
        finally:
            self.root.configure(cursor="")
        if not picked:
            return messagebox.showerror("ProfMute", "No movie file was found in what is picked.")
        self.start_picked(picked)

    def start_picked(self, picked):
        """Start (or add to the run going now) these movies [(movie, subtitle, root)]."""
        if self.running:
            return self.add_to_run(picked)
        forget_waiting(m for m, _, _ in picked)         # (back to them: no reminder; a new one if shut down again)
        built = self.batch_jobs(picked)
        if not built:
            return
        jobs, skipped = built
        if not jobs:
            return self.status.set(f"Nothing to do: all {skipped} movie(s) skipped.")
        self.later = None
        if self.wants_rounds():
            self.in_rounds(jobs)
        self.run_jobs(jobs, skipped)

    def wants_rounds(self):
        """Listen to every movie first, ask everything together, then write: three rounds (see LATER_TIP)."""
        return not self.dry.get() and (self.review_transcript.get() or
                                       self.batch_later.get() and (self.batch_ask.get() or self.ask_unresolved.get()))

    def run_movies(self):
        """Every job of the run going now (the one running, those waiting, those listened to for later rounds, and
        those added to run after it)."""
        jobs = ([self.job] if self.job else []) + self.jobs + (self.later or []) + self.queued
        if self.reviewing:
            jobs.append(self.reviewing[0])
        return jobs

    def add_to_run(self, picked):
        """Movies picked while a run is going. They join it while it is still listening (or, without rounds, while
        it runs); once its questions have started, they run right after it, in rounds of their own if chosen."""
        self.seen()
        taken = self.run_movies()
        busy = {os.path.normcase(j["movie"]) for j in taken}
        new = [p for p in picked if os.path.normcase(str(p[0])) not in busy]
        if not new:
            return messagebox.showinfo("ProfMute", "The picked movies are already in this run.")
        built = self.batch_jobs(new, {os.path.normcase(j["out"]) for j in taken})
        if not built:
            return
        jobs, skipped = built
        self.results["skipped"] += skipped
        if not jobs:
            return messagebox.showinfo("ProfMute", "Nothing to add: the picked movies already have a ProfMute Edition.")
        rounds = self.wants_rounds()
        listening = self.proc and not self.reviewing and not self.transcript_win
        if listening and rounds and self.later is not None and (self.job or {}).get("round") == 1:
            self.in_rounds(jobs, add=True)          # listened to now, asked about with the rest
        elif not (listening and not rounds and self.later is None):
            self.queued += jobs
            self.queue_add(jobs)
            for j in jobs:
                self.mark(j["movie"], "Waiting: after this run")
            return self.write(f"    Added {len(jobs)} movie(s): they run when this run is done.\n")
        self.jobs += jobs
        self.job_total += len(jobs)
        self.queue_add(jobs)
        self.write(f"    Added {len(jobs)} movie(s) to this run.\n")

    def batch_jobs(self, picked, busy=()):
        """The jobs for picked movies [(movie, subtitle, root)] with this run's settings -> (jobs, skipped), or None
        after telling the user what is wrong. busy: the output files of the run going now (normcase)."""
        dry, out_dir = self.dry.get(), self.path(self.batch_out)
        own_folder, log_beside = self.own_folder.get(), self.log_beside.get()
        shared = self.shared_args(log_box=not log_beside)
        if not shared:
            return None
        shared += ["--conflicts", "ask" if self.batch_ask.get() else "auto"]
        jobs, skipped = [], 0
        for movie, srt, root in picked:
            # the output folder if one is chosen, else the editions library (Libraries...), else beside the
            # movie; the other places are where a ProfMute Edition made earlier may be (other settings, old names)
            out, *before = profmute.clean_names(movie, self.libraries, out_dir, own_folder, root)
            if not movie.is_file():
                self.mark(movie, "Movie file is missing")
            elif srt and not os.path.isfile(srt):
                self.mark(movie, "Subtitle file is missing")
            elif not dry and self.skip_done.get() and any(p.exists() for p in [out] + before):
                self.mark(movie, "Skipped: has a ProfMute Edition")
            else:
                cmd = self.command(movie) + shared + (["--srt", srt] if srt else []) + \
                      (["--log-dir", str(out.parent)] if log_beside else []) + \
                      ([] if dry else ["--keep-analysis", str(review_file(movie, out))])
                jobs.append({"cmd": cmd if dry else cmd + ["--out", str(out)], "out": str(out),
                             "title": movie.name, "batch": True, "movie": str(movie), "srt": srt,
                             "root": str(root) if root else ""})
                self.mark(movie, "Waiting")
                continue
            skipped += 1
        if not dry:
            outs = [os.path.normcase(j["out"]) for j in jobs]
            if len(set(outs)) < len(outs) or busy and set(outs) & set(busy):
                for j in jobs:
                    self.mark(j["movie"], "")
                same = next(j["out"] for j in jobs if outs.count(os.path.normcase(j["out"])) > 1
                            or os.path.normcase(j["out"]) in busy)
                return messagebox.showerror("ProfMute", "Two picked movies have the same file name, so they would "
                                            f"write the same ProfMute Edition:\n{same}\n\nLeave the output folder "
                                            "empty, tick \"Keep the folder layout\" (Settings...), or pick only one "
                                            "of them.")
            existing = [j["out"] for j in jobs if os.path.exists(j["out"])]
            if existing and not messagebox.askyesno("ProfMute", f"{len(existing)} ProfMute Edition(s) already exist "
                                                    "and will be replaced:\n" + "\n".join(existing[:8]) +
                                                    ("\n..." if len(existing) > 8 else "") + "\n\nContinue?"):
                for j in jobs:
                    self.mark(j["movie"], "")
                return None
        return jobs, skipped

    def in_rounds(self, jobs, add=False):
        """Listen to every movie, then the questions and transcripts, then write (see LATER_TIP): each job gets
        its saved analysis, and the command for each round. add: jobs joining a run that is still listening."""
        REVIEW.mkdir(exist_ok=True)
        prune_reviews()
        for j in jobs:
            path = j["fc"]["review"] if self.fc else str(review_file(j["movie"], j["out"]))
            j.update(review=path, round=1, write_cmd=j["cmd"] + ["--from-review", path] + (["--keep-review"] if self.fc else []),
                     cmd=j["cmd"] + ["--review-file", path])
        if add:
            self.later += jobs
        else:
            self.later, self.later_transcript = jobs[:], self.review_transcript.get()

    # ------------------------------------------------------------ running

    def run_jobs(self, jobs, skipped=0, fresh=True):
        """fresh=False: the next round of the same batch (the messages and the counts so far are kept)."""
        if fresh:
            self.text.configure(state="normal")
            self.text.delete("1.0", "end")
            self.text.configure(state="disabled")
            self.results = Counter(skipped=skipped)
            self.qtree.delete(*self.qtree.get_children())
            self.queue_rows = {}
        self.queue_add(jobs)
        self.jobs, self.job_n, self.job_total = list(jobs), 0, len(jobs)
        self.cancelled = False
        if fresh:
            self.seen()
        self.set_running(True)
        self.status.set("Starting...")
        self.next_job()

    def next_job(self):
        self.job = job = self.jobs.pop(0)
        self.job_n += 1
        self.writing, self.pending_cr, self.found, self.linebuf = None, False, None, ""
        self.step = None
        self.bar.configure(value=0)
        if job.get("batch"):
            self.write(f"{'' if self.job_n == 1 else chr(10)}===== [{self.job_n}/{self.job_total}] {job['title']} =====\n")
            self.mark(job["movie"], {1: "Listening...", 3: "Writing..."}.get(job.get("round"), "Running..."))
            items = self.view.items_of(job["movie"])
            if items:
                self.tree.see(items[0])
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        self.proc = subprocess.Popen(job["cmd"], cwd=HERE, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
        threading.Thread(target=self.pump, args=(self.proc,), daemon=True).start()

    def pump(self, proc):
        """Runs in a thread: hand the process output, then its exit code, to the window."""
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        while chunk := proc.stdout.read1(4096):
            self.q.put(decoder.decode(chunk))
        self.q.put(proc.wait())

    def poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                if isinstance(item, int):
                    self.finished(item)
                elif isinstance(item, str):
                    self.feed(item)
                elif item[0] == "models":
                    self.show_models(item[1])
                    save_settings(models={r["name"]: {"size": r.get("size"), "downloaded": r.get("downloaded")}
                                          for r in item[1]})
                elif item[0] == "voice_models":
                    self.show_voice_models(item[1])
                    save_settings(voice_models={r["name"]: {"size": r.get("size"), "downloaded": r.get("downloaded")}
                                                for r in item[1]})
                elif item[0] == "note":
                    self.write(item[1] + "\n")
                elif item[0] == "ffmpeg":
                    self.start_btn.configure(state="normal")
                    self.status.set("ffmpeg is installed. Press Start again." if item[1] else "ffmpeg was not installed.")
                    if not item[1]:
                        messagebox.showinfo("ProfMute", profmute.FFMPEG_HELP)
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def feed(self, text):
        """Output from the script: show it, except whole lines that are questions for the user."""
        self.linebuf += text
        while "\n" in self.linebuf:
            line, _, self.linebuf = self.linebuf.partition("\n")
            if line.lstrip("\r").startswith(profmute.ASK):
                self.ask(json.loads(line.lstrip("\r")[len(profmute.ASK):]))
            else:
                self.write(line + "\n")
        start = self.linebuf.lstrip("\r")[:len(profmute.ASK)]
        if start and not profmute.ASK.startswith(start):  # cannot become a question: show it now (progress counters)
            self.write(self.linebuf)
            self.linebuf = ""

    def write(self, text):
        t = self.text
        t.configure(state="normal")
        for part in re.split(r"([\r\n])", text):
            if part == "\r":
                self.pending_cr = True
            elif part == "\n":
                self.pending_cr = False
                t.insert("end", "\n")
            elif part:
                counter = self.pending_cr
                if self.pending_cr:  # progress counters rewrite their own line
                    t.delete("end-1c linestart", "end-1c")
                    self.pending_cr = False
                t.insert("end", part)
                self.move_bar(part, counter)
                if re.match(r"\d/\d ", part):
                    batch = f"[{self.job_n}/{self.job_total}] " if self.job and self.job.get("batch") else ""
                    batch = {1: "Listening ", 3: "Writing "}.get((self.job or {}).get("round"), "") + batch
                    self.status.set(batch + part.strip())
                    if part.startswith("4/4") and self.job:   # written as "<edition>.part", put in place when done
                        self.writing = self.job["out"] + ".part"
                found = re.match(r"Found (\d+) spots", part)
                if found:
                    self.found = int(found.group(1))
        t.see("end")
        t.configure(state="disabled")

    def move_bar(self, part, counter):
        """The progress bar follows the script: its steps ("2/4 listening...") and, within a step, the counters
        that rewrite their own line ("  37%", "removing the voice 3/12")."""
        step = re.match(r"(\d+)/(\d+) ", part)
        if step and not counter:
            k, of = int(step.group(1)), int(step.group(2))
            if 0 < k <= of:
                self.step = (k, of)
                self.bar.configure(value=(k - 1) / of)
            return
        if not (counter and self.step):
            return
        pct = re.search(r"(\d+(?:\.\d+)?)%", part)
        frac = re.search(r"(\d+)/(\d+)\s*$", part)
        inside = float(pct.group(1)) / 100 if pct else int(frac.group(1)) / max(1, int(frac.group(2))) if frac else None
        if inside is not None:      # (a step can have several counters, one after another: never backwards)
            k, of = self.step
            self.bar.configure(value=max(float(self.bar.cget("value")), (k - 1 + min(1.0, inside)) / of))

    # ------------------------------------------------------------ conflicts: the user decides

    def ask(self, info, movie=None, number=None):
        """Show a question about a conflict or an unresolved word: the script waits for the answer, or (in a
        batch's question round, with the movie's name and the question's number among all of them) it is saved."""
        self.ask_info = info
        unresolved = info.get("kind") == "unresolved"
        what = "unresolved word" if unresolved else "conflict"
        counted = f"question {number[0]} of {number[1]}" if number else f"{what} {info['n']} of {info['of']}"
        self.status.set(f"Waiting for you: {counted}")
        if winsound and (not number or number[0] == 1):   # in the question round: one beep at the start
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        win = self.ask_win = tk.Toplevel(self.root)
        win.title(f"ProfMute - {counted}")
        win.transient(self.root)
        win.resizable(False, False)
        if self.dark.get():
            win.configure(background=DARK["bg"])
        box = ttk.Frame(win, padding=18)
        box.pack(fill="both", expand=True)
        movie = movie or (self.job["title"] if self.job else "")
        if unresolved:
            headline = f"“{info['word']}” somewhere near {info['time'][:8]}"
            explanation = ("The subtitles have this word, but Whisper did not hear it, so nothing is muted yet. "
                           "Whatever you choose, it is taken out of the clean subtitles.")
            facts = [("Movie", movie),
                     ("Subtitle line", f"{info['line']}   ({info['line_seconds']:.1f} seconds)"),
                     ("Whisper heard", info["heard"] or "(nothing there)"),
                     ("Best guess", f"{info['spot']}   ({info['spot_seconds']:.1f} seconds)")]
            plays = [("play_line", "▶  Play the line", "clip"), ("play_spot", "▶  Play the spot", "clip_spot")]
            choices = [("line", "Mute the whole line", "line"), ("spot", "Mute the estimated spot", "spot"),
                       ("leave_unresolved", "Leave it", "leave")]
            rest = ("leave_rest", "Leave this one and all the rest in this movie")
        else:
            headline = f"“{info['word']}” at {info['time'][:8]}"
            explanation = "Whisper heard this word, but the subtitles do not have it."
            facts = [("Movie", movie),
                     ("Whisper heard", f"{info['before']}  »{info['word']}«  {info['after']}".strip()),
                     ("Subtitles say", info["subtitles"] or "(nothing at that moment)")]
            if info.get("listens"):
                facts.append(("Second listens", info["listens"].capitalize()))
            plays = [("play", "▶  Play", "clip")]
            choices = [("mute", "Mute it", "mute"), ("leave", "Leave it", "leave")]
            rest = ("auto", "Decide the rest of this movie automatically")
        if info.get("previous"):   # back at a question answered before
            facts.append(("You answered", ANSWER_WORDS.get(info["previous"], info["previous"])))

        def button(parent, tip, text, command, enabled=True):
            b = ttk.Button(parent, text=text, command=command, state="normal" if enabled else "disabled")
            Tooltip(b, BUTTON_TIPS[tip])
            return b

        ttk.Label(box, text=headline, style="Big.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(box, text=explanation, style="Hint.TLabel", wraplength=560, justify="left").grid(row=1, column=0, columnspan=2, sticky="w", pady=(2, 12))
        for r, (label, value) in enumerate(facts, 2):
            ttk.Label(box, text=label).grid(row=r, column=0, sticky="nw", pady=3, padx=(0, 14))
            ttk.Label(box, text=value, wraplength=460, justify="left").grid(row=r, column=1, sticky="w", pady=3)
        listen = ttk.Frame(box)
        listen.grid(row=len(facts) + 2, column=0, columnspan=2, sticky="w", pady=(16, 0))
        for tip, text, clip in plays:
            button(listen, tip, text, lambda clip=clip: self.play_clip(clip),
                   bool(winsound and info.get(clip))).pack(side="left", padx=(0, 6))
        decide = ttk.Frame(box)
        decide.grid(row=len(facts) + 3, column=0, columnspan=2, sticky="w", pady=(10, 0))
        for tip, text, reply in choices:
            button(decide, tip, text, lambda reply=reply: self.answer(reply)).pack(side="left", padx=(0, 6))
        bottom = ttk.Frame(box)
        bottom.grid(row=len(facts) + 4, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        button(bottom, rest[0], rest[1], lambda: self.answer("auto")).pack(side="left")
        button(bottom, "back", "◀  Back", lambda: self.answer("back"), bool(info.get("can_go_back"))).pack(side="right")
        win.protocol("WM_DELETE_WINDOW", lambda: self.answer("auto"))
        self.title_bar(win)
        fs.fit_dialog(win, over=self.root)       # over ProfMute's window, on its screen
        win.lift()
        win.focus_force()
        self.notify_waiting(f"{number[1] - number[0] + 1} question(s) are waiting for your answers, {movie} first."
                            if number else f"A question about {movie} is waiting for your answer.")

    def play_clip(self, which="clip"):
        clip = self.ask_info.get(which)
        if winsound and clip and os.path.isfile(clip):
            winsound.PlaySound(clip, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)

    def close_ask(self):
        if winsound:
            winsound.PlaySound(None, winsound.SND_PURGE)   # stop playing: the script deletes the clip next
        if self.ask_win:
            self.ask_win.destroy()
            self.ask_win = None

    def answer(self, reply):
        info = self.ask_info
        self.seen()
        self.close_ask()
        if reply == "back":
            self.write("    Back to the question before\n")
        elif info.get("kind") == "unresolved":
            said = {"line": "whole line muted", "spot": "estimated spot muted", "leave": "left in",
                    "auto": "left in, and so are the rest"}[reply]
            self.write(f"    Unresolved {info['n']}/{info['of']} at {info['time']} \"{info['word']}\": {said}\n")
        else:
            said = {"mute": "muted", "leave": "left in", "auto": "three listens decide this one and the rest"}[reply]
            self.write(f"    Conflict {info['n']}/{info['of']} at {info['time']} \"{info['word']}\": {said}\n")
        if self.reviewing:
            return self.review_back() if reply == "back" else self.save_answer(reply)
        self.status.set("Working...")
        if self.proc:
            try:
                self.proc.stdin.write((reply + "\n").encode())
                self.proc.stdin.flush()
            except OSError:
                pass  # the run ended meanwhile

    # ------------------------------------------------------------ a batch's question round (see LATER_TIP)

    def start_review(self):
        """Every movie has been listened to: all their open questions, one after another."""
        self.questions = []
        for j in self.later:
            data = read_review(j["review"]) if j.get("listened") else None
            if data:
                self.questions += [(j, part, info) for part, info in open_questions(data)]
        self.question_n, self.question_total = 0, len(self.questions)
        self.review_history, self.review_previous = [], {}   # answered: (question, answer, answered with it, number)
        if not self.questions:
            return self.transcript_round(after_listening=True)
        if self.waiting_point([q[0] for q in self.questions]):
            return
        movies = len({id(q[0]) for q in self.questions})
        self.write(f"\n===== {self.question_total} question(s) about {movies} movie(s): waiting for you =====\n")
        for j in {id(q[0]): q[0] for q in self.questions}.values():
            self.job_row(j, "Waiting for your answers")
        self.set_running(True)
        self.next_question()

    def next_question(self):
        job, part, info = self.reviewing = self.questions.pop(0)
        self.question_n += 1
        self.bar.configure(value=(self.question_n - 1) / max(1, self.question_total))   # the questions answered
        info = dict(info, can_go_back=bool(self.review_history), previous=self.review_previous.get((id(job), part, info["n"])))
        self.ask(info, movie=job["title"], number=(self.question_n, self.question_total))

    def save_answer(self, reply):
        """Kept in the movie's saved analysis right away: stopping now loses nothing."""
        job, part, info = self.reviewing
        data = read_review(job["review"])
        if data is not None:
            data["answers"][part][str(info["n"])] = reply
            profmute.save_review(job["review"], data)
        gone = []
        if reply == "auto":   # the rest of this movie's questions of this kind are answered by that too
            gone = [q for q in self.questions if q[0] is job and q[1] == part]
            self.questions = [q for q in self.questions if q not in gone]
            self.question_n += len(gone)
        self.review_history.append((self.reviewing, reply, gone, self.question_n - len(gone)))
        if not any(q[0] is job for q in self.questions):
            self.job_row(job, "Answered")
        if self.questions:
            return self.next_question()
        self.transcript_round()

    def review_back(self):
        """Back to the question answered last: its saved answer is taken back, and so are the ones it answered
        along with it ('decide the rest'), which come back in turn."""
        (job, part, info), reply, gone, number = self.review_history.pop()
        data = read_review(job["review"])
        if data is not None:
            data["answers"][part].pop(str(info["n"]), None)
            profmute.save_review(job["review"], data)
        self.review_previous[(id(job), part, info["n"])] = reply
        self.questions = [(job, part, info)] + gone + [self.reviewing] + self.questions
        self.question_n = number - 1
        self.job_row(job, "Waiting for your answers")
        self.next_question()

    def transcript_round(self, after_listening=False):
        """After the questions: each movie's transcript, to check and change before it is written. after_listening:
        straight after listening (no questions), so maybe nobody is there (Shut down the PC...)."""
        self.reviewing = None
        self.transcripts = [j for j in self.later if j.get("listened") and self.later_transcript
                            and (self.fc or not (read_review(j["review"]) or {}).get("transcript_done"))]
        self.transcript_total = len(self.transcripts)
        if self.transcripts and after_listening and self.waiting_point(self.transcripts):
            return
        if self.transcripts:
            self.write(f"\n===== {len(self.transcripts)} transcript(s) to review: waiting for you =====\n")
            for j in self.transcripts:
                self.job_row(j, "Transcript to review")
            self.set_running(True)
        self.next_transcript()

    def next_transcript(self):
        if not self.transcripts:
            return self.write_round()
        total = getattr(self, "transcript_total", 0) or 1
        self.bar.configure(value=(total - len(self.transcripts)) / total)              # the transcripts checked
        job = self.transcripts.pop(0)
        data = read_review(job["review"])
        if data is None:
            return self.next_transcript()
        self.status.set(f"Waiting for you: the transcript of {job['title']}")
        self.notify_waiting(f"The transcript of {job['title']} is waiting for you to check.")
        self.job_row(job, "Reviewing the transcript")
        self.transcript_win = Transcript(self, job, data, lambda data, job=job: self.transcript_done(job, data))

    def transcript_done(self, job, data):
        self.seen()
        self.transcript_win = None
        profmute.save_review(job["review"], data)
        picks = data.get("picks") or {}
        self.write(f"    Transcript of {job['title']}: {len(picks.get('mute', []))} muted by you, "
                   f"{len(picks.get('keep', []))} kept by you, {len(picks.get('say', []))} word(s) chosen by you\n")
        self.job_row(job, "Reviewed")
        if self.fc:
            self.familycut_result(job)
        self.next_transcript()

    def write_round(self):
        """The last round: every ProfMute Edition, written with the answers."""
        self.reviewing = None
        jobs = [dict(j, cmd=j["write_cmd"], round=3) for j in self.later if j.get("listened")]
        if self.fc:                    # FamilyCut writes the sound itself, when it makes its copy
            return self.familycut_done([j for j in self.later if j.get("listened")])
        self.later = None
        if not jobs:
            return self.batch_done()
        self.write("\n===== Writing the ProfMute Editions =====\n")
        self.run_jobs(jobs, fresh=False)

    def waiting_point(self, waiting):
        """Everything that can be done without you is done and these movies wait for your answers or transcripts.
        With "Shut down the PC..." ticked: for FamilyCut, ProfMute closes and FamilyCut shuts the PC down -> True;
        otherwise the PC shuts down with a reminder for the next start, and the questions are shown as usual (stop the
        shutdown and answer) -> False."""
        if not self.shutdown.get():
            return False
        if self.fc:
            self.hand_over_shutdown()
            return True
        remember_waiting({id(j): j for j in waiting + self.queued}.values())
        why = (f"{len({id(j) for j in waiting})} movie(s) wait for you; ProfMute reminds you of them when you start "
               "it next.")
        self.shut_down_now(why)
        self.tell("waiting", "ProfMute shuts the PC down", why, tags=("zzz",))
        self.wait_told = True                       # (this was the "waiting for you" notification)
        return False

    def shut_down_now(self, why):
        """Shut the PC down in two minutes (FamilyCut's and SubSync's queues do it the same way)."""
        self.shutdown.set(False)
        libraryview.shut_down("ProfMute")
        self.write(f"\n===== The PC shuts down in 2 minutes (shutdown -a stops that). {why} =====\n")

    def hand_over_shutdown(self):
        """FamilyCut's movies, with "Shut down the PC..." ticked: ProfMute closes; FamilyCut runs what waits in its
        queue, shuts the PC down, and at its next start reminds you of the movies not done (their analyses and
        answers are kept in its work folder)."""
        self.close_ask()
        self.reviewing, self.questions, self.later, self.transcripts = None, [], None, []
        self.jobs, self.job = [], None
        self.status.set("Everything that can be done without you is done. Closing: FamilyCut shuts the PC down and "
                        "reminds you next time.")
        self.write(f"\n===== {self.status.get()} =====\n")
        self.set_running(False)
        self.exit_code = SHUT_DOWN_AFTER
        self.root.after(1500, self.close)

    def stop_review(self):
        """Stopped during the question round or the transcripts: the answers and reviewed transcripts so far stay
        saved (a transcript open now is not)."""
        self.close_ask()
        for j in {id(q[0]): q[0] for q in ([self.reviewing] if self.reviewing else []) + self.questions}.values():
            self.job_row(j, "Waiting for your answers")
        if self.transcript_win:
            self.job_row(self.transcript_win.job, "Transcript to review")
            self.transcript_win.close()
        for j in self.transcripts:
            self.job_row(j, "Transcript to review")
        self.reviewing, self.questions, self.later, self.transcripts, self.transcript_win = None, [], None, [], None
        self.drop_queued()
        self.status.set("Stopped. Your answers so far are saved: start the same movies again to carry on.")
        self.write(f"\n===== {self.status.get()} =====\n")
        self.set_running(False)

    def drop_queued(self):
        """The run stopped: the movies added to run after it are not run."""
        for j in self.queued:
            self.mark(j["movie"], "Not run")
        self.queued = []

    def job_row(self, job, status):
        """A batch movie's row in the list; a single movie has none."""
        if job.get("batch"):
            self.mark(job["movie"], status)

    # ------------------------------------------------------------ finishing

    def finished(self, code):
        self.proc = None
        self.close_ask()
        if self.linebuf:
            self.write(self.linebuf)
            self.linebuf = ""
        job, batch = self.job, bool(self.job.get("batch"))
        skipped, self.skip_job = self.skip_job, False
        if skipped and not self.cancelled:          # Stop this job: only this movie; the run goes on
            outcome, row = "stopped", "Stopped"
            if self.writing and os.path.exists(self.writing):
                os.remove(self.writing)
                self.write(f"\nStopped. Removed the unfinished output file:\n{self.writing}\n")
            else:
                self.write("\nStopped.\n")
        elif self.cancelled:
            outcome, row = "cancelled", "Cancelled"
            if self.writing and os.path.exists(self.writing):
                os.remove(self.writing)
                self.write(f"\nCancelled. Removed the unfinished output file:\n{self.writing}\n")
            else:
                self.write("\nCancelled.\n")
        elif code != 0:
            outcome, row = "failed", "Failed - see the messages"
            if self.writing and os.path.exists(self.writing):  # a broken file must not pass for a ProfMute Edition later
                os.remove(self.writing)
                self.write(f"\nRemoved the unfinished output file:\n{self.writing}\n")
        elif self.dry.get():
            outcome, row = "done", f"Preview: {self.found} found"
        elif self.found == 0:
            outcome, row = "done", "Nothing to mute"
        else:
            outcome, row = "done", f"Done: {self.found} muted"
        self.bar.configure(value=1.0 if outcome == "done" else 0)
        listening = job.get("round") == 1
        if listening and outcome == "done":   # the first round of three: listened to, written later
            data = read_review(job["review"])
            job["listened"] = data is not None
            asks = len(open_questions(data)) if data else 0
            row = f"Listened: {asks} question(s)" if asks else "Listened: no questions"
            if self.fc and job["listened"]:
                self.seed_familycut(job)                # FamilyCut's word swaps, before the questions
        else:
            self.results[outcome] += 1
        if outcome == "done" and not listening and not self.dry.get():   # a ProfMute Edition was written
            self.view.refresh(job["movie"])
            if not self.fc:
                forget_waiting([job["movie"]])
        if batch and not listening and outcome == "done":
            self.tell("each", f"Done: {job['title']}", row + ".", tags=("white_check_mark",))
        elif batch and outcome == "failed":
            self.tell("each", f"Failed: {job['title']}", "See the messages in ProfMute.", notify.HIGH, ("x",))
        if batch:
            self.mark(job["movie"], row)
            if self.jobs and not self.cancelled:
                return self.next_job()
            for waiting in self.jobs:
                self.mark(waiting["movie"], "Not run")
        if listening and not self.cancelled and self.later and (batch or outcome == "done"):   # on to the questions
            self.jobs, self.job = [], None
            return self.start_review()
        if batch:
            return self.batch_done()
        self.status.set({"cancelled": "Cancelled.", "stopped": "Stopped.", "done": "Done.",
                         "failed": "Something went wrong - see the messages below."}[outcome])
        self.jobs, self.job = [], None
        self.set_running(False)
        if outcome in ("done", "failed") and self.shutdown.get() and not self.fc:
            self.shut_down_now("ProfMute is done.")
        threading.Thread(target=self.fetch_models, daemon=True).start()   # a model may have been downloaded just now

    def batch_done(self):
        if self.queued and not self.cancelled:          # movies added once the run was past listening: now
            jobs, self.queued = self.queued, []
            self.write(f"\n===== The {len(jobs)} movie(s) added during the run =====\n")
            self.later = None
            if self.wants_rounds():
                self.in_rounds(jobs)
            return self.run_jobs(jobs, fresh=False)
        self.drop_queued()
        r = self.results
        summary = f"{r['done']} done, {r['failed']} failed, {r['skipped']} skipped" + \
                  (f", {r['stopped']} stopped" if r["stopped"] else "") + \
                  (f", {len(self.jobs)} not run" if self.jobs else "")
        self.status.set(("Cancelled: " if self.cancelled else "Finished: ") + summary + ".")
        self.write(f"\n===== {self.status.get()} =====\n")
        if not self.cancelled and not self.fc:
            self.tell("done", "ProfMute is done", summary[0].upper() + summary[1:] + ".",
                      notify.HIGH if r["failed"] else notify.NORMAL, ("tada",))
        self.jobs, self.job, self.later = [], None, None
        self.set_running(False)
        if not self.cancelled and not self.fc and self.shutdown.get():
            self.shut_down_now("ProfMute's run is done.")
        threading.Thread(target=self.fetch_models, daemon=True).start()   # a model may have been downloaded just now

    def remind_waiting(self):
        """At the start: the movies left waiting for you when ProfMute last shut the PC down (Shut down the PC...)."""
        data = read_waiting()
        movies = [m for m in (data or {}).get("movies", []) if os.path.isfile(m.get("movie", ""))]
        if not movies:
            return forget_waiting()
        names = "\n".join(f"    {m['title']}" for m in movies[:12]) + ("\n    ..." if len(movies) > 12 else "")
        answer = libraryview.ask_reminder(self.root, "ProfMute", (
            f"When ProfMute shut the PC down ({data.get('when', 'last time')}), "
            + ("this movie was" if len(movies) == 1 else f"these {len(movies)} movies were")
            + f" waiting for you:\n\n{names}\n\n"
            + ("It was listened to and its analysis saved. Carry on now starts it again: it is not listened to "
               if len(movies) == 1 else
               "Each was listened to and its analysis saved. Carry on now starts them again: they are not listened to ")
            + "again, only the questions not answered yet are asked, then the transcripts, and then the ProfMute "
            + ("Edition is written" if len(movies) == 1 else "Editions are written") + ".\n\n"
            "Don't remind me only drops this reminder: nothing saved is deleted, and picking the same "
            + ("movie" if len(movies) == 1 else "movies") + " and pressing Start carries on just the same."),
            dress=self.title_bar)
        if answer == "forget":
            forget_waiting()
        elif answer == "now":
            self.start_picked([(Path(m["movie"]), m.get("srt") or "", Path(m["root"]) if m.get("root") else None)
                               for m in movies])

    def set_running(self, running):
        self.running = running
        for w in self.inputs:
            w.configure(state="disabled" if running else "readonly" if w in (self.model_box, self.voice_box) else "normal")
        if not running and not self.separate.get():
            self.voice_box.configure(state="disabled")
            self.speak_box.configure(state="disabled")
        if not running:
            self.dry_changed()
            self.show_log_box()
        self.cancel_btn.configure(state="normal" if running else "disabled")
        if self.fc:
            self.start_btn.configure(state="disabled" if running else "normal")
            self.familycut_lock()
        else:
            self.selection_changed()

    def cancel(self):
        """Stop the running job (under the queue, as in FamilyCut and SubSync): during the questions or the
        transcripts, those; otherwise the movie being worked on (the run goes on with the next) or the whole run."""
        if self.reviewing or self.transcript_win:
            if libraryview.ask_stop(self.root, "ProfMute", "Stop the questions and transcripts? Your answers so far "
                                    "are saved: start the same movies again to carry on.", dress=self.title_bar):
                self.stop_review()
            return
        if self.proc:
            waiting = len(self.jobs) + len(self.queued or [])
            what = libraryview.ask_stop(
                self.root, "ProfMute", f"Stop {self.job['title']}? A ProfMute Edition that was only half written is "
                "deleted; one being written again stays as it was. Your original movie is never touched.", waiting, dress=self.title_bar)
            if not what or not self.proc:
                return
            if what == "all" or not waiting:
                self.cancelled = True
            else:
                self.skip_job = True
            self.status.set("Stopping...")
            self.kill_run()

    def kill_run(self):
        """End the script now; /T also stops the ffmpeg that profmute.py may have started."""
        if self.proc:
            subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"],
                           capture_output=True, creationflags=NO_WINDOW)

    def close(self):
        if self.proc:
            if not messagebox.askyesno("ProfMute", "A movie is still being processed.\n\nStop it and close?"):
                return
            self.cancelled = True
            self.kill_run()
            self.proc.wait()
            if self.writing and os.path.exists(self.writing):
                os.remove(self.writing)
        self.close_ask()
        self.remember_layout()
        self.root.destroy()

    def remember_layout(self):
        """The window's size and place, the divider and the list's own window, for the next start."""
        zoomed = self.root.state() == "zoomed"
        layout = dict(zoomed=zoomed, split=self.split.sashpos(0))   # ("divider" before the queue list came)
        if self.root.state() == "normal":
            layout["window"] = self.root.geometry()
        save_settings(**layout)

    def restore_layout(self):
        s = load_settings()
        if fits_screen(self.root, s.get("window")):
            self.root.geometry(s["window"])
        if s.get("zoomed"):
            self.root.state("zoomed")
        if isinstance(s.get("split"), int):
            self.root.update()   # the window at its full size first, or the divider is fitted into a smaller one
            self.split.sashpos(0, s["split"])
            self.keep_divider()


def main():
    try:  # crisp text on high-DPI screens, and our own taskbar button instead of Python's
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ProfMute")
        # held while ProfMute is open: its installer and uninstaller (AppMutex) ask to close it first
        _running_mark = ctypes.windll.kernel32.CreateMutexW(None, False, "SevynTech.ProfMute")
    except Exception:
        pass
    familycut = None   # profmute_gui.py --familycut <request.json>: opened by FamilyCut (App.enter_familycut)
    if len(sys.argv) == 3 and sys.argv[1] == "--familycut":
        familycut = load_familycut(sys.argv[2])
    root = tk.Tk()
    root.title(f"ProfMute {profmute.__version__}")
    fs.fit(root, 1360, 880, 900, 560)
    if ICON.is_file():
        root.iconbitmap(default=str(ICON))
    app = App(root, familycut)
    app.pack(fill="both", expand=True)
    app.restore_layout()
    if not familycut:
        root.after(400, app.remind_waiting)
    root.mainloop()
    sys.exit(app.exit_code)


if __name__ == "__main__":
    main()
