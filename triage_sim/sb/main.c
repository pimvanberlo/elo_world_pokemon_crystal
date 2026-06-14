#include <stdio.h>
#include <stdint.h>
#include "gb.h"

int main(int argc, char **argv) {
    GB_gameboy_t *gb = GB_alloc();
    GB_init(gb, GB_MODEL_CGB_E);
    if (GB_load_rom(gb, "static_files/pokecrystal11.gbc")) { printf("ROM load FAILED\n"); return 1; }
    const char *state = argc > 1 ? argv[1] : "static_files/captured_battlemenu.sn1";
    int r = GB_load_state(gb, state);
    printf("GB_load_state(%s) -> %d (0 = ok)\n", state, r);
    int php = (GB_safe_read_memory(gb, 0xc63c) << 8) | GB_safe_read_memory(gb, 0xc63d);
    int ehp = (GB_safe_read_memory(gb, 0xd216) << 8) | GB_safe_read_memory(gb, 0xd217);
    printf("playerSpecies(c62c)=%d HP=%d | enemySpecies(d206)=%d HP=%d\n",
           GB_safe_read_memory(gb, 0xc62c), php, GB_safe_read_memory(gb, 0xd206), ehp);
    GB_free(gb);
    return 0;
}
