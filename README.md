# ProfMute

**I could not find a free program that does this locally, on my own PC, so I made one.**

**ProfMute was coded 100% by AI. I did not write any of the code myself.**

ProfMute makes a **ProfMute Edition** of a movie: a copy with the profanity muted or replaced. It listens to
the audio with [Whisper](https://github.com/openai/whisper) speech recognition, finds the words on
your word list, and silences just those moments, or says a clean word in their place in the actor's
own voice. The picture is not re-encoded, and your original file is never changed.

It also writes a copy of the subtitles with the same words removed, and a log of every word it
muted so you can check its work.

Which words count is up to you: the word list is a plain text file you can change (see
[Word list](#word-list)), and every word ProfMute is unsure about can be put to you to hear and decide.

Everything runs on your own PC. Nothing about your movies is sent anywhere. ProfMute goes online to
download the AI models and libraries it runs on, and, only if you choose to set them, to reach your
own Plex server and an ntfy server for notifications (see [What it connects to](#what-it-connects-to)).

![ProfMute's main window: the movie library with its subtitles, SubSync column and editions, the buttons, this run's options and the queue on the right](docs/profmute-main.png)

*The movie in these pictures is a short demo made for them; the titles in the list are made up.*

## The three programs together

ProfMute, FamilyCut and SubSync are made to work together, and each one also works on its own.

| Program | What it does | What it gives you |
|---|---|---|
| **[SubSync](https://github.com/SevynTech/SubSync)** | Puts a movie's subtitles in step with it | The same subtitle file, fixed |
| **ProfMute** | Mutes the swearing, or says a clean word in its place in the actor's own voice | A ProfMute Edition, with clean subtitles |
| **[FamilyCut](https://github.com/SevynTech/FamilyCut)** | Points out the scenes and lines a parent may want to know about, and cuts the ones you choose | A FamilyCut Edition, with the language cleaned by ProfMute |

**How they hand work to each other**

- FamilyCut has SubSync put the subtitles in step before a scan reads them, so the dialogue flags land on the right
  lines.
- FamilyCut's **Clean the language** sends ProfMute one movie or a whole batch. Your answers in ProfMute come back to
  FamilyCut, so each FamilyCut Edition has both your scene choices and the clean language. When you cut nothing,
  it is still a FamilyCut Edition: ProfMute writes it with the picture copied as it is, so it takes minutes.
- ProfMute has SubSync fix the subtitles right after Whisper has listened to the movie, using the words Whisper heard,
  so the movie is not listened to twice.
- Either program's SubSync step can be turned off in its Settings.

A movie through all three: **Scan** in FamilyCut (SubSync first), **Review** the flagged scenes, **Clean the
language** (ProfMute), then **Make** the FamilyCut Edition.

**What they share**

- They look and work the same: the same list of movies and TV shows, the same **Show** filter, and Ctrl+A to pick
  every movie showing.
- The same queue under the list: **Remove** takes out jobs that have not started, and **Stop the running job**
  stops the one running. It asks whether to stop just that job (the queue goes on with the next) or the whole queue.
  Double-click a job to see its own messages and, if it failed, why.
- The same **Shut down the PC when the queue is done** box under the queue. Windows gives two minutes' notice
  (`shutdown -a` stops it). ProfMute shuts down once everything it can do without you is done: if questions or
  transcripts are waiting for you, it saves where it is, and the next time you start ProfMute (or FamilyCut, for
  its movies) it reminds you and offers to carry on. Nothing is lost if you skip the reminder. Rest the mouse on the
  box for the whole story.
- Their lists show each other's work. FamilyCut's and ProfMute's lists both have a column for each program's
  editions, and a **SubSync** column with what SubSync last made of each movie's subtitles, whichever program ran it.
- Settings are typed in once. Until you set its own, FamilyCut uses ProfMute's Plex libraries, Plex server and ntfy
  notifications, and SubSync uses FamilyCut's or ProfMute's libraries and ntfy.
- They take turns on the graphics card: FamilyCut's queue waits while ProfMute is open, and SubSync's Thorough is
  best run when the other two are not busy.

**What installs what**

- FamilyCut's installer also installs ProfMute and SubSync, or updates them if yours are too old.
- ProfMute's installer also installs SubSync.
- SubSync's installer installs only SubSync.
- Each uninstaller offers to remove the programs its installer put on your PC. Those boxes start unticked, so the
  other programs keep working. Your editions and subtitle files are never removed.

ProfMute never needs FamilyCut, and SubSync needs neither of them.

## Its sister program: FamilyCut

ProfMute works on the language. For the rest of a movie there is
[FamilyCut](https://github.com/SevynTech/FamilyCut), made for parents who like to decide what their
children watch: a local AI points out the scenes and lines you may want to know about first (sex
scenes and nudity, for example), you decide what happens to each one, and FamilyCut makes a
**FamilyCut Edition** with your choices applied. It uses ProfMute to clean the language, so its
editions have both. FamilyCut can send ProfMute one movie or a whole batch: ProfMute opens with them
in its queue and works through them in three rounds, as it does on its own (listen to each, then the
questions together, then each transcript).

The two programs look and work the same, use the same Plex libraries, and show each other's work:
every movie in ProfMute's list shows whether it has a ProfMute Edition, a FamilyCut Edition, or
both. FamilyCut's installer installs ProfMute too; ProfMute on its own never needs FamilyCut.

When you cut nothing in FamilyCut but still want the swearing gone, it is still a FamilyCut Edition:
ProfMute writes it for FamilyCut with the picture copied as it is, so it takes minutes.

For a movie you already know has no scenes to cut, ProfMute can look for talk about sex by itself: see
[The FamilyCut check](#the-familycut-check).

## Another sister: SubSync

[SubSync](https://github.com/SevynTech/SubSync) puts a subtitle file back in step with its movie:
subtitles that are early or late, made for another speed of the movie, or made for another cut of it
(an extended edition, a director's cut). It comes with ProfMute and is also a program of its own.

ProfMute uses it right after Whisper has listened to a movie: when the subtitle file next to the
movie is out of step, SubSync fixes the file using the words Whisper just heard, so nothing is
listened to twice. The double-check below then lines up line by line, even for subtitles from
another cut, where a single shift could never fit, and the clean subtitles come out in step too.
**Put the subtitles in step first (SubSync)** in **Settings...** turns it off; it is on to start
with. The **SubSync** column in the list shows which movies SubSync has already done. SubSync
changes the subtitle file itself; whether it keeps the original as `Movie.en.srt.original` is set
in SubSync's own window (off to start with). Subtitles taken from inside the movie file are not
changed.

## What you need

- Windows 10 or 11, 64-bit.
- About 16 GB of free disk space: 7.5 GB of libraries, 3.1 GB for the default speech model, 0.9 GB
  for the voice removal model, and room for the sound track while it is being cleaned (up to 5 GB
  for a long surround movie, removed afterwards). **Speak a clean word** (off by default) needs
  about 14 GB more for its models, downloaded the first time you use it.
- An internet connection for the first run.
- **A graphics card from NVIDIA is strongly recommended.** With one, a two-hour movie takes
  roughly 10 to 15 minutes. Without one ProfMute still works, on the processor, but the default
  model can take hours per movie; pick a smaller model (see [Choosing the Whisper model](#choosing-the-whisper-model)).
  AMD and Intel graphics cards are not used for speed-up.
- [ffmpeg](https://ffmpeg.org). If it is not installed, ProfMute offers to install it for you.

## Install

Both downloads are on the [latest release](https://github.com/SevynTech/ProfMute/releases/latest).

**With the installer (easiest).** Download the `ProfMute-Setup` exe and run it. It installs for
your Windows account only, so it needs no administrator rights. Its last step downloads Python and
the speech recognition and voice removal libraries (about 4.7 GB), which takes a few minutes.
If SubSync is not on your PC yet, the installer installs it too (about 1.5 GB more), with a desktop
shortcut unless you untick it. ProfMute and SubSync are then in the Start menu. To remove it, see
[Uninstalling](#uninstalling).

**From the zip (nothing is installed).** Download the `ProfMute` zip, unzip the `ProfMute`
folder somewhere you can write to, such as `Documents` (not `Program Files`), and double-click
`ProfMute.exe`. The first time, it asks to download the same 4.7 GB into that folder. To remove
it, delete the folder.

Windows may show "Windows protected your PC" because neither file is signed. Choose **More info**,
then **Run anyway**. If you would rather not run an exe at all, unzip the zip, open a terminal in
the ProfMute folder and run `tools\uv.exe run python profmute_gui.py`.

## Using it

ProfMute's window is a list of your movies and TV shows, with what to do on the right and the
messages below. It looks and works like [FamilyCut](https://github.com/SevynTech/FamilyCut)'s.

1. **Settings... > Where files go > Plex libraries...**: tell ProfMute where your Plex movie and TV
   libraries are (see [Plex libraries](#plex-libraries)). The list then shows them: **Movies** or
   **TV shows** at the top, **Find** to look for a title, and **Show** to see only the movies with
   or without a ProfMute Edition, or with a FamilyCut Edition (in TV shows, the episodes).
2. **Pick** a movie, or several (Ctrl or Shift, or Ctrl+A for the whole list). In **TV shows**, picking
   a show or a season picks all its episodes (with **Show** set, only those listed).
3. Check the **Subtitles** column: the subtitles each movie will use, found by themselves (a `.srt`
   next to the movie with the same name, or else the ones inside the movie file). An accurate
   subtitle file makes a big difference: see [Use good subtitles](#use-good-subtitles). **Set
   subtitle...** chooses one by hand for the picked movies; **Find them myself** goes back to the
   ones ProfMute finds. The **SubSync** column says what SubSync last made of those subtitles ("In
   sync", "Fixed", "Out of sync", "Not sure"), whether ProfMute, FamilyCut or SubSync itself ran it;
   it is empty when SubSync has not looked at them, or the file changed since.
4. Press **Make the ProfMute Edition**.

The first run with a model downloads it, which takes a while.

Movies that are not in your Plex libraries (a download, another drive) are added with **Add
files...** or **Add folder...**. They stay at the top of the list; select one and press Delete to
take it off the list (nothing is deleted from your disk).

The list has two columns for the editions: **ProfMute Edition** and **FamilyCut Edition**, with the
day each was made (the day the edition's file was last changed, read from the file itself). ProfMute and
FamilyCut read the same folders, so each one shows what the other has made. **Status** shows how each
movie's run went.

The **Queue** on the right lists every movie in the run and how far it is, and the messages below the
list show what ProfMute is doing. Drag the divider between them to give either more room.

### Several movies at once

The picked movies run one after another. One failing does not stop the rest, and with "Skip movies
that already have a ProfMute Edition" (on by default) an interrupted run can simply be started
again.

**Nothing to mute?** With "Make an edition even when nothing needs changing" (on by default), a movie
or episode with no swearing still gets a ProfMute Edition: a copy of it with nothing changed (a few
minutes, nothing is encoded again), with its clean subtitles next to it. So when you watch a show from
the clean library, no episode is missing. The list says "Copied: nothing to mute". Untick it and
nothing is written for such a movie; the list then says "Nothing to mute".

**Forgot one?** While a run is going, the button reads **Add to this run**: pick more movies and
press it. While the movies are still being listened to, the new ones join them (and their questions
come with the rest); once the questions have started, they run right after this run, in rounds of
their own. Either way the movie shows up in the **Queue**. A movie already in the run is not added
twice. **Remove** takes picked movies out of the run if they have not started yet. **Stop the running
job**, under the queue next to Remove, stops the movie being worked on: just that movie (the run goes
on with the next) or the whole run, which drops the ones still waiting. You are asked which.

**Start it and walk away.** With "Listen to every movie first, then ask me everything at once"
ticked (the default), the movies run in three rounds, so you only need to be there for the middle
one:

1. **Listening.** Every movie is listened to and checked against its subtitles, without asking
   anything. Start a big run at night.
2. **Questions.** All the questions about all the movies (the conflicts and unresolved words you
   chose to be asked about) come one after another, each with its movie's name, its number among
   all of them, and the Play buttons. Answer them in the morning.
3. **Writing.** Every ProfMute Edition is written with your answers, without asking anything: it
   runs while you are at work.

Each answer is saved as you give it. If you press **Stop the running job** or close ProfMute during the
questions, pick the same movies and start again later: the movies are not listened to again, and
only the questions you have not answered come back. The saved analyses are kept in a `review` folder
next to ProfMute; one kept with its ProfMute Edition stays as long as the edition is there (see
[Reviewing your choices](#reviewing-your-choices)), and ones never used are removed after a month.

**Shut down the PC when the queue is done** (under the queue) fits this: tick it, start a big run
at night, and once every movie has been listened to the PC shuts down instead of waiting for your
answers (Windows gives two minutes' notice; `shutdown -a` stops it). If nothing needs you (no
questions, no transcripts), the ProfMute Editions are written first. The next time you start
ProfMute, it reminds you of the movies waiting for you: **Carry on now** starts them again
(not listened to again; only the questions come, then the transcripts, then the writing), **Remind
me next time**, or **Don't remind me** (only the reminder goes; pick the same movies and press
Start whenever you like). For FamilyCut's movies, ProfMute closes instead and FamilyCut shuts the PC
down after its own queue, and reminds you at its next start.

Unticked, each movie is listened to, asked about and written before the next one starts, so the
run waits for you at every movie with questions (and a question keeps the PC on, even with Shut
down the PC ticked).

### Reviewing your choices

Pick a movie that has a ProfMute Edition and press **Review...** next to the Start button (or
double-click the movie), as in FamilyCut's review screen. Every word that was muted, or said
differently with **Speak a clean word**, and every one left in, is listed with its time and why:
on your word list, found on a second listen, your answer to a question, your change in the
transcript. Pick a spot and press **Hear it in the ProfMute Edition** (or Space, or double-click)
to check how it turned out, or **Hear the original** for the same moment in your movie. **Show**
narrows the list to what was left in, what was said differently, or your own choices. It is read
from the edition's log, so it works for every ProfMute Edition that still has its log, the ones
made before this version too.

For a movie FamilyCut sent, **Review...** is in ProfMute's window for FamilyCut, in the same place:
it shows what was muted in the movie's FamilyCut Edition, and **Hear it in the FamilyCut Edition**
plays each spot there (a spot in a scene that was cut out is marked, and only the original has
it). To change a choice, press Start again (ProfMute uses what it heard before), change it in the
transcript, and make the FamilyCut Edition again in FamilyCut.

![Reviewing the choices in a ProfMute Edition: each muted word with its time and why, and buttons to hear it in the edition or in the original](docs/profmute-review.png)

ProfMute keeps what it heard for each ProfMute Edition it writes (in its `review` folder, a few
hundred KB a movie, for as long as the edition is there). So **Change and write again...** in the
review screen opens the transcript as the edition has it: click a word to mute it or keep it, or
right-click to say another word, and press **Write it again**. The edition is written again with
your changes in a few minutes, without listening to the movie again. Making an edition again from
the list (untick "Skip movies that already have a ProfMute Edition") does not listen again either,
and keeps your answers, unless the movie file or the listening settings have changed. Editions
made before this version listen once more the first time they are made again. If you stop or a
write fails partway, the edition you had stays as it was.

To start a movie over, pick it and press **Forget what it heard...** (under the Start button), as
FamilyCut's **Forget the scan...**: what ProfMute heard and your answers are deleted, so making the
edition again listens again and asks you again. The movie and its ProfMute Edition are not touched,
and **Review...** still works from the log.

### The FamilyCut check

Some movies have no scenes to cut, but still have talk about sex or sexual orientation. A word list does not catch
that. Tick **FamilyCut check** under "This run", and ProfMute looks for it too:

1. It listens to the movie as always.
2. A local AI (Gemma 4, the one FamilyCut uses, asked the same questions) reads what was heard, and the subtitles when
   there are any. A line found in either one is flagged.
3. The transcript opens with the flagged lines highlighted. **Next** and **Previous** go from one to the next, with the
   reason the AI gave. For each one, press **Mute this line**, click only the words you want muted, or leave it in.

**A flag is only a question for you: nothing is muted by itself.** The AI flags too much rather than too little, so
some flagged lines will be fine, and it can still miss one.

**Give it an accurate English subtitle file.** Without one, ProfMute only has what it hears, and it misses far more:
mumbled words, words it hears wrong, and lines in another language. In one test movie it missed 24 of 63 lines by
hearing alone, and only 4 with the subtitles. Put an `.srt` next to the movie with the same name, or use **Set
subtitle...**; text subtitles inside the movie count too. If a movie has none, ProfMute says so before it starts, and
you choose: add one, leave the movie out, or check it anyway. Subtitles that turn out not to fit the movie are not
used, and the messages and the transcript say that.

**The result is called a FamilyCut Edition**, not a ProfMute Edition, because talk about sex was checked too, not only
the swearing. That way the name always means the same thing. **The pictures are not checked**: for scenes to cut, use
[FamilyCut](https://github.com/SevynTech/FamilyCut) itself.

- **Settings > What to flag** has the two kinds of talk it looks for: sexual talk, and talk about a same-sex
  relationship or sexual orientation. Untick one you do not want to be asked about.
- A movie ProfMute has listened to before, and still has what it heard, is not listened to again.
- If the check fails on a movie, no edition of that movie is written, and the messages say why.
- A FamilyCut Edition made in FamilyCut may have scenes cut out. ProfMute skips that movie and says so; with "Skip
  movies that already have a FamilyCut Edition" unticked, it asks you first.
- It needs an NVIDIA graphics card, and takes a few minutes a movie. With a Plex server set, it reads the movie's cast
  list, which helps it tell who is talking about whom.

### Options

The options for each run are on the right of the list. Everything else is in **Settings...**:
**Cleaning** (the word list, the models, padding and how words are muted), **What to flag** (for
[the FamilyCut check](#the-familycut-check)) and **Where files go**
(the Plex libraries, the output folder and the logs), with **Dark mode** at the bottom.

![ProfMute's Settings, Cleaning tab: the word list, Whisper model, voice model, padding and how words are muted](docs/profmute-settings.png)

- **Put the log next to the ProfMute Edition**: on by default. Untick it and every log goes to the
  **Log folder** instead, which starts as a `log` folder next to the program.
- **Word list**: the list of words to mute. **Edit** opens it. See [Word list](#word-list).
- **Whisper model**: bigger is more accurate and slower. See [Choosing the Whisper model](#choosing-the-whisper-model).
- **Padding**: extra silence before and after each word. If you can hear the end of a word, raise
  "after the word".
- **Confirm each word with a second listen**: on by default. See
  [How well it works](#how-well-it-works).
- **Let me hear and decide unresolved words**: on by default. See
  [How well it works](#how-well-it-works).
- **Let me review the transcript before writing**: off by default. See
  [Reviewing the transcript](#reviewing-the-transcript).
- **Preview only**: writes only the log, so you can see what would be muted.
- **Fade in and out at each mute**, **Mute only the dialogue channel**, **Check the front
  left/right speakers too**, **Remove only the voice with AI** and **Voice model**: see
  [How a muted word sounds](#how-a-muted-word-sounds).
- **Speak a clean word in the actor's voice (AI)**: off by default. See
  [Speaking a clean word](#speaking-a-clean-word).
- **Put the subtitles in step first (SubSync)**: on by default (greyed out if SubSync is not
  installed). See [Another sister: SubSync](#another-sister-subsync).

## Where the ProfMute Editions go

Each ProfMute Edition goes to your editions library (see [Plex libraries](#plex-libraries)) unless
you choose an **Output folder** in **Settings... > Where files go**; with neither, it goes next to
its own movie.

**Rather keep each edition with its original?** Leave the editions libraries and the output folder
empty, and each ProfMute Edition goes in the same folder as its original movie
(`Movies\Iron Man (2008)\Iron Man (2008) {edition-ProfMute}.mkv`), where Plex lists the two
together as one movie with two editions. An episode's edition goes in a `Show {edition-ProfMute}`
folder next to the show's own folder, because Plex keeps editions for whole shows.

With an output folder, "Keep the folder layout in the output folder" (on by default) recreates
the folders below the Plex library or the folder you added, so a library stays a library:

```
TV\Show\Season 1\Show S01E01.mkv             ->  Output\Show {edition-ProfMute}\Season 1\Show S01E01.mkv
Movies\Iron Man (2008)\Iron Man (2008).mkv   ->  Output\Iron Man (2008)\Iron Man (2008) {edition-ProfMute}.mkv
```

A movie without a folder of its own (added with **Add files...**, or lying loose in an added
folder) gets one named after it, as in `Output\Iron Man (2008)\Iron Man (2008) {edition-ProfMute}.mkv`.

### Plex libraries

In **Settings... > Where files go**, press **Plex libraries...** and tell ProfMute where four
folders are: your movie library, the library for movie editions, your TV library and the library
for TV editions. ProfMute remembers them, and FamilyCut uses the same ones. From then on the list
shows your libraries, and every ProfMute Edition goes to the right editions library by itself,
unless you choose an output folder:

```
Movies\Iron Man (2008)\Iron Man (2008).mkv
  ->  Clean Movies\Iron Man (2008)\Iron Man (2008) {edition-ProfMute}.mkv
TV Shows\1883\Season 1\1883 S01E01 1883.mkv
  ->  Clean TV Shows\1883 {edition-ProfMute}\Season 1\1883 S01E01 1883.mkv
```

- **Movie or episode?** Anything in your TV library is an episode and anything in your movie library
  a movie. A file from anywhere else (another library, a download) is an episode when its name has an
  episode number (`S01E02` or `1x02`), else a movie.
- **A movie** goes into the folder it has in the movie library (or its own folder, or a new one
  named after it).
- **An episode** goes into its show's folder and season folder. When the original has no season
  folder, one is made from the episode number (`Season 2`).
- **The `{edition-ProfMute}` tag** is Plex's edition tag. In a library of its own, the ProfMute
  Edition shows up as the movie with "ProfMute" as its edition; kept in the same library as the
  original, Plex lists the two together as editions of one movie, each with its own watch progress,
  instead of a second copy that shows up twice in Continue Watching. Plex keeps editions for whole
  shows, not single episodes, so for TV the tag is on the show's folder. TV show editions are new in
  Plex (2026); Plex says they need Plex Pass and Plex Media Server 1.43.3 or newer.
- **An editions library left empty:** those ProfMute Editions go next to their originals. An
  episode then goes in a `Show {edition-ProfMute}` folder next to the show's own folder.
- Editions (ProfMute's and FamilyCut's) are never listed as movies to clean.

**Deleting editions.** You can delete editions whenever you like, one or all of them, for example to
start fresh. ProfMute looks for them again when you switch back to its window (or press F5), so the
edition columns show what is really there, and "Skip movies that already have a ProfMute Edition"
only skips the ones that still exist.

Jellyfin and Emby users: point the output folder at a library folder and the ProfMute Editions show
up after its next scan.

## Plex server

Optional. Plex often does not notice new files on a network drive until its next full library scan,
which can be hours away. In **Settings... > Where files go > Plex libraries...**, give ProfMute your
server's address and token and press **Test**: after each new ProfMute Edition, ProfMute asks your
server to scan just that edition's folder, so it shows up within seconds. ProfMute matches its
folders to the server's by name, so it doesn't matter where the drive is mounted on either side.

**Why a token?** Plex does not let any program ask your server for anything without one: the token
is Plex's password for apps, and it proves the request comes from you. ProfMute uses it only to ask
your own server to scan a folder. It is never sent anywhere else (not even to plex.tv), never written
to the log, and kept only in ProfMute's settings on your PC. Leave the address and token empty and
everything else works the same.

To find your token: in Plex Web, pick any movie, choose **...** > **Get Info** > **View XML**, and
copy the text after `X-Plex-Token=` at the end of the page's address. The address is your server's,
like `192.168.1.20` (Plex's usual port 32400 is added, or give your own after a colon:
`192.168.1.20:32401`).

## Notifications

Optional. ProfMute can tell your phone when it needs you, so a long run can go on while you are
somewhere else: when it is waiting for your answers or for you to check a transcript (only if you have
not been at the PC for the last two minutes, and once until you answer), when each movie is done or
fails, and when the whole run is done. Choose which in **Settings... > Notifications**. It uses
[ntfy](https://ntfy.sh), a free notification service you can also run yourself.

**Where to get it.** Install the free ntfy app (Android or iPhone), subscribe to a topic (any name you
make up), and type the same topic in **Settings... > Notifications**. Press **Send a test** to check. The server is
`https://ntfy.sh` unless you run your own: give its address instead (`https://ntfy.example.com`, or
`http://192.168.1.30:8080` on your own network). For a server or topic that needs a login, fill in the user name and
password, or put an access token in the password box with no user name.

**What is sent.** Only a short message such as "Done: Iron Man (2008).mkv", to the server you named, and only
while a topic is filled in. Anyone who knows a topic on ntfy.sh can read it, so pick a long name nobody would guess,
or use your own server. The settings, password included, are kept only in ProfMute's settings on your PC.

## How a muted word sounds

Older versions silenced the whole sound track for each word, so the music and effects dropped out
with it. Now, with every option on (the default), only the voice goes:

- **Fades.** Each mute fades out and back in over 30 ms instead of switching off and on, so there
  is no click. The fades sit in the padding; the word itself is fully muted.
- **Dialogue channel.** In a 5.1 or 7.1 movie, dialogue is almost always in the centre speaker, so
  only that channel is changed; the music and effects in the other speakers keep playing. Stereo
  and mono movies have no separate dialogue channel, so the voice removal below does the work.
- **Front left/right check.** Some mixes put part of the dialogue in the front left and right
  speakers too. ProfMute listens to those two speakers on their own around each muted word, and
  where Whisper hears the word there, it changes those speakers as well. The log says how many
  words that was.
- **Remove only the voice with AI.** Around each muted word, an AI model splits the sound into the
  voice and everything else, and the word is replaced with everything else, so music and effects
  continue underneath. Only the few seconds around each word are processed, not the whole movie,
  which takes about a minute per movie with an NVIDIA graphics card and roughly ten minutes
  without one. Untick it and the changed channels are silenced instead.

The voice models are listed in `voice-models.txt`, next to `ProfMute.exe`, and each is downloaded
the first time it is used:

| Voice model | Download | |
|---|---|---|
| Kim MelBand RoFormer | 0.9 GB | the default: removed the voice most completely in our tests |
| viperx BS RoFormer | 0.6 GB | a second choice; try it if a word can still be heard |

If the voice removal cannot run (no model, no internet on first use), the word is silenced
instead and the log says why.

## Speaking a clean word

> **Experimental.** It works well on calm, normal speech, but it struggles with shouting and
> screaming, and some spots sound off: an odd pause, or a word that doesn't quite sit in the
> line. It is also slow on swear-heavy movies. For the most natural result, leave it off: the
> word is then simply removed and the music and effects keep playing.

With **Speak a clean word in the actor's voice (AI)** ticked, a swear in normal speech is not left
as a gap: the actor says a clean word in its place, in their own voice, inside their own sentence.
"Now get the fuck out of my bar" becomes "Now get the **heck** out of my bar", and "You're a fucking
joke" becomes "You're a **freaking** joke". It works on surround and stereo movies.

How it works, for each sentence with a swear:

1. **Choosing the word.** Gemma, an AI language model, reads the sentence and picks a plain, mild
   word that fits it: "heck" in "where the heck", "screw" in "screw you", "freaking" before a word,
   "jerk" for an insult. It never picks made-up sound-alikes like "fudge". Words you set yourself in
   the word list's `[replacements]` section (see [Word list](#word-list)) always come first, and
   with [Reviewing the transcript](#reviewing-the-transcript) you can see every chosen word before
   anything is written and change any of them, or have any other word or phrase replaced with one
   of yours ("Oh, God." becomes "Oh, gosh."). (When a movie is listened to first and written later,
   as with the transcript review or the three rounds of several movies, the words are chosen while listening.)
2. **Saying it.** The voice is separated from the music, and dots.tts, an AI speech model, says the
   sentence again with the clean word, copying the actor's voice and delivery. Only the swear is cut
   out and replaced; the words around it stay the actor's own.
3. **Checking it.** Whisper listens to the new sentence. If the clean word is not clearly there, or
   anything else is off, it is tried again with different settings, up to three times.
4. **Fitting it in.** The new word is placed exactly where the swear was, at the quiet moments around
   it, over the music and effects.

Screams are the weak spot: the speaking AI copies the delivery of the line, and it yells badly.
So each new word is also measured: if it came out yelled (a very high pitch, or a word with no
pitch at all that is clearly louder than the actor's own voice in that line), it is tried again
with calmer instructions, and if it still yells, that spot is
muted instead. Some swears stay muted as before, and the log's `SPOKEN` part says which and why:
a word that came out yelled (with what was measured), anything that did not pass the check after
three tries, and swears too close to another muted word. The yell check is tuned on male voices;
an excited line from a high voice (a woman or a child) may now and then be muted that way.

The clean subtitles have the same words ("Heck no."), wherever the subtitle line has that swear.

It needs an NVIDIA graphics card. The first time, it downloads about 14 GB of models (see
[Models ProfMute uses](#models-profmute-uses)). It adds about 10 seconds for each sentence with a
swear: 5 to 10 minutes for a typical movie, up to about 40 minutes for one full of swearing.

## How well it works

Speech recognition is not perfect, and you should know where it goes wrong:

- It can **miss** a word, especially under music or shouting.
- It can **misplace** a word by up to a second, muting the wrong moment.
- It can, rarely, **hear a word that was not said**.

ProfMute has three defences, and the log shows what each one did.

**Subtitles.** If the movie has English subtitles, they are used as a second opinion. A subtitle
line with a word Whisper missed is listened to again, up to three times: plainly, then with the
subtitle line shown to Whisper as a hint, then on a filtered copy of the sound (100-4000 Hz),
because Whisper misses different words in differently prepared audio. If the word still is not
found, it is listed in the log under `UNRESOLVED` and **not muted**; those are the spots to check
by ear.

Tick "Let me hear and decide unresolved words" and ProfMute asks you about each of those instead.
It knows which subtitle line the word is in, but not exactly when it is said, so it offers three
choices after you have played the line: mute the whole line, mute only its best guess at the spot
(worked out from the words around it that Whisper did hear, and playable first), or **Only clean the
subtitles**, which leaves the sound alone (good for a word you can hardly hear). Whichever you
choose, and also when you are not asked, the word is taken out of the clean subtitles, so a swear
nobody can really hear is not shown on screen either ("What the hell?" becomes "What the heck?").

**Second listens.** With "Confirm each word with a second listen" ticked, every word found is
listened to again on its own. If the two listens disagree about where the word is, a third decides,
and only the place two of them agree on is muted. If no two agree and the subtitles contain the
word, every place it was heard is muted.

**Conflicts.** A conflict is a word Whisper heard that the subtitles do not contain. With "Ask me
about conflicts" ticked, ProfMute plays a sound and asks you: it shows the word, the time, what
Whisper heard around it and what the subtitles say, and **Play** lets you hear those few seconds.
Choose **Mute it** or **Leave it**. Pressed the wrong one? **Back** returns to the question before
(it shows what you answered) so you can answer it again, for conflicts and unresolved words alike:
nothing is decided until the last question of the movie (or, in the question round of several
movies, of them all) is answered. With several movies the questions come all together after every
movie has been listened to (see [Several movies at once](#several-movies-at-once)). Leave it
unticked and three listens decide: the word is muted only if two of them hear it in the same place.
Without subtitles there are no conflicts; everything Whisper hears is muted.

### Reviewing the transcript

A word list cannot know every way a word is used: you may want "butt" and "sex" left alone but
"butt sex" muted, or "hell" muted except in "a hell of a game". With **Let me review the transcript
before writing** ticked, you get the last word on every movie before its ProfMute Edition is written.

After the listening and your answers, a window shows the movie's whole dialogue as the ProfMute Edition
will have it, line by line with the time each line starts:

- **Muted words show masked**, like `f*****`, in blue. So any swear you can still read plainly is
  one ProfMute missed.
- **Click any word to mute it** (it turns green). For several words, drag across them and press
  **Mute selected**. The word is muted exactly where Whisper heard it.
- **Click a muted word to keep it** in this movie (it turns orange). Click again to undo.
- **Find** searches the whole transcript, with **Next** and **Previous**. It skips muted words, since
  a missed word is one that will still be heard; tick **Include muted words** to find those too
  (to keep one, for example).
- **Click a time** to hear that line from the movie.
- **With "Speak a clean word"**, a swear that will be replaced shows the clean word instead, in
  purple ("heck"). **Right-click** it to type your own word, to **just mute** that spot, or to go
  back to the AI's word. Your word still goes through the same checks as the AI's: if the actor
  shouted, or the spoken word does not come out clearly, that spot is muted instead (the log's
  `SPOKEN` part says so).
- **With "Speak a clean word"**, you can also **right-click any other word** ("Oh, God." becomes
  "Oh, gosh."), or drag across several words and right-click them, to type what is said in their
  place. Your word shows in purple and goes through the same checks. Click it to undo, or
  right-click it to change it, to just mute it, or to leave the words as they were. Where the
  subtitles have the same words, the clean subtitles show yours.
- **Done** saves your changes. The ProfMute Edition and the clean subtitles follow them, and the log lists
  them under `TRANSCRIPT`.

With several movies the transcripts come after all the questions, before any ProfMute Edition is
written, so the run can still go on while you are away: listen overnight, answer and review in the
morning, write during the day. For a single movie it works the same way, in the same order. If you stop before
pressing Done, start again later: the movie is not listened to again, and the transcripts you
already finished are not asked again.

### Use good subtitles

**The quality of the subtitle file matters a lot.** ProfMute trusts the subtitles as its second
opinion, so a poor file causes a flood of questions: every swear Whisper hears that the file left
out becomes a conflict, and every line the file gets wrong can become an unresolved word.

Many subtitle files online are **machine-made**: generated by a speech-recognition AI, often a
weak one, and never checked by a person. They tend to leave out or bleep swears, merge several
lines into one long one, drop punctuation and mishear words. A file like that disagrees with
Whisper all the time, even where Whisper heard the movie correctly.

- **Best:** the subtitles from the disc or the official release (Blu-ray, DVD, or a streaming
  service). "SDH" or "HI" subtitles for the hearing impaired are fine too; the extra `[sound]`
  notes do no harm.
- **From a subtitle site:** pick one made from a retail release (often marked "Blu-ray", "BluRay"
  or "retail"), made for your copy of the movie, and well rated. Avoid ones marked as AI-made,
  auto-generated, machine-translated or "Whisper".
- **How to spot a poor file:** many `CONFLICTS` in the log for words that were clearly said,
  subtitle lines that do not match what is said, or ProfMute reporting that the subtitles "do
  NOT match this audio".
- **If you only have a poor file:** replace it if you can. Otherwise, untick "Ask me about
  conflicts" so three listens decide each one instead of you, or move the `.srt` away and run
  without subtitles: then everything Whisper hears is muted, without the double-check.
- **Out of step:** a file that is early, late or made for another cut of the
  movie is put in step by SubSync first (see above). The log says what SubSync did.

Even so, **watch the result before showing it to anyone**. The log tells you where to look.

## Word list

`words.txt`, next to `ProfMute.exe`, is a plain text file you can edit. Changes apply to the next run.

```
[words]
hell          only the word hell (not hello, not shell)
bitch*        bitch, bitches, bitching ...
*fuck*        any word with fuck in it

[phrases]
son of a bitch*     several words, muted from the first to the last

[censored]    advanced: patterns for bleeped spellings such as f*** and s**t

[cut-off]     word beginnings that subtitles cut off, like "Oh, sh..."

[replacements]
motherfucker* = son of a gun     your own clean word, for "Speak a clean word"
```

A hyphenated word counts as the words it is made of, the way Whisper hears it: `ass` mutes the
"ass" in "fat-ass" and leaves "fat" (the clean subtitles say "fat mouth"). A word on the list as a
whole goes as a whole: with `dumbass` listed, "dumb-ass" is removed entirely from the subtitles.

Capital letters do not matter, and lines starting with `#` are notes. If a line cannot be
understood, ProfMute says which line and does not start.

`[replacements]` is for the clean subtitles, and for [Speaking a clean word](#speaking-a-clean-word). Each line is
`swear = clean word`, with `*` working as in `[words]`. A swear listed there always gets your word;
every other swear gets the AI's choice. A clean word that is itself on the list is refused.

You can keep several lists and choose one with the **Word list** box. If `words.txt` is deleted, a
fresh copy with the default words is created the next time ProfMute opens.

## Models ProfMute uses

All of them run on your own PC; nothing is sent anywhere. Each downloads itself the first time it is
needed.

| Model | What it does | Download | Licence | Downloaded |
|---|---|---|---|---|
| Whisper large-v3 (faster-whisper) | listens to the movie and finds the swears | 3.1 GB | MIT | first run |
| Kim MelBand RoFormer | takes the voice out of a muted moment, keeping music and effects | 0.9 GB | MIT | first run with voice removal |
| viperx BS RoFormer | second choice for voice removal | 0.6 GB | none stated | only if you choose it |
| Gemma 4 12B | reads the sentence and chooses the clean word; reads the dialogue for the FamilyCut check | 7.0 GB | Apache 2.0 | first "Speak a clean word" or FamilyCut check run |
| dots.tts.edit | says the clean word in the actor's voice, inside their sentence | 5.2 GB | Apache 2.0 | first "Speak a clean word" run |
| wav2vec2 large 960h | finds exactly where each word starts and ends, for a clean cut | 1.2 GB | MIT | first "Speak a clean word" run |
| llama.cpp (an engine, not a model) | runs Gemma on the graphics card | 0.6 GB | MIT | with Gemma |

The Whisper models are in `%USERPROFILE%\.cache\huggingface`, the voice models in the
`voice-models` folder and the "Speak a clean word" models in the `speak-models` folder, both next to
`ProfMute.exe`.

### Choosing the Whisper model

`models.txt`, next to `ProfMute.exe`, lists the speech recognition (Whisper) models offered in
the window, one per line as `name | note`. The window shows each model's download size and whether
you already have it.

| Model | Download | |
|---|---|---|
| `large-v3` | 3.1 GB | the default: biggest, most accurate, slowest |
| `large-v3-turbo` | 1.6 GB | much faster, a little less accurate |
| `small.en` | 0.5 GB | fast, misses more words |
| `tiny.en` | 80 MB | fastest, least accurate |

ProfMute works in English only.

### Adding a Whisper model

1. Close ProfMute and open `models.txt` in a text editor such as Notepad.
2. Add a line `name | note`. The name can be:
   - a model name faster-whisper knows, such as `medium` or `distil-large-v3.5`;
   - a Hugging Face repository holding a model converted for faster-whisper (CTranslate2
     format), written as `someone/some-model`;
   - a folder on your PC holding such a model, such as `D:\Models\my-whisper`.
3. Save the file and open ProfMute. The model is in the **Whisper model** list, and it downloads
   itself the first time you use it.

The first line of the file is the default. To remove a model from the list, delete its line;
deleting `models.txt` brings back the original list.

### Adding a voice model

The voice models (see [How a muted word sounds](#how-a-muted-word-sounds)) are listed in
`voice-models.txt` the same way, one per line:

```
name | architecture | weights address | settings address
```

- **architecture** is `mel_band_roformer` or `bs_roformer`, the two kinds ProfMute can run.
- **weights address** is a download link to the model's `.ckpt` file.
- **settings address** is a download link to its settings file (`.yaml`), in the format of
  [Music-Source-Separation-Training](https://github.com/ZFTurbo/Music-Source-Separation-Training),
  where many such files can be found. Use links to the raw file, not to a web page.
- The model has to be a *vocals* model with one output: its settings file says `num_stems: 1`
  and `target_instrument: vocals`.

ProfMute's own models are checked against their checksums. A model you add cannot be checked, so add
only ones you trust. Both addresses must start with `https`.

Save the file, open ProfMute, and choose the model in the **Voice model** list. It downloads into
the `voice-models` folder the first time it is used. The first line of the file is the default.

## What you get

- `<movie> {edition-ProfMute}.mkv`: the copy with the words muted. Video and other tracks are
  copied as they are; only the cleaned audio track is re-encoded (AAC). The `{edition-ProfMute}`
  tag is Plex's edition tag (see [Plex libraries](#plex-libraries)). A movie that already has an
  edition keeps it: `{edition-Extended}` becomes `{edition-Extended ProfMute}`. An episode keeps its
  own name and goes in `<show> {edition-ProfMute}\Season N\` (see [Plex libraries](#plex-libraries)
  for where); only an episode with no show folder to go in, or a run writing everything into one
  output folder, gets `<episode>.clean.mkv`. ProfMute Editions made before 1.6.0 are named
  `<movie>.clean.mkv`; "Skip movies that already have a ProfMute Edition" knows every name and place.
  With [the FamilyCut check](#the-familycut-check) on, the tag is `{edition-FamilyCut}`.
- `<edition name>.en.srt`: the subtitles with a clean word in place of each swear, so the line still
  makes sense ("Where the hell did it go?" -> "Where the heck did it go?"), also where the sound is only
  muted. With **Speak a clean word** it is the word that is spoken. The word comes from your word list's
  `[replacements]` if it has one, else Gemma chooses it from the line (only when Gemma is on your PC
  already and there is an NVIDIA graphics card), else it is a plain word ("heck", "crap"). A word with
  no plain clean word is deleted, and so are words and lines you muted yourself in the transcript; the
  log lists the words under `SUBTITLES`. The lines and their timing are the original file's (after SubSync, if
  it put them in step), shifted only when the whole file runs early or late. Media players and Plex
  pick it up by its name. The movie's own English subtitle tracks (and tracks that say no language)
  are left out of the clean `.mkv`, as they would still show the words. Its forced English subtitles
  (the few lines shown on their own, for scenes in another language) are kept when they are text, with
  each swear replaced by a clean word so the line still makes sense ("Get the hell out" -> "Get the
  heck out"). The word comes from your word list's `[replacements]` if it has one, else Gemma chooses
  it from the line, as for **Speak a clean word** (only when Gemma is on your PC already and there is
  an NVIDIA graphics card), else a plain word by the swear (heck, crap, freaking, jerk...). The log
  lists each one under FORCED SUBTITLES. Forced subtitles that are pictures cannot be changed and are
  left out.
  Subtitle tracks in other languages are copied as they are.
- `<movie>.profmute.txt`, next to the ProfMute Edition unless you chose the log folder: every muted
  spot with its time and length, how conflicts were settled, anything `UNRESOLVED`, the lines the
  FamilyCut check `FLAGGED` and what became of each, and the settings used.

Every option in the window explains itself when the mouse rests on it.

## Command line

Everything the window does is available from a terminal in the ProfMute folder:

```
tools\uv.exe run python profmute.py "D:\Movies\Some Movie.mkv" --confirm
tools\uv.exe run python profmute.py --help
```

To listen now and answer later, as the three rounds do: run once with `--review-file answers.json`
(it listens, saves the questions and writes nothing), add your answers to that file, then run the
same command with `--from-review answers.json` instead to write the ProfMute Edition. Add
`--keep-analysis kept.json` to keep what was heard with the edition: run again with the same file
(and settings), it writes the edition without listening again. `--dialogue-check` does
[the FamilyCut check](#the-familycut-check): the flagged lines are listed in the log (muting them is done in the
window's transcript).

## What it connects to

ProfMute has no account, no telemetry and no update check. It connects to these places, and no others:

- **GitHub and PyPI**, and PyTorch's own site, for Python and its libraries, the first time it is started after installing (by `uv`,
  which comes with it). When ffmpeg is missing, Windows' own `winget` installs it.
- **Hugging Face, GitHub and PyTorch's site**, for the AI models, each the first time it is needed. When the window
  opens, it also asks Hugging Face and GitHub how big the models you have not downloaded are, to show their size.
- **Your own Plex server and an ntfy server**, only if you set them. The Plex token is only ever sent to the Plex
  server you typed in, and the ntfy login only to the ntfy server you typed in.

**Downloads are checked.** Every AI file is fixed to one exact version and has its SHA-256 checksum in
[downloads.py](downloads.py); every Python package has its checksum in [uv.lock](uv.lock). A file that does not match
is deleted and not used. Files already on your PC are checked the same way before they are used.

**Logins are encrypted.** The Plex token and your ntfy topic, user name and password are saved in
`profmute_gui.json`, in ProfMute's folder, encrypted by Windows for your Windows account on this PC
(Windows' Data Protection API). On another PC or in another account the file is of no use: there you
type them in again. The three programs can read each other's, so you only type them in once.

## Building from source

You need [uv](https://docs.astral.sh/uv/) and Windows. To run from a clone of this repository:

```
uv sync
uv run python profmute_gui.py
```

The release files are assembled by `build_dist.py`. The installer also needs
[Inno Setup 6](https://jrsoftware.org/isinfo.php) (`winget install --id JRSoftware.InnoSetup -e`);
without it only the zip is built.

```
uv run python build_dist.py
```

It compiles the small launcher (`launcher\ProfMute.cs`), copies an explicit list of files into
`dist\ProfMute`, zips that folder, and builds the installer from it (`installer\ProfMute.iss`).

## Uninstalling

Uninstall ProfMute from Windows' **Installed apps** (or, from the zip, delete its folder). It keeps
what you made yours, so installing again picks it up: the word list, the model lists, your
settings, the `log` folder and the `review` folder (what it heard for each edition, with your
answers and changes) in ProfMute's folder. Everything ProfMute downloaded into its folder (Python,
the libraries, the voice and speaking models) is removed. The Whisper speech models stay as well:
they are stored in `%USERPROFILE%\.cache\huggingface`, where SubSync uses the same ones.

To take it all, tick **Remove everything** in the window that appears while uninstalling (it is
unticked unless you tick it): that also removes the word list, model lists, settings, logs, what it
heard, and the Whisper models ProfMute downloaded (SubSync downloads one again when it next needs
it). Your ProfMute Editions and clean subtitles are never removed. When ProfMute's installer put
SubSync on your PC, that window also offers **Also remove SubSync** (unticked, so you can keep
using it).

## License

MIT, see [LICENSE](LICENSE). ProfMute builds on faster-whisper, CTranslate2, OpenAI's Whisper
models, PyTorch, the voice separation code and models from Music-Source-Separation-Training and
their authors, ffmpeg and uv, listed in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

Use it on media you have the right to copy and modify.
