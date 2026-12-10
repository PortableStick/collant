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


class Embedder:
    """Sort une fenêtre de la gestion du bureau et la place dans une fenêtre à nous.

    Qt ne sait pas le faire avec une fenêtre déjà gérée par GNOME : il faut d'abord
    la retirer (withdraw), puis la reparenter, comme le fait le protocole XEmbed.
    """

    def __init__(self):
        lib = _x()
        for name, args in (
            ("XWithdrawWindow", [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int]),
            ("XReparentWindow", [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_int, ctypes.c_int]),
            ("XMapWindow", [ctypes.c_void_p, ctypes.c_ulong]),
            ("XMoveResizeWindow", [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]),
            ("XSetInputFocus", [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]),
            ("XSync", [ctypes.c_void_p, ctypes.c_int]),
            ("XFlush", [ctypes.c_void_p]),
            ("XDefaultScreen", [ctypes.c_void_p]),
            ("XQueryPointer", [ctypes.c_void_p, ctypes.c_ulong] + [ctypes.c_void_p] * 7),
        ):
            getattr(lib, name).argtypes = args
        self.lib = lib
        self.dpy = lib.XOpenDisplay(None)
        self.wid = None

    def withdraw(self, wid):
        self.wid = wid
        self.lib.XWithdrawWindow(self.dpy, wid, self.lib.XDefaultScreen(self.dpy))
        self.lib.XSync(self.dpy, 0)

    def is_withdrawn(self):
        # le bureau a relâché la fenêtre quand elle n'a plus de WM_STATE « normal »
        state = _cardinals(self.lib, self.dpy, self.wid, b"WM_STATE")
        return not state or state[0] == 0

    def reparent(self, parent, w, h):
        self.lib.XReparentWindow(self.dpy, self.wid, parent, 0, 0)
        self.lib.XMoveResizeWindow(self.dpy, self.wid, 0, 0, max(1, w), max(1, h))
        self.lib.XMapWindow(self.dpy, self.wid)
        self.lib.XSync(self.dpy, 0)

    def resize(self, w, h):
        if self.wid:
            self.lib.XMoveResizeWindow(self.dpy, self.wid, 0, 0, max(1, w), max(1, h))
            self.lib.XFlush(self.dpy)

    def buttons_down(self):
        """Vrai si un bouton de la souris est enfoncé (ex. pendant qu'on déplace la fenêtre)."""
        if not self.dpy:
            return False
        root, child = ctypes.c_ulong(), ctypes.c_ulong()
        rx, ry, wx, wy = (ctypes.c_int() for _ in range(4))
        mask = ctypes.c_uint()
        self.lib.XQueryPointer(
            self.dpy, self.lib.XDefaultRootWindow(self.dpy), ctypes.byref(root), ctypes.byref(child),
            ctypes.byref(rx), ctypes.byref(ry), ctypes.byref(wx), ctypes.byref(wy), ctypes.byref(mask),
        )
        return bool(mask.value & (0x1F << 8))  # Button1Mask … Button5Mask

    def focus(self):
        if self.wid:
            self.lib.XSetInputFocus(self.dpy, self.wid, 2, 0)  # RevertToParent, CurrentTime
            self.lib.XFlush(self.dpy)

    def close(self):
        if self.dpy:
            self.lib.XCloseDisplay(self.dpy)
            self.dpy = None
        self.wid = None
