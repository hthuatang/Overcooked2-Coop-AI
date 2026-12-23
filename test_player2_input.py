"""Test player 2 movement in a local Overcooked! 2 level on Windows."""

import argparse
import ctypes
from ctypes import wintypes
import subprocess
import time


def hold_key(user32, window, scan_code, flags, duration):
    if user32.GetForegroundWindow() != window:
        raise SystemExit("Foreground window changed. Stopped the sequence.")
    send_key(user32, scan_code, flags)
    try:
        end = time.monotonic() + duration
        while time.monotonic() < end:
            if user32.GetForegroundWindow() != window:
                raise SystemExit('Focus lost. Releasing key.')
            time.sleep(max(0, min(.01, end - time.monotonic())))
    finally:
        send_key(user32, scan_code, flags | 0x0002)
    time.sleep(0.15)


def chop(user32, window):
    started_at = time.perf_counter()
    hold_key(user32, window, 0x1D, 0x0009, 0.15)
    time.sleep(max(0.0, 1.5 - (time.perf_counter() - started_at)))


class KeyboardInput(ctypes.Structure):
    _fields_ = [
        ("virtual_key", wintypes.WORD),
        ("scan_code", wintypes.WORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("extra_info", ctypes.c_size_t),
    ]


class MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouse_data", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("extra_info", ctypes.c_size_t),
    ]


class InputData(ctypes.Union):
    _fields_ = [("keyboard", KeyboardInput), ("mouse", MouseInput)]


class Input(ctypes.Structure):
    _fields_ = [("kind", wintypes.DWORD), ("data", InputData)]


def send_key(user32, scan_code, flags):
    translate=getattr(user32,"translate_key",None)
    if translate:
        scan_code,flags=translate(scan_code,flags)
    event = Input(1, InputData(keyboard=KeyboardInput(0, scan_code, flags, 0, 0)))
    ctypes.set_last_error(0)
    if user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(event)) != 1:
        raise SystemExit(f"Windows rejected the keyboard event (error {ctypes.get_last_error()}).")


def game_window(attempts=1, *, delay=5):
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = (
        wintypes.HWND, ctypes.POINTER(wintypes.DWORD)
    )
    user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(Input), ctypes.c_int)
    user32.SendInput.restype = wintypes.UINT

    if delay:
        print("Switch to an active local two-player Overcooked! 2 level within 5 seconds.")
        time.sleep(delay)
    window = user32.GetForegroundWindow()
    pid = wintypes.DWORD()
    if not window or not user32.GetWindowThreadProcessId(window, ctypes.byref(pid)):
        raise SystemExit("Could not identify the foreground window.")
    process = subprocess.check_output(
        ["tasklist", "/FI", f"PID eq {pid.value}", "/FO", "CSV", "/NH"]
    )
    if not process.lower().lstrip().startswith(b'"overcooked2.exe",'):
        if attempts > 1: return game_window(attempts-1)
        raise SystemExit("Overcooked! 2 is not in the foreground. No key sent.")
    if user32.GetForegroundWindow() != window:
        raise SystemExit("Foreground window changed. No key sent.")

    return user32, window


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--pickup", action="store_true", help="Tap player 2's right Shift.")
    mode.add_argument(
        "--chop", action="store_true",
        help="Tap player 2's right Ctrl and allow 1.5 seconds total before continuing.",
    )
    mode.add_argument(
        "--deliver", type=float, metavar="UP_SECONDS",
        help="From the lettuce counter, move up, move left to the board, and place.",
    )
    mode.add_argument(
        "--return-to-counter", type=float, metavar="RIGHT_SECONDS",
        help="Pick up from the left board, move right, and place on the shared counter.",
    )
    mode.add_argument(
        "--chop-and-return", type=float, metavar="RIGHT_SECONDS",
        help="Chop at the left board, then place on the shared counter.",
    )
    args = parser.parse_args()
    return_seconds = args.chop_and_return
    if return_seconds is None:
        return_seconds = args.return_to_counter
    if args.deliver is not None and not 0.05 <= args.deliver <= 1.0:
        parser.error("--deliver must be between 0.05 and 1.0 seconds.")
    if return_seconds is not None and not 0.05 <= return_seconds <= 1.0:
        parser.error("Return movement must be between 0.05 and 1.0 seconds.")

    user32, window = game_window()
    if args.deliver is not None:
        hold_key(user32, window, 0x48, 0x0009, args.deliver)
        hold_key(user32, window, 0x4B, 0x0009, 0.8)
        hold_key(user32, window, 0x36, 0x0008, 0.15)
    elif return_seconds is not None:
        if args.chop_and_return is not None:
            chop(user32, window)
        hold_key(user32, window, 0x36, 0x0008, 0.15)
        hold_key(user32, window, 0x4D, 0x0009, return_seconds)
        hold_key(user32, window, 0x50, 0x0009, 0.25)
        hold_key(user32, window, 0x36, 0x0008, 0.15)
    elif args.chop:
        chop(user32, window)
    elif args.pickup:
        hold_key(user32, window, 0x36, 0x0008, 0.15)
    else:
        hold_key(user32, window, 0x4D, 0x0009, 0.5)
    print("Windows accepted both keyboard events. Check player 2 in the game.")


if __name__ == "__main__":
    main()

