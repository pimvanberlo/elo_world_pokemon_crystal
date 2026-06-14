"""Gambatte tagged-savestate parser/patcher + BESS converter."""
import ctypes, os

def parse_gqs(data):
    """Parse gambatte classic savestate: header, then label\0 + size24(BE) + payload."""
    entries = {}
    order = []
    # Auto-detect entry-table start: header length varies (thumbnail marker etc.).
    def count_from(start):
        i, n = start, 0
        while i < len(data):
            j = data.find(b'\x00', i, i + 9)
            if j < 0:
                break
            label = data[i:j]
            if not label or not all(0x21 <= c <= 0x7e for c in label):
                break
            i = j + 1
            size = int.from_bytes(data[i:i+3], 'big')
            i += 3 + size
            n += 1
        return n
    i = max(range(0, 24), key=count_from)
    while i < len(data):
        # read label (printable ascii, NUL-terminated, max 8)
        j = data.index(b'\x00', i)
        label = data[i:j]
        if not label or len(label) > 8 or not all(0x21 <= c <= 0x7e for c in label):
            break
        i = j + 1
        size = int.from_bytes(data[i:i+3], 'big'); i += 3
        entries[label.decode()] = (i, size)
        order.append(label.decode())
        i += size
    return entries, order, i

_LAYOUT_CACHE = {}

def parse_gqs_cached(data):
    """Layout cache: gambatte savestates from one core build have a fixed
    entry table (all sizes constant), so key on length and verify cheaply
    via the 'pc' entry's label bytes."""
    key = len(data)
    hit = _LAYOUT_CACHE.get(key)
    if hit is not None:
        entries, order, end, probe_off = hit
        if data[probe_off:probe_off+3] == b'pc\x00':
            return entries, order, end
    entries, order, end = parse_gqs(data)
    off, _ = entries['pc']
    _LAYOUT_CACHE[key] = (entries, order, end, off - 6)   # label+size24 precede payload
    return entries, order, end


def get(data, entries, label):
    o, s = entries[label]
    return data[o:o+s]

def put(data, entries, label, value: bytes):
    o, s = entries[label]
    assert len(value) == s, "size mismatch for %s: %d vs %d" % (label, len(value), s)
    data[o:o+s] = value

def be(v, n):
    return int(v).to_bytes(n, 'big')

def parse_bess(raw: bytes):
    """Return (core_offset, region_table) for a BGB .sn1 BESS file."""
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import detrng_protocol
    co = detrng_protocol._bess_core_offset(bytearray(raw))
    names = ["WRAM", "VRAM", "SRAM", "OAM", "HRAM", "BGpal", "OBJpal"]
    regions = {}
    for k, nm in enumerate(names):
        sz = int.from_bytes(raw[co+152+k*8:co+156+k*8], 'little')
        off = int.from_bytes(raw[co+156+k*8:co+160+k*8], 'little')
        regions[nm] = (off, sz)
    return co, regions


def gqs_to_bess(gqs: bytes, bess_template: bytes) -> bytes:
    """Write Gambatte architectural state back into a BESS .sn1 (template =
    the in_save the segment started from; non-arch BGB metadata stays)."""
    entries, _, _ = parse_gqs_cached(gqs)
    def num(label):
        return int.from_bytes(get(gqs, entries, label), 'big')
    d = bytearray(bess_template)
    co, regions = parse_bess(d)
    af = (num('a') << 8) | num('f')
    bc = (num('b') << 8) | num('c')
    de = (num('d') << 8) | num('e')
    hl = (num('h') << 8) | num('l')
    for off, val in ((8, num('pc')), (10, af), (12, bc), (14, de), (16, hl), (18, num('sp'))):
        d[co+off:co+off+2] = int(val).to_bytes(2, 'little')
    d[co+20] = 1 if num('ime') else 0
    hram = get(gqs, entries, 'hram')          # ioamhram 0x200
    d[co+21] = hram[0x1ff]                    # IE
    d[co+22] = 1 if num('halt') else 0        # execution state
    d[co+24:co+24+0x80] = hram[0x100:0x180]   # IO snapshot
    # gambatte computes LY/STAT from vcycles on read; the ioamhram copy is
    # stale. Reconstruct them so the next bess_to_gqs restores the true phase.
    if 'vcycles' in entries:
        vc = num('vcycles') % 70224
        ly = vc // 456
        sub = vc % 456
        mode = 1 if ly >= 144 else (2 if sub < 80 else (3 if sub < 252 else 0))
        d[co+24+0x44] = ly
        d[co+24+0x41] = (d[co+24+0x41] & 0xf8) | mode
    for nm, payload in (("WRAM", get(gqs, entries, 'wram')),
                        ("VRAM", get(gqs, entries, 'vram')),
                        ("OAM", hram[0x000:0x0a0]),
                        ("HRAM", hram[0x180:0x1ff])):
        off, sz = regions[nm]
        d[off:off+sz] = payload[:sz]
    off, sz = regions["SRAM"]
    sram = get(gqs, entries, 'sram')[:sz].ljust(sz, b'\x00')
    d[off:off+sz] = sram
    # MBC writes: refresh values for bank-select / ram-enable ranges
    rombank, rambank, sramon = num('rombank'), num('rambank'), num('sramon')
    off2 = int.from_bytes(d[-8:-4], 'little')
    while True:
        ident = d[off2:off2+4]
        if ident == b'END ':
            break
        ln = int.from_bytes(d[off2+4:off2+8], 'little')
        if ident == b'MBC ':
            for k in range(0, ln, 3):
                p = off2 + 8 + k
                addr = int.from_bytes(d[p:p+2], 'little')
                if addr < 0x2000:
                    d[p+2] = 0x0a if sramon else 0x00
                elif addr < 0x4000:
                    d[p+2] = rombank & 0xff
                elif addr < 0x6000:
                    d[p+2] = rambank & 0xff
        off2 += 8 + ln
    return bytes(d)


def bess_to_gqs(bess, template: bytes) -> bytes:
    """Patch a gambatte template state with BESS architectural state.
    `bess` may be a path or the raw BESS bytes."""
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import detrng_protocol
    raw = open(bess, 'rb').read() if isinstance(bess, str) else bytes(bess)
    co = detrng_protocol._bess_core_offset(bytearray(raw))
    u16 = lambda o: int.from_bytes(raw[co+o:co+o+2], 'little')
    regs = dict(PC=u16(8), AF=u16(10), BC=u16(12), DE=u16(14), HL=u16(16), SP=u16(18),
                IME=raw[co+20], IE=raw[co+21])
    io = raw[co+24:co+24+128]
    regions = {}
    names = ["WRAM","VRAM","SRAM","OAM","HRAM","BGpal","OBJpal"]
    for k, nm in enumerate(names):
        sz = int.from_bytes(raw[co+152+k*8:co+156+k*8], 'little')
        off = int.from_bytes(raw[co+156+k*8:co+160+k*8], 'little')
        regions[nm] = raw[off:off+sz]
    # MBC writes
    mbc = []
    d = bytearray(raw); off2 = int.from_bytes(d[-8:-4], 'little')
    while True:
        ident = d[off2:off2+4]
        if ident == b'END ': break
        ln = int.from_bytes(d[off2+4:off2+8], 'little')
        if ident == b'MBC ':
            mb = d[off2+8:off2+8+ln]
            for k in range(0, ln, 3):
                mbc.append((int.from_bytes(mb[k:k+2], 'little'), mb[k+2]))
        off2 += 8 + ln

    data = bytearray(template)
    entries, order, _ = parse_gqs_cached(data)
    # CPU
    put(data, entries, 'pc', be(regs['PC'], len(get(data, entries, 'pc'))))
    put(data, entries, 'sp', be(regs['SP'], len(get(data, entries, 'sp'))))
    for lbl, val in (('a', regs['AF'] >> 8), ('f', regs['AF'] & 0xFF),
                     ('b', regs['BC'] >> 8), ('c', regs['BC'] & 0xFF),
                     ('d', regs['DE'] >> 8), ('e', regs['DE'] & 0xFF),
                     ('h', regs['HL'] >> 8), ('l', regs['HL'] & 0xFF)):
        put(data, entries, lbl, be(val, len(get(data, entries, lbl))))
    put(data, entries, 'ime', be(1 if regs['IME'] else 0, len(get(data, entries, 'ime'))))
    put(data, entries, 'halt', be(0, len(get(data, entries, 'halt'))))
    put(data, entries, 'skip', be(0, len(get(data, entries, 'skip'))))
    # Memory
    put(data, entries, 'wram', bytes(regions['WRAM']))
    put(data, entries, 'vram', bytes(regions['VRAM']))
    sram_len = len(get(data, entries, 'sram'))
    sram = bytes(regions['SRAM'])[:sram_len].ljust(sram_len, b'\x00')
    put(data, entries, 'sram', sram)
    # ioamhram: OAM(0xa0) + fea0 gap(0x60) + IO(0x80) + HRAM(0x7f) + IE(1) = 0x200
    cur = bytearray(get(data, entries, 'hram'))
    assert len(cur) == 0x200
    cur[0x000:0x0a0] = regions['OAM']
    new_io = bytearray(io)
    KEEP_FROM_TEMPLATE = {0x04, 0x05, 0x41, 0x44}   # DIV, TIMA, STAT, LY: PPU/timer-internal coupling
    for k in range(0x80):
        if k in KEEP_FROM_TEMPLATE:
            continue
        cur[0x100 + k] = new_io[k]
    cur[0x180:0x1ff] = regions['HRAM']
    cur[0x1ff] = regs['IE']
    put(data, entries, 'hram', bytes(cur))
    # PPU phase: whether the state sits before or inside vblank decides which
    # demo byte the first joypad read sees -- take LY from the BESS, not the
    # template (456 video cycles per scanline).
    if 'vcycles' in entries and os.environ.get("GB_PHASE", "lymode") != "template":
        ly = min(io[0x44], 153)
        mode = io[0x41] & 3
        sub = 0
        if os.environ.get("GB_PHASE", "lymode") == "lymode":
            # STAT mode gives the position within the scanline:
            # 2=OAM scan (start), 3=transfer (~80), 0=hblank (~252), 1=vblank
            sub = {2: 4, 3: 84, 0: 256, 1: 4}[mode]
        v = ly * 456 + sub + int(os.environ.get("GB_PHASE_ADD", "0"))
        put(data, entries, 'vcycles', be(max(0, min(v, 70223)), len(get(data, entries, 'vcycles'))))
    # Banking
    rombank = 1
    rambank = 0
    sramon = 0
    for addr, val in mbc:
        if 0x2000 <= addr < 0x4000: rombank = val if val else 1
        elif 0x4000 <= addr < 0x6000: rambank = val & 3
        elif addr < 0x2000: sramon = 1 if (val & 0x0f) == 0x0a else 0
    put(data, entries, 'rombank', be(rombank, len(get(data, entries, 'rombank'))))
    put(data, entries, 'rambank', be(rambank, len(get(data, entries, 'rambank'))))
    put(data, entries, 'sramon', be(sramon, len(get(data, entries, 'sramon'))))
    return bytes(data)
