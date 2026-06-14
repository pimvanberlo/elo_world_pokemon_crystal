"""Gambatte spike: Gate 2 (speed) + savestate format inspection."""
import ctypes, time, os, sys

lib = ctypes.CDLL(os.path.abspath("triage_sim/sb/gambatte.dll"))
lib.gambatte_create.restype = ctypes.c_void_p
lib.gambatte_loadbuf.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint, ctypes.c_uint]
lib.gambatte_runfor.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint), ctypes.c_int,
                                ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint)]
INPUTGETTER = ctypes.CFUNCTYPE(ctypes.c_uint, ctypes.c_void_p)
lib.gambatte_setinputgetter.argtypes = [ctypes.c_void_p, INPUTGETTER, ctypes.c_void_p]
lib.gambatte_savestate.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint), ctypes.c_int, ctypes.c_char_p]
lib.gambatte_savestate.restype = ctypes.c_uint

g = lib.gambatte_create()
rom = open("static_files/pokecrystal11_detrng.gbc", "rb").read()
rc = lib.gambatte_loadbuf(g, rom, len(rom), 1 | 32)   # CGB_MODE | NO_BIOS
print("loadbuf rc:", rc, "(0 = ok)")

getter = INPUTGETTER(lambda ctx: 0)
lib.gambatte_setinputgetter(g, getter, None)

video = (ctypes.c_uint * (160 * 144))()
audio = (ctypes.c_uint * (35112 + 2064) * 2)()
audio_p = ctypes.cast(audio, ctypes.POINTER(ctypes.c_uint))

def run_frames(n):
    frames = 0
    while frames < n:
        samples = ctypes.c_uint(35112)
        r = lib.gambatte_runfor(g, video, 160, audio_p, ctypes.byref(samples))
        if r >= 0:
            frames += 1
run_frames(60)   # boot stabilize
t0 = time.perf_counter()
N = 5000
run_frames(N)
dt = time.perf_counter() - t0
print("GATE 2: %d frames in %.2fs = %.0f fps (%.0fx realtime)" % (N, dt, N/dt, N/dt/59.7))

# Savestate format peek (classic tagged format; size first via NULL? returns size when stateBuf null?)
size = lib.gambatte_savestate(g, None, 160, None)
print("savestate size:", size)
buf = ctypes.create_string_buffer(int(size))
lib.gambatte_savestate(g, None, 160, buf)
data = buf.raw
open("scratch/gambatte_template.gqs", "wb").write(data)
# show first tags
i = data.find(b'pc\x00')
print("header:", data[:16].hex(), "... 'pc' tag at offset", i)
