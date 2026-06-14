// Frame-level trace of one battle segment in SameBoy: demo bytes applied,
// menu-flow routine hits, Random calls. For diagnosing input desync vs BGB.
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include "gb.h"

typedef struct { uint8_t bank; uint16_t addr; const char *name; } watch_t;
static const watch_t WATCH[] = {
    {0x0f,0x6139,"BattleMenu"}, {0x0f,0x6192,"BattleMenu_Fight"}, {0x0f,0x64bc,"MoveSelectionScreen"},
    {0x0f,0x412f,"BattleTurn"}, {0x0f,0x4434,"ParsePlayerAction"},
    {0x0d,0x401d,"DoTurn"}, {0x0d,0x402c,"DoMove"}, {0x00,0x2f8c,"Random"},
};
#define NW (int)(sizeof(WATCH)/sizeof(WATCH[0]))
static uint32_t fb[256*256];
static uint8_t *demo; static long dn, di;
static long frame = 0; static int rand_calls = 0;

static uint32_t rgb_enc(GB_gameboy_t *g,uint8_t r,uint8_t gg,uint8_t b){return 0;}
static GB_key_mask_t remap(uint8_t d){
    GB_key_mask_t m=0;
    if(d&0x01)m|=GB_KEY_A_MASK; if(d&0x02)m|=GB_KEY_B_MASK;
    if(d&0x10)m|=GB_KEY_RIGHT_MASK; if(d&0x20)m|=GB_KEY_LEFT_MASK;
    if(d&0x40)m|=GB_KEY_UP_MASK; if(d&0x80)m|=GB_KEY_DOWN_MASK;
    return m;
}
static void vbl(GB_gameboy_t *g, GB_vblank_type_t t){
    di++; frame++;
    uint8_t b = (demo && di < dn) ? demo[di] : 0;
    static uint8_t last = 0xFF;
    if (b != last) { printf("F%-5ld vbl(%d) byte=%02x\n", frame, (int)t, b); last = b; }
    GB_set_key_mask(g, remap(b));
}
int main(int argc, char **argv){
    GB_gameboy_t *gb = GB_alloc(); GB_init(gb, GB_MODEL_CGB_E);
    GB_set_rgb_encode_callback(gb, rgb_enc); GB_set_vblank_callback(gb, vbl);
    GB_set_pixels_output(gb, fb); GB_set_rendering_disabled(gb, true);
    GB_load_rom(gb, "static_files/pokecrystal11_detrng.gbc");
    GB_load_state(gb, "static_files/seg3_sb_in.sn1");
    FILE *f = fopen("static_files/seg3.dem", "rb");
    fseek(f,0,SEEK_END); dn = ftell(f); fseek(f,0,SEEK_SET);
    demo = malloc(dn); fread(demo,1,dn,f); fclose(f);
    printf("entry pc=%04x demo=%ld bytes\n", gb->pc, dn);
    GB_set_key_mask(gb, remap(demo[0]));
    int menu_hits = 0; uint16_t entry = gb->pc; int moved = 0;
    for (long step = 0; step < 60000000 && frame < 1200; step++) {
        uint16_t pc = gb->pc; int bank = (pc < 0x4000) ? 0 : gb->mbc_rom_bank;
        if (moved) for (int i = 0; i < NW; i++) {
            if (pc == WATCH[i].addr && bank == WATCH[i].bank) {
                if (i == 7) { rand_calls++; if (rand_calls <= 12) printf("F%-5ld Random call #%d\n", frame, rand_calls); }
                else {
                    printf("F%-5ld %s\n", frame, WATCH[i].name);
                    if (i == 0 && ++menu_hits >= 2) { printf("-- second BattleMenu, stopping --\n"); goto done; }
                }
            }
        }
        if (pc != entry) moved = 1;
        GB_run(gb);
    }
done:
    printf("end: frames=%ld rand_calls=%d\n", frame, rand_calls);
    return 0;
}
