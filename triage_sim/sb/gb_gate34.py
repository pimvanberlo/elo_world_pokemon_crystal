"""Gates 3+4: BESS->Gambatte conversion + demo replay + bank-aware breakpoints,
validated against the saved BGB output of the same segment (seg3)."""
import ctypes, os, sys
sys.path.insert(0, os.getcwd()); sys.path.insert(0, "triage_sim/sb")
from gb_state import parse_gqs, bess_to_gqs

lib = ctypes.CDLL(os.path.abspath("triage_sim/sb/gambatte.dll"))
lib.gambatte_create.restype = ctypes.c_void_p
lib.gambatte_loadbuf.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint, ctypes.c_uint]
lib.gambatte_runfor.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint), ctypes.c_int,
                                ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint)]
INPUTGETTER = ctypes.CFUNCTYPE(ctypes.c_uint, ctypes.c_void_p)
lib.gambatte_setinputgetter.argtypes = [ctypes.c_void_p, INPUTGETTER, ctypes.c_void_p]
lib.gambatte_loadstate.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint]
lib.gambatte_loadstate.restype = ctypes.c_bool
lib.gambatte_getregs.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
lib.gambatte_cpuread.argtypes = [ctypes.c_void_p, ctypes.c_ushort]
lib.gambatte_cpuread.restype = ctypes.c_ubyte
lib.gambatte_setinterruptaddresses.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int), ctypes.c_int]
lib.gambatte_gethitinterruptaddress.argtypes = [ctypes.c_void_p]
lib.gambatte_gethitinterruptaddress.restype = ctypes.c_int

g = lib.gambatte_create()
rom = open("static_files/pokecrystal11_detrng.gbc", "rb").read()
assert lib.gambatte_loadbuf(g, rom, len(rom), 1 | 32) == 0

template = open("scratch/gambatte_template.gqs", "rb").read()
state = bess_to_gqs("static_files/seg3_in.sn1", template)
ok = lib.gambatte_loadstate(g, state, len(state))
print("loadstate:", ok)

regs = (ctypes.c_int * 10)()
lib.gambatte_getregs(g, regs)
print("PC after load: %04x (expect 6139)" % regs[0])
print("hRandomSub: %02x (expect 68)" % lib.gambatte_cpuread(g, 0xFFE2))

# demo input, one byte per video frame (formats are identical!)
demo = open("static_files/seg3.dem", "rb").read()
frame = [0]
def get_input(ctx):
    i = frame[0]
    return demo[i] if i < len(demo) else 0
getter = INPUTGETTER(get_input)
lib.gambatte_setinputgetter(g, getter, None)

# breakpoints (bank<<16 | addr) -- gambatte's native format
BPS = [(0x0f << 16) | 0x6139, (0x0f << 16) | 0x52f7, (0x0f << 16) | 0x4fa4, (0x0f << 16) | 0x538e]
arr = (ctypes.c_int * len(BPS))(*BPS)

video = (ctypes.c_uint * (160 * 144))()
audio = (ctypes.c_uint * (35112 + 2064) * 2)()
audio_p = ctypes.cast(audio, ctypes.POINTER(ctypes.c_uint))

def run_step():
    samples = ctypes.c_uint(35112)
    r = lib.gambatte_runfor(g, video, 160, audio_p, ctypes.byref(samples))
    if r >= 0:
        frame[0] += 1

run_step()                                # leave the entry address first
lib.gambatte_setinterruptaddresses(g, arr, len(BPS))
hit = -1
for step in range(20000):
    run_step()
    h = lib.gambatte_gethitinterruptaddress(g)
    if h != -1:
        hit = h
        break
print("stopped at breakpoint: %06x after %d frames" % (hit, frame[0]))
lib.gambatte_getregs(g, regs)
def hp(addr):
    return (lib.gambatte_cpuread(g, addr) << 8) | lib.gambatte_cpuread(g, addr + 1)
print("GAMBATTE: pc=%04x hRandomSub=%02x playerHP=%d enemyHP=%d" %
      (regs[0], lib.gambatte_cpuread(g, 0xFFE2), hp(0xc63c), hp(0xd216)))

# BGB reference from the saved out-state
from utils.files import load_save
ref = load_save("static_files/seg3_bgb_out.sn1")
import constants.memory as memory
rs = ref.save
core = ref.blocks['CORE']
hram_off = int.from_bytes(core[188:192], 'little')
def rhp(a):
    v = ref.get_value(memory.MemoryAddress(a, 2)); return (v[0] << 8) | v[1]
print("BGB ref : pc=%04x hRandomSub=%02x playerHP=%d enemyHP=%d" %
      (ref.get_program_counter(), rs[hram_off + 0x62], rhp(0xc63c), rhp(0xd216)))
