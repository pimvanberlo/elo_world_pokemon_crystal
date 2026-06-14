"""Gambatte backend: a call_bgb-compatible function backed by gambatte.dll
(pokemon-speedrunning core, ~4.7x faster than SameBoy). State interchange
stays BESS .sn1 on disk; conversion via gb_state (validated bit-exact vs BGB
on captured segment seg3)."""
import os, ctypes

_ROOT = os.getcwd()
_HERE = os.path.dirname(os.path.abspath(__file__))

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

import gb_state
import detrng_protocol

_DEFAULT_DLL = os.path.join(_HERE, "gambatte_v2.dll")
if not os.path.exists(_DEFAULT_DLL):
    _DEFAULT_DLL = os.path.join(_HERE, "gambatte.dll")
_lib = ctypes.CDLL(os.environ.get("GB_DLL", _DEFAULT_DLL))
_lib.gambatte_create.restype = ctypes.c_void_p
_lib.gambatte_loadbuf.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint, ctypes.c_uint]
_lib.gambatte_runfor.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint), ctypes.c_int,
                                 ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint)]
INPUTGETTER = ctypes.CFUNCTYPE(ctypes.c_uint, ctypes.c_void_p)
_lib.gambatte_setinputgetter.argtypes = [ctypes.c_void_p, INPUTGETTER, ctypes.c_void_p]
_lib.gambatte_loadstate.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint]
_lib.gambatte_loadstate.restype = ctypes.c_bool
_lib.gambatte_savestate.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint), ctypes.c_int, ctypes.c_char_p]
_lib.gambatte_savestate.restype = ctypes.c_int
_lib.gambatte_setinterruptaddresses.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int), ctypes.c_int]
_lib.gambatte_gethitinterruptaddress.argtypes = [ctypes.c_void_p]
_lib.gambatte_gethitinterruptaddress.restype = ctypes.c_int
_lib.gambatte_getregs.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
_lib.gambatte_setregs.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
_lib.gambatte_cpuread.argtypes = [ctypes.c_void_p, ctypes.c_ushort]
_lib.gambatte_cpuread.restype = ctypes.c_ubyte
_lib.gambatte_cpuwrite.argtypes = [ctypes.c_void_p, ctypes.c_ushort, ctypes.c_ubyte]

_g = _lib.gambatte_create()
_ROM = os.environ.get("SB_ROM", os.path.join(_ROOT, "static_files/pokecrystal11_detrng.gbc"))
_rom_data = open(_ROM, "rb").read()
if _lib.gambatte_loadbuf(_g, _rom_data, len(_rom_data), 1 | 32) != 0:   # CGB_MODE | NO_BIOS
    raise RuntimeError("gambatte ROM load failed: %s" % _ROM)

# NO_SOUND(1)|NO_VIDEO(4): skip sample generation and video blitting — both
# discarded by the harness. NO_PPU_CALL(2) must stay OFF (breaks the LCD/STAT
# interrupt the detRNG protocol depends on).
if hasattr(_lib, "gambatte_setspeedupflags"):
    _lib.gambatte_setspeedupflags.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    _lib.gambatte_setspeedupflags(_g, int(os.environ.get("GB_SPEEDUP", "5")))

_TEMPLATE = open(os.path.join(_ROOT, "scratch/gambatte_template.gqs"), "rb").read()
_video = (ctypes.c_uint * (160 * 144))()
_audio = (ctypes.c_uint * ((35112 + 2064) * 2))()
_audio_p = ctypes.cast(_audio, ctypes.POINTER(ctypes.c_uint))

_demo = b""
_frame = [0]
# BGB .dem byte i is the input the game's vblank handler sees at vblank i.
# gambatte_runfor completes the frame AFTER the vblank handler has run, so
# the natural per-completed-frame index already lines up (validated vs BGB).
INPUT_OFFSET = int(os.environ.get("GB_INPUT_OFFSET", "0"))
def _get_input(_ctx):
    i = _frame[0] + INPUT_OFFSET
    if i < 0:
        i = 0
    return _demo[i] if i < len(_demo) else 0
_getter = INPUTGETTER(_get_input)   # keep a module ref so it isn't GC'd
_lib.gambatte_setinputgetter(_g, _getter, None)

_total_frames = [0]
MAX_FRAMES = 60 * 60 * 5   # 5 emulated minutes; segments are normally <1000 frames


def _run_frame():
    samples = ctypes.c_uint(35112)
    r = _lib.gambatte_runfor(_g, _video, 160, _audio_p, ctypes.byref(samples))
    if r >= 0:
        _frame[0] += 1
        _total_frames[0] += 1


def gb_frames():
    return _total_frames[0]


_HAS_RUNSEGMENT = hasattr(_lib, "gambatte_runsegment")
if _HAS_RUNSEGMENT:
    _lib.gambatte_runsegment.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int,
                                         ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
    _lib.gambatte_runsegment.restype = ctypes.c_int
_STATE_SIZE = [0]


def call_gambatte(in_save, out_save, breakpoint_list, demo=None, movie_context=None, hf=True, timeout=10):
    global _demo
    bps = []
    for entry in breakpoint_list:
        name = entry.split("/")[0].rstrip(",")
        if name not in SYM:
            raise KeyError("unknown breakpoint symbol: %r" % name)
        bank, addr = SYM[name]
        bps.append((bank << 16) | addr)

    with open(in_save, "rb") as f:
        bess_in = bytes(detrng_protocol.normalize_state_bytes(bytearray(f.read())))
    state = gb_state.bess_to_gqs(bess_in, _TEMPLATE)
    if not _lib.gambatte_loadstate(_g, state, len(state)):
        raise RuntimeError("gambatte loadstate failed for %s" % in_save)

    demo_bytes = b""
    if demo and os.path.exists(demo):
        with open(demo, "rb") as f:
            demo_bytes = f.read()

    # The dll is patched with resume semantics: an armed address the CPU is
    # currently parked on only fires after it is reached again (mirrors the
    # BGB TOTALCLKS!= conditions), so the full set can be armed immediately.
    arr = (ctypes.c_int * len(bps))(*bps)
    _lib.gambatte_setinterruptaddresses(_g, arr, len(bps))
    if _HAS_RUNSEGMENT:
        frames = ctypes.c_int(0)
        hit = _lib.gambatte_runsegment(_g, demo_bytes, len(demo_bytes), MAX_FRAMES,
                                       ctypes.byref(frames))
        _total_frames[0] += frames.value
    else:
        _demo = demo_bytes
        _frame[0] = 0
        hit = -1
        while _frame[0] < MAX_FRAMES:
            _run_frame()
            h = _lib.gambatte_gethitinterruptaddress(_g)
            if h != -1:
                hit = h
                break
    if hit == -1:
        raise RuntimeError("gambatte: no breakpoint hit in %d frames (%r)" % (MAX_FRAMES, breakpoint_list))

    if not _STATE_SIZE[0]:
        _STATE_SIZE[0] = _lib.gambatte_savestate(_g, None, 160, None)
    buf = ctypes.create_string_buffer(_STATE_SIZE[0])
    _lib.gambatte_savestate(_g, None, 160, buf)
    out = gb_state.gqs_to_bess(buf.raw, bess_in)
    with open(out_save, "wb") as f:
        f.write(out)
    return 0
