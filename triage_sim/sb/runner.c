#include <stdio.h>
#include <stdint.h>
#include "gb.h"

typedef struct { uint8_t bank; uint16_t addr; const char *name; } bp_t;
static const bp_t BPS[] = {
    {0x0f,0x6139,"BattleMenu"}, {0x0f,0x4fa4,"WinTrainerBattle"}, {0x0f,0x538e,"LostBattle"},
    {0x0f,0x52f7,"SetUpBattlePartyMenu"}, {0x0e,0x446c,"AI_Switch"}, {0x11,0x40ce,"AIChooseMove"},
};
#define NBP (int)(sizeof(BPS)/sizeof(BPS[0]))
static uint32_t fb[256*256];
static uint32_t rgb_enc(GB_gameboy_t *gb,uint8_t r,uint8_t g,uint8_t b){return (r<<16)|(g<<8)|b;}
static void vbl(GB_gameboy_t *gb, GB_vblank_type_t t){(void)gb;(void)t;}

static void setup(GB_gameboy_t *gb){
    GB_init(gb,GB_MODEL_CGB_E);
    GB_set_rgb_encode_callback(gb,rgb_enc); GB_set_vblank_callback(gb,vbl);
    GB_set_pixels_output(gb,fb); GB_set_rendering_disabled(gb,true);
    GB_load_rom(gb,"static_files/pokecrystal11.gbc");
}

// Run until PC == a target breakpoint (bank-aware), stopping BEFORE that instruction
// (matches BGB). Skips the entry hit. Returns bp index or -1 on timeout.
static int run_to_bp(GB_gameboy_t *gb, long max_steps){
    uint16_t entry = gb->pc; int moved = 0; long steps_at_first=-1; long n=0;
    for(long s=0; s<max_steps; s++){
        uint16_t pc = gb->pc; int bank = (pc<0x4000)?0:gb->mbc_rom_bank;
        if(moved) for(int i=0;i<NBP;i++) if(pc==BPS[i].addr && bank==BPS[i].bank){ printf("  stopped at %s after %ld steps\n", BPS[i].name, s); return i; }
        if(pc!=entry) moved=1;
        // placeholder input: mash A to advance menus/text
        GB_set_key_state(gb,GB_KEY_A,(s%10)<3);
        unsigned c = GB_run(gb); n+=c;
        if(s<3) steps_at_first = n; // sample cycle granularity
    }
    printf("  timeout after %ld steps (avg cycles/step ~%ld)\n", max_steps, steps_at_first/3);
    return -1;
}

int main(void){
    GB_gameboy_t *gb=GB_alloc(); setup(gb);
    GB_load_state(gb,"static_files/captured_battlemenu.sn1");
    printf("entry PC=%04x\n", gb->pc);
    int bp = run_to_bp(gb, 5000000);
    printf("run_to_bp -> %d\n", bp);
    if(bp>=0){
        GB_save_state(gb,"static_files/sb_out.sn1");
        printf("saved sb_out.sn1; reloading in fresh instance...\n");
        GB_gameboy_t *gb2=GB_alloc(); setup(gb2);
        int r = GB_load_state(gb2,"static_files/sb_out.sn1");
        printf("reload -> %d, PC=%04x (round-trip %s)\n", r, gb2->pc, (r==0)?"OK":"FAIL");
        GB_free(gb2);
    }
    GB_free(gb); return 0;
}
