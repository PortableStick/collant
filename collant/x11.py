"""Deux ou trois appels Xlib via ctypes, juste de quoi retrouver la fenêtre d'un processus."""

import ctypes
import ctypes.util

_lib = None


def _x():
    global _lib
    if _lib is None:
        path = ctypes.util.find_library("X11")
        if not path:
            raise OSError("libX11 introuvable")
        lib = ctypes.cdll.LoadLibrary(path)
        lib.XOpenDisplay.restype = ctypes.c_void_p
        lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
        lib.XDefaultRootWindow.restype = ctypes.c_ulong
        lib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        lib.XInternAtom.restype = ctypes.c_ulong
        lib.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        lib.XGetWindowProperty.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_long, ctypes.c_long,
            ctypes.c_int, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_void_p),
        ]
        lib.XFree.argtypes = [ctypes.c_void_p]
        lib.XCloseDisplay.argtypes = [ctypes.c_void_p]
        _lib = lib
    return _lib


def _cardinals(lib, dpy, win, atom_name):
    atom = lib.XInternAtom(dpy, atom_name, 0)
    actual_type = ctypes.c_ulong()
    actual_format = ctypes.c_int()
    nitems = ctypes.c_ulong()
    after = ctypes.c_ulong()
    data = ctypes.c_void_p()
    ok = lib.XGetWindowProperty(
        dpy, win, atom, 0, 4096, 0, 0,  # 0 = AnyPropertyType
        ctypes.byref(actual_type), ctypes.byref(actual_format),
        ctypes.byref(nitems), ctypes.byref(after), ctypes.byref(data),
    )
    if ok != 0 or not data.value:
        return []
    # les propriétés en 32 bits sont rendues sous forme de « long » C
    values = list((ctypes.c_ulong * nitems.value).from_address(data.value)) if actual_format.value == 32 else []
    lib.XFree(data)
    return values


def window_of_pid(pid):
    """Renvoie l'id X11 de la fenêtre principale du processus, ou None."""
    lib = _x()
    dpy = lib.XOpenDisplay(None)
    if not dpy:
        return None
    try:
        root = lib.XDefaultRootWindow(dpy)
        for win in _cardinals(lib, dpy, root, b"_NET_CLIENT_LIST"):
            pids = _cardinals(lib, dpy, win, b"_NET_WM_PID")
            if pids and pids[0] == pid:
                return win
        return None
    finally:
        lib.XCloseDisplay(dpy)


class _ClientMessage(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
        ("display", ctypes.c_void_p), ("window", ctypes.c_ulong), ("message_type", ctypes.c_ulong),
        ("format", ctypes.c_int), ("data", ctypes.c_long * 5),
    ]


class _XEvent(ctypes.Union):
    _fields_ = [("xclient", _ClientMessage), ("pad", ctypes.c_long * 24)]


class Follower:
    """Pilote la fenêtre du simulateur, qui reste une fenêtre à part entière :
    sans bordure, rattachée au post-it, hors de la barre des tâches, et placée
    à la main sur la zone prévue du post-it.

    (La reparenter dans le post-it, façon XEmbed, empêchait GNOME de déplacer
    le post-it et la détruisait quand Qt recréait sa fenêtre.)
    """

    ADD, REMOVE = 1, 0

    def __init__(self, wid):
        lib = _x()
        for name, args in (
            ("XMoveResizeWindow", [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]),
            ("XMapWindow", [ctypes.c_void_p, ctypes.c_ulong]),
            ("XRaiseWindow", [ctypes.c_void_p, ctypes.c_ulong]),
            ("XWithdrawWindow", [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int]),
            ("XSetTransientForHint", [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong]),
            ("XChangeProperty", [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_int,
                                 ctypes.c_int, ctypes.c_void_p, ctypes.c_int]),
            ("XSendEvent", [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long, ctypes.c_void_p]),
            ("XDefaultScreen", [ctypes.c_void_p]),
            ("XSync", [ctypes.c_void_p, ctypes.c_int]),
            ("XFlush", [ctypes.c_void_p]),
            ("XQueryPointer", [ctypes.c_void_p, ctypes.c_ulong] + [ctypes.c_void_p] * 7),
            ("XTranslateCoordinates", [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
                                       ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
                                       ctypes.POINTER(ctypes.c_ulong)]),
        ):
            getattr(lib, name).argtypes = args
        self.lib = lib
        self.dpy = lib.XOpenDisplay(None)
        self.root = lib.XDefaultRootWindow(self.dpy)
        self.wid = wid
        self.owner = None
        self.visible = True

    def _atom(self, name):
        return self.lib.XInternAtom(self.dpy, name.encode(), 0)

    def _wm_state(self, action, *states):
        ev = _XEvent()
        m = ev.xclient
        m.type = 33  # ClientMessage
        m.send_event = 1
        m.display = self.dpy
        m.window = self.wid
        m.message_type = self._atom("_NET_WM_STATE")
        m.format = 32
        m.data[0] = action
        m.data[1] = self._atom(states[0])
        m.data[2] = self._atom(states[1]) if len(states) > 1 else 0
        m.data[3] = 1  # demande venant d'une application normale
        mask = (1 << 19) | (1 << 20)  # SubstructureNotify | SubstructureRedirect
        self.lib.XSendEvent(self.dpy, self.root, 0, mask, ctypes.byref(ev))

    def setup(self, owner_wid, above):
        """Pas de bordure, rattachée au post-it, invisible dans la barre des tâches."""
        hints = (ctypes.c_long * 5)(2, 0, 0, 0, 0)  # flags=decorations, decorations=0
        motif = self._atom("_MOTIF_WM_HINTS")
        self.lib.XChangeProperty(self.dpy, self.wid, motif, motif, 32, 0, hints, 5)
        self.set_owner(owner_wid)
        self._wm_state(self.ADD, "_NET_WM_STATE_SKIP_TASKBAR", "_NET_WM_STATE_SKIP_PAGER")
        self.set_above(above)
        self.lib.XSync(self.dpy, 0)

    def set_owner(self, owner_wid):
        # « transient » : GNOME la garde au-dessus du post-it
        if owner_wid == self.owner:
            return
        self.owner = owner_wid
        self.lib.XSetTransientForHint(self.dpy, self.wid, owner_wid)
        self.lib.XFlush(self.dpy)

    def ensure_states(self, above):
        """Renvoie les états manquants. GNOME ignore ceux demandés avant d'avoir pris la
        fenêtre en charge, et les efface quand elle est masquée puis réaffichée."""
        current = set(_cardinals(self.lib, self.dpy, self.wid, b"_NET_WM_STATE"))
        skip = [n for n in ("_NET_WM_STATE_SKIP_TASKBAR", "_NET_WM_STATE_SKIP_PAGER")
                if self._atom(n) not in current]
        if skip:
            self._wm_state(self.ADD, *skip)
        if self._atom("_NET_WM_STATE_DEMANDS_ATTENTION") in current:
            # sinon GNOME affiche une notification « Epsilon est prêt »
            self._wm_state(self.REMOVE, "_NET_WM_STATE_DEMANDS_ATTENTION")
        if (self._atom("_NET_WM_STATE_ABOVE") in current) != above:
            self._wm_state(self.ADD if above else self.REMOVE, "_NET_WM_STATE_ABOVE")
        self.lib.XFlush(self.dpy)
        return not skip

    def set_above(self, on):
        self._wm_state(self.ADD if on else self.REMOVE, "_NET_WM_STATE_ABOVE")
        self.lib.XFlush(self.dpy)

    def window_pos(self, wid):
        """Position réelle (coin haut-gauche, en pixels écran) d'une fenêtre, lue auprès de X11."""
        x, y, child = ctypes.c_int(), ctypes.c_int(), ctypes.c_ulong()
        self.lib.XTranslateCoordinates(self.dpy, wid, self.root, 0, 0,
                                       ctypes.byref(x), ctypes.byref(y), ctypes.byref(child))
        return x.value, y.value

    def place(self, x, y, w, h):
        # on ne déplace que si la fenêtre n'est pas déjà au bon endroit (position réelle)
        if self.window_pos(self.wid) == (x, y) and getattr(self, "_size", None) == (w, h):
            return
        self._size = (w, h)
        self.lib.XMoveResizeWindow(self.dpy, self.wid, x, y, max(1, w), max(1, h))
        self.lib.XFlush(self.dpy)

    def buttons_down(self):
        """Vrai si un bouton de la souris est enfoncé (ex. pendant un glisser)."""
        root, child = ctypes.c_ulong(), ctypes.c_ulong()
        rx, ry, wx, wy = (ctypes.c_int() for _ in range(4))
        mask = ctypes.c_uint()
        self.lib.XQueryPointer(self.dpy, self.root, ctypes.byref(root), ctypes.byref(child), ctypes.byref(rx),
                               ctypes.byref(ry), ctypes.byref(wx), ctypes.byref(wy), ctypes.byref(mask))
        return bool(mask.value & (0x1F << 8))

    def raise_(self):
        self.lib.XRaiseWindow(self.dpy, self.wid)
        self.lib.XFlush(self.dpy)

    def hide(self):
        if self.visible:
            self.lib.XWithdrawWindow(self.dpy, self.wid, self.lib.XDefaultScreen(self.dpy))
            self.lib.XFlush(self.dpy)
            self.visible = False

    def show(self, above):
        if not self.visible:
            # fenêtre retirée : le bureau a effacé ses états, on les pose avant de l'afficher
            names = ["_NET_WM_STATE_SKIP_TASKBAR", "_NET_WM_STATE_SKIP_PAGER"] + (["_NET_WM_STATE_ABOVE"] if above else [])
            atoms = (ctypes.c_ulong * len(names))(*[self._atom(n) for n in names])
            self.lib.XChangeProperty(self.dpy, self.wid, self._atom("_NET_WM_STATE"), 4, 32, 0, atoms, len(names))  # 4 = XA_ATOM
            self.lib.XMapWindow(self.dpy, self.wid)
            self.lib.XFlush(self.dpy)
            self.visible = True

    def close(self):
        if self.dpy:
            self.lib.XCloseDisplay(self.dpy)
            self.dpy = None
