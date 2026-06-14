"""Count DISTINCT Pidgeot-vs-Pikachu duel lines under fair detRNG. Signature =
per-turn (Pidgeot move, Pikachu LIVE HP after) until the duel ends. Writes the
distinct set seen in this shard's nonce range to scratch/lines/sig_<tag>.txt.
  py -3.10 triage_sim/sb/count_lines.py <start> <count> <tag>
"""
import sys, os, random, shutil
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detrng_protocol
os.environ.setdefault("FAST_UI","1"); rom=detrng_protocol.install(); os.environ["SB_ROM"]=rom
import battle_x_as_crystal as bx
import constants.file_paths as files, constants.memory as memory
import utils.data as udata
from utils.files import write_file, load_save
from utils.demos import generate_demo
from utils.hashids import encode_battle
import steered_search
from steered_search import Env, PlanRNG, decide_red_action, use_backend
import gb_backend
detrng_protocol.install_anims_off(bx)
use_backend(detrng_protocol.wrap_normalized(gb_backend.call_gambatte))
RED,BLUE=(63,1),(64,1); P_CLS,E_CLS=BLUE,RED; BATTLEMENU=0x6139
START=int(sys.argv[1]); COUNT=int(sys.argv[2]); TAG=sys.argv[3]
def rd2(s,a): v=s.get_value(memory.MemoryAddress(a,2)); return (v[0]<<8)|v[1]
INTRO=os.path.abspath("scratch/fair_cache_bluep_fast")
OUT=os.path.abspath("scratch/lines/sig_%s.txt"%TAG)
work=os.path.abspath("scratch/cl_%s"%TAG); shutil.rmtree(work,ignore_errors=True)
env=Env(work); env.red=udata.get_player_by_class_id(*P_CLS); env.blue=udata.get_player_by_class_id(*E_CLS)
base=load_save(files.BASE_SAVE); info=bx.load_trainer_info(P_CLS[0],P_CLS[1],base,env.out_save)
from utils.besssave import BessSave
tinfo=os.path.join(INTRO,"trainer_info.bin")
if os.path.exists(tinfo): info=BessSave(bytearray(open(tinfo,"rb").read()))
sigs={}
for nonce in range(START,START+COUNT):
    rng=random.Random(encode_battle(P_CLS[0],P_CLS[1],E_CLS[0],E_CLS[1],nonce)); rng.randint(0,999999999)
    ip=(rng.randint(0,255),rng.randint(0,255)); tb=rng.randint(0,8)
    key="%02x%02x_%d"%(ip[0],ip[1],tb); cf=os.path.join(INTRO,key+".st")
    if os.path.exists(cf): open(env.bsave,"wb").write(open(cf,"rb").read())
    else:
        b=bx.set_up_battle_save(base,info,E_CLS[0],E_CLS[1],"MALE",PlanRNG([ip[0],ip[1],tb]))
        write_file(env.bsave,b); write_file(env.demo,generate_demo([]))
        s=steered_search.run_main_segment(env)
        if s.get_program_counter()!=BATTLEMENU: continue
        open(cf,"wb").write(open(env.bsave,"rb").read())
    save=load_save(env.bsave); its=bytes(info.get_value(memory.wEnemyTrainerItems)); parts=[]
    for turn in range(20):
        pair=(rng.randint(0,255),rng.randint(0,255))
        try: seq,its,act=decide_red_action(env,save,its,pair)
        except Exception: parts.append("ERR"); break
        open(env.demo,"wb").write(seq)
        try: save=steered_search.run_main_segment(env)
        except Exception: parts.append("ERR"); break
        mv=act[1] if act[0]=="MOVE" else act[0]
        parts.append("%s:%d"%(mv, rd2(save,0xd216)))   # move : Pikachu live HP after
        pc=save.get_program_counter()
        if pc==memory.breakpoints["LostBattle"]: parts.append("L"); break
        if pc==memory.breakpoints["WinTrainerBattle"]: parts.append("W"); break
        if rd2(save,0xc63c)==0: parts.append("PIDGEOT_FAINT"); break
        if rd2(save,0xd216)==0: parts.append("PIKACHU_FAINT"); break
    sig="|".join(str(p) for p in parts)
    if sig not in sigs: sigs[sig]=nonce
with open(OUT,"w") as f:
    for sig,n in sigs.items(): f.write("%d\t%s\n"%(n,sig))
print("[%s] scanned %d, distinct lines in this shard: %d" % (TAG, COUNT, len(sigs)), flush=True)
