"""Build the common N64 NES library launcher and provision per-ROM SD saves."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

from build import build, ROOT, read_anvil_rom, EXPANSION_MAPPERS, MODULES, save_profile
from library_profiles import board_table_source


# THE CARTRIDGE: the menu at 0, the one emulator at CORE_BASE, whole. The emulator is the runtime cartridge of build.py's
# unit: every mapper's module is a file in it (modules.bin), and its loader installs the module of the game the menu
# copied to the cartridge (library/runtime.n64, modules/install.n64).
CORE_BASE = 0x1000000
CORE_MAPPER = 4         # only the module the build assembles first; the image is for every mapper
DIRECTORY_POINTER = 0x34
PI_BASE = 0x10000000


def word(image, offset):
    return struct.unpack_from(">I", image, offset)[0]


def replace_word(image, offset, expected, value):
    if word(image, offset) != expected:
        raise ValueError(f"unexpected core loader instruction at {offset:#x}")
    struct.pack_into(">I", image, offset, value)


def relocate_core(data, offset):
    """Place the emulator at a cartridge offset: its stage-2 loader reads its own header and executable there, and its
    file directory names its files there. Returns the image and the directory's PI address. The program finds the
    directory through the cartridge's own header (lpm_rspq.n64, LpmCartDir), so the library's header has to hold it."""
    image = bytearray(data)
    if offset % 0x10000:
        raise ValueError("the emulator needs a 64 KiB-aligned placement")
    stage = word(image, 0x1C)
    if not 0x1000 < stage <= len(image) - 0xC00:
        raise ValueError("invalid PureMetal stage 2")
    replace_word(image, stage + 0x6C, 0x3C15B000, 0x3C15B000 + (offset >> 16))
    replace_word(image, stage + 0x4E0, 0x3C0C1000, 0x3C0C1000 + (offset >> 16))
    directory = word(image, DIRECTORY_POINTER) - PI_BASE
    if not stage < directory < len(image) - 8 or image[directory:directory + 4] != b"CDIR":
        raise ValueError("the emulator has no cartridge files: its mapper modules are missing")
    store = None
    for entry in range(directory + 8, directory + 8 + 8 * word(image, directory + 4), 8):
        start = word(image, entry) - PI_BASE
        if not stage < start <= start + word(image, entry + 4) <= len(image):
            raise ValueError("an emulator file lies outside its image")
        if image[start:start + 8] == b"NESMODST":
            store = start
        struct.pack_into(">I", image, entry, PI_BASE + offset + start)
    if store is None:
        raise ValueError("the emulator carries no mapper modules")
    struct.pack_into(">I", image, DIRECTORY_POINTER, PI_BASE + offset + directory)
    return image, PI_BASE + offset + directory


# small, list, heading, large, the cartridge's label: the size, the width (2: the letter's own), the rows of a small letter and of a capital, the pixels of an upright, the characters
MENU_FONTS = ((11, 2, 6, 8, 3, "0x20-0x7E"), (13, 2, 7, 10, 3, "0x20-0x7E"), (20, 2, 10, 14, 4, "0x20-0x7E"),
              (44, 2, 22, 32, 8, "0x23-0x23,0x41-0x5A"), (11, 1.6, 6, 8, 2, "0x20-0x7E"))
MENU_STYLES = ("0=FFFFFFFF", "1=D8DCE8FF", "2=A0A6BCFF", "3=646A82FF", "4=FFC8C8FF", "5=FF4A50FF",
               "6=FFFFFFFF,SHADOW=00000090,2,1", "7=FFD250FF")
# THE START LOGO'S FONT (library/logo.n64): its picture is 320 x 240, a pixel as wide as high, so across 1; its styles
# fade its two lines in - 0 - 7 white and 8 - F gold, their alpha rising 32 a step to 255
LOGO_FONT = (11, 1, 6, 8, 1, "0x20-0x7E")
LOGO_STYLES = tuple(f"{k}=FFFFFF{min(255, 32 * (k + 1)):02X}" for k in range(8)) + \
              tuple(f"{k + 8}=FFD250{min(255, 32 * (k + 1)):02X}" for k in range(8))
# THE START LOGO'S PIECES (library/logo.n64, NlSetup): made as the Showcase's make_assets.py makes them, in NlSetup's
# order, each with the most bytes its place in the menu's memory holds. THEY ARE IN THE CARTRIDGE, not in the menu's
# image (with them its code, data and variables passed the stack's 256 KB below $80200000): at LOGO_AT, between the menu
# and the emulator - "NLOG", their count, then each one's offset from LOGO_AT and its length; each starts on 8 bytes
# (the PI's reads). The menu reads them there (#NL_CART in cores.pmi) by DMA when the logo starts.
LOGO_AT = 0x700000
LOGO_PIECES = (("logo_rsp.logo_prog.rspbin", 0x5000 - 512), ("logo_word1.lpmm", 0x10000), ("logo_word2.lpmm", 0x10000),
               ("logo_ring.lpmm", 0xC000), ("fx_stars.lpmm", 0xC000), ("fx_shards.lpmm", 0x10000), ("impact.pcm", 38400))


def logo_block(blobs):
    """The start logo's pieces as they lie in the cartridge at LOGO_AT (LOGO_PIECES)."""
    head = 8 + 8 * len(blobs)
    table, body = [b"NLOG", struct.pack(">I", len(blobs))], b""
    for data in blobs:
        at = head + len(body)
        table.append(struct.pack(">II", at, len(data)))
        body += data + bytes(-len(data) % 8)
    return b"".join(table) + body


def stage_logo(sdk, folder):
    """The start logo's pieces (logo.bin, for LOGO_AT in the cartridge; cores.pmi gets #NL_CART): the three logo meshes (tools/make_logo_mesh.py on the
    Showcase's Orbitron font, 4 steps a curve and 96 for the oval, then tools/lpm_model.py), the two shard meshes and the
    impact sound (the Showcase's make_intro_fx.py), and the RSP program (logo_prog.n64rsp, assembled by a compile of
    logo_rsp.n64)."""
    showcase = sdk / "Mips" / "Examples" / "Demos" / "Showcase"
    assets = folder / "logo_assets"
    assets.mkdir()
    quiet = dict(stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True)
    subprocess.run([sys.executable, "-I", str(sdk / "tools" / "make_logo_mesh.py"), str(showcase / "fonts" / "Orbitron-wght.ttf"),
                    str(assets / "logo"), "--steps", "4", "--ring", "96"], **quiet)
    subprocess.run([sys.executable, "-I", str(showcase / "make_intro_fx.py"), str(assets)], **quiet)
    for name in ("logo_word1", "logo_word2", "logo_ring", "fx_stars", "fx_shards"):
        subprocess.run([sys.executable, "-I", str(sdk / "tools" / "lpm_model.py"), str(assets / (name + ".obj")),
                        str(assets / (name + ".lpmm"))], **quiet)
    subprocess.run([str(sdk / "PureMetalForge.exe"), "--compile", "logo_rsp.n64", "-o", "logo_rsp.bin"], cwd=folder,
                   env=dict(os.environ, PMF_ROOT=str(sdk)), **quiet)
    blobs = []
    for name, room in LOGO_PIECES:
        data = (folder / name if name.endswith(".rspbin") else assets / name).read_bytes()
        if not 0 < len(data) <= room:
            raise ValueError(f"the start logo's {name} is {len(data)} bytes; its place holds {room}")
        blobs.append(data)
    (folder / "logo.bin").write_bytes(logo_block(blobs))
    with (folder / "cores.pmi").open("a", encoding="ascii") as cores:
        cores.write(f"#NL_CART=${PI_BASE + LOGO_AT:X}\n")


def stage_menu(sdk, folder):
    """The menu's sources and its generated includes: the emulator's mappers, its place, and the fonts as data (a program
    finds cartridge files through the header's one directory, which is the emulator's)."""
    shutil.copytree(ROOT / "n64" / "library", folder)
    (folder / "boards.pmi").write_text(board_table_source(MODULES), encoding="ascii")
    lines, room = ["DataSection", "NbFontData:"], 8
    fonts = [(face, MENU_STYLES) for face in MENU_FONTS] + [(LOGO_FONT, LOGO_STYLES)]
    for number, ((size, across, small, capital, upright, characters), styles) in enumerate(fonts):
        font = folder / f"font{number}.pmft"
        subprocess.run([sys.executable, "-I", str(ROOT / "n64" / "menu_font.py"), str(sdk / "tools" / "pmfont.py"),
                        str(ROOT / "fonts" / "source" / "lato" / "Lato-Regular.ttf"), str(font), str(size), str(across), str(small),
                        str(capital), str(upright), characters, *styles],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True)
        data = font.read_bytes()
        data += bytes(-len(data) % 4)
        words = struct.unpack(f">{len(data) // 4}I", data)
        room += len(data) + 8
        lines.append(f"  Data.l {len(data)}")
        lines += ["  Data.l " + ",".join(f"${value:X}" for value in words[at:at + 16]) for at in range(0, len(words), 16)]
    (folder / "cores.pmi").write_text(f"#NES_LIB_CORE=${PI_BASE + CORE_BASE:X}\n#NB_FONT_ROOM={room // 8 + 1}\n#NB_FONTS={len(fonts)}\n", encoding="ascii")
    (folder / "fonts.pmi").write_text("\n".join([*lines, "EndDataSection", ""]), encoding="ascii")
    stage_logo(sdk, folder)


def build_library(sdk, output, audio_rate, emulator_from=None):
    sdk = sdk.resolve()
    with tempfile.TemporaryDirectory(prefix="nes-n64-library-") as scratch:
        work = Path(scratch)
        if emulator_from:       # a change to the menu alone: the emulator of a library built before, as it is
            built = emulator_from.read_bytes()
            emulator, directory = built[CORE_BASE:], word(built, DIRECTORY_POINTER)
            if emulator[:4] != built[:4] or not emulator.count(b"NESMODST"):
                raise ValueError("that cartridge holds no library emulator")
        else:
            core = work / "emulator.z64"
            build(argparse.Namespace(sdk=sdk, out=core, runtime=True, runtime_mapper=CORE_MAPPER,
                                     runtime_chr_ram=False, audio_rate=audio_rate, check_frame=0))
            emulator, directory = relocate_core(core.read_bytes(), CORE_BASE)
        stage_menu(sdk, work / "menu")
        launch = work / "menu"
        subprocess.run([str(sdk / "PureMetalForge.exe"), "--compile", "menu.n64", "-o", "menu.bin"],
                       cwd=launch, env=dict(os.environ, PMF_ROOT=str(sdk)), stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, check=True)
        image = bytearray((launch / "menu.z64").read_bytes())
        if len(image) > 0x800000:
            raise ValueError("menu overlaps the library emulator")
        if word(image, DIRECTORY_POINTER):
            raise ValueError("the menu has cartridge files of its own: one header names one directory")
        image[0x20:0x34] = b"NES LIBRARY         "
        struct.pack_into(">I", image, DIRECTORY_POINTER, directory)
        logo = (launch / "logo.bin").read_bytes()
        if len(image) > LOGO_AT or LOGO_AT + len(logo) > CORE_BASE:
            raise ValueError("the menu or the start logo's pieces do not fit between the menu and the emulator")
        image = image.ljust(LOGO_AT, b"\0") + logo
        image = image.ljust(CORE_BASE, b"\0") + emulator
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(image)
    subprocess.run([sys.executable, "-I", str(sdk / "tools" / "n64_rom_check.py"), str(output)],
                   check=True)
    print(f"{sha256(image).hexdigest()}  {output}")


SETTINGS_NAME = "NESMENU.SET"
SETTINGS_SECTOR = 512


def settings_record():
    """The NES menu's settings record as first made (library/menu.n64 holds the layout): the magic "NSET", version 1,
    no field in use yet, every other byte unset (0xFF), which the menu reads as that setting's default. Fields only
    ever append; a full sector gets a second one appended to the file by this tool, never a rewrite of the first."""
    record = bytearray(b"\xff" * SETTINGS_SECTOR)
    record[0:6] = b"NSET\x01\x00"
    return bytes(record)


def prepare_settings(folder):
    """Create the NES menu's settings file once; an existing one is never rewritten, so saved settings survive."""
    settings = folder / SETTINGS_NAME
    if settings.exists():
        size = settings.stat().st_size
        if size < SETTINGS_SECTOR or size % SETTINGS_SECTOR:
            raise ValueError(f"existing menu settings file has the wrong size: {settings}")
        print(f"menu settings kept: {settings}")
        return
    with settings.open("xb") as stream:
        stream.write(settings_record())
    print(f"menu settings created: {settings}")


def prepare_saves(source, destination):
    """Provision erased 32 KiB save files without altering existing slots, and the menu's settings file beside the
    saves folder (NES/) when it is absent."""
    seen = {}
    for rom in sorted(source.iterdir()):
        if not rom.is_file() or rom.suffix.casefold() != ".nes":
            continue
        data = rom.read_bytes()
        try:
            cart, header = read_anvil_rom(rom, extra=EXPANSION_MAPPERS)
        except ValueError:
            continue
        profile = save_profile(cart, header)
        if not profile.size:
            continue
        size = 16 + data[4] * 16384 + data[5] * 8192
        fingerprint = zlib.crc32(data[:size])
        prior, _ = seen.setdefault(fingerprint, (rom, 131072 if cart.mapper == 5 else 32768))
        if prior != rom and prior.read_bytes()[:size] != data[:size]:
            raise ValueError(f"save fingerprint collision between {rom.name} and {prior.name}")
    destination.mkdir(parents=True, exist_ok=True)
    for fingerprint, (_, capacity) in seen.items():
        save = destination / f"{fingerprint:08X}.SAV"
        if save.exists():
            if save.stat().st_size != capacity:
                raise ValueError(f"existing save has the wrong size: {save}")
            continue
        with save.open("xb") as stream:
            stream.write(b"\xff" * capacity)
    print(f"{len(seen)} battery save slots in {destination}")
    prepare_settings(destination.resolve().parent)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    launcher = commands.add_parser("build")
    launcher.add_argument("--sdk", type=Path, required=True)
    launcher.add_argument("--out", type=Path, required=True)
    launcher.add_argument("--audio-rate", type=int, choices=(20000, 48000), default=20000)
    launcher.add_argument("--emulator-from", type=Path,
                          help="take the emulator from this library cartridge and build the menu alone")
    saves = commands.add_parser("saves")
    saves.add_argument("source", type=Path)
    saves.add_argument("destination", type=Path,
                       help="the SD card's NES/SAVES folder; the menu's settings file is made beside it, in NES/")
    args = parser.parse_args()
    try:
        if args.command == "build":
            build_library(args.sdk, args.out, args.audio_rate, args.emulator_from)
        else:
            prepare_saves(args.source, args.destination)
    except subprocess.CalledProcessError as error:
        parser.exit(1, (error.output or b"command failed").decode(errors="replace") + "\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
