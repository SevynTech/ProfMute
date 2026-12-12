"""plexscan - ask a Plex Media Server to scan the folder a new edition (ProfMute Edition or FamilyCut Edition) was written to, so it shows up at once.

Plex often does not notice new files on a network share by itself. Given the server's address and a token (Plex's
password for apps) this tells the server to scan just that one folder (a "partial scan"), which takes seconds.
Only the server itself is contacted, never plex.tv, and the token goes in a request header, so it is never part of
an address, a message or a log.

The local folder (M:\\Media\\Clean Movies\\Iron Man (2008)) is matched to the server's own path for it
(/srv/media/Clean Movies/Iron Man (2008)) by the longest end of a library location that appears in it:
nothing to type in, wherever the drive is mounted on either side.

Standard library only. The same file is ProfMute's plexscan.py and FamilyCut's familycut_plex.py: keep them alike.
"""

import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET

PORT = 32400
TIMEOUT = 10        # seconds; a scan request answers at once, the scan itself runs on the server afterwards
TOKEN_HELP = ("To find your token: open Plex Web, pick any movie, choose ... > Get Info > View XML; the token is "
              "the text after \"X-Plex-Token=\" at the end of the page's address.")


class PlexError(Exception):
    """What went wrong, in words for the user (never with the token in it)."""


def server_url(text):
    """What was typed -> 'http://192.168.1.20:32400' ('' for nothing). Raises PlexError when it is not an address."""
    t = (text or "").strip().rstrip("/")
    if not t:
        return ""
    if "://" not in t:
        t = "http://" + t
    try:
        u = urllib.parse.urlsplit(t)
        port = u.port or PORT
    except ValueError:
        raise PlexError(f"\"{text.strip()}\" is not a server address (like 192.168.1.20 or 192.168.1.20:32400).")
    if u.scheme not in ("http", "https") or not u.hostname or re.search(r"\s", u.hostname):   # a pasted .../web: fine
        raise PlexError(f"\"{text.strip()}\" is not a server address (like 192.168.1.20 or 192.168.1.20:32400).")
    host = f"[{u.hostname}]" if ":" in u.hostname else u.hostname
    return f"{u.scheme}://{host}:{port}"


class _SameServer(urllib.request.HTTPRedirectHandler):
    """A redirect is only followed on the same server: the token would go along to any other."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
        if (new.hostname, new.port) != (old.hostname, old.port) or (new.scheme != old.scheme and new.scheme != "https"):
            raise PlexError(f"Plex was not asked: {old.netloc} sends on to another address, {new.scheme}://{new.netloc}. If "
                            f"that is your server, type that address instead.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _get(url, token, path, params=None, product="ProfMute"):
    q = urllib.parse.urlencode(params or {}, quote_via=urllib.parse.quote)
    req = urllib.request.Request(server_url(url) + path + ("?" + q if q else ""), headers={
        "X-Plex-Token": token.strip(), "Accept": "application/xml", "X-Plex-Product": product,
        "X-Plex-Client-Identifier": f"{product.lower()}-{uuid.getnode():x}"})
    try:
        with urllib.request.build_opener(_SameServer()).open(req, timeout=TIMEOUT) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise PlexError("Plex did not accept the token. " + TOKEN_HELP) from None
        raise PlexError(f"Plex answered with an error ({e.code} {e.reason}).") from None
    except (urllib.error.URLError, OSError) as e:
        why = getattr(e, "reason", None) or e
        raise PlexError(f"Plex did not answer at {server_url(url)} ({why}). Is the server on, and the address "
                        f"right?") from None


def _xml(data):
    try:
        return ET.fromstring(data)
    except ET.ParseError:
        raise PlexError("Plex's answer could not be read (is that address a Plex server?).") from None


def sections(url, token, product="ProfMute"):
    """The server's libraries: [{"key", "title", "type" (movie / show / ...), "locations": [server paths]}]."""
    root = _xml(_get(url, token, "/library/sections", product=product))
    return [{"key": d.get("key"), "title": d.get("title") or "", "type": d.get("type") or "",
             "locations": [loc.get("path") for loc in d.iter("Location") if loc.get("path")]}
            for d in root.iter("Directory") if d.get("key")]


def check(url, token, product="ProfMute"):
    """Test the address and token. -> (server name, [library titles]). Raises PlexError."""
    root = _xml(_get(url, token, "/", product=product))
    return root.get("friendlyName") or server_url(url), [s["title"] for s in sections(url, token, product)]


def _parts(path):
    return [p for p in re.split(r"[\\/]+", str(path)) if p]


def find_section(folder, libraries):
    """The library a local folder is in, as the server sees it. -> (section, the folder's path on the server), or
    None when it is in none of them. The location whose longest end appears in the folder wins."""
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
                        sep = "\\" if "\\" in loc and "/" not in loc else "/"     # a Plex server on Windows
                        best = (n, s, loc.rstrip("\\/") + "".join(sep + p for p in f[at + n:]))
                    break
    return (best[1], best[2]) if best else None


def scan(url, token, folder, product="ProfMute"):
    """Ask Plex to scan one folder. -> a line for the user, or None when the folder is in none of the server's
    libraries. Raises PlexError."""
    found = find_section(folder, sections(url, token, product))
    if not found:
        return None
    s, path = found
    _get(url, token, f"/library/sections/{s['key']}/refresh", {"path": path}, product)
    return f"Plex was asked to scan \"{path}\" in its library \"{s['title']}\"."
