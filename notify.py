"""Notifications on your phone through ntfy (https://ntfy.sh, or an ntfy server of your own): ProfMute and FamilyCut
tell you when they are waiting for you or done. The same file in both programs.

Nothing is sent unless a topic is set, and only the server named in the settings is contacted. The settings are a
dict: {"server", "topic", "user", "password", "events": {event: on}}; the password may be an access token instead
(with no user name). Sending never stops the program: it happens in the background, and a failure is only noted.
"""
import base64
import json
import threading
import tkinter as tk
import urllib.error
import urllib.request
from tkinter import ttk

SERVER = "https://ntfy.sh"
TIMEOUT = 10
URGENT, HIGH, NORMAL = 5, 4, 3       # ntfy's priorities (1 = min .. 5 = max)


class NotifyError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: the login would go along to wherever it points, and the message would get lost."""
    def redirect_request(self, *_):
        return None


def server_url(text):
    """What was typed -> a base address: "ntfy.example.com" -> "https://ntfy.example.com"; empty -> ntfy.sh."""
    text = (text or "").strip().rstrip("/")
    if not text:
        return SERVER
    if "://" not in text:
        text = "https://" + text
    if not text.lower().startswith(("http://", "https://")):
        raise NotifyError("The ntfy server address must start with http:// or https://")
    return text


def clean(cfg):
    """Settings as saved -> the same with every key there ({} when nothing usable is set)."""
    if not isinstance(cfg, dict) or not str(cfg.get("topic") or "").strip():
        return {}
    events = cfg.get("events") if isinstance(cfg.get("events"), dict) else {}
    return {"server": str(cfg.get("server") or SERVER).strip() or SERVER, "topic": str(cfg["topic"]).strip(),
            "user": str(cfg.get("user") or "").strip(), "password": str(cfg.get("password") or ""),
            "events": {str(k): bool(v) for k, v in events.items()}}


def publish(cfg, title, message, priority=NORMAL, tags=(), product="ProfMute"):
    """Send one notification now (waits for the server). Raises NotifyError with a plain explanation."""
    cfg = clean(cfg)
    if not cfg:
        raise NotifyError("Fill in a topic first.")
    body = json.dumps({"topic": cfg["topic"], "title": title, "message": message, "priority": int(priority),
                       "tags": list(tags)}).encode("utf-8")
    headers = {"Content-Type": "application/json", "User-Agent": product}
    if cfg["user"]:
        pair = f"{cfg['user']}:{cfg['password']}".encode("utf-8")
        headers["Authorization"] = "Basic " + base64.b64encode(pair).decode("ascii")
    elif cfg["password"]:
        headers["Authorization"] = "Bearer " + cfg["password"].strip()
    req = urllib.request.Request(server_url(cfg["server"]) + "/", data=body, headers=headers, method="POST")
    try:
        with urllib.request.build_opener(_NoRedirect()).open(req, timeout=TIMEOUT) as r:
            r.read()
    except urllib.error.HTTPError as e:
        if 300 <= e.code < 400:
            raise NotifyError(f"The ntfy server says it has moved to {e.headers.get('Location') or 'another address'}: "
                              f"type that address as the server.") from None
        if e.code in (401, 403):
            raise NotifyError("The ntfy server refused: check the user name and password or access token "
                              "(this topic may need them).") from None
        if e.code == 429:
            raise NotifyError("The ntfy server says too many messages were sent; try again later.") from None
        raise NotifyError(f"The ntfy server answered with an error ({e.code}).") from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        reason = getattr(e, "reason", e)
        raise NotifyError(f"The ntfy server could not be reached ({reason}).") from None


def send(cfg, event, title, message, priority=NORMAL, tags=(), product="ProfMute", said=None):
    """Send in the background if a topic is set and this event is ticked. said(text): told if it fails."""
    cfg = clean(cfg)
    if not cfg or not cfg["events"].get(event):
        return False

    def work():
        try:
            publish(cfg, title, message, priority, tags, product)
        except NotifyError as e:
            if said:
                said(f"Notification not sent: {e}")
    threading.Thread(target=work, daemon=True).start()
    return True


def rows(box, row, cfg, product, events, note=""):
    """The notification rows of a settings window (grid rows from row, 3 columns): server, topic, user, password
    or access token (hidden unless "Show"), what to be told about, and a Test button. events = [(event, label,
    on by default)]. -> get(): the settings as typed (raises NotifyError if the server address is wrong)."""
    cfg = cfg if isinstance(cfg, dict) else {}
    saved_events = cfg.get("events") if isinstance(cfg.get("events"), dict) else {}
    ttk.Label(box, text="Notifications (optional)", style="Head.TLabel").grid(row=row, column=0, columnspan=3,
                                                                             sticky="w", pady=(0, 6))
    ttk.Label(box, wraplength=640, justify="left", text=(
        f"{product} can tell your phone when it is waiting for you or done, through ntfy: install the ntfy app "
        f"(Android or iPhone), subscribe to a topic, and type the same topic here. Use ntfy.sh, which is free, or "
        f"your own ntfy server.{note}")).grid(row=row + 1, column=0, columnspan=3, sticky="w")
    server = tk.StringVar(value=cfg.get("server") or SERVER)
    topic = tk.StringVar(value=cfg.get("topic") or "")
    user = tk.StringVar(value=cfg.get("user") or "")
    password = tk.StringVar(value=cfg.get("password") or "")
    status = tk.StringVar()
    fields = (("Server", server, ""), ("Topic", topic, ""), ("User name", user, ""),
              ("Password or token", password, "•"))
    entries = []
    for r, (label, var, show) in enumerate(fields, row + 2):
        ttk.Label(box, text=label).grid(row=r, column=0, sticky="w", pady=(10 if r == row + 2 else 4, 4))
        entry = ttk.Entry(box, textvariable=var, width=60, show=show)
        entry.grid(row=r, column=1, sticky="ew", padx=8, pady=(10 if r == row + 2 else 4, 4))
        entries.append(entry)
    shown = tk.BooleanVar(value=False)
    ttk.Checkbutton(box, text="Show", variable=shown,
                    command=lambda: entries[3].configure(show="" if shown.get() else "•")).grid(
        row=row + 5, column=2, sticky="w")
    ttk.Label(box, style="Muted.TLabel", wraplength=560, justify="left", text=(
        "Anyone who knows a topic on ntfy.sh can read it, so pick a long name nobody would guess, or use your own "
        "server. The messages name the movie. User name and password: only for a server or topic that needs them; "
        "an access token goes in the password box with no user name. Nothing is sent while the topic is empty, and "
        "only this server is contacted.")).grid(row=row + 6, column=1, columnspan=2, sticky="w", padx=8, pady=(4, 0))

    ttk.Label(box, text="Tell me").grid(row=row + 7, column=0, sticky="nw", pady=(12, 0))
    ticks = ttk.Frame(box)
    ticks.grid(row=row + 7, column=1, columnspan=2, sticky="w", padx=8, pady=(12, 0))
    event_vars = {}
    for key, label, default in events:
        var = event_vars[key] = tk.BooleanVar(value=bool(saved_events.get(key, default)))
        ttk.Checkbutton(ticks, text=label, variable=var).pack(anchor="w", pady=1)

    def get():
        return {"server": server_url(server.get()), "topic": topic.get().strip(), "user": user.get().strip(),
                "password": password.get(), "events": {k: v.get() for k, v in event_vars.items()}}

    def test():
        try:
            now = get()
        except NotifyError as e:
            return status.set(str(e))
        if not now["topic"]:
            return status.set("Fill in a topic first.")
        status.set("Sending...")
        button.state(["disabled"])
        answer = []

        def work():
            try:
                publish(now, f"{product}: test", f"Notifications from {product} arrive here.", NORMAL,
                        ("white_check_mark",), product)
                answer.append("Sent. It should be on your phone in a few seconds.")
            except NotifyError as e:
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

    button = ttk.Button(box, text="Send a test", command=test)
    button.grid(row=row + 8, column=0, sticky="w", pady=(12, 0))
    ttk.Label(box, textvariable=status, wraplength=560, justify="left").grid(row=row + 8, column=1, columnspan=2,
                                                                            sticky="w", padx=8, pady=(12, 0))
    return get
