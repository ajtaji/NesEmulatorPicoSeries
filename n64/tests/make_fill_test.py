r"""make_fill_test.py - an NROM test cartridge for the N64 port's name-table fill batch (n64/unit/fillbatch.n64;
n64/README.md, "The fill loop as a batch"): STA $2007 / DEX or DEY / BNE in every form the batch takes, in the forms
that end it early, and in the near misses it must leave alone.
    py make_fill_test.py <out.nes> [--vertical]
The board has fixed mirroring, so the two arrangements are two images: horizontal, or vertical with --vertical.

WHAT IT DOES: with rendering off, the numbered sections below (SECTIONS), one after the other. Each ends with the CPU's
flags and counter, the $2007 read buffer (a write must not touch it), a marker byte written where the PPU's address was
left (so a wrong address shows), and a two-byte sum over $2000-$2FFF read back through $2007 (so a wrong byte or a
wrong page shows). They go to RAM at $0300, 8 bytes a section: sum low, sum high, buffer, flags, X EOR Y. At the end the
results are drawn, two sections a row (number, sum, buffer, flags, X EOR Y, in hex), rendering goes on, and the program
stops in JMP to itself. It holds no NMI or raster work after that.
HOW IT IS USED: a checking cart (build.py --runtime, the CPU trace and the show check) with and without the batch, run
to the same guest frame (400): the guest digest, every shown picture, the checkpoints and the sound must be the same.
The checking build prints the batches by kind ("NES FILL KINDS"): every kind must be there, or the case was not tested.
Hand-written 6502, assembled by the small two-pass assembler below; no third-party ROM, code or data."""
import sys
from pathlib import Path

PRG = 0x8000                       # 32 KB at $8000-$FFFF
code = []                          # ("b", bytes) ("l", label) ("r", opcode, label) ("a", opcode, label) ("o", address)


def op(*b): code.append(("b", list(b)))
def lab(n): code.append(("l", n))
def br(o, n): code.append(("r", o, n))
def ab(o, n): code.append(("a", o, n))
def org(a): code.append(("o", a))
def jsr(n): ab(0x20, n)


S0, S1, BUF, FLG, CNT, SEC, PTR, NMIS, NMIOFF, T0 = 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x18, 0x19, 0x1A
RES = 0x0300
SECTIONS = []                      # (number, what), in the order they run


def ppuaddr(v):
    op(0xAD, 0x02, 0x20)           # LDA $2002: the address toggle
    op(0xA9, v >> 8); op(0x8D, 0x06, 0x20)
    op(0xA9, v & 255); op(0x8D, 0x06, 0x20)


def ctrl(x): op(0xA9, x); op(0x8D, 0x00, 0x20)


def section(what):
    SECTIONS.append((len(SECTIONS) + 1, what))


def done():
    """The section's result: flags, X, Y, the read buffer, the marker at v, the sum."""
    jsr("result")


def fill(routine, v, count, value, inc=0, y=False):
    ctrl(inc)
    ppuaddr(v)
    op(0xA2 if not y else 0xA0, count)
    op(0xA0 if not y else 0xA2, 0x33)
    op(0xA9, value)
    jsr(routine)


def waitvb(n):
    lab(n); op(0x2C, 0x02, 0x20); br(0x10, n)


def program():
    org(0x8000)
    lab("reset")
    op(0x78, 0xD8, 0xA2, 0xFF, 0x9A)
    op(0xA9, 0); op(0x8D, 0x00, 0x20); op(0x8D, 0x01, 0x20)
    op(0x8D, 0x15, 0x40); op(0x8D, 0x10, 0x40)
    op(0xA9, 0x40); op(0x8D, 0x17, 0x40)                     # no APU frame interrupt: condition C can hold
    op(0xA9, 0); op(0xAA); lab("zero"); op(0x95, 0x00); op(0x9D, 0x00, 0x03); op(0x9D, 0x00, 0x02); op(0xE8); br(0xD0, "zero")
    op(0x85, NMIS)
    waitvb("w1"); waitvb("w2")
    jsr("palette")
    # every byte of both pages first: a known start
    ctrl(0); ppuaddr(0x2000); op(0xA9, 0x11); op(0xA0, 16); op(0xA2, 0)
    lab("clr"); op(0x8D, 0x07, 0x20); op(0xCA); br(0xD0, "clr"); op(0x88); br(0xD0, "clr")

    # ---- the counter and the value ----
    section("DEX, 256 turns (the counter starts at 0), A = $00"); fill("fx", 0x2000, 0, 0x00); done()
    section("DEY, 256 turns, A = $FF"); fill("fy", 0x2400, 0, 0xFF, y=True); done()
    section("DEX, 1 turn"); fill("fx", 0x2123, 1, 0x5A); done()
    section("DEX, 2 turns"); fill("fx", 0x2145, 2, 0x5B); done()
    section("DEY, 1 turn"); fill("fy", 0x2167, 1, 0x5C, y=True); done()
    section("DEY, 2 turns"); fill("fy", 0x2189, 2, 0x5D, y=True); done()
    section("DEX, every count 3-40 one after the other (batches ended by the counter and by the window at every phase)")
    ctrl(0); ppuaddr(0x2800); op(0xA9, 3); op(0x85, T0)
    lab("sw"); op(0xA6, T0); op(0xA5, T0); jsr("fx"); op(0xE6, T0); op(0xA5, T0); op(0xC9, 41); br(0xD0, "sw"); done()
    section("DEY, the same, a NOP more before each (another phase)")
    ctrl(0); ppuaddr(0x2C00); op(0xA9, 3); op(0x85, T0)
    lab("sy"); op(0xA4, T0); op(0xEA); op(0xA5, T0); op(0x49, 0xFF); jsr("fy"); op(0xE6, T0); op(0xA5, T0); op(0xC9, 41); br(0xD0, "sy"); done()

    # ---- the increment ----
    section("DEX, increment 32, 30 turns down a column"); fill("fx", 0x2005, 30, 0x21, inc=4); done()
    section("DEY, increment 32, 60 turns through two tables' columns"); fill("fy", 0x2806, 60, 0x22, inc=4, y=True); done()

    # ---- the branch across a page: 10 cycles a turn ----
    section("DEX, the branch crosses a page (the loop at $xxFC), 200 turns"); fill("cx", 0x2100, 200, 0x31); done()
    section("DEY, the branch crosses a page, 200 turns"); fill("cy", 0x2500, 200, 0x32, y=True); done()
    section("DEX, the next instruction first on the page (the loop at $xxFA): crosses"); fill("ex", 0x2900, 180, 0x33); done()
    section("DEX, the next instruction last on the page (the loop at $xxF9): does not"); fill("nx", 0x2A00, 180, 0x34); done()
    section("DEX, crosses, increment 32"); fill("cx", 0x2807, 29, 0x35, inc=4); done()

    # ---- the PPU address ----
    section("v reaches $3000 inside the fill, increment 1"); fill("fx", 0x2FC0, 200, 0x41); done()
    section("v reaches $3000 inside the fill, increment 32"); fill("fx", 0x2E08, 60, 0x42, inc=4); done()
    section("v runs through $3EFF into the palette"); fill("fx", 0x3EC0, 90, 0x03); done(); jsr("palette")
    section("across the 1 KB tables: $23C0 on, 256 turns"); fill("fy", 0x23C0, 0, 0x43, y=True); done()
    section("the same bytes again (nothing changes in the name table)"); fill("fy", 0x23C0, 0, 0x43, y=True); done()

    # ---- what stands around the fill ----
    section("a $2002 read between two fills, the address going on")
    fill("fx", 0x2200, 70, 0x51); op(0xAD, 0x02, 0x20); op(0xA2, 70); op(0xA9, 0x52); jsr("fx"); done()
    section("the frame's edge inside the fill, NMI off: twice 10 x 256 turns")
    waitvb("w3"); ctrl(0); ppuaddr(0x2000); op(0xA9, 0x61); op(0xA0, 10); op(0xA2, 0)
    lab("fe"); op(0x8D, 0x07, 0x20); op(0xCA); br(0xD0, "fe"); op(0x88); br(0xD0, "fe")
    ppuaddr(0x2000); op(0xA9, 0x62); op(0xA0, 10); op(0xA2, 0); jsr("nest"); done()
    section("the frame's edge inside the fill, NMI on beforehand")
    waitvb("w4"); op(0xA9, 0); op(0x85, NMIOFF); ctrl(0x80); ppuaddr(0x2000); op(0xA9, 0x63); op(0xA0, 14); op(0xA2, 0)
    jsr("nest"); ctrl(0); done()
    section("the NMI switches itself off inside the fill (the batch may start again)")
    waitvb("w5"); op(0xA9, 1); op(0x85, NMIOFF); ctrl(0x80); ppuaddr(0x2000); op(0xA9, 0x64); op(0xA0, 14); op(0xA2, 0)
    jsr("nest"); ctrl(0); done()

    # ---- where condition C does not hold ----
    section("the APU's frame interrupt possible (and masked): no batch")
    op(0xA9, 0); op(0x8D, 0x17, 0x40); fill("fx", 0x2300, 0, 0x71); op(0xA9, 0x40); op(0x8D, 0x17, 0x40); op(0xAD, 0x15, 0x40); op(0xA2, 0); done()
    section("a DMC sample playing: no batch")
    op(0xA9, 0x0F); op(0x8D, 0x10, 0x40); op(0xA9, 0); op(0x8D, 0x12, 0x40); op(0xA9, 4); op(0x8D, 0x13, 0x40)
    op(0xA9, 0x10); op(0x8D, 0x15, 0x40); fill("fx", 0x2700, 0, 0x72); op(0xA9, 0); op(0x8D, 0x15, 0x40); op(0xA2, 0); done()
    section("rendering on, inside vertical blank: no batch")
    waitvb("w6"); op(0xA9, 0x08); op(0x8D, 0x01, 0x20); fill("fx", 0x2B00, 100, 0x73); op(0xA9, 0); op(0x8D, 0x01, 0x20); op(0xA2, 0); done()

    # ---- near misses: loops that are not the batch's ----
    section("STA $2007 / INX / BNE"); fill("mi", 0x2010, 0x80, 0x81); done()
    section("STA $2007 / INY / BNE"); fill("mj", 0x2090, 0x80, 0x82, y=True); done()
    section("STA $2007 / DEX / NOP / BNE (another distance)"); fill("mn", 0x2410, 90, 0x83); done()
    section("STA $2007 / DEX / BPL"); fill("mb", 0x2490, 90, 0x84); done()
    section("STX $2007 / DEX / BNE"); fill("ms", 0x2510, 90, 0x85); done()
    section("STA $2006 / DEX / BNE"); fill("m6", 0x2590, 91, 0x26); done()
    section("STA $200F / DEX / BNE (a mirror of $2007)"); fill("mm", 0x2610, 90, 0x86); done()
    section("the loop in RAM")
    op(0xA2, 7); lab("cp"); ab(0xBD, "fx"); op(0x9D, 0x00, 0x02); op(0xCA); br(0x10, "cp")
    ctrl(0); ppuaddr(0x2690); op(0xA2, 90); op(0xA0, 0x33); op(0xA9, 0x87); op(0x20, 0x00, 0x02); done()
    section("the loop over the end of an 8 KB slot"); fill("me", 0x2710, 90, 0x88); done()

    # ---- the picture: two sections a row ----
    ctrl(0); ppuaddr(0x2000); op(0xA9, 0); op(0xA0, 16); op(0xA2, 0); jsr("nest")
    jsr("palette")
    n = len(SECTIONS)
    op(0xA9, 0); op(0x85, SEC)
    lab("row")
    op(0xA5, SEC); op(0x4A); op(0xAA)                                              # row = section / 2 + 4
    op(0xAD, 0x02, 0x20); ab(0xBD, "rowhi"); op(0x8D, 0x06, 0x20)
    op(0xA5, SEC); op(0x29, 1); br(0xF0, "left"); op(0xA9, 15); lab("left"); op(0x18); ab(0x7D, "rowlo"); op(0x8D, 0x06, 0x20)
    op(0xA5, SEC); op(0x18, 0x69, 1); jsr("hex"); op(0xA9, 0); op(0x8D, 0x07, 0x20)
    op(0xA5, SEC); op(0x0A, 0x0A, 0x0A); op(0x85, PTR); op(0xA5, SEC); op(0x4A, 0x4A, 0x4A, 0x4A, 0x4A); op(0x18, 0x69, RES >> 8); op(0x85, PTR + 1)
    op(0xA0, 1); op(0xB1, PTR); jsr("hex"); op(0xA0, 0); op(0xB1, PTR); jsr("hex"); op(0xA9, 0); op(0x8D, 0x07, 0x20)
    for k in (2, 3, 4):
        op(0xA0, k); op(0xB1, PTR); jsr("hex")
    op(0xE6, SEC); op(0xA5, SEC); op(0xC9, n); br(0xD0, "row")
    ppuaddr(0x2000); op(0xA9, 0); op(0x8D, 0x05, 0x20); op(0x8D, 0x05, 0x20)
    waitvb("w7"); op(0xA9, 0x0A); op(0x8D, 0x01, 0x20)
    lab("stop"); ab(0x4C, "stop")

    # ---- the routines ----
    lab("hex"); op(0x48); op(0x4A, 0x4A, 0x4A, 0x4A); op(0x18, 0x69, 0x10); op(0x8D, 0x07, 0x20)
    op(0x68); op(0x29, 0x0F); op(0x18, 0x69, 0x10); op(0x8D, 0x07, 0x20); op(0x60)
    lab("palette"); ctrl(0); ppuaddr(0x3F00); op(0xA2, 0)
    lab("pl"); ab(0xBD, "pal"); op(0x8D, 0x07, 0x20); op(0xE8); op(0xE0, 32); br(0xD0, "pl"); op(0x60)
    lab("nest"); lab("ns"); op(0x8D, 0x07, 0x20); op(0xCA); br(0xD0, "ns"); op(0x88); br(0xD0, "ns"); op(0x60)
    lab("result")
    op(0x08); op(0x86, CNT); op(0x68); op(0x85, FLG); op(0x98); op(0x45, CNT); op(0x85, CNT)
    op(0xAD, 0x07, 0x20); op(0x85, BUF)                                            # the buffer as the fill found it
    op(0xE6, SEC); op(0xA5, SEC); op(0x8D, 0x07, 0x20)                             # the marker, where v is
    ctrl(0); ppuaddr(0x2000); op(0xAD, 0x07, 0x20); op(0xA9, 0); op(0x85, S0); op(0x85, S1); op(0xA0, 16); op(0xA2, 0)
    lab("sum"); op(0x18); op(0xAD, 0x07, 0x20); op(0x65, S0); op(0x85, S0); op(0x65, S1); op(0x85, S1); op(0xCA); br(0xD0, "sum"); op(0x88); br(0xD0, "sum")
    op(0xA5, SEC); op(0x38, 0xE9, 1); op(0x85, T0 + 1); op(0x0A, 0x0A, 0x0A); op(0x85, PTR)
    op(0xA5, T0 + 1); op(0x4A, 0x4A, 0x4A, 0x4A, 0x4A); op(0x18, 0x69, RES >> 8); op(0x85, PTR + 1)
    for k, z in enumerate((S0, S1, BUF, FLG, CNT)):
        op(0xA0, k); op(0xA5, z); op(0x91, PTR)
    op(0x60)
    lab("nmi"); op(0x48); op(0xE6, NMIS); op(0xA5, NMIOFF); br(0xF0, "nmr"); op(0xA9, 0); op(0x8D, 0x00, 0x20); lab("nmr"); op(0x68, 0x40)
    lab("irq"); op(0x40)
    lab("rowhi")
    rows = (n + 1) // 2
    op(*[(0x2000 + (4 + r) * 32 + 1) >> 8 for r in range(rows)])
    lab("rowlo"); op(*[(0x2000 + (4 + r) * 32 + 1) & 255 for r in range(rows)])
    lab("pal"); op(*([0x0F, 0x30, 0x10, 0x00] * 8))

    # the loops, each placed so that its branch crosses a page or does not
    def loop(name, at, body, tail=(0x60,)):
        org(at); lab(name); op(*body); op(*tail)
    loop("fx", 0xA010, (0x8D, 0x07, 0x20, 0xCA, 0xD0, 0xFA))
    loop("fy", 0xA020, (0x8D, 0x07, 0x20, 0x88, 0xD0, 0xFA))
    loop("mi", 0xA030, (0x8D, 0x07, 0x20, 0xE8, 0xD0, 0xFA))
    loop("mj", 0xA040, (0x8D, 0x07, 0x20, 0xC8, 0xD0, 0xFA))
    loop("mn", 0xA050, (0x8D, 0x07, 0x20, 0xCA, 0xEA, 0xD0, 0xF9))
    loop("mb", 0xA060, (0x8D, 0x07, 0x20, 0xCA, 0x10, 0xFA))
    loop("ms", 0xA070, (0x8E, 0x07, 0x20, 0xCA, 0xD0, 0xFA))
    loop("m6", 0xA080, (0x8D, 0x06, 0x20, 0xCA, 0xD0, 0xFA))
    loop("mm", 0xA090, (0x8D, 0x0F, 0x20, 0xCA, 0xD0, 0xFA))
    loop("nx", 0xA1F9, (0x8D, 0x07, 0x20, 0xCA, 0xD0, 0xFA))
    loop("ex", 0xA3FA, (0x8D, 0x07, 0x20, 0xCA, 0xD0, 0xFA))
    loop("cx", 0xA5FC, (0x8D, 0x07, 0x20, 0xCA, 0xD0, 0xFA))
    loop("cy", 0xA7FC, (0x8D, 0x07, 0x20, 0x88, 0xD0, 0xFA))
    loop("me", 0xBFFC, (0x8D, 0x07, 0x20, 0xCA, 0xD0, 0xFA))
    org(0xC000); lab("bfend")
    org(0xC040); op(*[(i * 37) & 255 for i in range(80)])    # the sample's bytes ($C000 on; the first 64 are zero)
    org(0xFFFA); ab(None, "nmi"); ab(None, "reset"); ab(None, "irq")


def assemble():
    labels = {}
    for final in (False, True):
        out, pc = bytearray(0x8000), PRG
        used = set()
        for item in code:
            k = item[0]
            if k == "o":
                pc = item[1]
            elif k == "l":
                labels[item[1]] = pc
            else:
                if k == "b":
                    data = item[1]
                elif k == "r":
                    d = labels.get(item[2], pc) - (pc + 2)
                    if final and not -128 <= d <= 127:
                        raise SystemExit("branch out of range to " + item[2])
                    data = [item[1], d & 255]
                else:
                    t = labels.get(item[2], 0)
                    data = ([] if item[1] is None else [item[1]]) + [t & 255, t >> 8]
                for b in data:
                    if final and pc in used:
                        raise SystemExit("two things at $%04X" % pc)
                    used.add(pc)
                    out[pc - PRG] = b
                    pc += 1
    return bytes(out), labels


# 3 x 5, a digit of 0-7 a row (its three bits the three dots), by hex digit
GLYPHS = {0: "75557", 1: "26227", 2: "71747", 3: "71717", 4: "55711", 5: "74717", 6: "74757", 7: "71111", 8: "75757", 9: "75717",
          10: "75755", 11: "65656", 12: "74447", 13: "65556", 14: "74747", 15: "74744"}


def tiles():
    """Tile 0 blank, $10-$1F the hex digits, every other tile a pattern of its own number."""
    chr_ = bytearray(8192)
    for t in range(1, 256):
        for r in range(8):
            chr_[t * 16 + r] = (t * (r + 1)) & 255
            chr_[t * 16 + 8 + r] = (t >> (r & 3)) & 255
    for d, rows in GLYPHS.items():
        g = bytearray(16)
        for r, ch in enumerate(rows):
            g[r + 1] = int(ch) << 3
        chr_[(0x10 + d) * 16:(0x11 + d) * 16] = g
    return bytes(chr_)


def main():
    out = Path(sys.argv[1])
    vertical = "--vertical" in sys.argv[2:]
    program()
    prg, labels = assemble()
    header = b"NES\x1A" + bytes([2, 1, int(vertical), 0]) + bytes(8)
    out.write_bytes(header + prg + tiles())
    print(out, "mirroring", "vertical" if vertical else "horizontal", len(SECTIONS), "sections")
    for n, what in SECTIONS:
        print("%02X  %s" % (n, what))


if __name__ == "__main__":
    main()
