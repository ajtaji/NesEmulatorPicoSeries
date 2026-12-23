r"""make_upload_test.py - test cartridges for pattern-table writes ($2007 with the address below $2000, CHR-RAM) in the N64
port: what must not change when such a write stops bringing every device to itself (n64/README.md, "Pattern writes on the
burst: the argument").
    py make_upload_test.py <out.nes> [--board 1|2|4] [--vertical]
Boards: 2 UxROM (default), 1 MMC1, 4 MMC3; each with 64 KB PRG and 8 KB CHR-RAM; the program lies in the last 16 KB. The
mirroring is the header's on UxROM, a register's on the other two.

WHAT IT DOES: the numbered sections below, one after the other, rendering off but where a section says otherwise. A section
uploads bytes from the switchable bank and leaves in RAM, 8 bytes a section from $0300: the sum of the 512 bytes read back
from its place (low, high), the $2007 read buffer the upload left, the interrupts taken, the sum of the addresses they were
taken at (low, high), 1 if the sum or the count is not what this script computed, 0. At the end the results are drawn, two
sections a row (number, sum, count, bad), then the number of bad ones, and the program stops in JMP to itself.
WHAT IS CHECKED WHERE: the sums and the counts here (a byte lost, a wrong address, an interrupt lost); the exact cycle and
instruction of every interrupt and window by the checking cart's digests (cputrace.n64: the guest digest and the grid
digest), which must be the same before and after a change. The interrupt's address is what this emulator gives, not a
console's: a frame interrupt pending when I is cleared is taken at the CPU window's end here.
Hand-written 6502, assembled by make_fill_test.py's assembler; no third-party ROM, code or data."""
import sys
from pathlib import Path

import make_fill_test as asm
from make_fill_test import op, lab, br, ab, org, jsr, waitvb

BOARD = 2
VERT = 0
S0, S1, BUF, SEC, PTR = 0x10, 0x11, 0x12, 0x15, 0x16
SRC, D, PAR, LOGA, LOGB, CNT, MODE, NMODE, SLED, BASE, BAD, T = 0x20, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x2A, 0x28, 0x2B, 0x2C, 0x2D
RES = 0x0300
SL_CLI, SL_PLP, SL_RTI, SL_WR, SLIDE, BANKS = 0xF000, 0xF100, 0xF200, 0xF300, 0xF3E0, 0xF3F8   # fixed places (jumped into)
SECTIONS, EXPECT = [], []

# ---- the model: what the uploads leave ----
chrram, ciram = bytearray(8192), bytearray(2048)


def bank_byte(bank, i):
    return (i * 7 + bank * 31 + (i >> 8) * 13 + 5) & 255


def nt(v):
    t = v >> 10 & 3
    return ((t & 1) if VERT else (t >> 1)) << 10 | v & 1023


def put(v, x):
    v &= 0x3FFF
    if v < 0x2000:
        chrram[v] = x
    elif v < 0x3F00:
        ciram[nt(v)] = x


def get(v):
    v &= 0x3FFF
    return chrram[v] if v < 0x2000 else ciram[nt(v)]


# ---- pieces ----
def ldasta(value, address): op(0xA9, value); op(0x8D, address & 255, address >> 8)
def zp(value, z): op(0xA9, value); op(0x85, z)
def ctrl(x): ldasta(x, 0x2000)


def setv(v):
    op(0xAD, 0x02, 0x20); ldasta(v >> 8 & 255, 0x2006); ldasta(v & 255, 0x2006)


def source(off): zp(off & 255, SRC); zp(0x80 | off >> 8, SRC + 1)


def setbank(b):
    if BOARD == 2:
        op(0xA9, b); op(0x8D, (BANKS + b) & 255, BANKS >> 8)     # the ROM holds b there: no bus conflict
    elif BOARD == 13:
        pass                                                      # CPROM: 32 KB of PRG, fixed
    elif BOARD == 1:
        op(0xA9, b); jsr("m1prg")
    else:
        ldasta(6, 0x8000); ldasta(2 * b, 0x8001); ldasta(7, 0x8000); ldasta(2 * b + 1, 0x8001)


def model(v, off, n, inc=0, bank=0):
    for i in range(n):
        put(v + i * (32 if inc else 1), bank_byte(bank, off + i))


def upload(v, off, n, inc=0, routine="cpn", keep=True, nmi=0):
    """n bytes from the bank's offset off to v by LDA (zp),Y / STA $2007 / INY / DEX / BNE (cpn) or, n = 256, without DEX (cpy)"""
    ctrl((4 if inc else 0) | nmi); setv(v); source(off)
    op(0xA2, n & 255); op(0xA0, 0); jsr(routine)
    if keep:
        model(v, off, n, inc)


def section(what):
    SECTIONS.append((len(SECTIONS) + 1, what))
    zp(0, LOGA); zp(0, LOGB); zp(0, CNT)


def done(base, count=0, check=True):
    """the section's end: 512 bytes from base read back; expected: their sum by the model, the interrupts' count"""
    EXPECT.append((sum(get(base + i) for i in range(512)) & 0xFFFF if check else None, count))
    zp(base >> 8, BASE); jsr("result")


def loop(name, first, last, body):
    """body with D = first .. last"""
    zp(first, D); lab(name); body()
    op(0xE6, D); op(0xA5, D); op(0xC9, last + 1); br(0xF0, name + "x"); ab(0x4C, name); lab(name + "x")


def sled(end):
    """SLED = end - D: a jump there runs D NOPs"""
    op(0xA9, end & 255); op(0x38); op(0xE5, D); op(0x85, SLED); op(0xA9, end >> 8); op(0xE9, 0); op(0x85, SLED + 1)


def slide_by_d():
    """D cycles (0-14) more, a cycle at a time: into a run of CMP # / CMP zp / NOP"""
    op(0xA9, (SLIDE + 14) & 255); op(0x38); op(0xE5, D); op(0x85, SLED); op(0xA9, SLIDE >> 8); op(0xE9, 0); op(0x85, SLED + 1); jsr("go")


def frame_irq(on):
    if on:
        ldasta(0, 0x4017)
    else:
        ldasta(0x40, 0x4017); op(0xAD, 0x15, 0x40)


def begin():
    """The reset: registers, RAM, the board, CHR and both name tables zero (make_decode_test.py begins with it too)."""
    org(0xC000)
    lab("reset")
    op(0x78, 0xD8, 0xA2, 0xFF, 0x9A)
    ldasta(0, 0x2000); ldasta(0, 0x2001); ldasta(0, 0x4015); ldasta(0, 0x4010); ldasta(0x40, 0x4017)
    op(0xA9, 0); op(0xAA); lab("zero"); op(0x95, 0x00); op(0x9D, 0x00, 0x03); op(0x9D, 0x00, 0x04); op(0xE8); br(0xD0, "zero")
    if BOARD == 1:
        ldasta(0x80, 0x8000); op(0xA9, 0x0E if VERT else 0x0F); jsr("m1ctl"); op(0xA9, 0); jsr("m1chr0"); op(0xA9, 1); jsr("m1chr1")
    if BOARD == 4:
        for r, x in enumerate((0, 2, 4, 5, 6, 7, 0, 1)):
            ldasta(r, 0x8000); ldasta(x, 0x8001)
        ldasta(0 if VERT else 1, 0xA000); ldasta(0, 0xE000)
    waitvb("w1"); waitvb("w2")
    setbank(0)
    # a known start: CHR and both name tables
    ctrl(0); setv(0x0000); op(0xA9, 0); op(0xA0, 48); op(0xA2, 0); jsr("nest")


def program():
    begin()
    # ---- the loops ----
    section("(zp),Y INY BNE, 256 bytes to $0000"); upload(0x0000, 0, 256, routine="cpy"); done(0x0000)
    section("the same to $1000"); upload(0x1000, 0x100, 256, routine="cpy"); done(0x1000)
    section("(zp),Y INY DEX BNE, the source page crossed at byte $40 (a cycle more from there)"); upload(0x0200, 0x1C0, 256); done(0x0200)
    section("abs,X INX BNE, 256 bytes"); ctrl(0); setv(0x0400); op(0xA2, 0); jsr("cpx"); model(0x0400, 0x300, 256); done(0x0400)
    section("the 6-byte fill, into patterns"); ctrl(0); setv(0x0600); op(0xA2, 200); op(0xA9, 0x5A); jsr("fx")
    for i in range(200):
        put(0x600 + i, 0x5A)
    done(0x0600)
    section("the same bytes again (nothing changes)"); upload(0x0000, 0, 256, routine="cpy"); done(0x0000)
    section("increment 32, 64 bytes, twice through the table's rows"); upload(0x0803, 0x40, 64, inc=1); done(0x0800)

    # ---- the window's end at each alignment ----
    section("uploads of 20 bytes begun at each of 15 cycles")

    def body():
        slide_by_d(); upload(0x0A00, 0x500, 20, keep=False)
    loop("al", 0, 14, body); model(0x0A00, 0x500, 20); done(0x0A00)
    section("a write every ~140 cycles: a window runs out between two writes, begun at each of 15 cycles")

    def body():
        slide_by_d(); upload(0x0A80, 0x540, 12, routine="slow", keep=False)
    loop("sl", 0, 14, body); model(0x0A80, 0x540, 12); done(0x0A00)

    # ---- the frame interrupt pending, I set through the upload ----
    for name, place in (("CLI", SL_CLI), ("PLP", SL_PLP), ("RTI", SL_RTI)):
        section(f"the frame interrupt pending through an upload, then 0-95 NOPs and {name}, at both parities")
        frame_irq(True); zp(1, MODE); jsr("frame")

        def body():
            for parity in (0, 1):
                zp(parity, PAR); upload(0x0C00, 0x600, 16, keep=False); sled(place + 96); jsr("go")
        loop("i" + name, 0, 95, body); frame_irq(False); model(0x0C00, 0x600, 16); done(0x0C00, count=192)
    section("pending, CLI, 0-40 NOPs, then a pattern write: the interrupt waits for no window but the write's")
    frame_irq(True); zp(1, MODE); jsr("frame")

    def body():
        ctrl(0); setv(0x0C40); sled(SL_WR + 40); jsr("gowr")
    loop("iw", 0, 40, body); frame_irq(False); put(0x0C40, 0x77); done(0x0C00, count=41)

    # ---- the frame interrupt due inside the upload ----
    for i, (what, mode, cli) in enumerate((("I clear, acknowledged", 0, True), ("I clear, not acknowledged: the handler sets I", 1, True), ("I set, CLI after it", 1, False))):
        section(f"the frame interrupt due inside an upload, at 15 phases; {what}")
        zp(mode, MODE)

        def body():
            frame_irq(True); slide_by_d(); jsr("most")
            if cli:
                op(0x58)
            upload(0x0E00, 0x700, 256, keep=False, routine="cpy"); jsr("cpy2")
            if not cli:
                op(0x58)
                op(*([0xEA] * 70))
            op(0x78); frame_irq(False)
        loop("d%d" % i, 0, 14, body); model(0x0E00, 0x700, 512); done(0x0E00, count=15)

    # ---- NMI ----
    for i, (what, nm, ok) in enumerate((("the handler counts", 0, True), ("the handler writes $2007 itself", 1, False), ("the handler reads $2002", 2, True))):
        section(f"an upload cut by NMI at 15 phases; {what}")
        zp(nm, NMODE)

        def body():
            waitvb("wn%d" % i); ctrl(0x80); slide_by_d(); jsr("most")
            upload(0x1200, 0x800, 256, keep=False, routine="cpy", nmi=0x80); jsr("cpy2"); jsr("cpy2"); ctrl(0)
        loop("n%d" % i, 0, 14, body); model(0x1200, 0x800, 768); done(0x1200, count=15, check=ok)
    zp(0, NMODE)

    # ---- the address ----
    section("$1FFF to $2000 inside an upload, increment 1"); upload(0x1FC0, 0x900, 128); done(0x1F00)
    section("$1FFF to $2000, increment 32"); upload(0x1F05, 0x940, 24, inc=1); done(0x1F00)
    section("what the two left, seen at $2400: the mirroring"); done(0x2400)
    section("and at $2800"); done(0x2800)
    section("$2FFF to $3000 and on"); upload(0x2FE0, 0x980, 64); done(0x2F00)
    section("$3EFF to $3F00, into the palette"); ctrl(0); upload(0x3EF0, 0xA00, 32, keep=False)
    for i in range(16):
        put(0x3EF0 + i, bank_byte(0, 0xA00 + i))
    done(0x2E00)
    section("$3FFF to $0000"); jsr("palette"); ctrl(0); setv(0x3FFE); op(0xA9, 0x0F); op(0x8D, 7, 0x20); op(0x8D, 7, 0x20); op(0x8D, 7, 0x20)
    put(0x0000, 0x0F); done(0x0000)

    # ---- what stands between two writes ----
    section("a $2007 read between two writes: the buffer, the address"); ctrl(0); setv(0x0200); op(0xA2, 60)
    lab("rw"); op(0xAD, 7, 0x20); op(0x8D, 7, 0x20); op(0xCA); br(0xD0, "rw")
    buf, v = None, 0x0200                                   # the first read gives what the section before left in the buffer: not modelled
    for i in range(60):
        x, buf = buf, get(v)
        v += 1
        put(v, 0 if x is None else x)
        v += 1
    done(0x0200, check=False)
    section("a $2002 read between two writes"); ctrl(0); setv(0x0600); op(0xA2, 60); op(0xA9, 0x3C)
    lab("sw"); op(0x8D, 7, 0x20); op(0x2C, 2, 0x20); op(0xCA); br(0xD0, "sw")
    for i in range(60):
        put(0x600 + i, 0x3C)
    done(0x0600)
    section("a bank switch between two writes: the source changes under the pointer"); ctrl(0); setv(0x1A00); source(0xB00); op(0xA0, 0)
    lab("bs"); op(0xB1, SRC); op(0x8D, 7, 0x20); op(0x98); op(0x48); op(0x29, 1); br(0xF0, "bs0"); setbank(0); ab(0x4C, "bs1"); lab("bs0"); setbank(1); lab("bs1")
    op(0x68); op(0xA8); op(0xC8); op(0xC0, 64); br(0xD0, "bs"); setbank(0)
    for i in range(64):
        put(0x1A00 + i, bank_byte(1 if i & 1 else 0, 0xB00 + i))
    done(0x1A00)
    section("OAM DMA, a pad strobe and an APU write between two writes"); ctrl(0); setv(0x1600); op(0xA2, 9)
    lab("dm"); op(0x8E, 7, 0x20); ldasta(4, 0x4014); op(0x8E, 7, 0x20); ldasta(1, 0x4016); ldasta(0, 0x4016); op(0x8E, 7, 0x20); ldasta(0, 0x4011); op(0xCA); br(0xD0, "dm")
    for i in range(27):
        put(0x1600 + i, 9 - i // 3)
    done(0x1600)
    section("a DMC sample playing through an upload"); ldasta(0x0F, 0x4010); ldasta(0, 0x4012); ldasta(8, 0x4013); ldasta(0x10, 0x4015)
    upload(0x1800, 0xC00, 256, routine="cpy"); ldasta(0, 0x4015); done(0x1800)

    # ---- the board's own: before the rendering sections, whose writes land where the raster has the address ----
    if BOARD == 1:
        section("MMC1: CHR banks swapped between two uploads (4 KB mode)"); op(0xA9, 0x1E if VERT else 0x1F); jsr("m1ctl"); op(0xA9, 1); jsr("m1chr0"); op(0xA9, 0); jsr("m1chr1")
        upload(0x0040, 0xD00, 64, keep=False); model(0x1040, 0xD00, 64); op(0xA9, 0); jsr("m1chr0"); op(0xA9, 1); jsr("m1chr1"); upload(0x0080, 0xD40, 64); done(0x1000)
    if BOARD == 4:
        for i, (what, start, n, inc) in enumerate((("increment 1", 0x0FF8, 16, 0), ("increment 32", 0x0F10, 16, 1), ("inside $1000-$1FFF", 0x1100, 32, 0))):
            section(f"MMC3: the address goes through $1000 inside an upload, its counter at 0-3; {what}")
            zp(2, MODE)

            def body():
                op(0xA5, D); op(0x8D, 0, 0xC0); op(0x8D, 1, 0xC0); op(0x8D, 0, 0xE0); op(0x8D, 1, 0xE0); op(0x58)
                for k in range(3):
                    upload(start, 0xE00, n, inc=inc, keep=False)
                op(0x78); op(0x8D, 0, 0xE0)
            loop("m%d" % i, 0, 3, body); model(start, 0xE00, n, inc); done(start & 0x1F00, count=None)

    # ---- rendering ----
    section("rendering on, inside vertical blank: 64 bytes"); jsr("tiles"); waitvb("w3"); ldasta(0x0A, 0x2001); upload(0x0410, 0x320, 64); waitvb("w4"); ldasta(0, 0x2001); done(0x0400)
    section("rendering on, on visible lines: 24 writes a line apart, where the raster has the address"); waitvb("w5"); ldasta(0x0A, 0x2001); ctrl(0); setv(0x0000); jsr("lines")
    op(0xA2, 24); lab("ro"); op(0x8E, 7, 0x20); op(0xA0, 20); lab("ro1"); op(0x88); br(0xD0, "ro1"); op(0xCA); br(0xD0, "ro"); waitvb("w6"); ldasta(0, 0x2001); done(0x0000, check=False)
    jsr("tiles")
    section("the same lines with rendering off, by the same loop"); waitvb("w7"); ctrl(0); setv(0x0000); jsr("lines")
    op(0xA2, 24); lab("rf"); op(0x8E, 7, 0x20); op(0xA0, 20); lab("rf1"); op(0x88); br(0xD0, "rf1"); op(0xCA); br(0xD0, "rf"); waitvb("w8"); done(0x0000, check=False)
    jsr("tiles")
    section("rendering turned off in the middle of the picture, the tiles in use rewritten, on again; four frames")

    def body():
        waitvb("wr"); ldasta(0, 0x2005); ldasta(0, 0x2005); ldasta(0x0A, 0x2001); jsr("lines"); ldasta(0, 0x2001)
        op(0xA5, D); op(0x0A, 0x0A, 0x0A, 0x0A); op(0x85, SRC); zp(0x86, SRC + 1); ctrl(0); setv(0x0110); op(0xA2, 48); op(0xA0, 0); jsr("cpn")
        setv(0x2100); ldasta(0x0A, 0x2001)
    loop("rm", 0, 3, body); waitvb("w9"); ldasta(0, 0x2001); model(0x0110, 0x630, 48); done(0x0000, check=False)

    finish()


def finish():
    """The results drawn, the stop, every routine and table."""
    # ---- the picture ----
    n = len(SECTIONS)
    ctrl(0); setv(0x0000); op(0xA9, 0); op(0xA0, 1); op(0xA2, 0); jsr("nest")
    setv(0x0100); op(0xA2, 0); lab("fo"); ab(0xBD, "font"); op(0x8D, 7, 0x20); op(0xE8); br(0xD0, "fo")
    setv(0x2000); op(0xA9, 0); op(0xA0, 16); op(0xA2, 0); jsr("nest"); jsr("palette")
    zp(0, SEC)
    lab("row"); op(0xA5, SEC); op(0x4A); op(0xAA); op(0xAD, 2, 0x20); ab(0xBD, "rowhi"); op(0x8D, 6, 0x20)
    op(0xA5, SEC); op(0x29, 1); br(0xF0, "left"); op(0xA9, 15); lab("left"); op(0x18); ab(0x7D, "rowlo"); op(0x8D, 6, 0x20)
    op(0xA5, SEC); op(0x18, 0x69, 1); jsr("hex"); op(0xA9, 0); op(0x8D, 7, 0x20)
    jsr("entry")
    for k in (1, 0):
        op(0xA0, k); op(0xB1, PTR); jsr("hex")
    op(0xA9, 0); op(0x8D, 7, 0x20); op(0xA0, 3); op(0xB1, PTR); jsr("hex"); op(0xA9, 0); op(0x8D, 7, 0x20); op(0xA0, 6); op(0xB1, PTR); jsr("hex")
    op(0xE6, SEC); op(0xA5, SEC); op(0xC9, n); br(0xF0, "rowx"); ab(0x4C, "row"); lab("rowx")
    setv(0x2381); op(0xA5, BAD); jsr("hex")
    setv(0x2000); ldasta(0, 0x2005); ldasta(0, 0x2005); waitvb("wz"); ldasta(0x0A, 0x2001)
    lab("stop"); ab(0x4C, "stop")

    # ---- the routines ----
    lab("hex"); op(0x48); op(0x4A, 0x4A, 0x4A, 0x4A); op(0x18, 0x69, 0x10); op(0x8D, 7, 0x20); op(0x68); op(0x29, 0x0F); op(0x18, 0x69, 0x10); op(0x8D, 7, 0x20); op(0x60)
    lab("palette"); ctrl(0); setv(0x3F00); op(0xA2, 0); lab("pl"); ab(0xBD, "pal"); op(0x8D, 7, 0x20); op(0xE8); op(0xE0, 32); br(0xD0, "pl"); op(0x60)
    lab("nest"); lab("ns"); op(0x8D, 7, 0x20); op(0xCA); br(0xD0, "ns"); op(0x88); br(0xD0, "ns"); op(0x60)
    lab("entry"); op(0xA5, SEC); op(0x0A, 0x0A, 0x0A); op(0x85, PTR); op(0xA5, SEC); op(0x4A, 0x4A, 0x4A, 0x4A, 0x4A); op(0x18, 0x69, RES >> 8); op(0x85, PTR + 1); op(0x60)
    lab("result")                                                                   # the read buffer first
    op(0xAD, 7, 0x20); op(0x85, BUF); ctrl(0); op(0xAD, 2, 0x20); op(0xA5, BASE); op(0x8D, 6, 0x20); ldasta(0, 0x2006)
    op(0xAD, 7, 0x20); op(0xA9, 0); op(0x85, S0); op(0x85, S1); op(0xA0, 2); op(0xA2, 0)
    lab("sum"); op(0x18); op(0xAD, 7, 0x20); op(0x65, S0); op(0x85, S0); op(0xA9, 0); op(0x65, S1); op(0x85, S1); op(0xCA); br(0xD0, "sum"); op(0x88); br(0xD0, "sum")
    jsr("entry"); op(0xA6, SEC); op(0xA9, 0); op(0x85, T)
    ab(0xBD, "exp"); op(0xA8); op(0x29, 1); br(0xF0, "nosum"); ab(0xBD, "explo"); op(0xC5, S0); br(0xD0, "isbad"); ab(0xBD, "exphi"); op(0xC5, S1); br(0xD0, "isbad")
    lab("nosum"); op(0x98); op(0x29, 2); br(0xF0, "good"); ab(0xBD, "expn"); op(0xC5, CNT); br(0xF0, "good")
    lab("isbad"); op(0xE6, T); op(0xE6, BAD)
    lab("good")
    for k, z in enumerate((S0, S1, BUF, CNT, LOGA, LOGB, T)):
        op(0xA0, k); op(0xA5, z); op(0x91, PTR)
    op(0xE6, SEC); op(0x60)
    lab("go"); op(0xA5, PAR); br(0xD0, "go1"); lab("go1"); op(0x6C, SLED, 0x00)      # a taken branch is one cycle more
    lab("gowr"); op(0xA9, 0x77, 0x58, 0x6C, SLED, 0x00)
    lab("frame"); op(0xA0, 30); ab(0x4C, "dly")                                      # more than a frame, I set
    lab("most"); op(0xA0, 20)                                                       # ~25,700 cycles
    lab("dly"); op(0xA2, 0); lab("dl"); op(0xCA); br(0xD0, "dl"); op(0x88); br(0xD0, "dl"); op(0x60)
    lab("lines"); op(0xA0, 5); ab(0x4C, "dly")                                       # ~6,400 cycles from vertical blank: line ~36
    lab("cpy2"); op(0xE6, SRC + 1); op(0xA0, 0); ab(0x4C, "cpy")
    lab("tiles")                                                                    # tiles 0-3 in use on the screen
    ctrl(0); setv(0x0000); op(0xA2, 0); lab("ti"); op(0x8A); op(0x8D, 7, 0x20); op(0xE8); op(0xE0, 64); br(0xD0, "ti")
    setv(0x2000); op(0xA0, 4); op(0xA2, 0); lab("tn"); op(0x8A); op(0x29, 0x11); op(0x8D, 7, 0x20); op(0xE8); br(0xD0, "tn"); op(0x88); br(0xD0, "tn"); op(0x60)
    if BOARD == 1:
        for name, hi in (("m1ctl", 0x80), ("m1chr0", 0xA0), ("m1chr1", 0xC0), ("m1prg", 0xE0)):
            lab(name)
            for k in range(5):
                op(0x8D, 0, hi)
                if k < 4:
                    op(0x4A)
            op(0x60)
    # the interrupts: where they were taken is on the stack (X, A, P, address)
    for name in ("irq", "nmi"):
        lab(name); op(0x48); op(0x8A); op(0x48); op(0xBA); op(0x18); op(0xBD, 4, 1); op(0x65, LOGA); op(0x85, LOGA); op(0xBD, 5, 1); op(0x65, LOGB); op(0x85, LOGB); op(0xE6, CNT)
        if name == "irq":
            op(0xA5, MODE); br(0xF0, "ack"); op(0xC9, 2); br(0xF0, "ack"); op(0xBD, 3, 1); op(0x09, 4); op(0x9D, 3, 1); ab(0x4C, "back")
            lab("ack"); op(0xAD, 0x15, 0x40)
            if BOARD == 4:                                                          # MODE 2: the board's own interrupt, on again
                op(0xA5, MODE); br(0xF0, "back"); op(0x8D, 0, 0xE0); op(0x8D, 1, 0xE0)
            lab("back")
        else:
            op(0xA5, NMODE); br(0xF0, "nback"); op(0xC9, 1); br(0xD0, "nread"); op(0x8D, 7, 0x20); lab("nread"); op(0xAD, 2, 0x20); lab("nback")
        op(0x68); op(0xAA); op(0x68); op(0x40)
    rows = (n + 1) // 2                                                            # (more than 24 rows: the later ones over the first)
    lab("rowhi"); op(*[(0x2000 + (4 + r % 24) * 32 + 1) >> 8 for r in range(rows)])
    lab("rowlo"); op(*[(0x2000 + (4 + r % 24) * 32 + 1) & 255 for r in range(rows)])
    lab("exp"); op(*[(1 if s is not None else 0) | (2 if c is not None else 0) for s, c in EXPECT])
    lab("explo"); op(*[(s or 0) & 255 for s, c in EXPECT]); lab("exphi"); op(*[(s or 0) >> 8 for s, c in EXPECT]); lab("expn"); op(*[c or 0 for s, c in EXPECT])
    lab("pal"); op(*([0x0F, 0x30, 0x10, 0x00] * 8))
    lab("font"); op(*asm.tiles()[0x100:0x200])

    # the loops and the runs that are jumped into, at fixed places
    def place(name, at, body):
        org(at); lab(name); op(*body); op(0x60)
    org(0xEE00); lab("cpy"); op(0xB1, SRC, 0x8D, 7, 0x20, 0xC8, 0xD0, 0xF8, 0x60)
    place("cpn", 0xEE10, (0xB1, SRC, 0x8D, 7, 0x20, 0xC8, 0xCA, 0xD0, 0xF7))
    place("cpx", 0xEE20, (0xBD, 0, 0x83, 0x8D, 7, 0x20, 0xE8, 0xD0, 0xF7))
    place("fx", 0xEE30, (0x8D, 7, 0x20, 0xCA, 0xD0, 0xFA))
    org(0xEE40); lab("slow"); op(0xB1, SRC, 0x8D, 7, 0x20, 0x8A, 0xA2, 22, 0xCA, 0xD0, 0xFD, 0xAA, 0xC8, 0xCA, 0xD0, 0xF0, 0x60)
    nop80 = [0xEA] * 80
    org(SL_CLI); op(*([0xEA] * 96)); op(0x58); op(*nop80); op(0x78, 0x60)
    org(SL_PLP); op(*([0xEA] * 96)); op(0xA9, 0, 0x48, 0x28); op(*nop80); op(0x78, 0x60)
    org(SL_RTI); op(*([0xEA] * 96)); a = SL_RTI + 96 + 10; op(0xA9, a >> 8, 0x48, 0xA9, a & 255, 0x48, 0xA9, 0, 0x48, 0x40); op(*nop80); op(0x78, 0x60)
    org(SL_WR); op(*([0xEA] * 40)); op(0x8D, 7, 0x20); op(*nop80); op(0x78, 0x60)
    org(SLIDE); op(*([0xC9] * 12)); op(0xC5, 0xEA); op(0x60)
    org(BANKS); op(0, 1, 2, 3)
    org(0xFFFA); ab(None, "nmi"); ab(None, "reset"); ab(None, "irq")


def main():
    global BOARD, VERT
    out, rest = Path(sys.argv[1]), sys.argv[2:]
    VERT = int("--vertical" in rest)
    if "--board" in rest:
        BOARD = int(rest[rest.index("--board") + 1])
    if BOARD not in (1, 2, 4):
        raise SystemExit("--board 1, 2 or 4")
    program()
    prg, labels = asm.assemble()
    data = b"".join(bytes(bank_byte(b, i) for i in range(16384)) for b in range(3)) + prg[0x4000:]
    header = b"NES\x1A" + bytes([4, 0, BOARD << 4 | VERT, 0]) + bytes(8)
    out.write_bytes(header + data)
    print(out, "board", BOARD, "mirroring", "vertical" if VERT else "horizontal", len(SECTIONS), "sections")
    for (n, what), (s, c) in zip(SECTIONS, EXPECT):
        print("%02X  %s  [sum %s, interrupts %s]" % (n, what, "-" if s is None else "%04X" % s, "-" if c is None else c))


if __name__ == "__main__":
    main()
