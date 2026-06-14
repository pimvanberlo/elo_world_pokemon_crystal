from pyboy import PyBoy
from stage2_inject import parse_bess, inject

BREAKPOINTS = {
    (0x00, 0x126a): "PlaceCommandCharacter",
    (0x0e, 0x446c): "AI_Switch",
    (0x0f, 0x4fa4): "WinTrainerBattle",
    (0x0f, 0x52f7): "SetUpBattlePartyMenu",
    (0x0f, 0x538e): "LostBattle",
    (0x0f, 0x6139): "BattleMenu",
    (0x11, 0x40ce): "AIChooseMove",
}

fired = []
pyboy = PyBoy("static_files/pokecrystal11.gbc", window="null")
pyboy.tick(60, False)
regs, io, regions, mbc = parse_bess("static_files/base_state_1.sna")
inject(pyboy, regs, io, regions, mbc)

def mk(name):
    return lambda ctx: fired.append((name, pyboy.frame_count))
for (bank, addr), name in BREAKPOINTS.items():
    pyboy.hook_register(bank, addr, mk(name), None)

print("running up to 4000 frames from injected base state...")
for i in range(4000):
    pyboy.tick(1, False)
    if len(fired) >= 12:
        break

print(f"hooks fired ({len(fired)}):")
for name, fc in fired[:20]:
    print(f"  frame {fc}: {name}")
if not fired:
    print("  (none) -- PC now", hex(pyboy.register_file.PC))
pyboy.stop()
