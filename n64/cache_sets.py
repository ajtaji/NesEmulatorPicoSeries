"""The upload path's cache sets: a build in which two things its hot loop runs share a set is refused.

A guest loop that writes $2007 with rendering off runs the same lines once a write, 2,000 times a frame. The VR4300's
caches are direct-mapped (I: 16 KB, 32-byte lines; D: 8 KB, 16-byte lines, both 512 sets): two of those lines on one set
throw each other out at every write, ~80 cycles a pair, and nothing in the program shows it. The hot unit's own span
cannot do that to itself (build.py, check_hot_unit); what lies outside it can, and so can the variables and the stack.
build.py calls check() for every compile it makes (README.md, "The upload path's cache sets").
    python cache_sets.py <symbols> [record]     the same check on a build's symbol file
"""
import re
import sys
from pathlib import Path

# CODE. (first label - or the names it had, in order -, the end: a label, or bytes, or (label, bytes past it), why)
CODE = [
    ("c65_op_8d", "c65_op_8e", "STA abs, the store of nearly every upload loop"),
    ("c65_wr_ea", "c65_reload", "the core's store, the call-out, the guest state out and back"),
    ("c65_wend", "c65_leave", "the window's end: every synced write ends one"),
    ("u_nesramwaitrule", "u_nesmmc3maskedbudget", "asked at every window's end"),
    ("u_nesmmc3advancecputime", "mmc3_cpu_slow", "the CPU clock at every window's end"),
    ("u_workeradvance", "u_nesmmc3syncapu", "every synced write brings the devices to it"),
    ("u_neswrite", "nes_mmc3_bus_write_apu", "the bus write, condition C"),
    ("nes_mmc3_bus_write_close", "nes_mmc3_bus_write_pad", "its end"),
    ("u_ppuwrite", "nes_mmc3_ppu_palette_write", "the PPU bus write: CHR or a name table"),
    ("u_ppuadvance", "ppu_line_band_open", "the PPU to the write"),
    ("ppu_adv_draw", "ppu_draw_store", "the PPU to the write, inside a line"),
    ("u_ppucut", ("ppu_cut_done", 8), "asked before every PPU write"),
    ("u_ppuregwrite", "nes_ppu_write_ctrl", "the register's handler"),
    ("nes_ppu_write_data", "nes_ppu_port_done", "$2007's"),
    # outside the hot span: the pieces that can be anywhere
    ("ppu_cut_off", 120, "u_ppucut with rendering off (was on c65_wend's sets: 10 misses a write)"),
    ("c65_bne_shape", ("c65_bne_plain", 8), "every taken BNE -6 of a fill or an upload (was on the time advance's)"),
    ("u_mapperchrput", "nes_chr_flush_end", "the CHR-RAM store, and its tile decoded once for 16 of them"),
    ("nes_pattern_write", "nes_pw_ask", "a pattern write without the sync"),
    ("c65_copy", "cb_no_shape", "the copy batch: asked at every write whose next byte is a step"),
    ("nes_pw_end", "nes_pw_end_done", "the window's end passed behind a single write"),
    ("c65_fill_batch", "c65_fb_module", "the fill batch's tests, refused once a turn when it cannot run"),
]
# Pairs that may share a set because no loop runs both: (one, other): why.
UNSYNCED = "a pattern write either needs no sync, and then asks the batch, or is synced, and then runs this"
APART = {
    ("u_ppucut", "c65_copy"): UNSYNCED,
    ("u_ppuregwrite", "c65_copy"): UNSYNCED,
    ("nes_ppu_write_data", "c65_copy"): UNSYNCED,
}
# DATA. (variable, bytes, why). The stack is what the write path's frames reach: every build enters the unit at one depth.
STACK = ("the stack (write path)", 0x801FFEC0, 0x801FFF20)
DATA = [
    ("NesMmc3Bias", 32, "the PRG banks: every guest byte read from ROM; the core's base register"),
    ("BgCacheAddr", 8, "stored twice a PPU write (was on NesMmc3Bias's set)"),
    ("MapChrSlots", 64, "the CHR banks, all eight read a changed byte (was on the stack's sets)"),
    ("CartChr", 8, "the CHR's address"),
    ("NesDecodedBase", 8, "the decoded rows' address"),
    ("NesChrPendTile", 16, "the tile that waits for its decoding, its changed rows"),
    ("NesChrMaskBase", 16, "the empty-row bytes' and the pairs' addresses"),
    ("CpuCycles", 16, "the CPU clock, the window flag"),
    ("Budget", 8, "the window's length"),
    ("Left", 8, "what is left of it"),
    ("C65Ea", 16, "the store's address and link over the call-out"),
    ("C65Value", 8, "its value"),
    ("AccessPhase", 8, "the store's cycle in its instruction"),
    ("NesOpenBus", 8, "the bus's last byte"),
    ("PpuBus", 8, "the PPU registers' base"),
    ("PpuV", 8, "the PPU address"),
    ("PpuLine", 8, "the raster's line"),
    ("NesMmc3ApuClock", 16, "the APU's clock and limit"),
    ("WorkerClock", 8, "the devices' clock"),
    ("PpuMask", 8, "the pattern write's condition: rendering"),
    ("PpuCtrl", 8, "NMI and the increment"),
    ("DmcBytes", 8, "a sample playing"),
    ("CartPal", 8, "PAL"),
    ("MapIrqEnable", 8, "MMC1's split state"),
    ("ChrWritable", 8, "CHR-RAM"),
    ("NesUnitBase", 8, "the unit's data, where U_LIVE says a line is held back"),
    ("RgbLastKey", 8, "stored at every PPU write"),
    ("NesStatusHorizon", 8, "revoked at every write"),
    ("NesCpuHorizon", 8, "the same"),
]
# checked against the stack only: a table a write reads two entries of
STACK_ONLY = [("NesPairSpread", 512, "the CI4 bytes of four pixels")]
# THE CODE BEHIND THE UNIT. THE INVARIANT: in the shipped and the record cartridge the first code behind the hot unit's
# procedure lies BEHIND_START bytes past a multiple of 16 KB, and each procedure below - what an ordinary frame runs there -
# begins on the I-cache set it had when its frames were measured. unit/upload.n64 ends the unit with an alignment to that
# offset. It fills BEHIND_PAD bytes at most: a unit that has grown past the offset would be sent on to the next one, 16 KB of
# zeros further - then put something in front of the unit (unit/front.n64). What else can break the invariant is a change of
# the code behind the unit, of the compiler's order or of the library.
# Then measure the record cartridge's ordinary frames, and enter the new sets only if they are no slower.
# (name: shipped set, record set)
BEHIND_START = 2112
BEHIND_PAD = 256
BOARDS_BYTES = 17 * 4                  # nes_pattern_boards, the unit's last bytes
BEHIND = {
    "workerread": (418, 466),  # the sample's bytes from the cartridge (was on the time advance's sets: 3.8 ms)
    "nesshowadvance": (50, 93),  # the show's pictures
    "nesshowattach": (111, 111),
    "nesshowset": (62, 105),
    "lpmrspqsend": (320, 316),  # the RSP's queue
    "lpmrspqsendpri": (454, 458),
    "lpmrspqcmd7slow": (103, 54),
    "lpmrspqcmd7pri": (388, 385),
    "lpmrspqfence": (72, 122),
    "lpmrspqroom": (374, 370),
    "lpmrdpattach": (240, 244),  # the RDP's attachment
    "lpmrspqrdpdetachshow": (121, 72),
    "lpmdisplaytryget": (495, 492),  # the display's buffers
    "nesreadperipheral": (365, 413),  # the pads
    "hostpad": (386, 434),
    "hostqueueaudio": (261, 224),  # the sound's blocks
    "nessynseen": (382, 379),
    "nessetstatushorizon": (131, 34),  # the status poll
    "workercommand": (109, 446),  # OAM DMA
    "nespost": (126, 463),
    "mapperprg": (238, 201),  # a PRG bank
    "lpmjoystep": (305, 287),  # the pads' transfer
    "lpmrdpirq": (186, 168),
}
# clashes a build keeps: (build, one, other): why. None in the shipped cartridge.
KEPT = {
    ("check", "NesMmc3Bias", "C65Value"): "the checking builds only: the trace's own variables move the arrays 8 sets on; they time nothing",
}


def symbols_of(path):
    sym = {}
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        p = line.split()
        if len(p) >= 2:
            sym.setdefault(p[1], int(p[0], 16))
    return sym


def clashes(sym):
    """[(cache, set, one, other)], one entry a pair of names (its first set)."""
    out = []

    def place(start, end, line):
        return {(a // line) % 512 for a in range(start // line * line, end, line)}

    code = []
    for name, end, _ in CODE:
        names = (name,) if isinstance(name, str) else name
        n = next((x for x in names if x in sym), None)
        if n is None:
            raise RuntimeError(f"cache_sets.py guards {names[0]}, which this build does not have")
        a = sym[n]
        e = a + end if isinstance(end, int) else sym[end] if isinstance(end, str) else sym[end[0]] + end[1]
        if not a < e <= a + 4096:
            raise RuntimeError(f"cache_sets.py: {n}'s end ({end}) is not behind it")
        code.append((n, a, e, place(a, e, 32)))
    for i, (n, a, e, s) in enumerate(code):
        for m, b, f, t in code[i + 1:]:
            both = {x for x in s & t if not {q for q in range(a // 32, (e + 31) // 32) if q % 512 == x}
                    == {q for q in range(b // 32, (f + 31) // 32) if q % 512 == x}}     # (one line holding both is no clash)
            if both and (n, m) not in APART:
                out.append(("I", min(both), n, m))
    data = [(n, sym["global_" + n.lower()], size) for n, size, _ in DATA]
    data = [(n, a, a + size, place(a, a + size, 16)) for n, a, size in data]
    data.append((STACK[0], STACK[1], STACK[2], place(STACK[1], STACK[2], 16)))
    for i, (n, a, e, s) in enumerate(data):
        for m, b, f, t in data[i + 1:]:
            both = {x for x in s & t if not any(q % 512 == x and q in range(b // 16, (f + 15) // 16) for q in range(a // 16, (e + 15) // 16))}
            if both:
                out.append(("D", min(both), n, m))
    for n, size, _ in STACK_ONLY:
        a = sym["global_" + n.lower()]
        both = place(a, a + size, 16) & data[-1][3]
        if both:
            out.append(("D", min(both), n, STACK[0]))
    return out


def behind(sym, build):
    """what stands behind the unit on another set than it was measured on: [(what, is, should be)]"""
    k = ("shipped", "record").index(build)
    end = sym["nes_unit_behind"]
    pad = end - sym["nes_pattern_boards"] - BOARDS_BYTES
    if not 0 <= pad <= BEHIND_PAD:
        raise RuntimeError(f"the alignment behind the unit is {pad} bytes, at most {BEHIND_PAD} are expected: the unit's end has grown past "
                           f"{BEHIND_START} modulo 16 KB (cache_sets.py, BEHIND)")
    out = [] if end % 16384 == BEHIND_START else [("the first code behind the unit, in bytes past 16 KB", end % 16384, BEHIND_START)]
    for n, sets in BEHIND.items():
        if n not in sym:
            raise RuntimeError(f"cache_sets.py guards {n}, which this build does not have")
        if sym[n] < end:
            out.append((n + " lies in front of the unit's end; its set", sym[n] // 32 % 512, sets[k]))
        elif sym[n] // 32 % 512 != sets[k]:
            out.append((n + "'s set", sym[n] // 32 % 512, sets[k]))
    return out


def check(path, build="shipped"):
    sym = symbols_of(path)
    found = clashes(sym)
    kept = [c for c in found if (build, c[2], c[3]) in KEPT]
    bad = [c for c in found if c not in kept]
    if bad:
        raise RuntimeError("the upload path's cache sets: " + "; ".join(
            f"{n} and {m} share {c}-cache set {s}" for c, s, n, m in bad) + " - each write would throw them out in turn (cache_sets.py)")
    if build in ("shipped", "record"):
        moved = behind(sym, build)
        if moved:
            raise RuntimeError("the code behind the unit is not where it was measured: " + "; ".join(f"{w} is {a}, was {b}" for w, a, b in moved)
                               + " - ordinary frames would cost another time than the figures say (cache_sets.py, BEHIND)")
        print(f"NES code behind the unit: {len(BEHIND)} procedures on the I-cache sets they were measured on")
    for c, s, n, m in kept:
        print(f"NES upload path: {n} and {m} share {c}-cache set {s}, kept: {KEPT[build, n, m]}")
    print(f"NES upload path: {len(CODE)} routines and {len(DATA)} variables and the stack, no two on one cache set"
          + (f" but the {len(kept)} kept" if kept else ""))


if __name__ == "__main__":
    try:
        check(sys.argv[1], *(sys.argv[2:3]))
    except RuntimeError as error:
        sys.exit("REFUSED: " + str(error))
