"""Empirically measure the fair Pidgeot-beats-Pikachu rate. Scans a nonce range
(bluep: player=Blue=Pidgeot, enemy=Red=Pikachu), aborting the moment Pidgeot
faints (fast path). Counts EVERY battle where Pidgeot KOs Pikachu, records full
detail per success (nonce, code, turns, Pidgeot's moves, whether Blue then won
the whole battle), plus a survival funnel and the closest-ever result. Saves
live to scratch/pidgeot2m/ so nothing is lost.

  py -3.10 triage_sim/sb/find_pidgeot_2m.py <start> <count> <tag>
"""
import sys, os, time, random, shutil, json, collections
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detrng_protocol
os.environ.setdefault("FAST_UI","1"); rom=detrng_protocol.install(); os.environ["SB_ROM"]=rom
import battle_x_as_crystal as bx
import constants.file_paths as files, constants.memory as memory
import utils.data as udata
from utils.files import write_file, load_save
from utils.demos import generate_demo
from utils.hashids import encode_battle, prettify_hashid
import steered_search
from steered_search import Env, PlanRNG, decide_red_action, party_state, use_backend, P_HP, O_HP
import gb_backend
detrng_protocol.install_anims_off(bx)
use_backend(detrng_protocol.wrap_normalized(gb_backend.call_gambatte))
RED,BLUE=(63,1),(64,1); P_CLS,E_CLS=BLUE,RED; BATTLEMENU=0x6139
START=int(sys.argv[1]); COUNT=int(sys.argv[2]); TAG=sys.argv[3]
mn=lambda mid:(udata.moves.get(mid) or {}).get('name','?%d'%mid)
def mon_hp(s,a): v=s.get_value(memory.MemoryAddress(a,2)); return (v[0]<<8)|v[1]
INTRO=os.path.abspath("scratch/fair_cache_bluep_fast"); os.makedirs(INTRO,exist_ok=True)
TINFO=os.path.join(INTRO,"trainer_info.bin")
OUT=os.path.abspath("scratch/pidgeot2m"); os.makedirs(OUT,exist_ok=True)
WINS=os.path.join(OUT,"wins_%s.jsonl"%TAG)
PROG=os.path.join(OUT,"progress_%s.json"%TAG)

def get_info(env):
    if os.path.exists(TINFO):
        from utils.besssave import BessSave
        return BessSave(bytearray(open(TINFO,"rb").read()))
    info=bx.load_trainer_info(P_CLS[0],P_CLS[1],load_save(files.BASE_SAVE),env.out_save)
    open(TINFO,"wb").write(bytes(info.save)); return info

def setup_intro(env,info,ip,tb):
    key="%02x%02x_%d"%(ip[0],ip[1],tb); cf=os.path.join(INTRO,key+".st")
    if os.path.exists(cf): open(env.bsave,"wb").write(open(cf,"rb").read()); return True
    b=bx.set_up_battle_save(load_save(files.BASE_SAVE),info,E_CLS[0],E_CLS[1],"MALE",PlanRNG([ip[0],ip[1],tb]))
    write_file(env.bsave,b); write_file(env.demo,generate_demo([]))
    s=steered_search.run_main_segment(env)
    if s.get_program_counter()!=BATTLEMENU: return False
    open(cf,"wb").write(open(env.bsave,"rb").read()); return True

def main():
    work=os.path.abspath("scratch/findpbp_%s"%TAG); shutil.rmtree(work,ignore_errors=True)
    env=Env(work); env.red=udata.get_player_by_class_id(*P_CLS); env.blue=udata.get_player_by_class_id(*E_CLS)
    info=get_info(env)
    t0=time.time(); scanned=0; successes=0
    funnel=collections.Counter()        # turns Pidgeot survived (Pikachu misses)
    min_pika=99999; closest_nonce=None   # lowest Pikachu HP ever reached
    def flush_progress():
        json.dump({"tag":TAG,"start":START,"count":COUNT,"scanned":scanned,"successes":successes,
                   "elapsed":round(time.time()-t0,1),"rate":round(scanned/max(time.time()-t0,1e-9),2),
                   "survival_funnel":dict(sorted(funnel.items())),"min_pikachu_hp":min_pika,
                   "closest_nonce":closest_nonce}, open(PROG,"w"), indent=1)
    for nonce in range(START,START+COUNT):
        rng=random.Random(encode_battle(P_CLS[0],P_CLS[1],E_CLS[0],E_CLS[1],nonce)); rng.randint(0,999999999)
        ip=(rng.randint(0,255),rng.randint(0,255)); tb=rng.randint(0,8)
        if not setup_intro(env,info,ip,tb): continue
        save=load_save(env.bsave); its=bytes(info.get_value(memory.wEnemyTrainerItems))
        scanned+=1
        moves=[]; beat=False; beat_turn=-1; result="cap"; rf=0; turns_alive=0; local_min=170
        for turn in range(120):
            pair=(rng.randint(0,255),rng.randint(0,255))
            try: seq,its,act=decide_red_action(env,save,its,pair)
            except Exception: result="err"; break
            moves.append(mn(act[1]) if act[0]=="MOVE" else act[0])
            open(env.demo,"wb").write(seq)
            try: save=steered_search.run_main_segment(env)
            except Exception: result="err"; break
            pc=save.get_program_counter()
            if pc==memory.breakpoints["LostBattle"]: result="blue_lost"; break
            if pc==memory.breakpoints["WinTrainerBattle"]: result="blue_WON_battle"; rf=6; break
            pk=mon_hp(save,O_HP); pg=mon_hp(save,P_HP)
            if pk<local_min: local_min=pk
            if not beat and pk==0:
                beat=True; beat_turn=turn          # Pidgeot KO'd Pikachu; keep going to see outcome
            if not beat:
                if pg==0: result="pidgeot_died"; turns_alive=turn; break
                turns_alive=turn+1
        funnel[turns_alive]+=1
        if local_min<min_pika: min_pika=local_min; closest_nonce=nonce
        if beat:
            successes+=1
            rec={"nonce":nonce,"code":prettify_hashid(encode_battle(P_CLS[0],P_CLS[1],E_CLS[0],E_CLS[1],nonce)),
                 "beat_turn":beat_turn,"final_result":result,"blue_final_rf":rf,"pidgeot_moves":moves}
            with open(WINS,"a") as f: f.write(json.dumps(rec)+"\n"); f.flush()
            print("[%s] *** PIDGEOT BEAT PIKACHU @ nonce=%d code=%s turn=%d -> %s ***" %
                  (TAG,nonce,rec["code"],beat_turn,result), flush=True)
        if scanned%200==0: flush_progress()
    flush_progress()
    print("[%s] DONE scanned=%d successes=%d (%.2es)" % (TAG,scanned,successes,time.time()-t0), flush=True)

if __name__=="__main__": main()
