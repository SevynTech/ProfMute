# Changelog

## 2.0.5 - 2026-12-30

- **Editions that would not play on some devices.** In a ProfMute Edition with subtitle tracks inside, the sound was
  stored in the file minutes away from the picture it goes with. Most players cope, but a device that has Plex convert
  the video as it plays (a browser, for example) stalled after a few seconds. Now each moment's sound is stored beside
  its picture, as in the movie. An edition made before keeps the problem until it is made again.
- **A copied edition (nothing to mute) could show foreign subtitles by itself**: its first subtitle track, say the
  Czech one, was marked as the default. Now every track keeps the flags it has in the movie.

## 2.0.4 - 2026-12-30

- **Speaking a clean word needs far less memory**, so it no longer crashes so easily with other programs open. Loading
  the model that says the words took about 16 GB on top of the rest, for a model of 4 GB; now it takes about 6, and 6
  seconds instead of half a minute. The model itself is the same, bit for bit.
- **Double-click a movie in the queue to see its own messages**, and why it failed, in a window of its own. It follows
  a job that is still running, and remembers its size and place.
- **The messages stay where you scroll them.** Scrolled up to read something, they no longer jump back to the bottom
  with every new line; scroll back down and they follow again.
- **A crash says so.** With the PC short of memory, a job could end without a word about why.
  Now the queue and the messages say that it crashed, how little memory was free, and where it was.

## 2.0.3 - 2026-12-26

- **FamilyCut check**, for a movie you know has no scenes to cut but that may still have talk about sex or sexual
  orientation. Tick it in the main window, and after listening a local AI reads what was heard, and the subtitles when
  there are any, and points out those lines. The transcript opens with them highlighted: mute a whole line, mute a word
  of it, or leave it in. Nothing is muted by itself. It asks the same questions as FamilyCut's scan, and
  **Settings > What to flag** has the same two choices.
- **With the check on, the result is called a FamilyCut Edition** instead of a ProfMute Edition, because talk about sex
  was checked too, not only the swearing. The pictures are not checked. If the check fails on a movie, no edition of it
  is written. A FamilyCut Edition that FamilyCut made is never replaced without asking you, because it may have scenes
  cut out of it.
- **An accurate subtitle file matters a lot for this check.** By hearing alone it misses far more (in one test movie 24
  of 63 lines, against 4 with the subtitles). Before it starts, ProfMute tells you which movies have no English
  subtitles, and you can add them, leave those movies out, or check them anyway.
- **The clean subtitles still make sense.** Each swear is replaced by a clean word instead of only being deleted ("Where
  the hell did it go?" -> "Where the heck did it go?", where it was "Where the did it go?"), as the forced subtitles
  already were. Only the subtitles change: in the sound the word is muted as before. The word comes from your word list's
  `[replacements]`, else Gemma's choice when it is on your PC, else a plain word; the log lists them.
- **The Show filter works for TV shows too.** It was greyed out there. Now it lists only the shows and seasons with an episode that fits, with only those episodes in them, and picking a show or a season picks only those (the first time, it takes a moment to read every episode).
- **When a movie fails, it says why**, in plain words, in the list, the notification and the log: "Failed: the PC ran out
  of memory", for example, with what to do about it. It used to say only "Failed - see the messages", and the reason
  (when there was one) was lost among them.
- **What was heard is kept when writing fails.** Made again, the movie is only written, not listened to again.
- **No more missing episodes in the clean library.** An episode (or movie) with nothing to mute got no edition, so it
  was not there when you watched the show from the clean library. Now it is copied as an edition with nothing changed
  (minutes: nothing is encoded again), with its clean subtitles next to it, and the list says "Copied: nothing to
  mute". The new box **Make an edition even when nothing needs changing** (on by default) turns it off.
- **Only clean the subtitles**: the new name of "Leave it" in the question about a word the subtitles have but ProfMute
  did not hear. It does what it always did: the sound stays as it is, and the word is taken out of the clean subtitles.
- A movie ProfMute has listened to before is checked without listening to it again.

## 2.0.2 - 2026-12-15

- **The movie's own subtitle tracks.** A ProfMute Edition kept the English subtitle tracks inside the movie as they
  were, so with those subtitles on, the words still showed. They are now left out of the edition (and tracks that say
  no language, which are nearly always English); the cleaned `.en.srt` next to the edition is its English subtitles.
  Forced English subtitles (the lines shown for scenes in another language) are kept when they are text, with each
  swear replaced by a clean word so the line still makes sense ("Get the hell out" -> "Get the heck out"): your word
  list's `[replacements]`, else Gemma's choice when it is on your PC, else a plain word; the log lists them. Forced
  subtitles that are pictures cannot be changed and are left out. Tracks in other languages are copied as before. (Reported on FamilyCut's GitHub,
  [issue #2](https://github.com/SevynTech/FamilyCut/issues/2).)
- **For FamilyCut:** when FamilyCut makes an edition where nothing is cut, the cleaned subtitles are now written next
  to that edition; they stayed in FamilyCut's work folder.
- **Review... for FamilyCut's movies**, in ProfMute's window for FamilyCut, in the same place as on its own: what was
  muted in the movie's FamilyCut Edition, with why, to hear there or in the original.
- **Bigger Windows text and small screens.** With Windows' Scale at 125 % or more, or on a laptop screen, the right
  side of the window was cut off (the queue could be gone entirely). Now it grows with the text, its buttons wrap, and
  it scrolls when the window is too short. Each window opens no bigger than the screen it is on, and Settings keeps
  Close in view.
- The question windows open over the window they come from, on its screen. They could open on another screen when
  ProfMute was on a screen to the left of the main one.
- Comes with SubSync 1.0.2.

## 2.0.1 - 2026-12-12

A security update. Thank you to MrLeavingCursed on Reddit, who looked through the code and pointed
out that downloads were not checked; all three programs were then gone through.

- **Every AI file is checked before it is used.** Each download is fixed to one exact version, over
  https only, and its SHA-256 checksum must match the one in the program (`downloads.py`); a file
  that does not match is deleted and not used. What is already on your PC is checked once and not
  downloaded again.
- **llama.cpp's zip files** are checked before they are opened, and only the files on ProfMute's own
  list are taken out of them, each one checked as well.
- **Models you add yourself** (`models.txt`, `voice-models.txt`) still work. They cannot be checked,
  and ProfMute says so when it uses one. A voice model's addresses must start with `https`.
- **The Plex token and the ntfy login are saved encrypted**, by Windows itself, for your Windows
  account only. They were in plain text in the settings file before; what you had saved is encrypted
  when you update, and you don't have to type anything in again.
- **The Plex token and the ntfy login** never leave the server you typed in: an answer that sends on
  to another address is refused, with a message that says which address.
- The local AI server ProfMute starts while it works now needs a key that is made new each time, so
  no other program or web page on the PC can use it.
- Programs such as ffmpeg are only started from where they are installed, never from the folder a
  movie is in, and the sister programs are only looked for where their installers put them or next
  to this program's folder.
- **Uninstalling with "Remove everything"** removes only ProfMute's own files. Before, it removed
  the whole folder ProfMute was installed in, with anything else you had put there.
- A voice model's settings file is read as plain values only.
- PyAV, the library that reads the sound, is updated to 19.0.2 (19.0.1 was withdrawn by its makers
  for a memory error), filelock to 4.5.1 and certifi to 2026.11.20.
- Comes with SubSync 1.0.1. The README now lists everything ProfMute connects to.

## 2.0.0 - 2026-12-12

The biggest update yet: a main window with your Plex libraries, a queue, FamilyCut support, SubSync, a
review screen for the choices in every ProfMute Edition, and editions written again without listening.

### Added

- **SubSync comes with ProfMute.** SubSync, the suite's new subtitle syncer, fixes a subtitle file
  that is early, late, or made for another cut of the movie. Right after Whisper has listened,
  ProfMute hands it the words Whisper heard (nothing is listened to twice), so the double-check lines
  up line by line and the clean subtitles come out in step. **Put the subtitles in step first
  (SubSync)** in Settings, on to start with; only for a subtitle file next to the movie, and not for
  FamilyCut's runs (FamilyCut puts the subtitles in step when it scans). The installer installs
  SubSync when it is missing (with a desktop shortcut unless you untick it), and the uninstaller
  offers to remove it if ProfMute installed it. A **SubSync** column in the list shows what SubSync
  last made of each movie's subtitles ("In sync", "Fixed", ...), whoever ran it.

- **A new main window: your movies and TV shows.** ProfMute now opens on a list of your Plex movie
  and TV libraries (set in **Plex libraries...**), the same list FamilyCut has: **Movies** or **TV
  shows**, **Find**, and **Show** to see only the movies with or without a ProfMute Edition, or with
  a FamilyCut Edition. Pick one movie or many (Ctrl, Shift, Ctrl+A; a show or a season counts as
  all its episodes) and press **Make the ProfMute Edition**. **Status** shows how each movie's run
  went and **Subtitles** which subtitles it will use (**Set subtitle...** to choose one by hand).
  Movies from elsewhere are added with **Add files...** and **Add folder...** and stay at the top of
  the list.
- **ProfMute and FamilyCut see each other's work.** Two columns show the day each movie's ProfMute
  Edition and FamilyCut Edition were made, found in the same folders by both programs, so
  FamilyCut's list shows your ProfMute Editions too.
- **Plex sees new ProfMute Editions at once.** In **Plex libraries...** you can now give your Plex
  server's address and token (with a **Test** button). After each ProfMute Edition, ProfMute asks
  Plex to scan just that edition's folder, so it shows up within seconds instead of at the next
  library scan (Plex often misses new files on a network drive). Only your own server is contacted,
  and the token is never shown in the log. If Plex can't be reached, the edition is still made.
- **Works with FamilyCut.** FamilyCut (the scene cutter) can open ProfMute's window for one movie
  or several (`profmute_gui.py --familycut <request>`) with every setting as usual. Press Start and
  ProfMute listens to each, asks about the words it is not sure of (all together) and shows each
  transcript, with FamilyCut's own word swaps already in it; then, instead of writing a ProfMute
  Edition, it hands each movie's analysis back to FamilyCut as soon as its transcript is checked, and
  FamilyCut writes the sound into its FamilyCut Edition.
- **Add to a run that is going.** While ProfMute is working, the button reads **Add to this run**:
  pick the movie you forgot and press it. It joins the run while the movies are still being listened
  to, or runs right after it once the questions have started.
- **A queue list**, as FamilyCut has: every movie in the run and how far it is, and **Remove** to take
  out movies that have not started yet.
- **Notifications on your phone** through ntfy (ntfy.sh or your own server; **Settings... >
  Notifications**): when ProfMute is waiting for your answers or a transcript, when each movie is done
  or fails, and when a run is done. Off until you fill in a topic.
- **Deleted editions are noticed.** The list looks for editions again when you switch back to
  ProfMute's window or press F5, so it shows what is really there after you delete some.
- `--keep-review`: with `--from-review`, keep the saved analysis after writing.
- `--sound-only`: write only the cleaned audio track, lossless (FLAC), instead of a ProfMute Edition.

### Changed

- **"Clean copies" are now called ProfMute Editions** everywhere in ProfMute, and the clean
  libraries are the **movie editions** and **TV editions** libraries. Nothing changes on disk: the
  files are named `{edition-ProfMute}` as before.
- The One movie and Batch tabs are replaced by the list. The options for a run (skip existing
  editions, ask about conflicts and unresolved words, listen first, review the transcript, preview)
  are next to it; everything else (word list, models, padding, how words are muted, Plex libraries,
  output folder, logs, dark mode) is in **Settings...**. "Ask me about conflicts" now applies to a
  single movie too.
- The installer and uninstaller ask you to close ProfMute first, so no file is in use while they
  work.
- **Stop the running job** is under the queue, next to Remove, as in FamilyCut and SubSync (it was Cancel,
  beside Start). It asks whether to stop just the movie being worked on (the run goes on with the next) or the
  whole run; during the questions and transcripts it asks before stopping them.
- **A progress bar** above the queue, as in FamilyCut and SubSync: how far the movie being worked on is
  (its four steps and the progress inside each), then how many questions and transcripts are done.
- **Review your choices** in a ProfMute Edition already made (**Review...**, or double-click the movie), as in
  FamilyCut's review screen: every word muted, said differently or left in, with why, and each spot to hear in the
  ProfMute Edition or the original. Read from the edition's log, so older editions can be reviewed too.
- **Change and write again**: ProfMute keeps what it heard with each ProfMute Edition, so the review screen can open
  the transcript as the edition has it; change words, and the edition is written again in minutes without listening.
  Making an edition again from the list does not listen again either, and keeps your answers (unless the movie file
  or the listening settings changed). A saved analysis now also checks the movie file has not changed.
- **Forget what it heard...**, under the Start button, as FamilyCut's Forget the scan: the picked movies' saved
  analyses and answers are deleted, so making the edition again listens again and asks again. The movies and their
  editions are not touched.
- **NVIDIA's libraries are stored once** when ProfMute and SubSync are both installed: the files that are the same in both (about 2 GB) become one file with two names (hard links), so either program can still be uninstalled on its own.
- **Shut down the PC when the queue is done**, under the queue, as in FamilyCut and SubSync. It shuts down once
  everything that does not need you is done: after listening, when questions or transcripts are waiting, or when the
  run is done. Every analysis is saved, and at the next start ProfMute reminds you of the movies waiting for you
  (**Carry on now**, **Remind me next time**, **Don't remind me**); nothing is lost if you skip it. For FamilyCut's
  movies, ProfMute closes and FamilyCut shuts the PC down after its own queue. The box explains it all when the
  mouse rests on it.
- **A ProfMute Edition is put in place only once it is complete.** It is written beside it as
  `<edition>.mkv.part` first, so stopping (or a failure) while one is written again, by Change and write again or
  by making it again, leaves the edition you had as it was; before, it was deleted with the unfinished file.

## 1.7.0 - 2026-12-08

### Added

- **Plex libraries:** a new **Plex libraries...** button (next to Dark mode) where you set your
  movie library, the library for clean movies, your TV library and the library for clean TV shows.
  ProfMute remembers them, and every clean copy then goes to the right clean library by itself:
  - a movie into its own folder: `Clean Movies\Iron Man (2008)\Iron Man (2008) {edition-ProfMute}.mkv`;
  - an episode into its show's folder and season folder:
    `Clean TV Shows\1883 {edition-ProfMute}\Season 1\1883 S01E01 1883.mkv`.
  Anything in your TV library is an episode and anything in your movie library a movie; a file from
  anywhere else is an episode when its name has an episode number (`S01E02`, `1x02`). An output
  folder chosen for a batch still wins. No more clean copies landing next to the original when you
  forget to choose the output folder.

### Changed

- **Clean TV episodes are a Plex show edition** instead of `<episode>.clean.mkv`: they keep their own
  name and go in `<show> {edition-ProfMute}\Season N\` (in the clean TV library, else next to the
  show's own folder). Plex keeps editions for whole shows, set on the show's folder, not for single
  episodes. Plex says TV show editions need Plex Pass and Plex Media Server 1.43.3 or newer. An
  episode with no show folder, or a batch writing everything into one output folder, still gets
  `<episode>.clean.mkv`.
- A batch no longer picks up clean copies as movies to clean when they are in a clean library or in a
  folder tagged `{edition-ProfMute}`, so you can add your whole Plex folder.
- "Skip movies that already have a clean copy" looks in every place a clean copy may be (the clean
  library, next to the original, the names used before).

## 1.6.0 - 2026-12-08

### Changed

- **Clean copies of movies are now Plex editions:** `Iron Man (2008) {edition-ProfMute}.mkv`
  instead of `Iron Man (2008).clean.mkv`, and the subtitles `Iron Man (2008) {edition-ProfMute}.en.srt`.
  Plex used to take the clean copy for a second copy of the same movie, so a movie you were
  watching showed up twice in Continue Watching. With the tag, Plex lists the clean copy as an
  edition of the movie with its own watch progress. Checked on a Plex server: the renamed copy shows
  up as a movie of its own.
  - A movie that already has an edition keeps it: `{edition-Extended}` becomes
    `{edition-Extended ProfMute}` (Plex reads only one tag).
  - TV episodes (a name with `S01E02` or `1x02` in it) keep `<episode>.clean.mkv`: Plex has no
    editions for single episodes.
  - "Skip movies that already have a clean copy" recognises both the new name and the old one.
  - Copies you made earlier keep their old names. To change them, rename the `.mkv` and its
    `.en.srt` the same way. Plex then sees a new movie, so that copy's watch progress starts again.

### Fixed

- **Calm clean words with s-sounds were muted as "shouted"** ("spouse", "crap"). With "Speak a
  clean word", a new word with no measurable pitch counted as a yell whenever its loudest moment
  was above -18 dB, and words full of s-sounds have little pitch and loud peaks. Now a pitchless
  word counts as a yell only when it is clearly louder (6 dB) than the actor's own voice in the
  same line; the high-pitch check is unchanged. Checked by ear on 23 tries from four movies: the
  old limit muted 8 tries that sounded right and caught no bad one the pitch check missed; the
  new one muted none of them. In Eternals, "So excuse me for not giving a crap" is now spoken
  instead of muted. The log shows the new measurement ("no pitch, +2 dB against the actor").
  Short screamed lines ("Get [...]!") remain the weak spot: some tries that sound wrong still pass.
- **A drop-out right after a spoken clean word** ("not giving a crap ... about"). When the new word
  was much shorter than the swear it replaced, it could only be slowed down a little, and the rest
  of its slot held the music and effects alone; with no music there, that was a short hole in the
  sound. Now the new word takes in a little more of the re-spoken sentence around it (its run-in
  and run-out, in the same voice) and fills the slot.
- **Spoken clean words could be louder than the actor's own word** (3 to 5.5 dB louder in the
  tries measured), and stood out of a quiet line. The new word was matched to the loudness of the
  rest of the sentence, but the speaking AI often stresses the new word more than the actor did.
  Now it is made as loud as the actor's own word, at most 6 dB away from the sentence-wide level.

## 1.5.2 - 2026-10-19

### Fixed

- **A swear inside a hyphenated word stayed in the clean subtitles** ("He ran his fat-ass mouth").
  Whisper hears such a word as its parts ("fat", "-ass") and muted the swear, but the subtitles
  read "fat-ass" as one word that is not on the list. Now the subtitles split it the same way, so
  they lose or swap only what the sound does: "He ran his fat mouth", or with "Speak a clean word",
  "He ran his fat-butt mouth". Such a word is also no longer asked about as a conflict (heard by
  Whisper, "not in the subtitles"). A word on the list as a whole ("fucked-up", "dumb-ass") is still
  removed whole, and ordinary hyphenated words ("well-known") and bleeped spellings ("f**k-ing")
  are left alone. Checked on 1,487 subtitle files: 747 lines lose a swear they used to keep, and no
  other line changes.
- "Cock-a-doodle-doo" is no longer muted, in the sound or in the subtitles.

## 1.5.1 - 2026-10-19

### Added

- **Say another word in place of any word.** With "Speak a clean word", right-click any word in the
  transcript that is not muted ("Oh, God." becomes "Oh, gosh."), or drag across several words and
  right-click them, and type what is said in their place. Before, right-click worked only on the
  swears the AI had chosen a word for; a word you muted yourself was only muted. Your word shows in
  purple and goes through the same checks as the AI's: a shout, or a word that does not come out
  clearly, is muted instead. Click it to undo; right-click it to change it, to just mute it, or to
  leave the words as they were. The log lists it under `TRANSCRIPT` and `SPOKEN` ("your word"), and
  the clean subtitles show it where they have the same words. Without "Speak a clean word",
  right-clicking a word says how to turn it on, instead of doing nothing.

## 1.5.0 - 2026-10-19

### Added

- **Review the transcript before writing.** A new option, off by default: "Let me review the
  transcript before writing". After the listening and your answers, a window shows the movie's
  whole dialogue as the clean copy will have it, with every muted word masked (`f*****`), so a
  swear you can still read was missed. Click any word to mute it, drag across several and press
  **Mute selected** for a phrase, or click a muted word to keep it in this movie. Search the whole
  transcript (muted words only when you tick "Include muted words"), and click a time to hear the
  line. The clean copy and the clean subtitles follow your
  changes, and the log lists them under `TRANSCRIPT`. In a batch the transcripts come after the
  questions, so the batch still runs unattended before and after.
- **Choose the spoken words yourself.** With "Speak a clean word", the transcript shows the clean
  word that will be said in place of each swear, in purple. Right-click one to type your own word,
  to just mute that spot, or to go back to the AI's word. The clean copy is written with exactly
  those words (the log marks yours "your word"). Your words go through the same checks as the AI's:
  a shout, or a word that does not come out clearly, is muted instead.

### Changed

- With "Speak a clean word", when a movie is listened to first and written later (the transcript
  review, or a batch's three rounds), the AI chooses the clean words while listening, so you can see
  them; the writing then uses them without asking the AI again.
- The check that the spoken clean word was really said ignores spaces, hyphens and small spelling
  differences ("fiddle sticks" for "fiddlesticks"), so an unusual word is not muted for nothing. The
  check that no swear is left is as strict as before.
- "Butt sex" (and "buttsex") is in the word list. An existing `words.txt` is not changed.

## 1.4.1 - 2026-10-18

### Added

- **A Back button for the questions.** Answered a conflict or an unresolved word with the wrong
  button? **Back** returns to the question before, showing what you answered, so you can answer
  it again. It works through the conflicts and the unresolved words alike, during a movie and in
  a batch's question round. A movie's answers now count once its last question is answered, so
  any of them can still be changed until then.

### Changed

- **More sexual words in the word list:** cum (cums, cumming, cummed, cumshot), jizz, cuck (cucks,
  cucked, cucking, cuckold), tits, titties, titty, handjob, rimjob, boner, dildo, hard-on and
  deepthroat, and the phrases hand job, rim job, jerk off, jack off and deep throat (with their
  -s, -ed and -ing forms). Written so innocent words stay alone: cumulative, cumin, cucumber,
  cuckoo, title, "too hard on him" and "summa cum laude" are not muted. An existing `words.txt` is
  not changed: add the ones you want under `[words]` and `[phrases]` yourself, or delete
  `words.txt` (ProfMute then writes the new default list).
- The README has a new section, **Use good subtitles**: why an accurate subtitle file matters,
  how machine-made subtitles cause a flood of conflicts, where to get good ones and what to do
  with a poor one. The subtitle file's mouse-over in the window says so too.

## 1.4.0 - 2026-10-17

### Added

- **A batch you can start and walk away from.** With the new option "Listen to every movie first,
  then ask me everything at once" (on by default), a batch runs in three rounds:
  1. every movie is listened to and checked, without asking anything;
  2. all the questions about all the movies come together, each with its movie's name, its number
     among all of them and the Play buttons;
  3. every clean copy is written with your answers, without asking anything.

  Start a big batch at night, answer the questions in the morning, and the writing runs while
  you are away. Each answer is saved as you give it: stop during the questions, start the same
  batch again later, and only the unanswered questions come back, without listening again.
- On the command line: `--review-file` (listen and save the questions, write nothing) and
  `--from-review` (write the clean copy with the answers added to that file).
- **Remove everything when uninstalling.** The uninstaller asks, with a box that is unticked
  unless you tick it, whether to also remove your word list, model lists, settings and logs, and
  the Whisper models ProfMute downloaded into your user folder.

### Changed

- "Pause and ask me about conflicts" is now "Ask me about conflicts", since with the new option
  the batch no longer pauses for them.

### Fixed

- **Uninstalling deleted your word list.** It is now kept, with the model lists, your settings
  and logs, so installing again picks them up (unless you tick "Remove everything").
- A stretch to mute that lies past the end of the sound (a subtitle line after it, for example)
  no longer stops the clean copy from being written.

## 1.3.1 - 2026-10-16

### Fixed

- **Saving to a network share (a NAS) failed** with "Permission denied" when writing the clean
  copy. The temporary folder made next to the clean copy was locked to its owner, which a NAS
  can turn into "nobody". It is now made with the share's normal permissions. A failed run left
  an empty `.profmute-…` folder that Windows cannot delete; delete it on the NAS itself.
- "He'll" (and "she'd", "we're" and other contractions) is no longer read as a swear: "he'll" was
  taken for "hell" and muted.
- When ffmpeg fails, the messages show its reason only, not its long list of build options.

## 1.3.0 - 2026-10-15

### Added

- **Speak a clean word in the actor's voice (experimental).** A new option, off by default: instead of a gap, a
  swear in normal speech is replaced by a clean word said in the actor's own voice, inside their own
  sentence ("get the heck out of my bar"). An AI model (Gemma 4 12B) picks a plain word that fits
  the sentence, another (dots.tts) says it, Whisper checks it (up to three tries), and the new word
  is cut in exactly where the swear was, over the music and effects. A word that comes out yelled
  is tried again calmer, and muted if it still yells. The clean subtitles say the spoken word
  ("Heck no."). Anything that fails the check stays muted; the log's new `SPOKEN` part says what
  happened to each sentence. Needs an NVIDIA graphics card; the models (about 14 GB) download on
  first use. On the command line: `--speak`.
- **`[replacements]` in the word list:** `swear = clean word` lines choose the spoken word yourself;
  they always win over the AI's choice.
- The README lists every AI model ProfMute uses, what it does, its size and licence.
- **Batch: pick from a whole library.** **Add folder...** now shows the folder as a tree of its
  folders and movies, with a box on each row. Tick single movies or episodes, or tick a folder to
  take a whole show or season; a partly ticked folder shows a partly filled box. New buttons
  **Tick all** and **Untick all**, and Space ticks the selected rows. Only ticked movies are
  cleaned. Works on network shares, so you can point it at the media folders of a Plex, Jellyfin
  or Emby server.
- **More room for the list.** A taller window now makes the batch list taller. The divider above
  the messages can be dragged. **Pop out list** opens the list in a window of its own, to maximise
  or move to another screen; closing it puts the list back. The window size, the divider and
  the list's own window are remembered.

### Changed

- "Give each movie its own folder in the output folder" is now "Keep the folder layout in the
  output folder". The clean copies keep the folders they were in below the added folder, as in
  `Output\Show\Season 01\Episode.clean.mkv`. A movie without a folder of its own still gets one
  named after it.
- Movies added with **Add files...** start ticked; folders start with nothing ticked.
- New defaults: "Confirm each word with a second listen", "Let me hear and decide unresolved
  words" and "Keep the folder layout in the output folder" are now on. A choice you made yourself
  before is kept.
- The word list has "blowjob" and "blow job" in it. An existing `words.txt` is not changed; add
  `blowjob*` under `[words]` and `blow job*` under `[phrases]` to have them.
- The README explains how to add Whisper models and voice models.
- The first-time library download is about 4.7 GB (was 4.5 GB), for the speaking libraries.

### Fixed

- Subtitles made for a release that starts differently are lined up again when they are up to two
  minutes out (was 30 seconds); before, they were ignored. Saving Private Ryan's common subtitle
  file, for example, runs 40 seconds late.
- Subtitle lines that the line-up moves to before the start of the movie are dropped, instead of
  showing up in the log with a nonsense time.

## 1.2.0 - 2026-10-14

### Added

- **The music keeps playing under a muted word.** Before, a mute silenced the whole sound track.
  Now, by default, only the voice is taken out:
  - **Dialogue channel.** In 5.1 and 7.1 movies only the centre (dialogue) channel is changed;
    the other speakers keep playing. Checkbox "Mute only the dialogue channel in surround movies";
    on the command line `--all-channels` turns it off.
  - **Front left/right check.** Whisper also listens to the front left and right speakers around
    each muted word, and where it hears the word there too, those speakers are changed as well.
    Checkbox "Check the front left/right speakers too"; `--no-front-check` turns it off.
  - **AI voice removal.** Around each muted word, an AI model separates the voice from the music
    and effects, and the word is replaced with the music and effects alone. Works for stereo
    movies too. Checkbox "Remove only the voice with AI (keeps music)"; `--no-separate` turns it
    off. Two models are offered in the new **Voice model** box: Kim MelBand RoFormer (the
    default) and viperx BS RoFormer. Each downloads the first time it is used. The list is in
    the new `voice-models.txt`; `--voice-model` and `--list-voice-models` on the command line.
- **Fades.** Each mute fades out and in over 30 ms instead of switching off and on, so there are
  no clicks. Checkbox "Fade in and out at each mute"; `--no-fade` turns it off.
- The log says how each movie's sound was changed.

### Changed

- The cleaned audio is now written by ProfMute itself rather than by an ffmpeg volume filter. Every
  other stream is copied unchanged, in its original order, with its language, title and default
  flag. While a movie is written, its sound track is kept in a temporary file next to the output,
  up to about 5 GB for a long surround movie.
- The first-time download is larger, about 4.5 GB instead of 2.2 GB, because the voice removal
  needs PyTorch.

## 1.1.0 - 2026-10-12

### Added

- **You can decide unresolved words.** An unresolved word is one the subtitles have but Whisper
  never heard, so ProfMute knows which subtitle line it is in but not exactly when it is said.
  With the new checkbox "Let me hear and decide unresolved words", ProfMute plays a sound and shows
  each one. You can play the line, then mute the whole line, mute only an estimated spot, or leave
  it. The estimated spot is worked out from the words around it that Whisper did hear, and it can
  be played before you choose. On the command line: `--unresolved ask`.
- **Batch: a folder for each movie.** "Give each movie its own folder in the output folder" puts
  every clean copy and its clean subtitles in a folder named after the movie, as in
  `Output\Iron Man\Iron Man.clean.mkv`.
- **Log next to the clean copy.** A new checkbox on both tabs, "Put the log next to the clean
  copy". Untick it to send all logs to the Log folder instead.
- **Mouse-over explanations** for every setting in the window and every button in the pop-ups.

### Changed

- In the window, the log is now saved next to the clean copy by default. Before, it went to the
  `log` folder next to the program; that is still where it goes when the checkbox is unticked, and
  still the default on the command line.
- The `UNRESOLVED` part of the log now says what was decided for each line.
- The batch checkbox "Pause and ask me about conflicts (otherwise three listens decide)" is now
  labelled "Pause and ask me about conflicts"; the rest is in its mouse-over explanation.

## 1.0.0 - 2026-10-11

First release.

- Mutes the words on an editable word list in a copy of the movie; the original is never changed.
- Writes clean subtitles and a log of every muted spot.
- Uses the movie's subtitles to double-check Whisper, re-listening to lines whose words were
  missed, with a filtered copy of the sound as a last try.
- Optional second listens to confirm where each word is.
- Conflicts (a word Whisper heard that the subtitles do not have) are put to you, or decided by
  three listens.
- One movie or a batch; a choice of Whisper models; runs on an NVIDIA graphics card or, slowly,
  on the processor.
- Installer and zip for Windows.
