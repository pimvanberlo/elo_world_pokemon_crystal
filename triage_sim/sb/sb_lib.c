// SameBoy run-to-breakpoint, exported for ctypes. Replaces call_bgb.
//
// v2: fast-forward at frame granularity (GB_run_frame) with a per-frame state
// snapshot; an execution callback flags breakpoint hits mid-frame; on a flag we
// rewind to the frame snapshot and replay that single frame per-instruction to
// stop EXACTLY before the breakpoint instruction (BGB -br semantics), then save.
// Demo input advances one byte per vblank callback of ANY type (matches BGB
// demoplay, which consumes a byte per frame period even with the LCD off).
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "gb.h"
#define EXPORT __declspec(dllexport)

static GB_gameboy_t *gb = NULL;
static uint32_t fb[256*256];
static FILE *g_vf = NULL, *g_af = NULL;   // raw video/audio capture
static uint8_t *g_demo = NULL; static long g_dn = 0, g_di = 0;

#define MAX_BP 64
static int32_t g_bps[MAX_BP]; static int g_nbp = 0;
static uint8_t g_bp_present[0x10000];   // fast reject map
static volatile int g_hit;              // -1 none, else hit pc
static long g_frames = 0;               // emulated frames (diagnostics)
static int g_armed;                     // becomes 1 after first executed instruction
static uint16_t g_entry;

static uint32_t rgb_enc(GB_gameboy_t *g,uint8_t r,uint8_t gg,uint8_t b){return (r<<16)|(gg<<8)|b;}
static GB_key_mask_t remap(uint8_t d){
    GB_key_mask_t m=0;
    if(d&0x01)m|=GB_KEY_A_MASK; if(d&0x02)m|=GB_KEY_B_MASK;
    if(d&0x10)m|=GB_KEY_RIGHT_MASK; if(d&0x20)m|=GB_KEY_LEFT_MASK;
    if(d&0x40)m|=GB_KEY_UP_MASK; if(d&0x80)m|=GB_KEY_DOWN_MASK;
    return m;
}
static void vbl(GB_gameboy_t *g, GB_vblank_type_t t){
    // One callback per frame period regardless of type (display.c: the types are
    // mutually exclusive per period) -- matches BGB demoplay cadence.
    (void)t;
    if (g_vf) fwrite(fb, 4, 160 * 144, g_vf);   // one rendered frame per period
    g_di++;
    GB_set_key_mask(g, remap((g_demo && g_di < g_dn) ? g_demo[g_di] : 0));
}

static void apu_cb(GB_gameboy_t *g, GB_sample_t *sample){
    (void)g;
    if (g_af) fwrite(sample, 4, 1, g_af);       // s16le stereo
}

EXPORT int sb_record_start(const char *vpath, const char *apath){
    g_vf = fopen(vpath, "wb"); g_af = fopen(apath, "wb");
    if (!g_vf || !g_af) return -1;
    GB_set_rendering_disabled(gb, false);
    GB_set_sample_rate(gb, 44100);
    GB_apu_set_sample_callback(gb, apu_cb);
    return 0;
}

// Play a fixed number of frames from a state (no breakpoints) -- used to record
// the victory text after LostBattle.
EXPORT int sb_play(const char *in_path, const char *demo_path, int frames){
    if (GB_load_state(gb, in_path)) return -2;
    if (g_demo) { free(g_demo); g_demo = NULL; } g_dn = 0; g_di = 0;
    if (demo_path && demo_path[0]) {
        FILE *f = fopen(demo_path, "rb");
        if (f) { fseek(f,0,SEEK_END); g_dn = ftell(f); fseek(f,0,SEEK_SET); g_demo = malloc(g_dn); fread(g_demo,1,g_dn,f); fclose(f); }
    }
    GB_set_key_mask(gb, remap(g_dn > 0 ? g_demo[0] : 0));
    g_hit = -1; g_armed = 1; g_entry = 0xffff;
    memset(g_bp_present, 0, sizeof(g_bp_present)); g_nbp = 0;
    for (int i = 0; i < frames; i++) { GB_run_frame(gb); g_frames++; }
    return 0;
}

EXPORT void sb_record_stop(void){
    if (g_vf) { fclose(g_vf); g_vf = NULL; }
    if (g_af) { fclose(g_af); g_af = NULL; }
    GB_apu_set_sample_callback(gb, NULL);
    GB_set_rendering_disabled(gb, true);
}
static void exec_cb(GB_gameboy_t *g, uint16_t addr, uint8_t op){
    (void)op;
    if (!g_armed) { g_armed = 1; if (addr == g_entry) return; }
    if (g_hit >= 0 || !g_bp_present[addr]) return;
    int bank = (addr < 0x4000) ? 0 : g->mbc_rom_bank;
    int32_t key = (bank << 16) | addr;
    for (int i = 0; i < g_nbp; i++) if (g_bps[i] == key) { g_hit = addr; return; }
}

EXPORT long sb_frames(void){ return g_frames; }

EXPORT int sb_init(const char *rom){
    gb = GB_alloc(); GB_init(gb, GB_MODEL_CGB_E);
    GB_set_rgb_encode_callback(gb, rgb_enc); GB_set_vblank_callback(gb, vbl);
    GB_set_pixels_output(gb, fb); GB_set_rendering_disabled(gb, true);
    GB_set_execution_callback(gb, exec_cb);
    return GB_load_rom(gb, rom);
}

// bps[i] = (bank<<16)|addr. Returns hit PC, -1 timeout, -2 load fail.
EXPORT int sb_run(const char *in_path, const char *out_path, const int32_t *bps, int n, const char *demo_path){
    if (GB_load_state(gb, in_path)) return -2;

    g_nbp = (n > MAX_BP) ? MAX_BP : n;
    memset(g_bp_present, 0, sizeof(g_bp_present));
    for (int i = 0; i < g_nbp; i++) { g_bps[i] = bps[i]; g_bp_present[bps[i] & 0xffff] = 1; }

    if (g_demo) { free(g_demo); g_demo = NULL; } g_dn = 0; g_di = 0;
    if (demo_path && demo_path[0]) {
        FILE *f = fopen(demo_path, "rb");
        if (f) { fseek(f,0,SEEK_END); g_dn = ftell(f); fseek(f,0,SEEK_SET); g_demo = malloc(g_dn); fread(g_demo,1,g_dn,f); fclose(f); }
    }
    GB_set_key_mask(gb, remap(g_dn > 0 ? g_demo[0] : 0));

    g_hit = -1; g_armed = 0; g_entry = gb->pc;

    size_t snap_size = GB_get_save_state_size(gb);
    uint8_t *snap = malloc(snap_size);

    int hitpc = -1;
    long di_snap = 0; long snap_frame = -1;
    for (long frame = 0; frame < 30000; frame++) {
        if ((frame & 7) == 0) { GB_save_state_to_buffer(gb, snap); di_snap = g_di; snap_frame = frame; }
        GB_run_frame(gb);
        g_frames++;
        if (g_hit < 0) continue;

        // Rewind to frame start and replay precisely to the breakpoint.
        GB_load_state_from_buffer(gb, snap, snap_size);
        g_di = di_snap;
        GB_set_key_mask(gb, remap((g_demo && g_di < g_dn) ? g_demo[g_di] : 0));
        int moved = (snap_frame != 0);   // segment entry lives in frame 0 only
        uint16_t entry = g_entry;
        long di_limit = g_di + 9;        // replay window: the up-to-8 fast frames + slack
        for (long step = 0; step < 4000000; step++) {
            if (g_di >= di_limit) break;             // overran the window: missed (shouldn't happen)
            uint16_t pc = gb->pc; int bank = (pc < 0x4000) ? 0 : gb->mbc_rom_bank;
            if (moved && g_bp_present[pc]) {
                int32_t key = (bank << 16) | pc;
                for (int i = 0; i < g_nbp; i++) if (g_bps[i] == key) { hitpc = pc; goto done; }
            }
            if (pc != entry) moved = 1;
            GB_run(gb);
        }
        g_hit = -1;                                   // resilience: keep fast-forwarding
    }
done:
    free(snap);
    GB_save_state(gb, out_path);
    return hitpc;
}
