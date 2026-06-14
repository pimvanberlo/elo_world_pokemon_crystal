#include <stdio.h>
#include <stdint.h>
#include "gb.h"

typedef struct { uint8_t bank; uint16_t addr; const char *name; } bp_t;
static const bp_t BPS[] = {
    {0x0f,0x6139,"BattleMenu"}, {0x0f,0x4fa4,"WinTrainerBattle"}, {0x0f,0x538e,"LostBattle"},
    {0x0f,0x52f7,"SetUpBattlePartyMenu"}, {0x0e,0x446c,"AI_Switch"}, {0x11,0x40ce,"AIChooseMove"},
};
#define NBP (int)(sizeof(BPS)/sizeof(BPS[0]))
static long hits[NBP], first[NBP], frame=0;
static uint32_t fb[256*256];

static void exec_cb(GB_gameboy_t *gb, uint16_t addr, uint8_t op) {
    int bank = (addr < 0x4000) ? 0 : gb->mbc_rom_bank;
    for (int i=0;i<NBP;i++) if (addr==BPS[i].addr && bank==BPS[i].bank) { if(!hits[i]) first[i]=frame; hits[i]++; }
}
static uint32_t rgb_enc(GB_gameboy_t *gb,uint8_t r,uint8_t g,uint8_t b){return (r<<16)|(g<<8)|b;}
static void vbl(GB_gameboy_t *gb, GB_vblank_type_t t){(void)gb;(void)t;}
static int hp(GB_gameboy_t *gb,uint16_t a){return (GB_safe_read_memory(gb,a)<<8)|GB_safe_read_memory(gb,a+1);}

int main(void){
    GB_gameboy_t *gb=GB_alloc(); GB_init(gb,GB_MODEL_CGB_E);
    GB_set_rgb_encode_callback(gb,rgb_enc); GB_set_vblank_callback(gb,vbl);
    GB_set_pixels_output(gb,fb); GB_set_rendering_disabled(gb,true);
    GB_load_rom(gb,"static_files/pokecrystal11.gbc");
    GB_load_state(gb,"static_files/captured_battlemenu.sn1");
    GB_set_execution_callback(gb,exec_cb);
    printf("start: playerHP=%d enemyHP=%d\n", hp(gb,0xc63c), hp(gb,0xd216));
    for(frame=0;frame<4000;frame++){ GB_set_key_state(gb,GB_KEY_A,(frame%10)<3); GB_set_key_state(gb,GB_KEY_B,(frame%40)==20); GB_run_frame(gb);}
    printf("end:   playerHP=%d enemyHP=%d\n", hp(gb,0xc63c), hp(gb,0xd216));
    for(int i=0;i<NBP;i++) if(hits[i]) printf("  %-22s bank=%02x hits=%ld first=%ld\n", BPS[i].name, BPS[i].bank, hits[i], first[i]);
    GB_free(gb); return 0;
}
