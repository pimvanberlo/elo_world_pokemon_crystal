from pyboy import PyBoy
pyboy = PyBoy("static_files/pokecrystal11.gbc", window="null")
pyboy.tick(300, False)

# Real hardware: writing ANY value to DIV (0xFF04) resets the divider to 0.
before = pyboy.memory[0xFF04]
pyboy.memory[0xFF04] = 0x42
after = pyboy.memory[0xFF04]
pyboy.tick(1, False)
after_tick = pyboy.memory[0xFF04]
print(f"DIV before={before}, wrote 0x42, immediately read={after}, after 1 frame={after_tick}")
print("  -> hardware-accurate if write resulted in ~0 (reset), NOT 0x42")

# Determinism check: two fresh runs of N frames from boot should match exactly.
def run(n):
    p = PyBoy("static_files/pokecrystal11.gbc", window="null")
    p.tick(n, False)
    vals = (p.memory[0xFF04], p.memory[0xFF05], [p.memory[a] for a in range(0xC000,0xC010)])
    p.stop()
    return vals
a = run(5000); b = run(5000)
print(f"determinism (two 5000-frame boots identical): {a == b}")
pyboy.stop()
