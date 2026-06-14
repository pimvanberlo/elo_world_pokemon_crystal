#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include "gb.h"

typedef struct { uint8_t bank; uint16_t addr; const char *name; } bp_t;
static const bp_t BPS[] = {
    {0x0f,0x6139,"BattleMenu"},{0x0f,0x4fa4,"WinTrainerBattle"},{0x0f,0x538e,"LostBattle"},

};
#define NBP (int)(sizeof(BPS)/sizeof(BPS[0]))
static uint32_t fb[256*256];
static uint32_t rgb_enc(GB_gameboy_t *g,uint8_t r,uint8_t gg,uint8_t b){return (r<<16)|(gg<<8)|b;}
static void vbl(GB_gameboy_t *g,GB_vblank_type_t t){(void)g;(void)t;}

// Harness demo byte -> SameBoy key mask (bit layouts differ).
static GB_key_mask_t remap(uint8_t d){
    GB_key_mask_t m=0;
    if(d&0x01)m|=GB_KEY_A_MASK; if(d&0x02)m|=GB_KEY_B_MASK;
    if(d&0x10)m|=GB_KEY_RIGHT_MASK; if(d&0x20)m|=GB_KEY_LEFT_MASK;
    if(d&0x40)m|=GB_KEY_UP_MASK; if(d&0x80)m|=GB_KEY_DOWN_MASK;
    return m;
}
static int hp(GB_gameboy_t *g,uint16_t a){return (GB_safe_read_memory(g,a)<<8)|GB_safe_read_memory(g,a+1);}

int main(int argc,char**argv){
    GB_gameboy_t *gb=GB_alloc(); GB_init(gb,GB_MODEL_CGB_E);
    GB_set_rgb_encode_callback(gb,rgb_enc); GB_set_vblank_callback(gb,vbl);
    GB_set_pixels_output(gb,fb); GB_set_rendering_disabled(gb,true);
    GB_load_rom(gb,"static_files/pokecrystal11.gbc");
    GB_load_state(gb,"static_files/seg_in.sn1");
    FILE*f=fopen("static_files/seg.dem","rb"); fseek(f,0,SEEK_END); long dn=ftell(f); fseek(f,0,SEEK_SET);
    uint8_t*demo=malloc(dn); fread(demo,1,dn,f); fclose(f);
    printf("entry PC=%04x, demo frames=%ld\n", gb->pc, dn);

    const long FRAME=70224; long acc=0; long di=0; int moved=0; uint16_t entry=gb->pc;
    GB_set_key_mask(gb, remap(demo[0]));
    int hit=-1;
    for(long step=0; step<20000000 && hit<0; step++){
        uint16_t pc=gb->pc; int bank=(pc<0x4000)?0:gb->mbc_rom_bank;
        if(moved) for(int i=0;i<NBP;i++) if(pc==BPS[i].addr&&bank==BPS[i].bank){hit=i;break;}
        if(hit>=0) break;
        if(pc!=entry) moved=1;
        acc += GB_run(gb);
        if(acc>=FRAME){ acc-=FRAME; di++; GB_set_key_mask(gb, remap(di<dn?demo[di]:0)); }
    }
    if(hit>=0) printf("RESULT: stopped at %s (pc=%04x)  playerHP=%d enemyHP=%d\n", BPS[hit].name, gb->pc, hp(gb,0xc63c), hp(gb,0xd216));
    else printf("RESULT: timeout (pc=%04x)\n", gb->pc);
    printf("BGB reference: BattleMenu (pc=6139) playerHP=36 enemyHP=36\n");
    free(demo); GB_free(gb); return 0;
}
