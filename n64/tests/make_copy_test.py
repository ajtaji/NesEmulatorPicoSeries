r"""make_copy_test.py - test cartridges for the copy loops that fill pattern tables (LDA indexed / STA $2007 / step / count /
branch): what must not change when many turns of one run at once (n64/README.md, "The copy loop as a batch: the argument").
    py make_copy_test.py <out.nes> [--board 1|2|4] [--more | --single]
Boards: 2 UxROM (default), 1 MMC1, 4 MMC3 (whose pattern writes are never batched); horizontal mirroring. --more writes
another set of sections: the fills, and the corners of the counters, the pages and the loop's place. --single a third: writes
that no batch takes, one at a time, and what stands behind them.

WHAT IT DOES: every form of the loop the batch would take, each begun at 15 cycles; the forms and the places it must leave
alone; the frame interrupt pending and falling due, NMI, the frame's end inside a copy. The start, the end, the checks and
the routines are make_upload_test.py's: a section's sum of the bytes read back and its count of interrupts are checked by the
program, the exact cycle and instruction of every window and interrupt by the checking cart's digests, which must be the same
before and after a change. Hand-written 6502; no third-party ROM, code or data."""
import sys
from pathlib import Path

import make_fill_test as asm
import make_upload_test as u
from make_fill_test import op, lab, br, ab, org, jsr, waitvb
from make_upload_test import (D, SRC, MODE, NMODE, PAR, SL_CLI, SL_PLP, SL_RTI, ldasta, zp, ctrl, setv, source, section, done, loop, put, bank_byte,
                              slide_by_d, sled, frame_irq, setbank)

INX, INY, DEX, DEY, BNE, BPL, BCC, CPXI, CPYI = 0xE8, 0xC8, 0xCA, 0x88, 0xD0, 0x10, 0x90, 0xE0, 0xC0
STORE = (0x8D, 7, 0x20)
PLACES = []                                                 # (label, address, bytes)
at = [0xE700]
Z = 0xFF                                                    # a pointer whose high byte is at $00


def place(name, body, where=None):
    a = where if where is not None else at[0]
    PLACES.append((name, a, body))
    if where is None:
        at[0] += len(body) + 1
        if (a & 0xFF00) != (at[0] & 0xFF00):                # no loop crosses a page unless it is asked to
            PLACES.pop(); at[0] = (a & 0xFF00) + 256
            place(name, body)


def turn(load, steps, branch, extra=()):
    b = [*load, *STORE, *steps]
    return [*b, branch, (-len(b) - 2) & 255, *extra]


def zpy(): return (0xB1, SRC)
def absx(a): return (0xBD, a & 255, 0x80 | a >> 8)
def absy(a): return (0xB9, a & 255, 0x80 | a >> 8)


# the forms the batch would take: name, what, load, steps, branch, how a run of n is set up: (X, Y) from n; the index at
# turn i; the source's offset of the abs forms
FORMS = []


def form(name, what, load, steps, branch, start, index, base):
    """base: the source's offset; the loads by the pointer take it from SRC, the others hold it"""
    FORMS.append((name, what, start, index, base, load == zpy()))
    place(name, turn(load, steps, branch))


N = 40                                                      # turns a run; the source page is crossed inside it
B = 0x0EE0                                                  # ... at index $20
form("f1", "(zp),Y  INY  BNE", zpy(), (INY,), BNE, lambda n: (9, 256 - n), lambda i, n: 256 - n + i, 0x0E30)
form("f2", "(zp),Y  INY  DEX  BNE", zpy(), (INY, DEX), BNE, lambda n: (n, 0), lambda i, n: i, B)
form("f3", "(zp),Y  INY  CPY #  BNE", zpy(), (INY, CPYI, N), BNE, lambda n: (9, 0), lambda i, n: i, B)
form("f4", "(zp),Y  INY  CPY #  BCC", zpy(), (INY, CPYI, N), BCC, lambda n: (9, 0), lambda i, n: i, B)
form("f5", "abs,X  INX  BNE", absx(0x0E30), (INX,), BNE, lambda n: (256 - n, 9), lambda i, n: 256 - n + i, 0x0E30)
form("f6", "abs,X  INX  DEY  BNE", absx(B), (INX, DEY), BNE, lambda n: (0, n), lambda i, n: i, B)
form("f7", "abs,X  INX  CPX #  BNE", absx(B), (INX, CPXI, N), BNE, lambda n: (0, 9), lambda i, n: i, B)
form("f8", "abs,X  INX  CPX #  BCC", absx(B), (INX, CPXI, N), BCC, lambda n: (0, 9), lambda i, n: i, B)
form("f9", "abs,Y  INY  BNE", absy(0x0E30), (INY,), BNE, lambda n: (9, 256 - n), lambda i, n: 256 - n + i, 0x0E30)
form("fa", "abs,Y  INY  DEX  BNE", absy(B), (INY, DEX), BNE, lambda n: (n, 0), lambda i, n: i, B)
form("fb", "abs,Y  INY  CPY #  BNE", absy(B), (INY, CPYI, N), BNE, lambda n: (9, 0), lambda i, n: i, B)
form("fc", "abs,Y  INY  CPY #  BCC", absy(B), (INY, CPYI, N), BCC, lambda n: (9, 0), lambda i, n: i, B)
form("fd", "abs,X  DEX  BNE (index 0 is not read)", absx(B), (DEX,), BNE, lambda n: (n, 9), lambda i, n: n - i, B)
form("fe", "abs,X  DEX  BPL", absx(B), (DEX,), BPL, lambda n: (n - 1, 9), lambda i, n: n - 1 - i, B)
form("ff", "abs,Y  DEY  BNE", absy(B), (DEY,), BNE, lambda n: (9, n), lambda i, n: n - i, B)
form("fg", "abs,Y  DEY  BPL", absy(B), (DEY,), BPL, lambda n: (9, n - 1), lambda i, n: n - 1 - i, B)
form("fh", "abs,X  INX  DEY  BPL", absx(B), (INX, DEY), BPL, lambda n: (0, n - 1), lambda i, n: i, B)
form("fi", "abs,Y  INY  DEX  BPL", absy(B), (INY, DEX), BPL, lambda n: (n - 1, 0), lambda i, n: i, B)
form("fj", "(zp),Y  INY  DEX  BPL", zpy(), (INY, DEX), BPL, lambda n: (n - 1, 0), lambda i, n: i, B)
form("fk", "(zp),Y  DEY  BNE", zpy(), (DEY,), BNE, lambda n: (9, n), lambda i, n: n - i, B)
BY = {f[0]: f for f in FORMS}


def run(name, v, n=N, inc=0, nmi=0):
    """the code of one run; the caller has the model"""
    _, _, start, _, base, pointer = BY[name]
    ctrl((4 if inc else 0) | nmi); setv(v)
    if pointer:
        source(base)
    x, y = start(n); op(0xA2, x & 255); op(0xA0, y & 255); jsr(name)


def left(name, v, n=N, inc=0, bank=0):
    _, _, _, index, base, _ = BY[name]
    for i in range(n):
        put(v + i * (32 if inc else 1), bank_byte(bank, base + index(i, n)))


def bytes_at(v, off, n, bank=0, inc=0):
    for i in range(n):
        put(v + i * (32 if inc else 1), bank_byte(bank, off + i))


def program():
    u.begin()
    # ---- every form, at each alignment of the window; the source's page is crossed inside the run ----
    for k, f in enumerate(FORMS):
        section(f"{f[1]}: 40 turns begun at each of 15 cycles")
        v = 0x0000 + k * 0x40

        def body():
            slide_by_d(); run(f[0], v)
        loop("a" + f[0], 0, 14, body); left(f[0], v); done(v & 0x1F00)
    for name in ("f2", "f6", "fe"):
        section(f"{BY[name][1]}: 1 to 20 turns")
        ctrl(0); setv(0x0800)
        if BY[name][5]:
            source(B)

        def body():
            x, y = BY[name][2](0)                           # the register that counts gets D more
            count_x = BY[name][2](1)[0] != x
            op(0xA5, D); op(0x18, 0x69, (x if count_x else y) & 255); op(0xAA if count_x else 0xA8)
            op(0xA0 if count_x else 0xA2, 0); jsr(name)
        loop("b" + name, 1, 20, body); v = 0x0800
        for n in range(1, 21):
            left(name, v, n); v += n
        done(0x0800)

    # ---- long runs ----
    section("(zp),Y INY BNE, a page of 256, no page crossed"); ctrl(0); setv(0x0A00); source(0x0100); op(0xA0, 0); jsr("f1"); bytes_at(0x0A00, 0x100, 256); done(0x0A00)
    section("the same, eight pages in one go by a loop around it (the frame's end and its lines inside), at 4 phases")

    def body():
        waitvb("wl"); op(0xA5, D); op(0x0A, 0x0A); op(0xA8); lab("ph"); op(0x88); br(0x10, "ph")
        ctrl(0); setv(0x0C00); source(0x1000); op(0xA2, 8); op(0xA0, 0); jsr("pages")
    loop("lp", 0, 3, body); bytes_at(0x0C00, 0x1000, 2048); done(0x1000)
    section("abs,X INX CPX # BNE from index $F0 to $10: the index wraps"); ctrl(0); setv(0x1400); op(0xA2, 0xF0); jsr("wx")
    for i in range(32):
        put(0x1400 + i, bank_byte(0, 0x0200 + ((0xF0 + i) & 255)))
    done(0x1400)
    section("abs,Y INY DEX BNE, 200 turns from index $80: the index wraps with a counter of its own"); ctrl(0); setv(0x1440); op(0xA0, 0x80); op(0xA2, 200); jsr("fa")
    for i in range(200):
        put(0x1440 + i, bank_byte(0, B + ((0x80 + i) & 255)))
    done(0x1400)
    section("increment 32, the forms of 14, 15 and 13 cycles")
    for k, name in enumerate(("f1", "f7", "fe")):
        run(name, 0x1008 + k, inc=1); left(name, 0x1008 + k, inc=1)
    done(0x1000)
    section("the address leaves the pattern tables inside a run ($1FFF, $2000 and on)"); run("f2", 0x1FF0); left("f2", 0x1FF0); done(0x1F00)
    section("the same bytes again: nothing changes"); run("f2", 0x1FF0); left("f2", 0x1FF0); done(0x1E00)

    # ---- where the source lies ----
    section("the source runs from one 8 KB slot into the next ($9FE0 on)"); ctrl(0); setv(0x0400); source(0x1FE0); op(0xA2, N); op(0xA0, 0); jsr("f2"); bytes_at(0x0400, 0x1FE0, N); done(0x0400)
    section("from the switched bank into the fixed one ($BFE0 on)"); ctrl(0); setv(0x0440); source(0x3FE0); op(0xA2, 32); op(0xA0, 0); jsr("f2"); bytes_at(0x0440, 0x3FE0, 32); done(0x0400)
    section("another bank under the same loop and pointer"); setbank(1); ctrl(0); setv(0x0480); source(0x0EE0); op(0xA2, N); op(0xA0, 0); jsr("f2"); setbank(0); bytes_at(0x0480, 0x0EE0, N, bank=1); done(0x0400)
    section("the pointer at $FF and $00"); ctrl(0); setv(0x04C0); zp(0xE0, 0xFF); zp(0x8E, 0x00); op(0xA2, N); op(0xA0, 0); jsr("fz"); bytes_at(0x04C0, 0x0EE0, N); done(0x0400)
    section("from RAM, 64 bytes of $0500"); op(0xA2, 0); lab("rm1"); op(0x8A); op(0x49, 0x5A); op(0x9D, 0, 5); op(0xE8); br(0xD0, "rm1")
    ctrl(0); setv(0x0500); zp(0, SRC); zp(5, SRC + 1); op(0xA2, 64); op(0xA0, 0); jsr("f2")
    for i in range(64):
        put(0x0500 + i, i ^ 0x5A)
    done(0x0500)
    section("from RAM's mirror at $0D00"); ctrl(0); setv(0x0540); zp(0, SRC); zp(0x0D, SRC + 1); op(0xA2, 64); op(0xA0, 0); jsr("f2")
    for i in range(64):
        put(0x0540 + i, i ^ 0x5A)
    done(0x0500)
    section("from the stack page into $0200 and from $07F0 over the mirror's edge"); ctrl(0); setv(0x0580); zp(0xF0, SRC); zp(1, SRC + 1); op(0xA2, 32); op(0xA0, 0); jsr("f2")
    zp(0xF0, SRC); zp(7, SRC + 1); op(0xA2, 32); op(0xA0, 0); jsr("f2"); done(0x0500, check=False)
    setrange(0x0580, 64)
    section("the source reaches the PPU's registers ($1FF8 on): every read of one is a device's"); ctrl(0); setv(0x0600); zp(0xF8, SRC); zp(0x1F, SRC + 1); op(0xA2, 12); op(0xA0, 0); jsr("f2"); done(0x0600, check=False)
    setrange(0x0600, 32)
    section("the source at $5FF8, into $6000"); ctrl(0); setv(0x0640); zp(0xF8, SRC); zp(0x5F, SRC + 1); op(0xA2, 16); op(0xA0, 0); jsr("f2"); done(0x0600, check=False)
    setrange(0x0640, 32)
    section("the loop copies itself: the source is the page it lies on"); ctrl(0); setv(0x0680); zp(at_of("f2") & 255, SRC); zp(at_of("f2") >> 8, SRC + 1); op(0xA2, 10); op(0xA0, 0); jsr("f2")
    for i, x in enumerate(body_of("f2") + [0x60]):
        put(0x0680 + i, x)
    done(0x0600)

    # ---- where the loop lies ----
    section("the branch crosses a page: a cycle more a turn, at 15 phases")

    def body():
        slide_by_d(); ctrl(0); setv(0x0700); source(B); op(0xA2, N); op(0xA0, 0); jsr("gx")
    loop("gx1", 0, 14, body); bytes_at(0x0700, B, N); done(0x0700)
    section("the loop over the end of an 8 KB slot"); ctrl(0); setv(0x0740); source(B); op(0xA2, N); op(0xA0, 0); jsr("gs"); bytes_at(0x0740, B, N); done(0x0700)
    section("the loop in RAM, its operand another at the second run"); op(0xA2, 12); lab("cr"); ab(0xBD, "f6"); op(0x9D, 0x80, 5); op(0xCA); br(0x10, "cr")
    ctrl(0); setv(0x0780); op(0xA2, 0); op(0xA0, N); op(0x20, 0x80, 5); op(0xEE, 0x82, 5); op(0xA2, 0); op(0xA0, N); op(0x20, 0x80, 5)
    bytes_at(0x0780, B, N); bytes_at(0x0780 + N, B + 256, N); done(0x0700)
    section("the loop in RAM moves its own operand every turn"); op(0xA2, 12); lab("cs"); ab(0xBD, "ms"); op(0x9D, 0x80, 5); op(0xCA); br(0x10, "cs")
    ctrl(0); setv(0x0900); op(0xA2, 30); op(0x20, 0x80, 5); bytes_at(0x0900, 0x0300, 30); done(0x0900)

    # ---- near misses: loops the batch leaves alone ----
    section("the pointer moved by the loop: INC zp for INY"); ctrl(0); setv(0x0940); source(0x0300); op(0xA2, 30); op(0xA0, 0); jsr("n1"); bytes_at(0x0940, 0x300, 30); done(0x0900)
    section("the counter in the zero page, and the counter that is the pointer's low byte"); ctrl(0); setv(0x0980); source(0x0300); zp(30, 0x2E); op(0xA0, 0); jsr("n2"); source(0x0320); op(0xA0, 0x40); jsr("n3")
    bytes_at(0x0980, 0x300, 30)
    for i in range(32):
        put(0x0980 + 30 + i, bank_byte(0, 0x320 - i + 0x40 + i))
    done(0x0900)
    section("CPY zp, a step before the load, the store first, the store by a mirror"); source(0x0300); zp(30, 0x2E); ctrl(0); setv(0x1100); op(0xA0, 0); jsr("n4"); bytes_at(0x1100, 0x300, 30)
    op(0xA0, 0xFF); op(0xA2, 30); jsr("n5"); bytes_at(0x111E, 0x300, 30)
    op(0xA9, 0x77); op(0xA0, 0); op(0xA2, 30); jsr("n6"); put(0x113C, 0x77); bytes_at(0x113D, 0x300, 29)
    op(0xA0, 0); op(0xA2, 30); jsr("n7"); bytes_at(0x115A, 0x300, 30); done(0x1100)
    section("two stores a turn, two steps of the index"); ctrl(0); setv(0x1180); source(0x0300); op(0xA0, 0); op(0xA2, 20); jsr("n8"); bytes_at(0x1180, 0x300, 40)
    op(0xA0, 0); op(0xA2, 20); jsr("n9")
    for i in range(20):
        put(0x11A8 + i, bank_byte(0, 0x300 + 2 * i))
    done(0x1100)
    section("BCC with the compare met at the first turn, BPL from an index above $80: one turn each"); ctrl(0); setv(0x1200); op(0xA2, 0x90); jsr("f8"); op(0xA2, 0x90); jsr("fe")
    put(0x1200, bank_byte(0, B + 0x90)); put(0x1201, bank_byte(0, B + 0x90)); done(0x1200)
    for flip in (0, 1):
        section("(zp),Y / LDX zp / BPL +3 / JSR / STA / CPY zp / BEQ +3 / INY / BNE, the byte " + ("turned round by the call" if flip else "as it is") + ", at 15 phases")

        def body():
            slide_by_d(); ctrl(0); setv(0x1240 + 0x40 * flip); source(0x0300); zp(39, 0x2E); zp(0x80 if flip else 0, 0x2F); op(0xA0, 0); jsr("co")
        loop("co%d" % flip, 0, 14, body)
        for i in range(40):
            x = bank_byte(0, 0x300 + i)
            put(0x1240 + 0x40 * flip + i, int("{:08b}".format(x)[::-1], 2) if flip else x)
        done(0x1200)

    # ---- the frame interrupt pending, I set through the copy ----
    for name, place_, what in (("fe", SL_CLI, "CLI"), ("f7", SL_CLI, "CLI"), ("f1", SL_PLP, "PLP"), ("f6", SL_RTI, "RTI")):
        section(f"the frame interrupt pending through {BY[name][1]}, then 0-95 NOPs and {what}")
        frame_irq(True); zp(1, MODE); jsr("frame"); zp(0, PAR)

        def body():
            run(name, 0x1300, 40); sled(place_ + 96); jsr("go")
        loop("i" + name, 0, 95, body); frame_irq(False); left(name, 0x1300, 40); done(0x1300, count=96)
    # ---- falling due inside it ----
    for i, (name, what, mode, cli) in enumerate((("f1", "I clear, acknowledged", 0, True), ("f1", "I clear, the handler sets I", 1, True), ("f1", "I set, CLI after it", 1, False),
                                                 ("f6", "I clear, acknowledged; 15 cycles a turn, pages crossed", 0, True))):
        section(f"the frame interrupt due inside {BY[name][1]}, at 15 phases; {what}")
        zp(mode, MODE)

        def body():
            frame_irq(True); slide_by_d(); jsr("most")
            if cli:
                op(0x58)
            ctrl(0); setv(0x1500); source(0x0700); op(0xA0, 0); op(0xA2, 0); jsr(name); op(0xE6, SRC + 1); jsr(name)
            if not cli:
                op(0x58); op(*([0xEA] * 70))
            op(0x78); frame_irq(False)
        loop("d%d" % i, 0, 14, body)
        for k in range(512):
            put(0x1500 + k, bank_byte(0, (0x700 + k) if name == "f1" else B + (k & 255)))
        done(0x1500, count=15)
    # ---- NMI ----
    section("abs,X INX DEY BNE cut by NMI at 15 phases"); zp(0, NMODE)

    def body():
        waitvb("wn"); ctrl(0x80); slide_by_d(); jsr("most"); ctrl(0x80); setv(0x1700); op(0xA2, 0); op(0xA0, 0); jsr("f6"); jsr("f6"); jsr("f6"); ctrl(0)
    loop("nm", 0, 14, body)
    for k in range(768):
        put(0x1700 + k, bank_byte(0, B + (k & 255)))
    done(0x1700, count=15)
    section("a vertical blank with NMI off inside a copy: its flag read right behind it, at 15 phases")

    def body():
        waitvb("wv"); slide_by_d(); jsr("most"); ctrl(0); setv(0x1700); op(0xA0, 0); source(0x0900); jsr("f1"); op(0xE6, SRC + 1); jsr("f1"); op(0xAD, 2, 0x20); op(0x29, 0x80); op(0x18, 0x65, u.LOGA); op(0x85, u.LOGA)
    loop("nv", 0, 14, body); bytes_at(0x1700, 0x900, 512); done(0x1700)
    section("a DMC sample playing through a copy"); ldasta(0x0F, 0x4010); ldasta(0, 0x4012); ldasta(8, 0x4013); ldasta(0x10, 0x4015)
    run("f7", 0x1A00); left("f7", 0x1A00); ctrl(0); setv(0x1A40); source(0x0C00); op(0xA0, 0); jsr("f1"); bytes_at(0x1A40, 0x0C00, 256); ldasta(0, 0x4015); done(0x1A00)

    # ---- name tables with the frame interrupt pending: the 6-byte fill and a copy, which the bursts refuse then ----
    for k, (what, routine) in enumerate((("STA DEX BNE", "fx"), ("abs,X INX DEY BNE", "f6"))):
        section(f"name-table writes with the frame interrupt pending ({what}), then 0-47 NOPs and CLI")
        frame_irq(True); zp(1, MODE); jsr("frame"); zp(0, PAR)

        def body():
            ctrl(0); setv(0x2100 + 0x40 * k); op(0xA2, N if not k else 0); op(0xA0, N); op(0xA5, D); jsr(routine); sled(SL_CLI + 48); jsr("go")
        loop("t%d" % k, 0, 47, body); frame_irq(False)
        for i in range(N):
            put(0x2100 + 0x40 * k + i, 47 if not k else bank_byte(0, B + i))
        done(0x2100, count=48)
    section("the interrupt due inside a name-table fill, I clear, at 15 phases"); zp(0, MODE)

    def body():
        frame_irq(True); slide_by_d(); jsr("most"); op(0x58); ctrl(0); setv(0x2400); op(0xA2, 0); op(0xA9, 0x33); jsr("fx"); jsr("fx"); jsr("fx"); op(0x78); frame_irq(False)
    loop("tn", 0, 14, body)
    for i in range(768):
        put(0x2400 + i, 0x33)
    done(0x2400, count=15)

    # ---- rendering ----
    section("rendering on, inside vertical blank: a copy"); jsr("tiles"); waitvb("r1"); ldasta(0x0A, 0x2001); run("f7", 0x0410); waitvb("r2"); ldasta(0, 0x2001)
    done(0x0400, check=False)
    section("rendering off on a line, the tiles at its left end copied over right behind it, on again; at 8 places")

    def body():
        waitvb("r3"); ldasta(0, 0x2005); ldasta(0, 0x2005); ctrl(0); setv(0x2000); ldasta(0, 0x2005); ldasta(0, 0x2005); ldasta(0x0A, 0x2001); jsr("lines"); op(0xA6, D); lab("r4"); op(0xEA, 0xCA); br(0x10, "r4"); ldasta(0, 0x2001)
        ctrl(0); setv(0x0000); op(0xA5, D); op(0x18, 0x69, 0x85); op(0x85, SRC + 1); zp(0, SRC); op(0xA2, 64); op(0xA0, 0); jsr("f2"); setv(0x2180); ldasta(0x0A, 0x2001)
    loop("r5", 0, 7, body); waitvb("r6"); ldasta(0, 0x2001); done(0x0000, check=False)
    u.finish()
    for name, a, body in PLACES:
        if name not in ("ux", "uy", "dy", "wc"):
            org(a); lab(name); op(*body); op(0x60)


def more():
    u.begin()
    for k, (name, what, x, y) in enumerate((("fx", "STA DEX BNE", N, 9), ("ux", "STA INX BNE", 256 - N, 9), ("uy", "STA INY BNE", 9, 256 - N), ("dy", "STA DEY BNE", 9, N))):
        section(f"the fill of patterns by {what}: 40 turns begun at each of 15 cycles")

        def body():
            slide_by_d(); ctrl(0); setv(0x0000 + 0x40 * k); op(0xA2, x); op(0xA0, y); op(0xA9, 0x5B + k); jsr(name)
        loop("p%d" % k, 0, 14, body)
        for i in range(N):
            put(0x40 * k + i, 0x5B + k)
        done(0x0000)
    section("INX and DEX fills of 256 turns, and of 1, 2 and 3")
    ctrl(0); setv(0x0200)
    for name, x, n, value in (("ux", 0, 256, 0x11), ("fx", 0, 256, 0x22), ("ux", 255, 1, 0x33), ("ux", 254, 2, 0x44), ("fx", 3, 3, 0x55), ("ux", 253, 3, 0x66)):
        op(0xA2, x); op(0xA9, value); jsr(name)
    v = 0x0200
    for n, value in ((256, 0x11), (256, 0x22), (1, 0x33), (2, 0x44), (3, 0x55), (3, 0x66)):
        for i in range(n):
            put(v + i, value)
        v += n
    done(0x0200)
    section("a fill with increment 32; one that leaves the pattern tables"); ctrl(4); setv(0x0605); op(0xA2, 256 - N); op(0xA9, 0x77); jsr("ux"); ctrl(0); setv(0x1FF0); op(0xA0, N); op(0xA9, 0x78); jsr("dy")
    for i in range(N):
        put(0x0605 + 32 * i, 0x77); put(0x1FF0 + i, 0x78)
    done(0x0600)
    section("the same, seen at $1F00"); done(0x1F00)
    section("CPY # behind the index: it wraps on the way to it"); ctrl(0); setv(0x0700); source(0x0400); op(0xA0, 0x50); jsr("f3")
    for i in range(256 - 0x50 + N):
        put(0x0700 + i, bank_byte(0, 0x400 + ((0x50 + i) & 255)))
    done(0x0700)
    section("CPX # BCC to $F0, and the same from $EF"); ctrl(0); setv(0x0900); op(0xA2, 0); jsr("wc"); op(0xA2, 0xEF); jsr("wc"); bytes_at(0x0900, 0x0480, 0xF0); bytes_at(0x09F0, 0x0480 + 0xEF, 1); done(0x0900)
    section("a counter of 0 is 256, with the index wrapping: INX DEY BNE from $40"); ctrl(0); setv(0x0B00); op(0xA2, 0x40); op(0xA0, 0); jsr("f6")
    for i in range(256):
        put(0x0B00 + i, bank_byte(0, B + ((0x40 + i) & 255)))
    done(0x0B00)
    section("BPL counters from $80, $7F, 1 and 0"); ctrl(0); setv(0x0D00)
    v = 0x0D00
    for x, n in ((0x80, 129), (0x7F, 128), (1, 2), (0, 1)):
        op(0xA2, x); jsr("fe")
        for i in range(n):
            put(v + i, bank_byte(0, B + x - i))
        v += n
    for y, n in ((0x80, 129), (0, 1)):
        op(0xA2, 0); op(0xA0, y); jsr("fh"); bytes_at(v, B, n); v += n
    done(0x0D00)
    section("DEX BNE and DEY BNE from 0: 256 turns, the index wraps at the first step"); ctrl(0); setv(0x1000)
    for reg, name in ((0xA2, "fd"), (0xA0, "ff")):
        op(reg, 0); jsr(name)
    for k in range(2):
        for i in range(256):
            put(0x1000 + 256 * k + i, bank_byte(0, B + ((256 - i) & 255)))
    done(0x1000)
    section("a source page crossed downwards by a pointer, 200 turns"); ctrl(0); setv(0x1200); source(0x0490); op(0xA0, 200); jsr("fk")
    for i in range(200):
        put(0x1200 + i, bank_byte(0, 0x490 + 200 - i))
    done(0x1200)
    section("the source downwards out of an 8 KB slot, and up from its first byte"); ctrl(0); setv(0x1300); source(0x1FF0); op(0xA0, 40); jsr("fk"); source(0x2000); op(0xA2, 40); op(0xA0, 0); jsr("f2")
    for i in range(40):
        put(0x1300 + i, bank_byte(0, 0x1FF0 + 40 - i))
    bytes_at(0x1328, 0x2000, 40); done(0x1300)
    section("from the zero page, the pointer's own bytes among them, and up to $07FF"); ctrl(0); setv(0x1400); zp(0, SRC); zp(0, SRC + 1); op(0xA2, 48); op(0xA0, 0); jsr("f2"); zp(0xE0, SRC); zp(7, SRC + 1); op(0xA2, 32); op(0xA0, 0); jsr("f2"); done(0x1400, check=False)
    setrange(0x1400, 96)
    section("the loop's last byte the last of an 8 KB slot, its first the first of one; at 15 phases")

    def body():
        slide_by_d(); ctrl(0); setv(0x1500); source(B); op(0xA2, N); op(0xA0, 0); jsr("e1")                     # the first runs on into the second, X = 0, Y = N
    loop("en", 0, 14, body); bytes_at(0x1500, B, N)
    for i in range(256):
        put(0x1500 + N + i, bank_byte(0, B + ((N + i) & 255)))
    done(0x1500)
    section("eight pages by INX DEY BNE with the frame interrupt up and I set, then CLI; at 4 phases")
    zp(1, MODE)

    def body():
        frame_irq(True); jsr("frame"); slide_by_d(); ctrl(0); setv(0x1600); op(0xA2, 0); op(0xA0, 0)
        for _ in range(8):
            jsr("f6")
        op(0x58); op(*([0xEA] * 70)); op(0x78); frame_irq(False)
    loop("ei", 0, 3, body)
    for i in range(2048):
        put(0x1600 + i, bank_byte(0, B + (i & 255)))
    done(0x1600, count=4)
    section("the interrupt due inside a fill of patterns, I clear, at 15 phases"); zp(0, MODE)

    def body():
        frame_irq(True); slide_by_d(); jsr("most"); op(0x58); ctrl(0); setv(0x1800); op(0xA2, 0); op(0xA9, 0x3E); jsr("ux"); jsr("ux"); jsr("fx"); op(0x78); frame_irq(False)
    loop("fi", 0, 14, body)
    for i in range(768):
        put(0x1800 + i, 0x3E)
    done(0x1800, count=15)
    section("PLP that sets C and one that clears it, a copy between: C, V and D are the program's")
    for k, flags in enumerate((0x05, 0x4C)):
        op(0xA9, flags); op(0x48); op(0x28); run("f2", 0x1B00 + 40 * k); left("f2", 0x1B00 + 40 * k); op(0x08); op(0x68); op(0x85, 0x31 + k); op(0xD8)
    ctrl(0); setv(0x1B50); op(0xA5, 0x31); op(0x8D, 7, 0x20); op(0xA5, 0x32); op(0x8D, 7, 0x20); done(0x1B00, check=False)
    u.finish()
    for name, a, body in PLACES:
        if name not in ("gx", "gs"):
            org(a); lab(name); op(*body); op(0x60)
    org(0xDFF7); lab("e1x"); op(*turn(zpy(), (INY, DEX), BNE)); lab("e2"); op(*turn(zpy(), (INY, DEX), BNE)); op(0x60)
    org(0xE5E0); lab("e1"); ab(0x20, "e1x"); op(0x60)


def single():
    u.begin()
    section("STA, STX and STY in turn, 0-14 cycles before the first")

    def body():
        slide_by_d(); ctrl(0); setv(0x0000); op(0xA9, 0x11, 0xA2, 0x22, 0xA0, 0x33)
        for _ in range(4):
            op(*STORE, 0x8E, 7, 0x20, 0x8C, 7, 0x20, 0xEA)
    loop("s1", 0, 14, body)
    for i in range(12):
        put(i, (0x11, 0x22, 0x33)[i % 3])
    done(0x0000)
    section("STA $2007,X, STA (zp),Y and STA (zp,X), stores of 5 and 6 cycles, at 15 phases")

    def body():
        slide_by_d(); ctrl(0); setv(0x0040); zp(7, SRC); zp(0x20, SRC + 1); op(0xA2, 0, 0xA0, 0, 0xA9, 0x44)
        for _ in range(3):
            op(0x9D, 7, 0x20, 0x91, SRC, 0x81, SRC, *STORE)
    loop("s2", 0, 14, body)
    for i in range(12):
        put(0x40 + i, 0x44)
    done(0x0000)
    section("INC, DEC, ASL and ROL $2007: a read and two writes each, at 15 phases")

    def body():
        slide_by_d(); ctrl(0); setv(0x0080); op(0xEE, 7, 0x20, 0xCE, 7, 0x20, 0x0E, 7, 0x20, 0x2E, 7, 0x20, *STORE)
    loop("s3", 0, 14, body); done(0x0000, check=False)
    setrange(0x0080, 32)
    for name, place_ in (("CLI", SL_CLI), ("PLP", SL_PLP), ("RTI", SL_RTI)):
        section(f"the frame interrupt up, one write, 0-95 NOPs and {name}, at both parities")
        frame_irq(True); zp(1, MODE); jsr("frame")

        def body():
            for parity in (0, 1):
                zp(parity, PAR); ctrl(0); setv(0x0100); op(0xA9, 0x55); sled(place_ + 96); op(*STORE); jsr("go")
        loop("s4" + name, 0, 95, body); frame_irq(False); done(0x0100, count=192, check=False)
        setrange(0x0100, 2)
    section("a wait loop right behind a write: LDA zp / BEQ until the interrupt has counted; it falls due 0-14 cycles apart")
    zp(0, MODE)

    def body():
        op(0xA5, u.CNT); op(0x85, 0x30); zp(0, u.CNT); frame_irq(True); slide_by_d(); jsr("most"); ctrl(0); setv(0x0180); op(0xA9, 0x66); op(0x58); op(*STORE)
        lab("sw5"); op(0xA5, u.CNT); br(0xF0, "sw5"); op(0x78); frame_irq(False); op(0xA5, 0x30); op(0x18, 0x65, u.CNT); op(0x85, u.CNT)
    loop("s5", 0, 14, body); put(0x0180, 0x66); done(0x0100, count=15)
    section("a poll of vertical blank right behind a write, at 15 phases")

    def body():
        waitvb("sv"); slide_by_d(); ctrl(0); setv(0x01C0); op(0xA9, 0x77); op(*STORE); waitvb("sv2"); op(*STORE)
    loop("s6", 0, 14, body); put(0x01C0, 0x77); put(0x01C1, 0x77); done(0x0100)
    section("OAM DMA between writes, right behind one and right in front of one, at 15 phases")

    def body():
        slide_by_d(); ctrl(0); setv(0x0200); op(0xA2, 4); op(0xA0, 0x5C)
        for _ in range(3):
            op(0x8C, 7, 0x20, 0x8E, 0x14, 0x40, 0x8C, 7, 0x20, 0xEA)
    loop("s7", 0, 14, body)
    for i in range(6):
        put(0x0200 + i, 0x5C)
    done(0x0200)
    for i, (what, mode, cli) in enumerate((("I clear, acknowledged", 0, True), ("I clear, the handler sets I", 1, True), ("I set, CLI after it", 1, False))):
        section(f"the loop that is no form, the frame interrupt due inside it at 15 phases; {what}"); zp(mode, MODE)

        def body():
            frame_irq(True); slide_by_d(); jsr("most")
            if cli:
                op(0x58)
            ctrl(0); setv(0x0400); source(0x0300); zp(255, 0x2E); zp(0, 0x2F); op(0xA0, 0); jsr("co"); op(0xA0, 0); jsr("co")
            if not cli:
                op(0x58); op(*([0xEA] * 70))
            op(0x78); frame_irq(False)
        loop("s8%d" % i, 0, 14, body); bytes_at(0x0400, 0x300, 256); bytes_at(0x0500, 0x300, 256); done(0x0400, count=15)
    section("the same loop through eight pages, the frame's lines and end inside it, at 4 phases")

    def body():
        waitvb("sx"); slide_by_d(); ctrl(0); setv(0x0800); source(0x0500); zp(255, 0x2E); zp(0, 0x2F)
        for _ in range(8):
            op(0xA0, 0); jsr("co")
    loop("s9", 0, 3, body)
    for k in range(8):
        bytes_at(0x0800 + 256 * k, 0x500, 256)
    done(0x0E00)
    section("the same out of the pattern tables ($1FC0 on)"); ctrl(0); setv(0x1FC0); source(0x0500); zp(127, 0x2E); zp(0, 0x2F); op(0xA0, 0); jsr("co"); bytes_at(0x1FC0, 0x500, 128); done(0x1F00)
    section("two writes 100 to 157 cycles apart, the first at 2 parities: the window ends between them, at the second and behind it")

    def body():
        for parity in (0, 1):
            zp(parity, PAR); ctrl(0); setv(0x1100); sled(0xF400 + 32); op(0xA9, 0x21); op(*STORE); jsr("go")
    loop("sg", 0, 28, body); put(0x1100, 0x21); put(0x1101, 0x21); done(0x1100)
    u.finish()
    for name, a, body in PLACES:
        if name not in ("ux", "uy", "dy", "wc"):
            org(a); lab(name); op(*body); op(0x60)
    org(0xF400); op(*([0xEA] * 32)); op(0xA9, 0x21); op(0xA2, 14); lab("sgd"); op(0xCA); br(0xD0, "sgd"); op(*STORE); op(*([0xEA] * 70)); op(0x60)


def setrange(v, n):
    """what the program left there is not modelled: known bytes again"""
    ctrl(0); setv(v); op(0xA2, n); op(0xA9, 0); jsr("fx")
    for i in range(n):
        put(v + i, 0)


def at_of(name): return next(a for n, a, _ in PLACES if n == name)
def body_of(name): return list(next(b for n, _, b in PLACES if n == name))


# ---- the loops that are not the forms ----
place("pages", [0xB1, SRC, *STORE, INY, BNE, 0xF8, 0xE6, SRC + 1, DEX, BNE, 0xF3])
place("wx", turn(absx(0x0200), (INX, CPXI, 0x10), BNE))
place("fz", turn((0xB1, Z), (INY, DEX), BNE))
place("ms", [0xAD, 0x00, 0x83, *STORE, 0xEE, 0x81, 0x05, DEX, BNE, 0xF4])       # its place is $0580: the operand's low byte at $0581
place("n1", turn(zpy(), (0xE6, SRC, DEX), BNE))
place("n2", turn(zpy(), (INY, 0xC6, 0x2E), BNE))
place("n3", turn(zpy(), (INY, 0xC6, SRC), BNE))
place("n4", turn(zpy(), (INY, 0xC4, 0x2E), BNE))
place("n5", [INY, 0xB1, SRC, *STORE, DEX, BNE, 0xF7])
place("n6", [*STORE, 0xB1, SRC, INY, DEX, BNE, 0xF7])
place("n7", [0xB1, SRC, 0x8D, 0x0F, 0x20, INY, DEX, BNE, 0xF7])
place("n8", [0xB1, SRC, *STORE, INY, 0xB1, SRC, *STORE, INY, DEX, BNE, 0xF1])
place("n9", turn(zpy(), (INY, INY, DEX), BNE))
place("co", [0xB1, SRC, 0xA6, 0x2F, 0x10, 3, 0x20, 0xF0, 0xE6, *STORE, 0xC4, 0x2E, 0xF0, 3, INY, BNE, 0xED])
place("turned", [0x85, 0x30, 0xA2, 8, 0x46, 0x30, 0x2A, 0xCA, 0xD0, 0xFA], where=0xE6F0)     # A's bits the other way round
place("ux", [*STORE, INX, BNE, 0xFA])
place("uy", [*STORE, INY, BNE, 0xFA])
place("dy", [*STORE, DEY, BNE, 0xFA])
place("wc", turn(absx(0x0480), (INX, CPXI, 0xF0), BCC))
place("gx", turn(zpy(), (INY, DEX), BNE), where=0xE5FA)                         # the next instruction on the next page
place("gs", turn(zpy(), (INY, DEX), BNE), where=0xDFFC)


def main():
    out, rest = Path(sys.argv[1]), sys.argv[2:]
    if "--board" in rest:
        u.BOARD = int(rest[rest.index("--board") + 1])
    if u.BOARD not in (1, 2, 4):
        raise SystemExit("--board 1, 2 or 4")
    single() if "--single" in rest else more() if "--more" in rest else program()
    prg, _ = asm.assemble()
    data = b"".join(bytes(bank_byte(b, i) for i in range(16384)) for b in range(3)) + prg[0x4000:]
    # the bytes the sections read from the fixed bank ($C000 on) are the program's own
    out.write_bytes(b"NES\x1A" + bytes([4, 0, u.BOARD << 4, 0]) + bytes(8) + data)
    print(out, "board", u.BOARD, len(u.SECTIONS), "sections")
    for (n, what), (s, c) in zip(u.SECTIONS, u.EXPECT):
        print("%02X  %s  [sum %s, interrupts %s]" % (n, what, "-" if s is None else "%04X" % s, "-" if c is None else c))


if __name__ == "__main__":
    main()
