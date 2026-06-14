"""SameBoy backend: a call_bgb-compatible function backed by the SameBoy DLL.
Replaces utils.bgb.call_bgb so the existing Python harness runs in-process on
SameBoy instead of spawning BGB."""
import os, ctypes

_ROOT = os.getcwd()
SYM = {}
for _line in open(os.path.join(_ROOT, "static_files/pokecrystal11.sym"), encoding="utf-8", errors="ignore"):
    _line = _line.strip()
    if not _line or ":" not in _line.split(" ")[0]:
        continue
    _ba, _, _name = _line.partition(" ")
    _name = _name.strip()
    try:
        _bank, _addr = _ba.split(":")
        SYM.setdefault(_name, (int(_bank, 16), int(_addr, 16)))
    except ValueError:
        pass

# The MinGW-built DLL needs its runtime DLLs (libgcc/libwinpthread); make them findable.
_MINGW_BIN = r"C:\Users\pimme\AppData\Local\Microsoft\WinGet\Packages\BrechtSanders.WinLibs.POSIX.UCRT_Microsoft.Winget.Source_8wekyb3d8bbwe\mingw64\bin"
if os.path.isdir(_MINGW_BIN):
    os.add_dll_directory(_MINGW_BIN)
_lib = ctypes.CDLL(os.environ.get("SB_DLL", os.path.join(_ROOT, "triage_sim/sb/sb.dll")))
_lib.sb_init.argtypes = [ctypes.c_char_p]; _lib.sb_init.restype = ctypes.c_int
_lib.sb_run.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int32), ctypes.c_int, ctypes.c_char_p]
_lib.sb_run.restype = ctypes.c_int
_lib.sb_frames.restype = ctypes.c_long
if hasattr(_lib, "sb_record_start"):
    _lib.sb_record_start.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
    _lib.sb_record_start.restype = ctypes.c_int
SB_DEBUG = os.environ.get("SB_DEBUG") == "1"
_ROM = os.environ.get("SB_ROM", os.path.join(_ROOT, "static_files/pokecrystal11.gbc"))
if _lib.sb_init(_ROM.encode()) != 0:
    raise RuntimeError("SameBoy sb_init / ROM load failed: %s" % _ROM)


def call_sameboy(in_save, out_save, breakpoint_list, demo=None, movie_context=None, hf=True, timeout=10):
    if in_save != out_save and os.path.exists(out_save):
        os.remove(out_save)
    bps = []
    for entry in breakpoint_list:
        name = entry.split("/")[0].rstrip(",")
        if name not in SYM:
            raise KeyError("unknown breakpoint symbol: %r" % name)
        bank, addr = SYM[name]
        bps.append((bank << 16) | addr)
    arr = (ctypes.c_int32 * len(bps))(*bps)
    if SB_DEBUG:
        import time as _t
        f0, t0 = _lib.sb_frames(), _t.perf_counter()
        rc = _lib.sb_run(in_save.encode(), out_save.encode(), arr, len(bps), (demo or "").encode())
        df, dt = _lib.sb_frames() - f0, _t.perf_counter() - t0
        kind = breakpoint_list[0].split("/")[0][:14]
        print("SEG %-14s frames=%-6d wall=%.3fs fps=%-6d rc=%04x" % (kind, df, dt, int(df/dt) if dt else 0, rc & 0xffff), flush=True)
    else:
        rc = _lib.sb_run(in_save.encode(), out_save.encode(), arr, len(bps), (demo or "").encode())
    if rc < 0:
        raise RuntimeError("sb_run failed rc=%d (breakpoints=%r)" % (rc, breakpoint_list))
