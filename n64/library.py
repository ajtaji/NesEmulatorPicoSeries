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


def stage_menu(sdk, folder):
    """The menu's sources and its generated includes: the emulator's mappers, its place, and the fonts as data (a program
    finds cartridge files through the header's one directory, which is the emulator's)."""
    shutil.copytree(ROOT / "n64" / "library", folder)
    (folder / "boards.pmi").write_text(board_table_source(MODULES), encoding="ascii")
    lines, room = ["DataSection", "NbFontData:"], 8
    for number, (size, across, small, capital, upright, characters) in enumerate(MENU_FONTS):
        font = folder / f"font{number}.pmft"
        subprocess.run([sys.executable, "-I", str(ROOT / "n64" / "menu_font.py"), str(sdk / "tools" / "pmfont.py"),
                        str(ROOT / "fonts" / "source" / "lato" / "Lato-Regular.ttf"), str(font), str(size), str(across), str(small),
                        str(capital), str(upright), characters, *MENU_STYLES],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True)
        data = font.read_bytes()
        data += bytes(-len(data) % 4)
        words = struct.unpack(f">{len(data) // 4}I", data)
        room += len(data) + 8
        lines.append(f"  Data.l {len(data)}")
        lines += ["  Data.l " + ",".join(f"${value:X}" for value in words[at:at + 16]) for at in range(0, len(words), 16)]
    (folder / "cores.pmi").write_text(f"#NES_LIB_CORE=${PI_BASE + CORE_BASE:X}\n#NB_FONT_ROOM={room // 8 + 1}\n", encoding="ascii")
    (folder / "fonts.pmi").write_text("\n".join([*lines, "EndDataSection", ""]), encoding="ascii")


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
