"""Windowed BGB runner for movie recording. BGB only renders video when
windowed, but windowed breakpoints pause in the debugger instead of exiting.
This wrapper watches for the debugger window ('... - breakpoint - ...') and
closes BGB gracefully: on exit BGB writes -stateonexit AND finalizes the AVI.
"""
import os, time, subprocess, ctypes
from ctypes import wintypes

import constants.file_paths as files

user32 = ctypes.windll.user32
WM_CLOSE = 0x0010


def _windows_of_pid(pid):
    result = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, lparam):
        wpid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(wpid))
        if wpid.value == pid and user32.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, buf, 256)
            result.append((hwnd, buf.value))
        return True

    user32.EnumWindows(cb, 0)
    return result


def call_bgb_windowed(in_save, out_save, breakpoint_list, demo=None, movie_context=None, timeout=900):
    if in_save != out_save and os.path.exists(out_save):
        os.remove(out_save)
    args = [files.BGB_PATH, '-rom', in_save,
            '-br', ",".join(breakpoint_list),
            '-nobatt',
            '-stateonexit', out_save,
            "-set", "CheatAutoSave=1"]
    if demo:
        args += ['-demoplay', demo]
    if movie_context is not None:
        args += ["-set", "RecordAVI=1", "-set", "WavFileOut=1",
                 "-set", "RecordAVIfourCC=cscd", "-set", "RecordHalfSpeed=0", "-set", "Speed=1",
                 "-set", f"RecordPrefix={movie_context.movie_working_dir}/movie{movie_context.movie_index:05}"]

    proc = subprocess.Popen(args)
    t0 = time.time()
    closed = False
    while proc.poll() is None:
        if time.time() - t0 > timeout:
            proc.kill()
            raise RuntimeError("windowed BGB segment timed out")
        wins = _windows_of_pid(proc.pid)
        if any("breakpoint" in title.lower() for _, title in wins):
            time.sleep(0.3)                      # let the debugger settle
            for hwnd, _ in _windows_of_pid(proc.pid):
                user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            closed = True
        time.sleep(0.25 if not closed else 0.1)
    if proc.returncode not in (0,) and not os.path.exists(out_save):
        raise RuntimeError("windowed BGB exited rc=%s without state" % proc.returncode)
    if movie_context is not None:
        movie_context.movie_index += 1
