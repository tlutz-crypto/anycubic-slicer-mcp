"""Drive the Anycubic Slicer Next window: open it with chosen presets, restart it, take a screenshot
of it, and click inside it.

Everything else in this server works without the window. These tools exist for what only the window
does: showing the user a slice, sending a print from its device tab, or settings the command line
can't reach. Screenshots and clicks are limited to the slicer's own window, and clicks only land when
the slicer is the frontmost app.

macOS: screenshots need Screen Recording permission and clicks need Accessibility permission for the
app that runs this server (System Settings > Privacy & Security). Windows: no permission needed; the
screenshot is of the screen area under the slicer window (so it's brought to the front first), text is
read with the built-in Windows OCR, and clicks are refused unless the slicer is the foreground app.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from .install import Install

IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform.startswith("win")
OWNER_HINTS = ("AnycubicSlicerNext", "Anycubic Slicer Next")
TITLE_BAR_PT = 30  # macOS title bar with the close/minimise/zoom buttons; never clicked
KEYS = {"return": 36, "enter": 36, "escape": 53, "tab": 48, "space": 49, "delete": 51}


class WindowError(ValueError):
    pass


# ------------------------------------------------------------------ process
def running(install: Install) -> bool:
    name = install.executable.name
    if IS_WIN:
        # bytes, not text: German tasklist says 'ausgeführt' in the OEM code page, which text mode can't decode
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {name}"], capture_output=True,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout or b""
        return name.lower() in out.decode("ascii", "ignore").lower()
    return subprocess.run(["pgrep", "-f", str(install.executable)], capture_output=True).returncode == 0


def _bundle(install: Install) -> Path:
    exe = install.executable
    return exe.parents[2] if exe.parent.name == "MacOS" else exe


def launch(install: Install, path: Path | None = None) -> None:
    if not install.executable.is_file():
        raise WindowError(f"Anycubic Slicer Next not found at {install.executable}.")
    if IS_MAC:
        subprocess.run(["open", "-a", str(_bundle(install)), *([str(path)] if path else [])], check=True)
    else:
        subprocess.Popen([str(install.executable), *([str(path)] if path else [])],
                         creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))


def bring_to_front(install: Install) -> None:
    if IS_MAC:
        subprocess.run(["open", "-a", str(_bundle(install))], check=False)
        time.sleep(1.2)
    elif IS_WIN:
        wins = [w for w in _win_list() if _is_slicer(w) and (w["iconic"] or (w["w"] > 200 and w["h"] > 200))]
        iconic = [w for w in wins if w["iconic"]]
        if not iconic and _front_is_slicer():
            return  # an open dropdown or dialog is its own window; refocusing the main window would close it
        if wins:  # a minimised main window is restored first (SW_RESTORE, no user action needed)
            _win_front(iconic[0] if iconic else max(wins, key=lambda w: w["w"] * w["h"]))


def quit_slicer(install: Install, wait_s: float = 20.0) -> dict[str, Any]:
    """Ask the slicer to quit the way the user would. Never forces it: if it's asking whether to save the
    project, it stays open and the user answers."""
    if not running(install):
        return {"quit": True, "was_running": False}
    if IS_MAC:
        try:  # "quit" is the same Apple Event as Cmd-Q; it returns only after the app answers
            subprocess.run(["osascript", "-e", f'tell application "{_bundle(install).stem}" to quit'],
                           capture_output=True, timeout=wait_s)
        except subprocess.TimeoutExpired:
            pass
    elif IS_WIN:
        # WM_CLOSE to the main window = clicking its X (taskkill without /F didn't reach this slicer's window)
        wins = [w for w in _win_list() if _is_slicer(w) and (w["iconic"] or (w["w"] > 200 and w["h"] > 200))]
        if wins:
            u, _, _ = _w32()
            u.PostMessageW(max(wins, key=lambda w: w["w"] * w["h"])["id"], 0x0010, 0, 0)
    end = time.monotonic() + wait_s
    while time.monotonic() < end and running(install):
        time.sleep(0.5)
    if running(install):
        return {"quit": False, "was_running": True,
                "reason": "The slicer is still open: it's probably asking whether to save the current project. Look with "
                          "slicer_screenshot and let the user answer that dialog, then try again."}
    return {"quit": True, "was_running": True}


# ------------------------------------------------------------------ preset selection
def select_presets(install: Install, printer: str, process: str | None, filaments: list[str] | None,
                   colours: list[str] | None) -> Path:
    """Write the printer/process/filament selection into the slicer's settings file, which it reads when it
    starts. Only while it's closed, since it rewrites the file on exit. Keeps a backup next to it."""
    if running(install):
        raise WindowError("The slicer is open; it would overwrite the selection when it quits. Use restart_slicer.")
    from .presets import dump_conf, has_checksum, read_conf
    conf_path = install.config_file
    conf = read_conf(conf_path)
    if conf is None:
        raise WindowError(f"Couldn't read the slicer's settings file {conf_path}; nothing was changed.")
    checksum = has_checksum(conf_path)
    blocks = conf.get("anycubic_presets")
    if not isinstance(blocks, list):
        blocks = []
    block = next((b for b in blocks if isinstance(b, dict) and b.get("machine") == printer), None)
    if block is None:
        template = next((b for b in blocks if isinstance(b, dict)), {})
        block = {k: v for k, v in template.items() if k.startswith("flush_") or k == "curr_bed_type"}
        block["machine"] = printer
    else:
        blocks.remove(block)
    if process:
        block["process"] = process
    if filaments:
        for k in [k for k in block if re.fullmatch(r"filament_\d\d", k)]:
            del block[k]
        block["filament"] = filaments[0]  # the slicer's own layout: filament, filament_01, filament_02, ...
        for i, f in enumerate(filaments[1:], start=1):
            block[f"filament_{i:02d}"] = f
        old = [c for c in re.split(r"[;,]", str(block.get("filament_colors") or "")) if c]
        cols = list(colours or old)[: len(filaments)]
        cols += ["#FFFFFF"] * (len(filaments) - len(cols))
        block["filament_colors"] = ",".join(c.upper() for c in cols)
    blocks.insert(0, block)  # the slicer reads the first entry as the current selection
    conf["anycubic_presets"] = blocks
    if isinstance(conf.get("presets"), dict):
        conf["presets"]["machine"] = printer
    backup = conf_path.with_name(conf_path.name + ".bak-acmcp")
    shutil.copy2(conf_path, backup)
    tmp = conf_path.with_name(conf_path.name + ".tmp-acmcp")
    tmp.write_text(dump_conf(conf, checksum), encoding="utf-8")  # text mode: CRLF on Windows, like the slicer
    tmp.replace(conf_path)
    return backup


# ------------------------------------------------------------------ macOS window, screenshot, click
def _quartz():
    try:
        import Quartz  # pyobjc-framework-Quartz, installed on macOS with this package
    except ImportError as exc:
        raise WindowError("Window control needs pyobjc-framework-Quartz (pip install pyobjc-framework-Quartz).") from exc
    return Quartz


def _windows_front_to_back() -> list[dict[str, Any]]:
    Q = _quartz()
    opts = Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements
    out = []
    for w in Q.CGWindowListCopyWindowInfo(opts, Q.kCGNullWindowID) or []:
        if int(w.get("kCGWindowLayer", 1)) != 0:
            continue
        b = w.get("kCGWindowBounds") or {}
        out.append({"id": int(w["kCGWindowNumber"]), "owner": str(w.get("kCGWindowOwnerName", "")),
                    "pid": int(w.get("kCGWindowOwnerPID", 0)), "title": str(w.get("kCGWindowName") or ""),
                    "x": float(b.get("X", 0)), "y": float(b.get("Y", 0)),
                    "w": float(b.get("Width", 0)), "h": float(b.get("Height", 0))})
    return out


def _is_slicer(w: dict[str, Any]) -> bool:
    return any(h.lower() in w["owner"].lower() for h in OWNER_HINTS)


# ------------------------------------------------------------------ Windows window, screenshot, click (ctypes only)
VK = {"return": 0x0D, "enter": 0x0D, "escape": 0x1B, "tab": 0x09, "space": 0x20, "delete": 0x2E}
WIN_BUTTONS = (170, 44)  # min/max/close sit top right in the slicer's own top bar (px at 100 % scaling); never clicked
_W32: dict[str, Any] = {}


def _w32():
    """user32/kernel32/dwmapi with argtypes set (HWNDs and handles are pointer-sized on 64-bit)."""
    if _W32:
        return _W32["u"], _W32["k"], _W32["d"]
    import ctypes
    from ctypes import wintypes as wt
    u, k, d = ctypes.windll.user32, ctypes.windll.kernel32, ctypes.windll.dwmapi
    try:  # per-monitor DPI awareness: window rects, screenshots and clicks all in real pixels
        u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass
    for fn, args, res in (
            (u.IsWindowVisible, [wt.HWND], wt.BOOL), (u.IsIconic, [wt.HWND], wt.BOOL),
            (u.GetWindowThreadProcessId, [wt.HWND, ctypes.POINTER(wt.DWORD)], wt.DWORD),
            (u.GetWindowRect, [wt.HWND, ctypes.POINTER(wt.RECT)], wt.BOOL),
            (u.GetWindowTextLengthW, [wt.HWND], ctypes.c_int),
            (u.GetWindowTextW, [wt.HWND, wt.LPWSTR, ctypes.c_int], ctypes.c_int),
            (u.SetForegroundWindow, [wt.HWND], wt.BOOL), (u.ShowWindow, [wt.HWND, ctypes.c_int], wt.BOOL),
            (u.GetForegroundWindow, [], wt.HWND), (u.GetDpiForWindow, [wt.HWND], wt.UINT),
            (u.SetCursorPos, [ctypes.c_int, ctypes.c_int], wt.BOOL),
            (u.PostMessageW, [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM], wt.BOOL),
            (k.OpenProcess, [wt.DWORD, wt.BOOL, wt.DWORD], wt.HANDLE), (k.CloseHandle, [wt.HANDLE], wt.BOOL),
            (k.QueryFullProcessImageNameW, [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)], wt.BOOL),
            (d.DwmGetWindowAttribute, [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD], ctypes.c_long)):
        fn.argtypes, fn.restype = args, res
    _W32.update(u=u, k=k, d=d)
    return u, k, d


def _exe_name(pid: int) -> str:
    import ctypes
    from ctypes import wintypes as wt
    _, k, _ = _w32()
    h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf, size = ctypes.create_unicode_buffer(1024), wt.DWORD(1024)
        return Path(buf.value).name if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)) else ""
    finally:
        k.CloseHandle(h)


def _win_info(hwnd) -> dict[str, Any]:
    import ctypes
    from ctypes import wintypes as wt
    u, _, d = _w32()
    pid = wt.DWORD()
    u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    r = wt.RECT()
    # DWMWA_EXTENDED_FRAME_BOUNDS = the visible frame, without Windows 10/11's invisible resize border
    if d.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) != 0:
        u.GetWindowRect(hwnd, ctypes.byref(r))
    n = u.GetWindowTextLengthW(hwnd)
    title = ctypes.create_unicode_buffer(n + 1)
    u.GetWindowTextW(hwnd, title, n + 1)
    return {"id": hwnd, "pid": pid.value, "owner": _exe_name(pid.value), "title": title.value,
            "x": float(r.left), "y": float(r.top), "w": float(r.right - r.left), "h": float(r.bottom - r.top),
            "iconic": bool(u.IsIconic(hwnd))}


def _win_list() -> list[dict[str, Any]]:
    """Visible top-level windows, front to back (EnumWindows walks the Z-order from the top)."""
    import ctypes
    from ctypes import wintypes as wt
    u, _, _ = _w32()
    hwnds: list = []
    cb = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)(lambda h, _: hwnds.append(h) or True)
    u.EnumWindows(cb, 0)
    return [_win_info(h) for h in hwnds if h and u.IsWindowVisible(h)]


def _win_foreground() -> dict[str, Any] | None:
    u, _, _ = _w32()
    h = u.GetForegroundWindow()
    return _win_info(h) if h else None


def _win_front(w: dict[str, Any]) -> None:
    u, _, _ = _w32()
    if w["iconic"]:
        u.ShowWindow(w["id"], 9)  # SW_RESTORE
    if not u.SetForegroundWindow(w["id"]):
        # Windows only lets the foreground app hand over focus; a key event makes this process count as active.
        u.keybd_event(0x12, 0, 0, 0)  # Alt down/up
        u.keybd_event(0x12, 0, 2, 0)
        u.SetForegroundWindow(w["id"])
    time.sleep(0.6)


def _front_is_slicer() -> bool:
    if IS_WIN:
        fg = _win_foreground()
        return fg is not None and _is_slicer(fg)
    top = next(iter(_windows_front_to_back()), None)
    return top is not None and _is_slicer(top)


LOGIN_HINTS = ("login expired", "log in again", "please log in", "sign in again", "session expired",
               "anmeldung abgelaufen", "erneut anmelden", "bitte anmelden")


def login_prompt(texts: list[str]) -> str | None:
    """The text that shows an Anycubic cloud sign-in prompt, if any (window title or OCR line)."""
    return next((t for t in texts if any(h in norm(t) for h in LOGIN_HINTS)), None)


def other_windows() -> list[str]:
    """Titles of the slicer's other visible windows (dialogs) next to its main window; Windows only."""
    if not IS_WIN:
        return []
    wins = [w for w in _win_list() if _is_slicer(w) and not w["iconic"]]
    if len(wins) < 2:
        return []
    main = max(wins, key=lambda w: w["w"] * w["h"])
    return [w["title"] for w in wins if w is not main and w["title"]]


def in_window_buttons(win: dict[str, Any], sx: float, sy: float, scale: float = 1.0) -> bool:
    """True for a screen point on the slicer's own minimise/maximise/close buttons (Windows)."""
    bw, bh = WIN_BUTTONS
    return sy - win["y"] < bh * scale and win["x"] + win["w"] - sx < bw * scale


def slicer_window(install: Install, front: bool = True) -> dict[str, Any]:
    if not (IS_MAC or IS_WIN):
        raise WindowError("Screenshots and clicks are supported on macOS and Windows only.")
    if not running(install):
        raise WindowError("Anycubic Slicer Next isn't running. Open it with open_in_slicer or restart_slicer.")
    if IS_WIN:
        deadline = time.monotonic() + (25.0 if front else 0.0)  # a fresh start shows its window after ~10-20 s
        while True:
            if front:
                bring_to_front(install)
            wins = [w for w in _win_list() if _is_slicer(w) and not w["iconic"] and w["w"] > 200 and w["h"] > 200]
            if wins or time.monotonic() >= deadline:
                break
            time.sleep(1.0)
        if not wins:
            if any(_is_slicer(w) and w["iconic"] for w in _win_list()):
                raise WindowError("The slicer window is minimised and Windows didn't restore it. Ask the user to click "
                                  "Anycubic Slicer Next in the taskbar once, then try again.")
            raise WindowError("The slicer is running but shows no window yet (still starting, or only in the tray). "
                              "Wait a moment and try again.")
        return max(wins, key=lambda w: w["w"] * w["h"])
    if front:
        bring_to_front(install)
    # A full-screen slicer lives on its own Space; switching there animates for about a second, and until it ends
    # the window isn't on screen. Wait for it rather than guess.
    deadline = time.monotonic() + (4.0 if front else 0.0)
    while True:
        wins = [w for w in _windows_front_to_back() if _is_slicer(w) and w["w"] > 200 and w["h"] > 200]
        if wins or time.monotonic() >= deadline:
            break
        time.sleep(0.25)
    if not wins:
        raise WindowError("The slicer has no window on this screen. It may be minimised or on another Space.")
    return max(wins, key=lambda w: w["w"] * w["h"])


def screenshot(install: Install, out: Path, max_px: int = 1600, ocr: bool = False) -> dict[str, Any]:
    """Capture only the slicer's window. Returns the image path and how image pixels map to the screen. With ocr,
    also the window's text ("items"), read at full resolution and given in the saved image's pixels."""
    win = slicer_window(install)
    items: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="acmcp-shot-") as tmp:
        raw = Path(tmp) / "w.png"
        if IS_WIN:
            _win_grab(win, raw)
        else:
            for attempt in range(2):  # a capture taken while a dialog opens can fail once; look the window up again
                if attempt:
                    time.sleep(0.8)
                    win = slicer_window(install)
                r = subprocess.run(["screencapture", "-x", "-o", "-l", str(win["id"]), str(raw)], capture_output=True,
                                   text=True)
                if r.returncode == 0 and raw.is_file():
                    break
            else:
                raise WindowError("macOS refused the screenshot. Give the app running this server Screen Recording "
                                  "permission (System Settings > Privacy & Security > Screen Recording), then restart it.")
        from PIL import Image
        img = Image.open(raw)
        img.load()
        if ocr:
            items = read_text(raw)
    scale = min(1.0, max_px / max(img.width, 1))
    for i in items:
        i["box"] = [round(v * scale) for v in i["box"]]
    if scale < 1.0:
        img = img.resize((round(img.width * scale), round(img.height * scale)))
    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out, "PNG")
    meta = {"image": str(out), "image_size": [img.width, img.height], "window": {k: win[k] for k in ("x", "y", "w", "h")},
            "title": win["title"], "note": "Click coordinates are pixels in this image."}
    if ocr:
        meta["items"] = items
    return meta


def _win_grab(win: dict[str, Any], out: Path) -> None:
    """Grab the screen under the slicer window. It must be in front, or the picture would show another app."""
    if not _front_is_slicer():
        raise WindowError("Windows didn't bring the slicer to the front (another app kept focus), so no screenshot "
                          "was taken. Ask the user to click the slicer window once, then try again.")
    from PIL import ImageGrab
    box = (int(win["x"]), int(win["y"]), int(win["x"] + win["w"]), int(win["y"] + win["h"]))
    ImageGrab.grab(bbox=box, all_screens=True).save(out, "PNG")


def _accessibility_ok() -> bool:
    if IS_WIN:
        return True  # no permission system for input on Windows (an elevated slicer still ignores our clicks)
    try:
        from ApplicationServices import (
            AXIsProcessTrusted,  # pyobjc-framework-ApplicationServices
        )
    except ImportError:
        return False
    return bool(AXIsProcessTrusted())


def _full_screen(win: dict[str, Any]) -> bool:
    """True only when macOS says this window is in full screen. Then its title bar is hidden above the window and
    the slicer's own tabs and buttons start at the window's top edge. Any doubt counts as not full screen, which
    keeps the title-bar refusal."""
    try:
        from ApplicationServices import (
            AXUIElementCopyAttributeValue,
            AXUIElementCreateApplication,
            AXValueGetValue,
            kAXValueCGPointType,
            kAXValueCGSizeType,
        )
        err, wins = AXUIElementCopyAttributeValue(AXUIElementCreateApplication(win["pid"]), "AXWindows", None)
        for w in (wins or []) if err == 0 else []:
            pos = AXValueGetValue(AXUIElementCopyAttributeValue(w, "AXPosition", None)[1], kAXValueCGPointType, None)[1]
            size = AXValueGetValue(AXUIElementCopyAttributeValue(w, "AXSize", None)[1], kAXValueCGSizeType, None)[1]
            same = (abs(pos.x - win["x"]) < 2 and abs(pos.y - win["y"]) < 2
                    and abs(size.width - win["w"]) < 2 and abs(size.height - win["h"]) < 2)
            if same:
                return AXUIElementCopyAttributeValue(w, "AXFullScreen", None)[1] is True
    except Exception:  # noqa: BLE001 - no pyobjc, no permission or an odd window: keep the refusal
        return False
    return False


def click(install: Install, x: float, y: float, image_size: tuple[int, int], double: bool = False) -> dict[str, Any]:
    """Click at (x, y) in the last screenshot's pixels. Refuses points outside the slicer window, and refuses
    unless the slicer's window is the frontmost window, so a click can never land in another app."""
    if not _accessibility_ok():
        raise WindowError("Clicking needs Accessibility permission for the app running this server (System Settings "
                          "> Privacy & Security > Accessibility). Ask the user; it's their call.")
    win = slicer_window(install)
    iw, ih = image_size
    if not (0 <= x < iw and 0 <= y < ih):
        raise WindowError(f"({x}, {y}) is outside the {iw}x{ih} screenshot.")
    sx, sy = win["x"] + x * win["w"] / iw, win["y"] + y * win["h"] / ih
    if IS_WIN:
        u, _, _ = _w32()
        if in_window_buttons(win, sx, sy, (u.GetDpiForWindow(win["id"]) or 96) / 96):
            raise WindowError("That point is on the window's minimise/maximise/close buttons; clicks there are refused.")
    elif sy - win["y"] < TITLE_BAR_PT and not _full_screen(win):
        raise WindowError("That point is in the window's title bar (close, minimise and full-screen buttons); "
                          "clicks there are refused.")
    if not _front_is_slicer():
        raise WindowError("Another window is in front of the slicer, so the click was not sent.")
    if IS_WIN:
        # The slicer's own dropdowns only react to a press after they've seen the pointer arrive (hover state);
        # a pointer that jumps in and presses at once just gets a tooltip.
        u.SetCursorPos(round(sx) - 3, round(sy))
        time.sleep(0.05)
        u.SetCursorPos(round(sx), round(sy))
        time.sleep(0.25)
        for _ in range(2 if double else 1):
            u.mouse_event(0x0002, 0, 0, 0, 0)  # left down
            time.sleep(0.06)
            u.mouse_event(0x0004, 0, 0, 0, 0)  # left up
            time.sleep(0.08)
        time.sleep(0.6)
        return {"clicked": [round(sx), round(sy)], "double": double}
    Q = _quartz()
    for i in range(2 if double else 1):
        for kind in (Q.kCGEventLeftMouseDown, Q.kCGEventLeftMouseUp):
            ev = Q.CGEventCreateMouseEvent(None, kind, (sx, sy), Q.kCGMouseButtonLeft)
            Q.CGEventSetIntegerValueField(ev, Q.kCGMouseEventClickState, i + 1)
            Q.CGEventPost(Q.kCGHIDEventTap, ev)
            time.sleep(0.05)
    time.sleep(0.6)
    return {"clicked": [round(sx), round(sy)], "double": double}


# ------------------------------------------------------------------ reading the window (macOS Vision OCR)
# Labels that start, stop, send, delete or discard something. A click on one needs confirm=True, which the agent
# may only pass after the user said yes to that exact action.
GUARDED = ("start print", "print", "print now", "send", "end", "stop", "pause", "resume", "skip", "delete",
           "remove", "discard", "don't save", "dont save", "no", "overwrite", "replace", "upload", "format",
           # the same buttons in a German slicer UI
           "druck starten", "drucken", "jetzt drucken", "senden", "beenden", "stopp", "stoppen", "anhalten",
           "pausieren", "fortsetzen", "überspringen", "löschen", "entfernen", "verwerfen", "nicht speichern", "nein",
           "überschreiben", "ersetzen", "hochladen", "formatieren")
_GLYPHS = re.compile(r"^[\W_]+|[^\w.%)]+$")  # \w, not A-Z: keeps umlauts ('Überschreiben')


def norm(text: str) -> str:
    """Lower-case, without the icon glyphs OCR reads around labels ('• End', '„ Print Plate', 'Print A... ›')."""
    return re.sub(r"\s+", " ", _GLYPHS.sub("", text.strip()).replace("\u2019", "'").lower())


def variants(text: str) -> list[str]:
    """The label, and the label without a short leading token where OCR read an icon as letters ('a Skip', '1l Pause')."""
    n = norm(text)
    m = re.match(r"^[a-z0-9]{1,2} (.+)$", n)
    return [n, m.group(1)] if m else [n]


def read_text(image: Path) -> list[dict[str, Any]]:
    """Every line of text in an image, with its box in the image's pixels. Uses Apple's Vision framework on macOS
    and the built-in Windows.Media.Ocr on Windows."""
    if IS_WIN:
        return _read_text_windows(image)
    if not IS_MAC:
        return []
    try:
        import Vision  # pyobjc-framework-Vision, installed on macOS with this package
        from Foundation import NSURL
    except ImportError as exc:
        raise WindowError("Reading the window needs pyobjc-framework-Vision (pip install pyobjc-framework-Vision).") from exc
    from PIL import Image
    with Image.open(image) as im:
        w, h = im.size
    req = Vision.VNRecognizeTextRequest.alloc().init()
    req.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    req.setUsesLanguageCorrection_(False)
    handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(NSURL.fileURLWithPath_(str(image)), None)
    ok, _err = handler.performRequests_error_([req], None)
    if not ok:
        return []
    items = []
    for obs in req.results() or []:
        cand = obs.topCandidates_(1)
        if not cand:
            continue
        bb = obs.boundingBox()  # normalised, origin bottom-left
        x, y = bb.origin.x * w, (1 - bb.origin.y - bb.size.height) * h
        items.append({"text": str(cand[0].string()), "conf": round(float(cand[0].confidence()), 2),
                      "box": [round(x), round(y), round(bb.size.width * w), round(bb.size.height * h)]})
    items.sort(key=lambda i: (i["box"][1] // 8, i["box"][0]))
    return items


def _read_text_windows(image: Path) -> list[dict[str, Any]]:
    try:
        import asyncio

        from winrt.windows.globalization import Language
        from winrt.windows.graphics.imaging import BitmapDecoder
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.storage import FileAccessMode, StorageFile
    except ImportError as exc:
        raise WindowError("Reading the window needs the Windows OCR bindings (pip install winrt-Windows.Media.Ocr "
                          "winrt-Windows.Graphics.Imaging winrt-Windows.Storage winrt-Windows.Globalization).") from exc

    async def run():
        f = await StorageFile.get_file_from_path_async(str(image.resolve()))
        bmp = await (await BitmapDecoder.create_async(await f.open_async(FileAccessMode.READ))).get_software_bitmap_async()
        # English first: the guarded button labels and the Workbench parser expect an English slicer UI
        eng = OcrEngine.try_create_from_language(Language("en-US")) or OcrEngine.try_create_from_user_profile_languages()
        if eng is None:
            raise WindowError("Windows has no OCR language installed. Add English under Settings > Time & language.")
        return await eng.recognize_async(bmp)

    items = []
    for line in asyncio.run(run()).lines:
        rects = [w.bounding_rect for w in line.words]
        if not rects:
            continue
        x0, y0 = min(r.x for r in rects), min(r.y for r in rects)
        x1, y1 = max(r.x + r.width for r in rects), max(r.y + r.height for r in rects)
        items.append({"text": line.text, "conf": None, "box": [round(x0), round(y0), round(x1 - x0), round(y1 - y0)]})
    items.sort(key=lambda i: (i["box"][1] // 8, i["box"][0]))
    return items


def compact(items: list[dict[str, Any]]) -> list[list]:
    """[text, centre x, centre y] per line: what the agent needs to read the window and click by position."""
    return [[i["text"], i["box"][0] + i["box"][2] // 2, i["box"][1] + i["box"][3] // 2] for i in items]


def _words(text: str) -> list[str]:
    return [w for w in re.split(r"\s*[|·•]\s*|\s{2,}", text) if w.strip()]


def guarded_label(text: str) -> str | None:
    """The guarded action a label stands for, if any: the whole label, or one part of a 'Skip | Pause | End' row."""
    for part in [text, *_words(text)]:
        for n in variants(part):
            if n in GUARDED or n.startswith(("start print", "send ", "delete ", "remove ", "discard ", "druck starten",
                                             "senden ", "löschen ", "entfernen ", "verwerfen ")):
                return n
    return None


def guarded_at(items: list[dict[str, Any]], x: float, y: float, pad: int = 6, icon: int = 30) -> str | None:
    """The guarded label under (x, y), counting a button's icon just left of its text and a little margin."""
    for i in items:
        bx, by, bw, bh = i["box"]
        if not (bx - icon - pad <= x <= bx + bw + pad and by - pad <= y <= by + bh + pad):
            continue
        t = i["text"]
        parts = _words(t)
        if len(parts) > 1:  # a 'Skip | Pause | End' row: find the part under the point by its share of the line
            for part in parts:
                k = t.find(part)
                x0, x1 = bx + bw * k / len(t), bx + bw * (k + len(part)) / len(t)
                if x0 - icon <= x <= x1 + pad and guarded_label(part):
                    return guarded_label(part)
        g = guarded_label(t)
        if g:
            return g
    return None


def find_text(items: list[dict[str, Any]], query: str, occurrence: int | None = None) -> dict[str, Any]:
    """Where to click for a label. Exact matches (ignoring icons and case) win over lines that contain the text.
    Returns the point and the matched line; raises if nothing or more than one thing matches."""
    q = norm(query)
    if not q:
        raise WindowError("Give the text of the button or label to click.")
    exact = [i for i in items if q in variants(i["text"])]
    parts = []
    if not exact:
        for i in items:
            t = i["text"]
            k = t.lower().find(query.strip().lower())
            if k < 0:
                continue
            bx, by, bw, bh = i["box"]  # aim at the matched part of a longer line
            mid = (k + len(query.strip()) / 2) / max(len(t), 1)
            parts.append({**i, "point": [round(bx + bw * mid), by + bh // 2]})
    hits = [{**i, "point": [i["box"][0] + i["box"][2] // 2, i["box"][1] + i["box"][3] // 2]} for i in exact] or parts
    if not hits:
        raise WindowError(f"No text matching '{query}' in the slicer window. Look at slicer_screenshot's text list.")
    if len(hits) > 1 and occurrence is None:
        where = "; ".join(f"{n + 1}: '{h['text']}' at {h['point']}" for n, h in enumerate(hits[:8]))
        raise WindowError(f"'{query}' appears {len(hits)} times ({where}). Pass occurrence, or click by x/y.")
    n = occurrence or 1
    if not 1 <= n <= len(hits):
        raise WindowError(f"occurrence must be 1 to {len(hits)}.")
    return hits[n - 1]


def has(items: list[dict[str, Any]], *texts: str) -> bool:
    lines = [norm(i["text"]) for i in items]
    return any(any(norm(t) in line for line in lines) for t in texts)


VK_NAMES = {**VK, "backspace": 0x08, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "pageup": 0x21,
            "pagedown": 0x22, "home": 0x24, "end": 0x23, **{f"f{i}": 0x6F + i for i in range(1, 13)}}
MODIFIERS = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12}
EXTENDED = {0x26, 0x28, 0x25, 0x27, 0x21, 0x22, 0x24, 0x23, 0x2E}  # need KEYEVENTF_EXTENDEDKEY


def parse_keys(combo: str) -> tuple[list[int], int]:
    """'ctrl+shift+i' -> ([VK_CONTROL, VK_SHIFT], ord('I')). Single letters, digits, named keys, F1-F12."""
    parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
    if not parts:
        raise WindowError("Give a key, e.g. 'tab', 'down' or 'ctrl+i'.")
    *mods, key = parts
    if any(m not in MODIFIERS for m in mods) or len(set(mods)) != len(mods):
        raise WindowError(f"Modifiers must be among {', '.join(MODIFIERS)}, each once: '{combo}'.")
    if key in VK_NAMES:
        vk = VK_NAMES[key]
    elif len(key) == 1 and key.isascii() and key.isalnum():
        vk = ord(key.upper())
    else:
        raise WindowError(f"Unknown key '{key}'. Use a letter, digit, F1-F12 or one of: {', '.join(VK_NAMES)}.")
    return [MODIFIERS[m] for m in mods], vk


def _win_type(text: str) -> None:
    """Type text into the focused field as Unicode key events (SendInput), independent of keyboard layout."""
    import ctypes
    from ctypes import wintypes as wt

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                    ("dwExtraInfo", ctypes.c_size_t)]

    class MOUSEINPUT(ctypes.Structure):  # only so the union, and INPUT, have Windows' size
        _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD),
                    ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class INPUT(ctypes.Structure):
        class _U(ctypes.Union):
            _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]
        _anonymous_ = ("u",)
        _fields_ = [("type", wt.DWORD), ("u", _U)]

    u, _, _ = _w32()
    for ch in text:
        for flags in (0x0004, 0x0004 | 0x0002):  # KEYEVENTF_UNICODE, then with KEYEVENTF_KEYUP
            inp = INPUT(type=1, ki=KEYBDINPUT(0, ord(ch), flags, 0, 0))
            if u.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT)) != 1:
                raise WindowError("Windows refused the typed input (is the slicer running as administrator?).")
        time.sleep(0.01)


def type_text(install: Install, text: str) -> dict[str, Any]:
    if not IS_WIN:
        raise WindowError("Typing text is supported on Windows only.")
    if not text or len(text) > 200 or any(ord(c) < 32 for c in text):
        raise WindowError("text must be 1-200 characters on one line (no Enter; press it separately).")
    slicer_window(install)
    if not _front_is_slicer():
        raise WindowError("Another window is in front of the slicer, so nothing was typed.")
    _win_type(text)
    time.sleep(0.4)
    return {"typed": len(text)}


def press(install: Install, key: str) -> dict[str, Any]:
    if IS_WIN:
        mods, vk = parse_keys(key)
    elif key not in KEYS:
        raise WindowError(f"key must be one of: {', '.join(KEYS)} (combinations and arrows on Windows only)")
    if not _accessibility_ok():
        raise WindowError("Key presses need Accessibility permission for the app running this server.")
    slicer_window(install)
    if not _front_is_slicer():
        raise WindowError("Another window is in front of the slicer, so the key was not sent.")
    if IS_WIN:
        u, _, _ = _w32()
        ext = 1 if vk in EXTENDED else 0
        for m in mods:
            u.keybd_event(m, 0, 0, 0)
        u.keybd_event(vk, 0, ext, 0)
        u.keybd_event(vk, 0, ext | 2, 0)  # KEYEVENTF_KEYUP
        for m in reversed(mods):
            u.keybd_event(m, 0, 2, 0)
        time.sleep(0.6)
        return {"pressed": key}
    Q = _quartz()
    for down in (True, False):
        Q.CGEventPost(Q.kCGHIDEventTap, Q.CGEventCreateKeyboardEvent(None, KEYS[key], down))
        time.sleep(0.05)
    time.sleep(0.6)
    return {"pressed": key}
