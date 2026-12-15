#!/usr/bin/env python3
"""make_unzip_test.py SDK OUT_DIR - builds unzip_test.z64: library/unzip.n64 against three zips made here with Python's
zipfile (the demo game deflated and stored, and a 655,376-byte file made from the demo, deflated). Run it in the N64
emulator for 600 frames; each "UNZIP n size differing time-us" line must say the file's size and 0 differing."""
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sdk, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
out.mkdir(parents=True, exist_ok=True)
demo = (ROOT / "demo" / "PureMetalDemo.nes").read_bytes()
# big: the demo's header, then 640 KB of the demo's bytes, each 32 KB copy changed a little (so deflate finds matches
# near and far, and literals): byte i of copy c is demo[i] ^ ((i >> 9) + c) & 0x0F
body = bytearray()
for c in range(20):
    body += bytes(b ^ (((i >> 9) + c) & 0x0F) for i, b in enumerate(demo[16:32784]))
big = demo[:16] + bytes(body)
for name, data in (("demo.nes", demo), ("big.nes", big)):
    (out / name).write_bytes(data)
with zipfile.ZipFile(out / "demo.zip", "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("readme.txt", "a member that is not a game comes first")
    z.writestr("PureMetalDemo.NES", demo)
with zipfile.ZipFile(out / "demo_stored.zip", "w", zipfile.ZIP_STORED) as z:
    z.writestr("PureMetalDemo.nes", demo)
with zipfile.ZipFile(out / "big.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.writestr("big.nes", big)
shutil.copy(HERE / "unzip_test.n64", out)
shutil.copy(ROOT / "n64" / "library" / "unzip.n64", out)
subprocess.run([str(sdk / "PureMetalForge.exe"), "--compile", "unzip_test.n64", "-o", "unzip_test.bin"], cwd=out,
               env=dict(os.environ, PMF_ROOT=str(sdk)), check=True, stdout=subprocess.DEVNULL)
print(out / "unzip_test.z64", len(big), "bytes in big.nes")
