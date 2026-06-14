import time
from pyboy import PyBoy

rom = "static_files/pokecrystal11.gbc"
pyboy = PyBoy(rom, window="null")

# Warm past the boot/intro a little.
pyboy.tick(600, False)

N = 60000
t0 = time.perf_counter()
pyboy.tick(N, False)          # N frames, no rendering
dt = time.perf_counter() - t0
fps = N / dt
print(f"{N} frames in {dt:.3f}s = {fps:,.0f} fps  ({fps/59.7:.0f}x realtime)")
# A Red-vs-Blue battle is ~5000-9000 in-game frames; rough battles/sec ceiling:
for fpb in (5000, 7000, 9000):
    print(f"  if ~{fpb} frames/battle -> {fps/fpb:.1f} battles/sec/core, ~{fps/fpb*12:.0f}/sec on 12 cores")
pyboy.stop()
