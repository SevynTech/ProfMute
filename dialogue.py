"""dialogue - finds talk about sex and about sexual orientation in a movie's lines (shared: the same file is in
FamilyCut and ProfMute, so both flag the same things).

A local AI reads the lines in parts and points out the ones that belong to a category; each one is then checked again
with the lines around it. Nothing is cut or muted here: a flag is only a question for you.

The lines are [(start, end, text)], in seconds: a movie's subtitles, or what ProfMute heard. ask(content, max_tokens,
system) puts one question to the AI and gives its JSON answer as a dict, or {"error": ...}.
"""
import hashlib
import re
import xml.etree.ElementTree as ET
from pathlib import Path

CHUNK, OVERLAP = 40, 6      # lines per question, and how many repeat from the previous part


class CheckFailed(RuntimeError):
    """The AI did not answer about some lines, so the check is not complete (and must not pass for one that is)."""


def stamp(t):
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{int(t % 60):02d}"


def question_id(question):
    """Kept answers carry the question they answer, so a better question is asked again on the next scan."""
    return hashlib.sha1(question.encode("utf-8")).hexdigest()[:8]


SAME_SEX = ("a same-sex couple: a man talking about his own husband or boyfriend, a woman about her own wife or "
            "girlfriend, or anyone talking about two men or two women as a couple (e.g. 'his husband', 'her "
            "girlfriend'). A woman's boyfriend or husband, or a man's girlfriend or wife, is NOT same-sex. Work out "
            "who is speaking and who is being talked to from the speaker names, the cast list and the surrounding "
            "lines; if the couple could be a man and a woman, do not flag it")
ORIENTATION = ("talk about being gay, lesbian, bisexual or homosexual: someone saying that they or another person is "
            "gay, lesbian or bisexual or attracted to their own sex (e.g. 'you're gay', 'I think I'm bisexual', 'he "
            "likes men'), coming out, gay rights or pride, or a slur for gay people. 'Gay' meaning happy or bright "
            "is NOT this")
SEXUAL_TALK = ("sexual talk, whoever it is about (a man and a woman, two men or two women): a line that describes sex "
               "or sexual acts; says or hints that people have sex, had sex or want to, in plain words, slang or a polite "
               "phrase (e.g. 'I slept with her', 'screwing her', 'banging', 'hooked up', 'got laid', 'a good shag', 'in "
               "bed with', 'he fucked me', 'spent the night together'); talks about sexual body parts in a sexual way, "
               "sexual desire or arousal ('horny'), virginity, strippers, private dances or prostitution; asks for, "
               "offers or boasts about sex; or makes a sexual joke or innuendo. Love, dating, marriage and kissing are "
               "NOT this, and neither is swearing that is not about sex ('fuck off', 'screw this up', 'what the hell')")
# the dialogue categories: all are always looked for, and the user's choices (familycut.FLAG_OPTIONS) decide which
# are flagged. The short names are the AI's and the results files' (the user sees familycut.REASON_WORDS instead).
DIALOGUE_KINDS = {"same-sex": SAME_SEX, "gay talk": ORIENTATION, "sexual talk": SEXUAL_TALK}
DIALOGUE_OPTION = {"same-sex": "orientation_talk", "gay talk": "orientation_talk", "sexual talk": "sexual_talk"}
KIND_WORDS = {"same-sex": "same-sex relationship", "gay talk": "sexual orientation", "sexual talk": "sexual talk"}


def dialogue_prompt(cast):
    who = ""
    if cast:
        who = ("The characters (name - sex). Use this to work out whether a couple is a man and a woman or two people "
               "of the same sex; subtitles sometimes start with the speaker's name in capitals (e.g. SERSI:):\n"
               + "\n".join(f"- {c}" for c in cast) + "\n")
    return ("You help a parent review a movie before their children watch it. You get numbered subtitle lines. "
            "Point out every line that belongs to one of these categories:\n"
            + "".join(f"- {k}: {v}\n" for k, v in DIALOGUE_KINDS.items()) + who +
            "Nothing outside these categories is flagged. Only flag what the lines themselves show; do not invent. "
            "Sound descriptions in brackets or parentheses count too.\n"
            'Answer with JSON only: {"flags": [{"line": <number>, "category": "same-sex", "gay talk" or "sexual talk", '
            '"reason": "<a few words>"}]}. If nothing fits, answer {"flags": []}.')


DIALOGUE_ID = question_id(dialogue_prompt([]) + " checks 5")     # kept in dialogue.json: changed categories are read again


def ask_part(ask, lines, first, last, system):
    """The AI's flags for lines[first:last] -> {line: (kind, reason)}. An answer that cannot be used (cut off because
    so much was flagged, say) is asked for again in two halves; a line that gets no answer at all is a CheckFailed."""
    user = "\n".join(f"{i + 1}. [{stamp(lines[i][0])}] {lines[i][2]}" for i in range(first, last))
    a = ask(user, 2000, system)
    if "error" in a:
        if last - first <= 1:
            raise CheckFailed(f"The AI gave no answer about the dialogue ({a['error']}).")
        half = (first + last) // 2
        return {**ask_part(ask, lines, first, half, system), **ask_part(ask, lines, half, last, system)}
    found = {}
    for f in a.get("flags") or []:
        try:
            idx = int(f.get("line")) - 1
        except (TypeError, ValueError, AttributeError):
            continue
        kind = str(f.get("category", "")).strip().lower()
        if first <= idx < last and kind in DIALOGUE_KINDS:
            found.setdefault(idx, (kind, str(f.get("reason", "")).strip()))
    return found


def read_lines(ask, lines, cast=(), say=lambda text, progress=None: None, check_stop=lambda: None, what="lines"):
    """Every line read, each flag checked again -> {"q": DIALOGUE_ID, "cast", "dropped": [text], "flags": [{"cue": the
    line's number from 0, "start", "end", "text", "why": {kind: reason}}]}. cast: from cast_sexes. what: the lines' name
    in the messages."""
    system = dialogue_prompt(cast)
    say(f"The AI reads the {len(lines)} {what}...")
    flags = {}
    starts = list(range(0, max(1, len(lines) - OVERLAP), CHUNK - OVERLAP)) if lines else []
    for n, s in enumerate(starts, 1):
        check_stop()
        for idx, found in ask_part(ask, lines, s, min(s + CHUNK, len(lines)), system).items():
            flags.setdefault(idx, found)
        say(f"  dialogue: {n} of {len(starts)} parts, {len(flags)} line(s) so far", progress=n / len(starts))
    dropped, kept = [], {}
    for idx in sorted(flags):
        check_stop()
        kind, reason = flags[idx]
        check = {"same-sex": check_same_sex, "gay talk": check_orientation, "sexual talk": check_sexual_talk}[kind]
        ok, why = check(ask, lines, idx, cast)
        if ok is False and kind == "same-sex" and why.endswith("unclear"):    # maybe still about sexual orientation
            ok2, why2 = check_orientation(ask, lines, idx, cast)
            if ok2:
                ok, why, kind = ok2, why2, "gay talk"
        if ok is None:                            # no answer to the second question: the flag stays, unchecked
            ok, why = True, reason
        if ok:
            kept[idx] = (kind, why)
        else:
            dropped.append(f"{stamp(lines[idx][0])}  {lines[idx][2]}  ({why})")
    say(f"  {len(kept)} line(s) flagged" + (f"; {len(dropped)} more dropped by the double-check" if dropped else ""))
    return {"q": DIALOGUE_ID, "cast": cast, "dropped": dropped,
            "flags": [{"cue": i, "start": lines[i][0], "end": lines[i][1], "text": lines[i][2],
                       "why": {kept[i][0]: kept[i][1]}} for i in sorted(kept)]}


def plex_cast(movie, plex, pms, product, say):
    """The movie's characters from Plex: ["Character (played by Actor)"], or [] without a Plex server or a match.
    plex: {"url", "token"} or {}; pms: the program's own Plex module; product: its name, for the server."""
    if not plex:
        return []
    try:
        found = pms.find_section(Path(movie).parent, pms.sections(plex["url"], plex["token"], product))
        if not found:
            return []
        section, folder = found
        m = re.match(r"(.+?)\s*\((\d{4})\)", Path(movie).parent.name)
        title = m.group(1) if m else Path(movie).stem
        root = ET.fromstring(pms._get(plex["url"], plex["token"], f"/library/sections/{section['key']}/all",
                                     {"title": title}, product))
        item = None
        for v in root.iter("Video"):
            files = [p.get("file") or "" for p in v.iter("Part")]
            if any(f.replace("\\", "/").rsplit("/", 1)[0].casefold() == folder.replace("\\", "/").casefold()
                   for f in files):
                item = v
                break
        if item is None:
            return []
        meta = ET.fromstring(pms._get(plex["url"], plex["token"], f"/library/metadata/{item.get('ratingKey')}",
                                     None, product))
        cast = [f"{r.get('role')} (played by {r.get('tag')})" for r in meta.iter("Role") if r.get("role")]
        say(f"  Plex knows {len(cast)} character(s) in this movie.")
        return cast[:40]
    except Exception as e:
        say(f"  The cast could not be read from Plex ({str(e)[:120]}); the dialogue is read without it.")
        return []


def cast_sexes(ask, cast):
    """["Character (played by Actor)"] -> ["Character - man/woman/boy/girl"] (Gemma knows most actors)."""
    a = ask("For each movie character below, say whether the character is a man, woman, boy or girl, "
                  "using what you know about the actor and the name. Answer with JSON only: "
                  '{"cast": [{"character": "<name>", "sex": "man|woman|boy|girl|unknown"}]}\n'
                  + "\n".join(cast), 1500)
    out = [f"{c.get('character')} - {c.get('sex')}" for c in a.get("cast") or []
           if isinstance(c, dict) and c.get("character") and c.get("sex") in ("man", "woman", "boy", "girl")]
    return out or cast


def check_same_sex(ask, cues, idx, cast):
    """Second look at a same-sex line: name the person and the partner and each one's sex, from 15 lines either
    side. -> (keep, explanation)."""
    lo, hi = max(0, idx - 15), min(len(cues), idx + 16)
    lines = "\n".join(f"{'>>' if i == idx else '  '} [{stamp(cues[i][0])}] {cues[i][2]}" for i in range(lo, hi))
    system = ("You check one movie subtitle line, marked >>, that may mention a same-sex couple. "
              + ("The characters (name - sex):\n" + "\n".join(f"- {c}" for c in cast) + "\n" if cast else "")
              + "Work it out step by step from the speaker names, the cast list and the lines around it: who speaks "
                "the marked line, who they are talking to, and which two people form the couple being mentioned "
                "(e.g. 'your ex-boyfriend' = the person spoken to and their ex-boyfriend). Answer with JSON only: "
                '{"speaker": "<name or unknown>", "listener": "<name or unknown>", "person": "<name or '
                'description>", "person_sex": "man|woman|unclear", "partner": "<name or description>", '
                '"partner_sex": "man|woman|unclear"}')
    a = ask(lines, 300, system)
    if "error" in a:
        return None, ""
    ps, qs = a.get("person_sex"), a.get("partner_sex")
    why = f"{a.get('person', '?')} ({ps}) + {a.get('partner', '?')} ({qs})"
    if ps in ("man", "woman") and qs in ("man", "woman"):
        return ps == qs, why
    return False, why + ", unclear"


def check_orientation(ask, cues, idx, cast):
    """Second look at a line that may be about sexual orientation: is it really, from 10 lines either side?
    -> (keep, explanation)."""
    lo, hi = max(0, idx - 10), min(len(cues), idx + 11)
    lines = "\n".join(f"{'>>' if i == idx else '  '} [{stamp(cues[i][0])}] {cues[i][2]}" for i in range(lo, hi))
    system = ("You check one movie subtitle line, marked >>, for a parent. Does the marked line itself talk about "
              "being gay, lesbian, bisexual or homosexual - someone saying they or another person is, or is "
              "attracted to their own sex, coming out, gay rights or pride, or a slur for gay people? 'Gay' "
              "meaning happy or bright does not count, nor does a man and a woman as a couple (her boyfriend, his "
              "wife), nor a line that only follows such talk "
              "without saying it. Answer with JSON only: {\"gay_talk\": true/false, \"about\": \"<who or "
              "what, a few words>\"}")
    a = ask(lines, 200, system)
    if "error" in a:
        return None, ""
    return a.get("gay_talk") is True, f"about {a.get('about') or '?'}"


def check_sexual_talk(ask, cues, idx, cast):
    """Second look at a line that may be sexual talk, from 10 lines either side. It only drops a line whose words
    clearly mean something else ("screw this up", "a bang-up job"): a parent would rather see one flag too many
    than miss one. -> (keep, explanation)."""
    lo, hi = max(0, idx - 10), min(len(cues), idx + 11)
    lines = "\n".join(f"{'>>' if i == idx else '  '} [{stamp(cues[i][0])}] {cues[i][2]}" for i in range(lo, hi))
    system = ("You check one movie subtitle line, marked >>, for a parent who wants to know about any talk of sex. "
              "Could the marked line be about sex, whoever it is about? It is when it describes sex or sexual acts; "
              "says or hints that people have sex, had sex or want to, in plain words, slang or a polite phrase "
              "('slept with her', 'screwing her', 'hooked up', 'got laid', 'shag', 'in bed with'); talks about "
              "sexual body parts in a sexual way, desire or arousal, virginity, strippers, private dances or "
              "prostitution; asks for, offers or boasts about sex; or is a sexual joke or innuendo, including a "
              "line that carries on such an exchange from the lines around it. When in doubt, it is. It is not "
              "only when the words clearly mean something else: swearing that is not about sex ('fuck off', "
              "'screw this up'), 'bang' or 'laid' in another sense ('a bang-up job', 'laid waste'), 'sleep' meaning "
              "rest, or love, dating, marriage or a kiss without sex. Answer with JSON only: "
              "{\"sexual\": true/false, \"about\": \"<who or what, a few words>\"}")
    a = ask(lines, 200, system)
    if "error" in a:
        return None, ""
    return a.get("sexual") is True, f"about {a.get('about') or '?'}"
