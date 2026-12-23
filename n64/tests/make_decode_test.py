r"""make_decode_test.py - test cartridges for the decoded forms of CHR-RAM in the N64 port: what must be on the screen when a
tile's decoding is put off until somebody reads it (n64/README.md, "The decode deferred: the argument").
    py make_decode_test.py <out.nes> [--board 1|2|4|13]
Boards: 2 UxROM (default), 1 MMC1, 4 MMC3, 13 CPROM (32 KB PRG, 16 KB CHR-RAM); horizontal mirroring.

WHAT IT DOES: each section rewrites tiles that are on the screen and lets the picture be drawn, frame by frame: by the
background, by sprites, by both. What a section proves is in the PICTURES: the checking cart hashes every one it shows, and
the hashes must be the same before and after a change. A wrong decode is a wrong picture and nothing else, so the sums of the
bytes read back, which the program checks itself as make_upload_test.py's does, say only that the raw bytes were right.
Sprite 0's hit is the one place where the guest itself reads a decoded tile: its section logs when the flag rose.
The start, the end and the routines are make_upload_test.py's. Hand-written 6502; no third-party ROM, code or data."""
import sys
from pathlib import Path

import make_fill_test as asm
import make_upload_test as u
from make_fill_test import op, lab, br, ab, jsr, waitvb
from make_upload_test import D, SRC, LOGA, LOGB, CNT, T, ldasta, zp, ctrl, setv, setbank, source, section, done, loop, put, bank_byte, BANKS

OAM = 0x0500
BG, SP, ALL = 0x0A, 0x14, 0x1E                              # PPUMASK: background, sprites, both (left column shown)
count = [0]


def vb():
    count[0] += 1
    waitvb("vb%d" % count[0])


def mask(x): ldasta(x, 0x2001)


def show(c=0, m=ALL):
    """the picture from the top left, in vertical blank: sprites by DMA, then rendering on"""
    ldasta(0, 0x2003); ldasta(OAM >> 8, 0x4014); ctrl(c); setv(0x2000); ldasta(0, 0x2005); ldasta(0, 0x2005); mask(m)


def tiles(v, page, n, step=16, inc=0, routine="cpn"):
    """n bytes to v from the bank's page + D x step: other bytes in every frame"""
    ctrl(4 if inc else 0); setv(v)
    op(0xA5, D)
    for _ in range({0: 0, 16: 4, 8: 3}[step]):
        op(0x0A)
    if not step:
        op(0xA9, 0)
    op(0x85, SRC); zp(0x80 | page, SRC + 1); op(0xA2, n & 255); op(0xA0, 0); jsr(routine)


def left(v, page, n, last, step=16, inc=0, bank=0):
    """the model: what tiles() leaves after its last frame"""
    for i in range(n):
        put(v + i * (32 if inc else 1), bank_byte(bank, page * 256 + last * step + i))


def fillb(v, value, n):
    ctrl(0); setv(v); op(0xA2, n & 255); op(0xA9, value); jsr("fx")
    for i in range(n):
        put(v + i, value)


def delay(n): op(0xA0, n); jsr("dly")                      # n x 1,281 cycles: ~11 lines each


def picture():
    """tiles 0-31 of both tables, a name table that uses all of them, 24 sprites with tiles 0-23, all flips and palettes"""
    if u.BOARD == 13:
        chr4k(0, 1)
    ctrl(0); u.upload(0x0000, 0x000, 256, routine="cpy"); u.upload(0x0100, 0x100, 256, routine="cpy")
    u.upload(0x1000, 0x200, 256, routine="cpy"); u.upload(0x1100, 0x300, 256, routine="cpy")
    setv(0x2000); op(0xA0, 4); op(0xA2, 0)
    lab("pn"); op(0x8A); op(0x29, 0x1F); op(0x8D, 7, 0x20); op(0xE8); br(0xD0, "pn"); op(0x88); br(0xD0, "pn")
    for i in range(1024):
        put(0x2000 + i, i & 31)
    jsr("colours")
    op(0xA2, 0); op(0xA9, 0xF8); lab("po"); op(0x9D, OAM & 255, OAM >> 8); op(0xE8); br(0xD0, "po")
    for i in range(24):
        for k, x in enumerate((0x20 + (i // 8) * 40, i, (i & 3) | (i & 7) << 5 & 0xE0, 24 + (i & 7) * 24)):
            op(0xA9, x); op(0x8D, (OAM + i * 4 + k) & 255, OAM >> 8)


def chr4k(lo, hi):
    """the two 4 KB halves, on the boards that have them"""
    if u.BOARD == 1:
        op(0xA9, lo); jsr("m1chr0"); op(0xA9, hi); jsr("m1chr1")
    elif u.BOARD == 13:                                     # $0000 is bank 0, always
        op(0xA9, hi); op(0x8D, (BANKS + hi) & 255, BANKS >> 8)
    elif u.BOARD == 4:                                      # 2 KB and 1 KB banks: lo, hi in units of 4 KB
        for r, x in enumerate((lo * 4, lo * 4 + 2, hi * 4, hi * 4 + 1, hi * 4 + 2, hi * 4 + 3)):
            ldasta(r, 0x8000); ldasta(x, 0x8001)


def program():
    u.begin(); picture()

    # ---- drawn in the frame it was written ----
    section("6 tiles rewritten in vertical blank, rendering off for it, drawn in the same frame by background and sprites")

    def body():
        vb(); mask(0); tiles(0x0000, 4, 96); show()
    loop("s1", 0, 5, body); vb(); mask(0); left(0x0000, 4, 96, 5); done(0x0000)
    for name, m in (("the background alone", BG), ("sprites alone", SP)):
        section("the same, drawn by " + name)

        def body():
            vb(); mask(0); tiles(0x0020, 5, 96); show(m=m)
        loop("s2" + name[4:6], 0, 3, body); vb(); mask(0); left(0x0020, 5, 96, 3); done(0x0000)
    section("rewritten twice before it is drawn, the second time by other bytes")

    def body():
        vb(); mask(0); tiles(0x0040, 6, 48); tiles(0x0040, 7, 48); show()
    loop("s3", 0, 3, body); vb(); mask(0); left(0x0040, 7, 48, 3); done(0x0000)
    section("rewritten, then put back as it was: nothing may show")

    def body():
        vb(); mask(0); tiles(0x0040, 8, 48); tiles(0x0040, 9, 48, step=0); show()
    loop("s4", 0, 2, body); vb(); mask(0); left(0x0040, 9, 48, 0, step=0); done(0x0000)
    section("one byte of a tile, one plane, a row further each frame; then the other plane")

    def body():
        vb(); mask(0); ctrl(0); op(0xAD, 2, 0x20); ldasta(0, 0x2006); op(0xA5, D); op(0x18, 0x69, 0x50); op(0x8D, 6, 0x20); op(0xA5, D); op(0x49, 0xFF); op(0x8D, 7, 0x20); show()
    loop("s5", 0, 15, body); vb(); mask(0)
    for i in range(16):
        put(0x50 + i, i ^ 0xFF)
    done(0x0000)
    section("rows emptied and filled again: the empty-row bytes")
    for k, value in enumerate((0, 0x18, 0, 0xFF)):
        vb(); mask(0); fillb(0x0060, value, 48); show()
    vb(); mask(0); done(0x0000)
    section("the odd tile of a pair alone, then the even one")

    def body():
        vb(); mask(0); tiles(0x0070, 10, 16); show(); vb(); mask(0); tiles(0x0080, 11, 16); show()
    loop("s6", 0, 2, body); vb(); mask(0); left(0x0070, 10, 16, 2); left(0x0080, 11, 16, 2); done(0x0000)
    section("increment 32: one row of every second tile")

    def body():
        vb(); mask(0); tiles(0x0003, 12, 16, inc=1); show()
    loop("s7", 0, 3, body); vb(); mask(0); left(0x0003, 12, 16, 3, inc=1); done(0x0000)

    # ---- inside a picture ----
    section("in the middle of a picture: rendering off, tiles used above and below rewritten, on again; at 8 places")

    def body():
        vb(); show(); delay(5); jsr("byd"); mask(0); tiles(0x0100, 13, 128); setv(0x2180); mask(ALL)
    loop("m1", 0, 7, body); vb(); mask(0); left(0x0100, 13, 128, 7); done(0x0100)
    section("the same twice in one picture")

    def body():
        vb(); show(); delay(5); mask(0); tiles(0x0100, 14, 64); setv(0x2120); mask(ALL); delay(4); mask(0); tiles(0x0100, 15, 64); setv(0x2240); mask(ALL)
    loop("m2", 0, 3, body); vb(); mask(0); left(0x0100, 15, 64, 3); done(0x0100)
    section("rendering off, rewritten, PPUMASK written without turning it on (emphasis, clipping), then on")

    def body():
        vb(); mask(0); tiles(0x0100, 16, 96); mask(0xE0); mask(0x06); show()
    loop("m3", 0, 2, body); vb(); mask(0); left(0x0100, 16, 96, 2); done(0x0100)
    section("off again at once: on and off inside vertical blank, then rewritten and drawn")

    def body():
        vb(); mask(0); tiles(0x0100, 17, 32); mask(ALL); mask(0); tiles(0x0100, 18, 32); show()
    loop("m4", 0, 2, body); vb(); mask(0); left(0x0100, 18, 32, 2); done(0x0100)

    # ---- long after ----
    section("rewritten in three frames that show nothing, drawn in the fourth")

    def body():
        vb(); mask(0); tiles(0x0000, 19, 128); vb(); tiles(0x0080, 20, 128); vb(); tiles(0x0040, 21, 128); vb(); show()
    loop("l1", 0, 2, body); vb(); mask(0); left(0x0000, 19, 128, 2); left(0x0080, 20, 128, 2); left(0x0040, 21, 128, 2); done(0x0000)
    section("the whole 8 KB rewritten in about four frames, then drawn; twice")

    def body():
        vb(); mask(0); ctrl(0); setv(0x0000); op(0xA5, D); op(0x18, 0x69, 0x90); op(0x85, SRC + 1); zp(0, SRC); op(0xA2, 32); op(0xA0, 0); jsr("pages"); vb(); show(); vb()
    loop("l2", 0, 1, body); vb(); mask(0)
    for i in range(8192):
        put(i, bank_byte(0, 0x1100 + i))
    done(0x0000)
    section("rewritten under a pending frame interrupt and with NMI on, drawn")

    def body():
        ldasta(0, 0x4017); vb(); mask(0); tiles(0x0000, 40, 64); ctrl(0x80); setv(0x0040); op(0xA2, 32); op(0xA9, 0x3C); jsr("fx"); show(); ldasta(0x40, 0x4017)
    loop("l3", 0, 2, body); vb(); mask(0); left(0x0000, 40, 64, 2)
    for i in range(32):
        put(0x40 + i, 0x3C)
    done(0x0000)

    # ---- read back ----
    section("rewritten and read back through $2007 before it is drawn, then drawn")

    def body():
        vb(); mask(0); tiles(0x0000, 41, 32); setv(0x0000); op(0xAD, 7, 0x20); op(0xA2, 32)
        lab("rb"); op(0xAD, 7, 0x20); op(0x18, 0x65, LOGA); op(0x85, LOGA); op(0xCA); br(0xD0, "rb"); show()
    loop("r1", 0, 2, body); vb(); mask(0); left(0x0000, 41, 32, 2); done(0x0000)
    section("read back and written on: every byte the one before it, then drawn")

    def body():
        vb(); mask(0); ctrl(0); setv(0x0180); op(0xAD, 7, 0x20); op(0xA2, 24); lab("rc"); op(0xAD, 7, 0x20); op(0x8D, 7, 0x20); op(0xCA); br(0xD0, "rc"); show()
    loop("r2", 0, 1, body); vb(); mask(0)
    for _ in range(2):
        buf, v = u.get(0x0180), 0x0181
        for _ in range(24):
            x, buf = buf, u.get(v)
            put(v + 1, x)
            v += 2
    done(0x0100)

    # ---- rendering on ----
    section("rewritten in vertical blank with rendering left on, then with it off, in turn")

    def body():
        vb(); show(); vb(); tiles(0x0000, 42, 64); ctrl(0); setv(0x2000); ldasta(0, 0x2005); ldasta(0, 0x2005); vb(); mask(0); tiles(0x0020, 43, 64); show()
    loop("o1", 0, 2, body); vb(); mask(0); left(0x0000, 42, 64, 2); left(0x0020, 43, 64, 2); done(0x0000)
    section("8 x 16 sprites: the second tile of each pair rewritten")

    def body():
        vb(); mask(0); tiles(0x0010, 44, 16); tiles(0x1010, 45, 32); show(c=0x20)
    loop("o2", 0, 3, body); vb(); mask(0); left(0x0010, 44, 16, 3); left(0x1010, 45, 32, 3); done(0x1000)
    section("sprite 0 and the background under it emptied and filled: when the hit flag rises, 0-3 filled by turns")

    def body():
        vb(); mask(0); op(0xA5, D); op(0x29, 1); br(0xF0, "h0"); op(0xA9, 0xFF); lab("h0"); op(0xA2, 16); op(0x85, T); ctrl(0); setv(0x0000); op(0xA5, T); jsr("fx")
        op(0xA5, D); op(0x29, 2); br(0xF0, "h1"); op(0xA9, 0xFF); lab("h1"); op(0x85, T); setv(0x0030); op(0xA2, 32); op(0xA5, T); jsr("fx"); show(); jsr("hit")
    loop("h", 0, 7, body); vb(); mask(0)
    for i in range(16):
        put(i, 0xFF)
    for i in range(32):
        put(0x30 + i, 0xFF)
    done(0x0000, count=2)                                   # both filled in 2 of the 8 turns (D = 3 and 7)

    # ---- banks ----
    section("the PRG bank switched between the two halves of a tile, then drawn")
    for k in (0, 1, 2):
        vb(); mask(0); ctrl(0); setv(0x0000); source(0x2E00 + 64 * k); op(0xA2, 8); op(0xA0, 0); jsr("cpn"); setbank(1); op(0xA2, 8); jsr("cpn"); setbank(0); show()
        for i in range(16):
            put(i, bank_byte(0 if i < 8 or u.BOARD == 13 else 1, 0x2E00 + 64 * k + i))
    vb(); mask(0); done(0x0000)
    if u.BOARD != 2:
        if u.BOARD == 1:
            op(0xA9, 0x1F); jsr("m1ctl"); chr4k(0, 1)
        section("rewritten, the CHR bank switched away before it is drawn, drawn, switched back, drawn")

        def body():
            vb(); mask(0); chr4k(0, 1); tiles(0x1000, 47, 64); chr4k(0, 0); show(c=0x10); vb(); mask(0); chr4k(0, 1); show(c=0x10)
        loop("b1", 0, 2, body); vb(); mask(0); chr4k(0, 1); left(0x1000, 47, 64, 2); done(0x1000)
        section("one tile seen through both pattern tables: written through one, drawn through the other")

        def body():
            vb(); mask(0); chr4k(0, 0); tiles(0x1000, 48, 64); show(c=0x08); vb(); mask(0); tiles(0x0020, 49, 32); show(c=0x10)
        loop("b2", 0, 2, body); vb(); mask(0); chr4k(0, 1); left(0x0000, 48, 64, 2); left(0x0020, 49, 32, 2); done(0x0000)
        section("the bank switched inside a picture, behind a rewrite with rendering off")

        def body():
            vb(); chr4k(0, 1); show(c=0x10); delay(5); mask(0); tiles(0x1000, 50, 64); chr4k(0, 0); setv(0x2180); mask(ALL); delay(3); mask(0); chr4k(0, 1); setv(0x2280); mask(ALL)
        loop("b3", 0, 3, body); vb(); mask(0); chr4k(0, 1); left(0x1000, 50, 64, 3); done(0x1000)
    # A line on which rendering goes off is handed to the renderer at its dot 256: v is set before that, the bytes come after
    # it, and they change the tiles at the line's left end. The line must show them as they were.
    section("rendering off early on a line, the tiles at that line's left end rewritten right behind it; at 8 places")

    def body():
        vb(); show(); delay(5); [op(0xEA) for _ in range(13)]; jsr("byd"); mask(0); tiles(0x0000, 51, 64); setv(0x2180); mask(ALL)
    loop("z1", 0, 7, body); vb(); mask(0); left(0x0000, 51, 64, 7); done(0x0000)
    more()
    u.finish()


def more():
    """the routines of this program, jumped over"""
    ab(0x4C, "past")
    lab("byd"); op(0xA6, D); op(0xE8); lab("by1"); op(0xCA); br(0xD0, "by1"); op(0x60)      # D x 5 cycles
    lab("pages"); op(0xB1, SRC); op(0x8D, 7, 0x20); op(0xC8); br(0xD0, "pages"); op(0xE6, SRC + 1); op(0xCA); br(0xD0, "pages"); op(0x60)
    lab("colours"); ctrl(0); setv(0x3F00); op(0xA2, 0); lab("co"); op(0x8A); op(0x18, 0x69, 0x11); op(0x8D, 7, 0x20); op(0xE8); op(0xE0, 32); br(0xD0, "co"); op(0x60)
    # sprite 0: the flag of the frame before gone, then the turns until it rises, at most 2,048 (LOGB LOGA the sum, CNT the hits)
    lab("hit"); op(0xA2, 0); op(0xA0, 0); lab("ha"); op(0x2C, 2, 0x20); br(0x70, "ha")
    lab("hb"); op(0x2C, 2, 0x20); br(0x70, "hc"); op(0xE8); br(0xD0, "hb"); op(0xC8); op(0xC0, 8); br(0xD0, "hb"); op(0x60)
    lab("hc"); op(0xE6, CNT); op(0x18); op(0x8A); op(0x65, LOGA); op(0x85, LOGA); op(0x98); op(0x65, LOGB); op(0x85, LOGB); op(0x60)
    lab("past")


def main():
    out, rest = Path(sys.argv[1]), sys.argv[2:]
    if "--board" in rest:
        u.BOARD = int(rest[rest.index("--board") + 1])
    if u.BOARD not in (1, 2, 4, 13):
        raise SystemExit("--board 1, 2, 4 or 13")
    if u.BOARD == 13:
        u.chrram.extend(bytes(8192))
    program()
    prg, _ = asm.assemble()
    banks = 1 if u.BOARD == 13 else 3
    data = b"".join(bytes(bank_byte(b, i) for i in range(16384)) for b in range(banks)) + prg[0x4000:]
    header = b"NES\x1A" + bytes([banks + 1, 0, u.BOARD << 4, 0]) + bytes(8)
    out.write_bytes(header + data)
    print(out, "board", u.BOARD, len(u.SECTIONS), "sections")
    for (n, what), (s, c) in zip(u.SECTIONS, u.EXPECT):
        print("%02X  %s  [sum %s]" % (n, what, "-" if s is None else "%04X" % s))


if __name__ == "__main__":
    main()
