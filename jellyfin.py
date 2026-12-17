"""jellyfin - tell a Jellyfin server about a new edition (ProfMute Edition or FamilyCut Edition), so it shows up at once,
and read a movie's cast for FamilyCut. Jellyfin's counterpart of the Plex module (plexscan / familycut_plex).

Jellyfin often does not notice new files on a network share by itself. Given the server's address and an API key
(Jellyfin's Dashboard > API Keys) this reports the new file to the server ("Library/Media/Updated"), which then scans
just the folder it is in. Only the server itself is contacted, and the key goes in a request header, so it is never part
of an address, a message or a log.

The local folder (M:\\Media\\Clean Movies\\Iron Man (2008)) is matched to the server's own path for it
(/srv/media/Clean Movies/Iron Man (2008)) by the longest end of a library location that appears in it, as for Plex:
nothing to type in, wherever the drive is mounted on either side.

Standard library only. The same file is in ProfMute and FamilyCut: keep them alike.
Not tested against a real Jellyfin server yet (written from Jellyfin's API description, version 12.4).
"""

import json
import re
import urllib.error
import urllib.parse
import urllib.request

PORT = 8096
TIMEOUT = 10        # seconds; a report answers at once, the scan itself runs on the server afterwards
KEY_HELP = ("To make an API key: in Jellyfin, open Dashboard > API Keys, press +, and name it (for example "
            "\"{product}\"). Copy the key it shows.")


class JellyfinError(Exception):
    """What went wrong, in words for the user (never with the key in it)."""


def server_url(text):
    """What was typed -> 'http://192.168.1.20:8096' ('' for nothing). Raises JellyfinError when it is not an address."""
    t = (text or "").strip().rstrip("/")
    if not t:
        return ""
    if "://" not in t:
        t = "http://" + t
    bad = f"\"{(text or '').strip()}\" is not a server address (like 192.168.1.20 or 192.168.1.20:8096)."
    try:
        u = urllib.parse.urlsplit(t)
        port = u.port
    except ValueError:
        raise JellyfinError(bad) from None
    if u.scheme not in ("http", "https") or not u.hostname or re.search(r"\s", u.hostname):
        raise JellyfinError(bad)
    if port is None and u.scheme == "http":     # Jellyfin's own port; https without one: behind a web server, as typed
        port = PORT
    host = f"[{u.hostname}]" if ":" in u.hostname else u.hostname
    base = u.path.rstrip("/")
    if base.lower().endswith("/web"):           # a pasted address of Jellyfin's web page: the server is above it
        base = base[:-4]
    return f"{u.scheme}://{host}{f':{port}' if port else ''}{base}"


class _SameServer(urllib.request.HTTPRedirectHandler):
    """A redirect is only followed on the same server: the key would go along to any other."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
        if (new.hostname, new.port) != (old.hostname, old.port) or (new.scheme != old.scheme and new.scheme != "https"):
            raise JellyfinError(f"Jellyfin was not asked: {old.netloc} sends on to another address, "
                                f"{new.scheme}://{new.netloc}. If that is your server, type that address instead.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _ask(url, key, path, params=None, body=None, product="ProfMute"):
    """One request to the server -> the answer's JSON (None for an empty answer). Raises JellyfinError."""
    q = urllib.parse.urlencode(params or {}, quote_via=urllib.parse.quote)
    headers = {"Accept": "application/json",
               "Authorization": f'MediaBrowser Client="{product}", Token="{(key or "").strip()}"'}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(server_url(url) + path + ("?" + q if q else ""), data=data, headers=headers,
                                 method="POST" if body is not None else "GET")
    try:
        with urllib.request.build_opener(_SameServer()).open(req, timeout=TIMEOUT) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise JellyfinError("Jellyfin did not accept the API key. " + KEY_HELP.format(product=product)) from None
        raise JellyfinError(f"Jellyfin answered with an error ({e.code} {e.reason}).") from None
    except (urllib.error.URLError, OSError) as e:
        why = getattr(e, "reason", None) or e
        raise JellyfinError(f"Jellyfin did not answer at {server_url(url)} ({why}). Is the server on, and the "
                            f"address right?") from None
    if not raw.strip():
        return None
    try:
        return json.loads(raw)
    except ValueError:
        raise JellyfinError("Jellyfin's answer could not be read (is that address a Jellyfin server?).") from None


def sections(url, key, product="ProfMute"):
    """The server's libraries: [{"key" (its id), "title", "type" (movies / tvshows / ...), "locations": [server paths]}]."""
    folders = _ask(url, key, "/Library/VirtualFolders", product=product) or []
    if not isinstance(folders, list):
        raise JellyfinError("Jellyfin's list of libraries could not be read.")
    return [{"key": f.get("ItemId") or "", "title": f.get("Name") or "", "type": f.get("CollectionType") or "",
             "locations": [p for p in (f.get("Locations") or []) if isinstance(p, str) and p]}
            for f in folders if isinstance(f, dict)]


def check(url, key, product="ProfMute"):
    """Test the address and key. -> (server name, [library titles]). Raises JellyfinError."""
    info = _ask(url, "", "/System/Info/Public", product=product) or {}
    libs = sections(url, key, product)                  # this one needs the key
    return (info.get("ServerName") if isinstance(info, dict) else None) or server_url(url), [s["title"] for s in libs]


def _parts(path):
    return [p for p in re.split(r"[\\/]+", str(path)) if p]


def find_section(folder, libraries):
    """The library a local folder is in, as the server sees it. -> (section, the folder's path on the server), or
    None when it is in none of them. The location whose longest end appears in the folder wins (as for Plex)."""
    f = _parts(folder)
    fold = [p.casefold() for p in f]
    best = None
    for s in libraries:
        for loc in s["locations"]:
            lp = [p.casefold() for p in _parts(loc)]
            for n in range(len(lp), 0, -1):                   # the longest end of the location first
                at = next((i for i in range(len(fold) - n, -1, -1) if fold[i:i + n] == lp[-n:]), None)
                if at is not None:
                    if not best or n > best[0]:
                        sep = "\\" if "\\" in loc and "/" not in loc else "/"     # a server on Windows
                        best = (n, s, loc.rstrip("\\/") + "".join(sep + p for p in f[at + n:]))
                    break
    return (best[1], best[2]) if best else None


def scan(url, key, file, product="ProfMute"):
    """Tell Jellyfin about a new file (an edition). -> a line for the user, or None when it is in none of the server's
    libraries. Raises JellyfinError."""
    from pathlib import PurePath
    found = find_section(PurePath(file).parent, sections(url, key, product))
    if not found:
        return None
    s, folder = found
    sep = "\\" if "\\" in folder and "/" not in folder else "/"
    path = folder.rstrip("\\/") + sep + PurePath(file).name
    _ask(url, key, "/Library/Media/Updated", body={"Updates": [{"Path": path, "UpdateType": "Created"}]},
         product=product)
    return f"Jellyfin was told about \"{path}\" in its library \"{s['title']}\"."


def cast(url, key, movie, product="FamilyCut"):
    """A movie's characters: ["Character (played by Actor)"] (at most 40), or [] when the movie is in none of the
    server's libraries or Jellyfin does not have it. Raises JellyfinError."""
    from pathlib import PurePath
    movie = PurePath(movie)
    found = find_section(movie.parent, sections(url, key, product))
    if not found:
        return []
    s, folder = found
    m = re.match(r"(.+?)\s*\((\d{4})\)", movie.parent.name)
    title = m.group(1) if m else movie.stem
    answer = _ask(url, key, "/Items", {"ParentId": s["key"], "Recursive": "true", "IncludeItemTypes": "Movie",
                                       "Fields": "Path,People", "SearchTerm": title}, product=product) or {}
    want = folder.replace("\\", "/").rstrip("/").casefold()
    for item in (answer.get("Items") or []) if isinstance(answer, dict) else []:
        path = (item.get("Path") or "").replace("\\", "/")
        if path.rsplit("/", 1)[0].casefold() == want or path.rstrip("/").casefold() == want:
            return [f"{p.get('Role')} (played by {p.get('Name')})" for p in (item.get("People") or [])
                    if p.get("Type") == "Actor" and p.get("Role") and p.get("Name")][:40]
    return []
