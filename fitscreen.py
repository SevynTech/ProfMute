"""fitscreen - windows that fit the screen they are on, at any Windows scaling.

Shared by FamilyCut, ProfMute and SubSync: keep the three copies the same.

With Windows' text made bigger (Settings > Display > Scale, 125 % to 200 %) or a small screen (a laptop), a window
can need more room than the screen has, and what does not fit was simply cut off. So every window:
  - opens no bigger than the screen it is on, and never asks for a smallest size bigger than that (fit), and
  - puts its content in a ScrollArea: whatever does not fit can be scrolled to (scroll bars show only then).
Sizes are given as at 100 % and grow with the scaling (scale), as the text does.
"""
import ctypes
import tkinter as tk
from ctypes import wintypes
from tkinter import ttk


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD)]


def scale(widget):
    """Windows' scaling for text: 1.0 at 100 %, 1.5 at 150 %..."""
    try:
        return max(1.0, float(widget.tk.call("tk", "scaling")) * 72 / 96)
    except (tk.TclError, ValueError):
        return 1.0


def work_area(widget):
    """(left, top, width, height) of the screen the window is on, without the taskbar."""
    try:
        user32 = ctypes.WinDLL("user32")            # (its own copy: the argument types set here stay here)
        user32.GetParent.argtypes = [wintypes.HWND]
        user32.GetParent.restype = wintypes.HWND
        user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
        user32.MonitorFromWindow.restype = wintypes.HMONITOR
        user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MonitorInfo)]
        top = widget.winfo_toplevel()
        top.update_idletasks()
        hwnd = user32.GetParent(top.winfo_id()) or top.winfo_id()
        info = _MonitorInfo()
        info.cbSize = ctypes.sizeof(info)
        if user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(info)):   # 2: the nearest one
            r = info.rcWork
            return r.left, r.top, r.right - r.left, r.bottom - r.top
    except Exception:
        pass
    return 0, 0, widget.winfo_screenwidth(), widget.winfo_screenheight() - 48


FRAME_W, FRAME_H = 16, 40         # a window's border and title bar, around the size given to it


def fit(win, width, height, min_width=0, min_height=0, center=True, over=None):
    """A window's size as at 100 % scaling (grown with the scaling), no bigger than the screen it is on (over: the
    screen that window is on, for a window opened from it), and its smallest size the same way. center: placed in
    the middle of that screen (else where it is, moved in if it would stick out). A remembered size and place
    (restore_window) is put on after this. -> (width, height)"""
    s = scale(win)
    left, top, area_w, area_h = work_area(over if over is not None else win)
    w = int(min(width * s, area_w - FRAME_W))
    h = int(min(height * s, area_h - FRAME_H))
    win.minsize(int(min(min_width * s, area_w * 0.9)), int(min(min_height * s, area_h * 0.9)))
    if center:
        x, y = left + (area_w - w - FRAME_W) // 2, top + (area_h - h - FRAME_H) // 2
    else:
        win.update_idletasks()
        x = min(max(win.winfo_x(), left), left + area_w - w - FRAME_W)
        y = min(max(win.winfo_y(), top), top + area_h - h - FRAME_H)
    win.geometry(f"{w}x{h}+{max(left, x)}+{max(top, y)}")
    return w, h


def fit_dialog(win, area=None, over=None):
    """A dialog sized by what is in it, once built: no bigger than the screen it is on, and on that screen. area: the
    ScrollArea its content is in (its buttons outside it, so they stay in view): as big as the content, or as the
    screen allows, scrolled. over: the window it is opened from: placed over its middle, a third of the way down
    (else where it is), and moved onto that window's screen if it would stick out."""
    win.update_idletasks()
    left, top, area_w, area_h = work_area(over if over is not None else win)
    if area is not None:
        rw, rh = area.inner.winfo_reqwidth(), area.inner.winfo_reqheight()
        around_w = max(0, win.winfo_reqwidth() - area.winfo_reqwidth())      # (the buttons, the padding)
        around_h = max(0, win.winfo_reqheight() - area.winfo_reqheight())
        room_h = area_h - FRAME_H - around_h
        bar = area.vbar.winfo_reqwidth() if rh > room_h else 0
        area.canvas.configure(width=max(50, min(rw, area_w - FRAME_W - around_w - bar)),
                              height=max(50, min(rh, room_h)))
        win.update_idletasks()
    w, h = win.winfo_reqwidth(), win.winfo_reqheight()
    if over is not None:
        x = over.winfo_rootx() + (over.winfo_width() - w) // 2
        y = over.winfo_rooty() + (over.winfo_height() - h) // 3
    else:
        x, y = win.winfo_x(), win.winfo_y()
    x = min(max(x, left), max(left, left + area_w - w - FRAME_W))
    y = min(max(y, top), max(top, top + area_h - h - FRAME_H))
    win.geometry(f"+{x}+{y}")


class Flow(ttk.Frame):
    """A row of buttons (or any widgets made with this frame as their parent) that wraps onto more rows when it is
    narrower than they need. Pack it with fill="x": it asks only for the width of its widest widget, and takes the
    rest it is given. add() puts a widget in (gap: room before it), show() shows or hides one."""

    def __init__(self, parent, gap=6, row_gap=4, **kw):
        super().__init__(parent, **kw)
        self.items, self.hidden, self.gap, self.row_gap = [], set(), gap, row_gap
        self.pending = None
        self.bind("<Configure>", lambda e: self.later(), add="+")

    def add(self, widget, gap=None):
        self.items.append((widget, self.gap if gap is None else gap))
        widget.bind("<Configure>", lambda e: self.later(), add="+")      # its text changed: maybe its size
        self.later()
        return widget

    def show(self, widget, shown=True):
        (self.hidden.discard if shown else self.hidden.add)(widget)
        if not shown:
            widget.place_forget()
        self.later()

    def later(self):
        if self.pending is None:
            self.pending = self.after_idle(self.wrap)

    def wrap(self):
        self.pending = None
        if not self.winfo_exists():
            return
        room = self.winfo_width()
        shown = [(w, g) for w, g in self.items if w not in self.hidden]
        if room <= 1:                                     # not laid out yet: one row
            room = sum(w.winfo_reqwidth() + g for w, g in shown)
        x = y = row_h = widest = 0
        for w, g in shown:
            rw, rh = w.winfo_reqwidth(), w.winfo_reqheight()
            if x and x + g + rw > room:
                x, y, row_h = 0, y + row_h + self.row_gap, 0
            x += g if x else 0
            w.place(x=x, y=y)
            x, row_h, widest = x + rw, max(row_h, rh), max(widest, rw)
        size = (widest, y + row_h)
        if (int(self.cget("width") or 0), int(self.cget("height") or 0)) != size:
            self.configure(width=size[0], height=max(1, size[1]))

    def one_row(self):
        """The width all of it needs on one row."""
        shown = [(w, g) for w, g in self.items if w not in self.hidden]
        return sum(w.winfo_reqwidth() + g for w, g in shown) - (shown[0][1] if shown else 0)


class ScrollArea(ttk.Frame):
    """A frame whose content (put in .inner) scrolls when the window is too small for it, up and down and left and
    right; the scroll bars show only then. With room to spare the content fills the area, as a frame packed with
    fill="both", expand=True would. The mouse wheel scrolls it (Shift+wheel: sideways) wherever the pointer is
    over it, except over a list or text box that scrolls itself."""
    SELF_SCROLLING = {"Text", "Treeview", "Listbox", "TCombobox", "Canvas", "Scrollbar", "TScrollbar", "Spinbox",
                      "TSpinbox", "Entry", "TEntry"}

    def __init__(self, parent, bg=None, **kw):
        super().__init__(parent, **kw)
        bg = bg or ttk.Style(self).lookup("TFrame", "background") or None
        step = int(20 * scale(self))
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, bg=bg, yscrollincrement=step,
                                xscrollincrement=step)
        self.vbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.hbar = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=self.vbar.set, xscrollcommand=self.hbar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.inner = ttk.Frame(self.canvas)
        self.item = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.pending, self.sizes, self.held = None, None, 0
        self.inner.bind("<Configure>", self.later, add="+")
        self.canvas.bind("<Configure>", self.later, add="+")
        self.watch()
        top = self.winfo_toplevel()
        top.bind("<MouseWheel>", self.wheel, add="+")
        top.bind("<Shift-MouseWheel>", lambda e: self.wheel(e, sideways=True), add="+")

    def watch(self):
        """Content that got smaller sends no event (it is given the area's size anyway): looked at a few times a
        second, so the scroll bars go when they are not needed any more."""
        if not self.winfo_exists():
            return
        sizes = (self.canvas.winfo_width(), self.canvas.winfo_height(), self.inner.winfo_reqwidth(),
                 self.inner.winfo_reqheight())
        if sizes != self.sizes:
            self.later()
        self.after(250, self.watch)

    def later(self, _event=None):
        if self.pending is None:
            self.pending = self.after_idle(self.layout)

    def hold(self):
        """Not laid out again till release(): for a window that changes its content's size in steps (a size tried,
        then another), so the scroll bars do not come and go in between, which would make the window fit itself
        again, and so on."""
        self.held += 1

    def release(self):
        self.held = max(0, self.held - 1)
        self.later()

    def layout(self):
        self.pending = None
        if self.held or not self.winfo_exists():
            return
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        rw, rh = self.inner.winfo_reqwidth(), self.inner.winfo_reqheight()
        self.sizes = (cw, ch, rw, rh)
        if cw <= 1 or ch <= 1:
            return
        self.canvas.itemconfigure(self.item, width=max(cw, rw), height=max(ch, rh))
        self.canvas.configure(scrollregion=(0, 0, max(cw, rw), max(ch, rh)))
        for bar, need, where in ((self.vbar, rh > ch, dict(row=0, column=1, sticky="ns")),
                                 (self.hbar, rw > cw, dict(row=1, column=0, sticky="ew"))):
            if need and not bar.winfo_ismapped():
                bar.grid(**where)
            elif not need and bar.winfo_ismapped():
                bar.grid_remove()
        if rh <= ch:
            self.canvas.yview_moveto(0)
        if rw <= cw:
            self.canvas.xview_moveto(0)

    def holds(self, widget):
        w = widget
        while w is not None:
            if w is self.inner:
                return True
            w = getattr(w, "master", None)
        return False

    def wheel(self, event, sideways=False):
        try:
            widget = event.widget if isinstance(event.widget, tk.Misc) else self.nametowidget(event.widget)
        except (KeyError, tk.TclError):
            return
        if not self.holds(widget):
            return
        if widget.winfo_class() in self.SELF_SCROLLING:     # a list or text box: it scrolls itself, if it can
            try:
                view = (widget.xview() if sideways else widget.yview())
            except (AttributeError, tk.TclError):
                return
            if tuple(float(v) for v in view) != (0.0, 1.0):
                return
        bar = self.hbar if sideways else self.vbar
        if not bar.winfo_ismapped():
            return
        steps = -1 if event.delta > 0 else 1
        (self.canvas.xview_scroll if sideways else self.canvas.yview_scroll)(steps * 3, "units")

    def see(self, widget):
        """Scrolled so that this widget (inside the area) is in view."""
        self.update_idletasks()
        y, h = widget.winfo_rooty() - self.inner.winfo_rooty(), widget.winfo_height()
        top, view = self.canvas.canvasy(0), self.canvas.winfo_height()
        total = max(1, self.inner.winfo_height())
        if y < top:
            self.canvas.yview_moveto(y / total)
        elif y + h > top + view:
            self.canvas.yview_moveto(max(0, y + h - view) / total)
