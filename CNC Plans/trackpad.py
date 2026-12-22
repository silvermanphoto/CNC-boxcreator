"""Two fingers on a Mac's trackpad, as Blender takes them: a swipe turns the view, a swipe
with Shift moves it, a swipe with Command or Ctrl or a pinch zooms.

Tk 8.6 does not pass on what is needed for that. It rounds every swipe to whole steps,
reports a sideways swipe exactly as an up and down one with Shift held, and drops the pinch.
So the events are read from macOS before Tk's own handling is over, with rubicon-objc,
which wgpu brings along on a Mac. They wait in `waiting` for the view under the pointer to
take: the reading happens inside Tk's event loop, where no Tk call may be made.
"""

import sys
import time
from collections import deque, namedtuple

# kind is "orbit", "pan", "zoom" (a swipe), "pinch" or "wheel" (a mouse's wheel). x and y are
# points to the right and down, except that a pinch has its magnification in y and a wheel its steps.
Gesture = namedtuple("Gesture", "kind x y when")

waiting = deque(maxlen=256)

_SCROLL, _MAGNIFY = 22, 30                                  # NSEventType
_SHIFT, _CONTROL, _COMMAND = 1 << 17, 1 << 18, 1 << 20      # NSEventModifierFlags
_monitor = None
_kind = "orbit"                 # of the swipe now under way


def swipe_kind(flags):
    """What a swipe does with these keys held."""
    if flags & (_CONTROL | _COMMAND):
        return "zoom"
    return "pan" if flags & _SHIFT else "orbit"


def listen():
    """Start reading the trackpad, once for the whole app. False where that is not
    possible, and Tk's own wheel events are all there is."""
    global _monitor
    if _monitor is None and sys.platform == "darwin":
        try:
            _monitor = _start()
        except Exception as e:
            print(f"Trackpad gestures unavailable: {e!r}")
            _monitor = False
    return bool(_monitor)


def _start():
    from ctypes import c_bool, c_double, c_ulong
    from rubicon.objc import Block, ObjCClass
    from rubicon.objc.runtime import objc_id, send_message

    def seen(event):
        global _kind

        def ask(name, kind=c_double):
            return send_message(event, name, restype=kind, argtypes=[])

        now = time.monotonic()
        if ask("type", c_ulong) == _MAGNIFY:
            waiting.append(Gesture("pinch", 0.0, ask("magnification"), now))
            return event.value
        coasting = ask("momentumPhase", c_ulong)
        if not coasting and not ask("phase", c_ulong):
            waiting.append(Gesture("wheel", 0.0, ask("deltaY") or ask("deltaX"), now))
            return event.value
        if not coasting:            # a key pressed while the swipe coasts to a stop changes nothing
            _kind = swipe_kind(ask("modifierFlags", c_ulong))
        x, y = ask("scrollingDeltaX"), ask("scrollingDeltaY")
        if _kind == "orbit" and not ask("isDirectionInvertedFromDevice", c_bool):
            x, y = -x, -y           # the piece turns with the fingers, whichever way the Mac scrolls
        waiting.append(Gesture(_kind, x, y, now))
        return event.value

    monitor = ObjCClass("NSEvent").addLocalMonitorForEventsMatchingMask(
        1 << _SCROLL | 1 << _MAGNIFY, handler=Block(seen, objc_id, objc_id))
    if monitor is None:
        raise OSError("macOS gave no event monitor")
    return monitor
