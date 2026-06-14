#include <stdio.h>
#include <stdint.h>
#include <time.h>
#include "gb.h"
static uint32_t fb[256*256];
static uint32_t rgb_enc(GB_gameboy_t *g,uint8_t r,uint8_t gg,uint8_t b){return 0;}
static void vbl(GB_gameboy_t *g, GB_vblank_type_t t){(void)g;(void)t;}
static void cb(GB_gameboy_t *g, uint16_t a, uint8_t o){(void)g;(void)a;(void)o;}
static double bench(GB_gameboy_t *gb, int frames){
    struct timespec t0,t1; clock_gettime(CLOCK_MONOTONIC,&t0);
    for(int i=0;i<frames;i++) GB_run_frame(gb);
    clock_gettime(CLOCK_MONOTONIC,&t1);
    return frames/((t1.tv_sec-t0.tv_sec)+(t1.tv_nsec-t0.tv_nsec)/1e9);
}
int main(void){
    GB_gameboy_t *gb=GB_alloc(); GB_init(gb,GB_MODEL_CGB_E);
    GB_set_rgb_encode_callback(gb,rgb_enc); GB_set_vblank_callback(gb,vbl);
    GB_set_pixels_output(gb,fb); GB_set_rendering_disabled(gb,true);
    GB_load_rom(gb,"static_files/pokecrystal11_detrng.gbc");
    GB_load_state(gb,"static_files/seg3_in.sn1");
    printf("baseline (no exec cb):        %6.0f fps\n", bench(gb,2000));
    GB_set_turbo_mode(gb,true,true);
    printf("turbo, no exec cb:            %6.0f fps\n", bench(gb,2000));
    GB_set_execution_callback(gb,cb);
    printf("turbo + empty exec cb:        %6.0f fps\n", bench(gb,2000));
    GB_set_turbo_mode(gb,false,false);
    printf("no turbo + empty exec cb:     %6.0f fps\n", bench(gb,2000));
    return 0;
}
