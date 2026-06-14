from pyboy import PyBoy
import io

pyboy = PyBoy("static_files/pokecrystal11.gbc", window="null")
pyboy.tick(300, False)

print("=== memory access ===")
try:
    v = pyboy.memory[0xC000]; pyboy.memory[0xC000] = 0x42
    print(f"  WRAM rw OK (0xC000 read {v}, wrote 0x42 -> {pyboy.memory[0xC000]})")
except Exception as e:
    print("  WRAM rw FAIL:", e)
try:
    print(f"  DIV(0xFF04) = {pyboy.memory[0xFF04]}; HRAM(0xFF80) = {pyboy.memory[0xFF80]}")
except Exception as e:
    print("  IO/HRAM FAIL:", e)

print("=== CPU registers ===")
for attr in ("register_file", "cpu"):
    obj = getattr(pyboy, attr, None)
    print(f"  pyboy.{attr}: {type(obj).__name__ if obj is not None else 'MISSING'}")
rf = getattr(pyboy, "register_file", None)
if rf is not None:
    for r in ("A","B","C","D","E","F","PC","SP","HL"):
        print(f"    {r} = {getattr(rf, r, 'n/a')}")
    try:
        rf.PC = 0x150; print(f"    set PC -> {rf.PC} (writable: {rf.PC==0x150})")
    except Exception as e:
        print("    PC write FAIL:", e)

print("=== savestate to bytes ===")
try:
    buf = io.BytesIO(); pyboy.save_state(buf); print(f"  save_state OK, {buf.tell()} bytes")
except Exception as e:
    print("  save_state FAIL:", e)

pyboy.stop()
