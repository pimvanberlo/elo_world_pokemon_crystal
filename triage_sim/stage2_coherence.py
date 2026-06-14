import sys, os; sys.path.insert(0, os.getcwd())
from pyboy import PyBoy
from stage2_inject import parse_bess, inject

BP = {(0x0e,0x446c):"AI_Switch",(0x0f,0x4fa4):"WinTrainerBattle",(0x0f,0x52f7):"SetUpBattlePartyMenu",
      (0x0f,0x538e):"LostBattle",(0x0f,0x6139):"BattleMenu",(0x11,0x40ce):"AIChooseMove"}

def hp(m,a): return (m[a]<<8)|m[a+1]

pyboy = PyBoy("static_files/pokecrystal11.gbc", window="null")
pyboy.tick(60, False)
regs, io, regions, mbc = parse_bess("static_files/captured_battlemenu.sn1")
inject(pyboy, regs, io, regions, mbc)
m = pyboy.memory
print(f"injected PC={pyboy.register_file.PC:04x} (BattleMenu=6139)")
print(f"start: playerSpecies={m[0xc62c]} HP={hp(m,0xc63c)}  enemySpecies={m[0xd206]} HP={hp(m,0xd216)}")

fired=[]
for (b,a),n in BP.items():
    pyboy.hook_register(b,a, (lambda nm: (lambda ctx: fired.append((nm,pyboy.frame_count))))(n), None)

# Mash A (and some B) to pick a move and advance text, for ~4000 frames.
for i in range(4000):
    if i % 10 < 3: pyboy.button_press("a")
    else: pyboy.button_release("a")
    if i % 37 == 0: pyboy.button_press("b")
    if i % 37 == 5: pyboy.button_release("b")
    pyboy.tick(1, False)

print(f"end:   playerHP={hp(m,0xc63c)}  enemyHP={hp(m,0xd216)}")
print(f"hooks fired ({len(fired)}):")
seen={}
for nm,fc in fired:
    seen[nm]=seen.get(nm,0)+1
for nm,c in seen.items(): print(f"  {nm}: {c}x")
pyboy.stop()
