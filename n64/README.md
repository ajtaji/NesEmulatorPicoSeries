# NES on Nintendo 64

Build a Nintendo 64 cartridge that boots directly into one NES game. The included PureMetal NES demo ran on a physical N64 with SummerCart64. The initial hardware build ran its animated scene at **4.60 NES frames per second** between guest frames 60 and 120. At that speed the AI runs out of samples between submissions and music plays intermittently. Real-time NTSC gameplay requires roughly 60 guest frames per second.

## Build and run

Use Python 3 and a Windows PureMetal Forge SDK with the Nintendo 64 target and LibPureMetal64. Set `PMF_ROOT` to the directory containing `PureMetalForge.exe` and the `Mips` directory. Run from the repository root.

```powershell
python n64/build.py
python n64/build.py --rom "C:\Games\game.nes" --out "C:\Games\game.z64"
```

The first command writes **n64/build/nes.z64** with the original demo. Copy the resulting big-endian `.z64` to a flash cartridge, or boot it in VR4300 RSP Studio. The cartridge runs on a Nintendo 64 and on VR4300 RSP Studio only: at start (and the library menu at start and before each game) it runs LibPureMetal64's console test, five CPU instruction sequences a console answers unlike the VR4300 manual and other emulators, and on anything else it stops on a red screen, *MEANT FOR HARDWARE ONLY*. The build also accepts `--sdk PATH` in place of the environment variable. A cartridge contains the game you selected. To change games, build another cartridge.

| NES control | N64 controller |
|---|---|
| D-pad | D-pad or analog stick |
| A / B | A / B |
| Start / Select | Start / Z |
| Player 1 / Player 2 | Controller port 1 / 2 |

The port reads NTSC or PAL guest timing from the NES header. The VI uses the console's TV standard. The guest PPU renders 256 Ã— 240 in a centered 320 Ã— 240 framebuffer with three VI buffers. In the runtime MMC3 cartridge everything outside the picture is black on every shown frame, and the outer 8 columns on each side, which a CRT's overscan hid, are drawn black as well (`#NES_CROP_X` and `#NES_CROP_Y` in `show.n64`). An emulator stop shows a red screen. The AI receives 16-bit stereo at a nominal 48 kHz, with the mono NES mix on both channels.

The VR4300 executes the Anvil 2A03 core. Its MIPS interpreter uses computed jumps and keeps the NES registers, flags and cycle budget in host registers across ordinary instructions. Memory-mapped operations use the shared bus handlers. The builder recognizes short read-only loops in the selected PRG banks. On MMC1 and CNROM, it verifies the entire loop fits within the active physical 8 KiB slot. The CPU can batch a RAM wait within an execution window, or a PPU status wait up to the first event that could change the returned value or signal an interrupt. Timed writes, sprite-zero hits, sprite overflow, frame IRQs and DMC reads bound those intervals.

The runtime MMC3 cartridge does not use that interpreter: it runs its own 2A03 core in documented VR4300 assembly, `cpu6502.n64`. One handler per opcode, one shared block per addressing mode, the guest registers and flags held in host registers for the whole window, internal RAM, the stack, PRG ROM and work RAM inline, and every other address a call to the same bus procedures. It reproduces the interpreter's behaviour exactly, including its access phases, open-bus values and polling shapes. A checking build (`build.py` with the CPU trace on, `cputrace.n64`) folds the state after every instruction into a per-frame digest, so the two cores can be compared frame by frame over the same fixed-input route. The other cartridge configurations still use the interpreter.

The playable runtime MMC3 cartridge can keep a record of a console run. `build.py --console-record` adds `console_record.n64`: once a guest frame it counts the pictures shown and not shown, the sound underruns, the frame period and the emulator's own work in it (Count ticks), the RSP band program's clocks and the RDP's busy counters, and once a second it writes them into the SummerCart64's memory (its ROM space, made writable at start), where a reader dumps them over USB after the run. Without the option the cartridge is byte for byte the same. The record also splits each frame's work into its parts (band closes, fallback lines, the hand-over, the APU timing and its calls, the sound synthesis, the DMC bytes and PPU writes, and what is left for the guest CPU) and hashes the pictures shown before the first button. `--record-every-picture` hashes every shown picture instead, in a record area of its own, for a test cartridge that runs by itself: `tests/make_nametable_test.py out.nes --scroll` writes one, a side-scrolling picture under both mirrorings that rewrites the column entering at the right edge, for about a minute, and then a plain screen.

The PPU produces a 256 × 240 indexed image. NROM and UxROM cartridges with 8 KiB of CHR use expanded pattern rows updated on CHR writes and tile descriptors updated on nametable writes. Scroll and sprite composition still run at guest timestamps. Banks with PPU fetch side effects retain the original callbacks. The VR4300 synthesizes audio in native blocks and supplies nominal 48 kHz stereo to the AI. The VI runs independently. A completed NES picture can be superseded if the VI still owns all three buffers and waiting would drain the audio reserve. The guest PPU renders each frame and processes its status edges.

## Cartridge support

The builder uses the project's Anvil mapper and header validation plus the VRC6 and Namco 163 support from the desktop port. It carries over the existing board restrictions, including unsupported trainers, Dendy timing, VRC6 nametable modes and Namco 163 CHR-RAM pattern banking. The game is embedded at build time, so the port needs no flash-cart filesystem driver.

Small games use base RDRAM. Larger games can use the Expansion Pak. On MMC5 and mapper 228, the loader can fetch 8 KiB PRG banks from the N64 cartridge on demand when the complete image would exceed the memory budget. The build checks the end of program statics against the VI buffer allocation.

## SummerCart64 NES Emulator

The launcher opens original `.nes` files on a FAT32 SummerCart64 SD card. It reads the header, copies the game to the cartridge and starts the one emulator, which installs the game's mapper module and maps the original ROM banks. The cartridge holds one emulator with every mapper module, not an emulator per mapper. A game whose mapper has no module (6, 19, 24, 26, 148, 158, 206 and 234) is refused in the menu. Backend selection uses board and memory geometry. The library contains no NES ROMs or per-title emulator images. It accepts NTSC iNES and linear-size NES 2.0 images for the project's mapper IDs, subject to board geometry and RDRAM limits. Legacy headers that require database corrections and PAL timing are still handled by the standalone build. [Runtime checks](validation/sd-library.txt)

```powershell
python n64/library.py build --sdk "$env:PMF_ROOT" --out "NES Emulator.z64"
python n64/library.py saves "path-to-roms" "path-to-sd\NES\SAVES"
```

Put the games in any folder inside `/NES/` (for example `/NES/USA/`; every folder there is read except `/NES/SAVES/`), as `.nes` files or as `.zip` files holding one `.nes` game each, and put `NES Emulator.z64` on the card beside the existing flashcart menu. A zipped game is unpacked on the console when it is opened: the whole zip goes to the cartridge's memory, then its first `.nes` member is inflated into the game's place and checked against the zip's CRC-32 (stored and deflated members; not encrypted or Zip64 ones). In the N64 emulator a 640 KB game unpacked in 1.2 seconds. Launch it from the flashcart menu. At power-on and after the reset button the PureMetal logo plays first, in 3D with its impact sound, about 18 seconds (any button skips it; it does not play when L+R comes back from a game). The user manual is [manual/NES Emulator Manual.pdf](manual/NES%20Emulator%20Manual.pdf), made from its Markdown by `python n64/manual/build_manual.py` (PyMuPDF). The menu has four pages, named along the top: GAMES, FIND, SETTINGS and HELP; L and R step from one to the next, and the bottom row says which buttons to press on each. On GAMES the games are sorted by title. Push the stick up or down to scroll, further for faster; the D-pad moves one game and speeds up while held. D-pad left/right moves a page, and C-left/C-right jumps by initial letter. Z opens Find: each letter typed on the pad narrows the list to the titles with words that start that way, and letters no title continues with are dimmed. A opens a game, B shows all games again after Find, and Start opens the settings; B or Start goes back to GAMES. After a reset the menu opens on the game played last. In a running game, hold L+R for half a second to return to the menu; the game's left border says so (HOLD L+R MENU). The HELP page says where the games and saves go and how the menu works; it also opens by itself when the card has no game. A game with an unsupported board or format shows an error in the browser.

Battery-backed games use individual 32 KiB files under `/NES/SAVES/`. MMC5 uses 128 KiB files. The hex filename is the CRC32 of the iNES header and declared PRG and CHR bytes. The host tool provisions erased files and preserves existing saves. The launcher configures SummerCart64 SD writeback for the selected file, then the emulator updates its SRAM as the guest saves. USB ROM deployment of the launcher still reads games and saves from SD.

## Battery saves on flashcarts

Playable builds persist battery RAM on supported boards and declare the required SRAM size in their N64 cartridge header. Ordinary work RAM remains volatile. `--no-persist-save` builds a playable cartridge with volatile RAM. Bounded verification leaves persistence off by default, so the same ROM and input schedule always start with fresh guest RAM.

Zelda retains the first 8,192 bytes of a 32 KiB N64 SRAM save. Use the game's normal file and save commands. The port restores those bytes after mapper initialization and writes changed 256-byte pages at the end of each guest frame. This stores the NES battery memory, so a cold boot returns to the game's own save selection screen. On an SRAM write error the port keeps the pending pages for retry.

The build selects the board's existing save memory, including banked MMC5 and Sunsoft RAM. Namco 163 packs its 128 internal bytes after any external save RAM. NES 2.0 headers select the nonvolatile region independently of volatile memory. A battery header with no supported backing produces a build diagnostic. To exercise battery saves in a bounded test, pass `--persist-save` and use a private emulator save directory.

The header uses the ED64 homebrew save type. The flashcart maps that SRAM into N64 PI domain 2 and handles transferring it to a save file. The sizes below are the N64 SRAM chip capacities. They can exceed the number of bytes the NES board retains. [Flashcart menu header parser](https://github.com/n64brew/N64FlashcartMenu/blob/1903b4bcfe388a4048bc14551115ff5525085a51/src/menu/rom_info.c#L726-L744) [SummerCart64 deployer header parser](https://github.com/Polprzewodnikowy/SummerCart64/blob/a1e7996d2cbece686820a5c785029c68514f17b0/sw/deployer/src/n64.rs#L18-L40)

| N64 capacity | ED64 save nibble | `sc64deployer --save-type` |
|---:|---:|---|
| 32 KiB | 3 | `sram` |
| 96 KiB | 4 | `sram-banked` |
| 128 KiB | 6 | `sram1m` |

SummerCart64 maps its 96 KiB mode as three 32 KiB banks and its 128 KiB mode as contiguous SRAM. The 128 KiB build uses the contiguous layout by default. Use `--banked-sram-128` only for the project's emulator or hardware that implements four banks at 256 KiB strides. Use the layout your flashcart implements when moving the cartridge between devices. [SummerCart64 PI address decoder](https://github.com/Polprzewodnikowy/SummerCart64/blob/a1e7996d2cbece686820a5c785029c68514f17b0/fw/rtl/n64/n64_pi.sv#L211-L228)

For normal SD boot with N64FlashcartMenu, copy the playable `.z64` to the SD card and select it in the menu. The menu recognizes the header and stores each game's file under a `saves` directory next to its ROM, using the same base name with a `.sav` extension. Give each game and save profile a distinct filename. Back up the existing save before changing the save type or moving it to another flashcart. [N64FlashcartMenu SD save files](https://github.com/n64brew/N64FlashcartMenu/blob/1903b4bcfe388a4048bc14551115ff5525085a51/docs/10_getting_started_sd.md#save-files)

For SummerCart64 USB boot, stop any other listener using that port and upload with the console off. Supply an existing save or a new dedicated file of exactly the selected N64 capacity. This 32 KiB direct-boot example uses the tag for Zelda's 8 KiB guest battery RAM.

```powershell
sc64deployer -p serial://<port> upload --direct --save-type sram --save "Zelda.sav" "Zelda.z64"
sc64deployer -p serial://<port> debug --save "Zelda-writeback.sav"
```

The second command receives USB writeback into a separate file. After saving in-game, wait for the writeback confirmation before stopping the listener or powering down. With USB power maintained, `sc64deployer download save <new-file>` reads the active save into a backup before an upload or reset replaces it. Keep ROM shadowing at its default. The default IS-Viewer address `0x03FF0000` overlaps 96 and 128 KiB saves, so omit `--isv` when using those modes. The benchmark listener uses `--no-writeback` and is intended for verification carts. [SummerCart64 shared save memory](https://github.com/Polprzewodnikowy/SummerCart64/blob/a1e7996d2cbece686820a5c785029c68514f17b0/docs/01_memory_map.md#pi-memory-map) [Deployer save and debug commands](https://github.com/Polprzewodnikowy/SummerCart64/blob/a1e7996d2cbece686820a5c785029c68514f17b0/sw/deployer/src/main.rs)

Use the postbuild helper if an already SRAM-enabled cartridge needs a corrected header. The helper creates a new file and leaves the original intact. It changes no guest code or cartridge checksums. Select the capacity the runtime expects, and apply this before any optional cartridge signing.

```powershell
python n64/save_header.py input.z64 output.z64 --sram-kib 32
```

## Display engine integration

The emulator uses LibPureMetal64 directly. It acquires a VI buffer with `LpmDisplayGet`, uploads indexed strips and scanline palettes through the RDP, and presents after the RDP interrupt with `LpmRdpDetachShow`. Joybus supplies controller input. The in-progress Neon Arcade Display Engine requires no changes for this port.

## Verification

Run `python n64/verify_save.py --sdk <sdk> --emulator <emulator>` to test all 8 KiB of MMC1 save RAM across two independent boots and check the volatile controls.

The physical-console log records the build hash, reset vector, CPU cycles, sample counts and program counter. At guest frame 120 the console reported 3,573,714 NES CPU cycles and 95,843 produced audio samples. The same image gave identical guest checkpoints in the N64 emulator. That console measurement predates the VR4300 interpreter, PPU and APU optimizations. [Hardware capture](validation/demo-console.txt)

For a reproducible end-to-end check, install Pillow and run:

```powershell
python n64/verify.py --sdk "$env:PMF_ROOT" --emulator "C:\path\to\VR4300RSPStudio.exe"
```

The check builds the bundled demo, boots it with 4 MiB RDRAM, and stops the guest after frame 60. It compares all 61,440 pixels against the desktop emulator's frame at N64 color precision, checks both borders, verifies the guest CPU and APU counters, and checks captured stereo PCM. Normal builds keep running. The same frame comparison also passed for a PAL-header copy of the demo. Synthetic tests in the N64 emulator exercised MMC1 and MMC3 PRG and CHR switching, MMC5 PCM read side effects, mapper 234 read-triggered banking, VRC6 and Namco 163 expansion audio, and large MMC5 and mapper 228 ROMs. Two controller masks verified all eight serial bits, strobe behavior and an idle second port. Across 1,500 guest frames, the optimized APU produced byte-identical audio and the same final picture as the earlier implementation. On the physical N64, Thwaite v0.04 also completed the scripted tutorial, handed off to the controller, and reached guest frame 1,800. The first hardware run exposed an address error on a row-end cache writeback. Aligning the writeback to a 16-byte cache line fixed startup. The corrected hardware baseline measured 56.10 guest fps and five queue-empty events between frames 180 and 240. [Thwaite console trace](validation/thwaite-console.txt)

For a timing run, add `--benchmark` to the verification command. It builds a continuously running cartridge and measures the difference in modeled CP0 Count between guest frames 60 and 120 at 46,875,000 ticks per second. Checkpoint builds additionally report AI buffer submissions and observed queue-empty transitions after playback starts. Comparing recorded PCM checks sample values. The queue counter measures interruptions in playback.

The initial cartridge measured 4.35 guest fps on the N64 model. The updated port reaches the VI rate in the bundled demo and in the active Thwaite input replay. The hardware timing above applies to the original cartridge.

The controller replay uses the upstream Thwaite v0.04 cartridge. Supply the NES file locally and run the following command. It checks the game state after starting the game, advancing the tutorial, moving and firing. The report times each 60-frame interval, counts AI underruns and compares the final picture and every complete PCM block to a reference. [Thwaite v0.04 release](https://github.com/pinobatch/thwaite-nes/releases/tag/v0.04)

```powershell
python n64/verify_game.py --sdk "$env:PMF_ROOT" --emulator "C:\path\to\VR4300RSPStudio.exe" --rom "C:\Games\thwaite.nes"
```

Thwaite sustained about 60 guest fps during movement and firing with zero observed AI underruns. The optimized tutorial interval from guest frames 180 to 240 averaged 60.76 fps. The entire 450-frame replay recorded zero underruns, and all 61 tutorial pictures matched the earlier renderer's frame fingerprints. During the busiest frame the guest uploads 3,199 nametable bytes. The CPU batches identical PPUDATA stores in counted loops only while rendering is disabled and the next device event is beyond the batch. The PPU updates the mirrored tile bytes and their cached rendering data together. In the optimized demo's 1,800-frame run, the last queue-empty event occurred at guest frame 41 during silent initialization. Playback stayed fed from the first audible sample onward. Nova the Squirrel v1.0.3 also reached its MMC1 title screen with identical guest state and pixels before and after banked wait batching. The current v1.0.6a cartridge requests 32 KiB of nonvolatile PRG RAM, beyond the port’s existing 8 KiB MMC1 work RAM. [Emulator results](validation/playability.txt)

## Commercial gameplay replays

Use a local NTSC ROM to replay World 1-1 in Super Mario Bros., the overworld in The Legend of Zelda, or Wood Man's stage in Mega Man 2. The verifier checks the ROM revision, applies controller input on guest frames, and compares the guest CPU cycles, PC, sample counts and final 320 by 240 framebuffer against the pre-optimization build. It checks the complete captured stereo stream against its verified audio reference. It reports guest fps using the modeled N64 Count register and counts AI queue-empty transitions during the gameplay interval.

```powershell
python n64/verify_library.py MegaMan2 --sdk "$env:PMF_ROOT" --emulator "C:\path\to\VR4300RSPStudio.exe" --rom "path-to-roms\Mega Man 2 (U).nes" --results n64/build/gameplay/verified/MegaMan2
```

Add `--extended` to the Mega Man 2 command to continue moving, jumping and firing through frame 1860 at 20 kHz. Its `metrics.txt` includes the later 600 frames and each 60-frame interval so short slowdowns and audio gaps are visible.

Use `--endurance` for the 20 kHz World 1-1 route through frame 1140, the Zelda sword pickup and return outdoors through frame 1440, or Wood Man through frame 3060. Add `--combat` on the Zelda command in place of `--endurance` to keep moving and attacking in the enemy room through guest frame 1980. Use `--combat 2940` to extend the same route with another 960 frames of movement and sword attacks. The per-interval results include coalesced video presentations.

Select `Mario` or `Zelda` and supply the corresponding ROM to run the other replays. Each results directory contains the debugger log, framebuffer, stereo WAV and bounded replay cartridge. Use `n64/build.py` without `--check-frame` to build a cartridge for unrestricted controller play.

The N64 build defaults to 48 kHz audio. Pass `--audio-rate 20000` to `n64/build.py` or `n64/verify_library.py` to mix the mono NES signal at 20 kHz and send it to both AI channels. Both rates use the same regional NES CPU and device clocks. The 20 kHz mode uses 512 sample frames per AI buffer (25.6 ms) and adjusts the DC filter for the lower rate.

At both output rates, the N64 mixer averages the nonlinear triangle/noise/DMC output over a triangle cycle when the active triangle timer is 0 or 1. The triangle sequencer continues advancing. When either counter stops it, the mixer uses the held DAC value. This removes the audible tone that appeared when Mega Man 2 parked the channel at an ultrasonic frequency. [Title and Wood Man measurements](validation/triangle-audio.txt)

## The armed $2007 burst

In the runtime MMC3 cartridge a `$2007` write that meets condition C (rendering and NMI off, no interrupt pending or possible, no DMC fetch, A12 low before and after the write) is applied without the PPU sync and without ending the CPU window: the burst in `unit/write.n64`. Every such write still went through the CPU core's call-out (`c65_out` / `c65_in`), `u_neswrite`, condition C's own test and the register dispatch. The armed burst (`unit/burst.n64`) keeps one word, `NesBurstArmed`: the burst sets it to the address increment (1 or 32) when the MMC3 module is installed, and the core's write path sends the next `$2007` write (or a mirror) straight to a lean store while it is set - PpuBus, the CIRAM byte with its write log and name-table aliases (`u_ppuwrite`'s own code), v plus the increment, the open bus - with only the increment's A12 test, which is the one term of C that depends on the write itself. Anything else goes on to the call-out.

What arms it: only the burst's own exit. What clears it, and why: `u_neswrite` at entry (every device, work-RAM and mapper write may sync or change a term of C), `c65_rd_call` (every device read syncs, and `$2002` / `$2007` reads move w or v), `c65_wend` and `c65_end` (every end of a CPU window: the catch-up, the DMC stalls, the interrupts, the frame hand-over), `c65_shape_status` and `c65_poll` (the poll batches' compiled status calls). Every other place that syncs or touches a device runs between CPU windows or below one of these. `cpu6502.n64` states exactly what the word asserts. Other mapper modules keep the burst as before (their PPU-bus notice may act on a name-table address).

Proof (MEASURED 2026-12-22, the reference game's fixed input, checking cart with the CPU trace and the show check, 3,600 guest frames, against the same cart built from the tree before the change): the guest digest identical in all 3,600 slices, every frame's shown-picture hash identical, the checkpoints (CPU cycles, PCM samples, PC), the final picture and the 4,791,340-byte WAV identical. In the trace build the lean store lies in the cold part (the trace's own hot bytes leave no room); its text is the same.

Measured (2026-12-22, the shipped cartridge, the reference game's power-on fill: the frames handed over in the five fields after one saved state): the write path (`c65_wr_call` through `u_ppuwrite`, with the call-out) 475 -> 167 cycles a `$2007` write; the fields the fill keeps the CPU busy: guest frames 9 to 12 took 4.70 M cycles (50.1 ms) of work before, 2.65 M (28.3 ms) after; frames 9 and 10 together now finish inside one 16.7 ms field. Ordinary frames after the fill: 4.13 ms of work each, before and after. Hot span 16,176 -> 16,336 bytes (48 to spare); the trace build's 16,240 -> 16,304. The trace and console record builds carry the lean store in the cold part (their own hot bytes leave no room for it); the record build also carries its timing wrapper of the APU advance there (`u_apuadvance`, now in `unit/apu_cold.n64`; the advance's body stays hot): its hot span 16,352 -> 16,288 bytes (96 to spare). The shipped and trace cartridges are byte for byte what they were before that move.

## The sound's rule at the picture wait

The console shows 59.83 pictures a second and the NES makes 60.10. A guest held to the display therefore makes 0.45 % too few samples, so about one picture in 220 is left out to keep the sound fed: when no picture buffer is free and the sound reserve is low, the frame before is not shown and the guest runs on (`NesShowGetFb`, `show.n64`). That rule was asked only at line 0, and only once the RDP had finished the picture before. A game with little to do reaches line 0 while the RDP is still drawing, so it was never asked: every frame slept at line 240 until the display freed a buffer, and the shortfall came out of the sound. The audio interface ran empty for about a millisecond once every 20 frames (20 frames are 13 audio blocks), while the music played. `NesShowFrameEnd` now asks the same rule at line 240 (`#NES_SHOW_END_WAIT`). The checking build with the show check still waits there, because it hashes every picture.

Measured (2026-12-22, the console record cartridge from power-on without input, 4,200 fields, before and after in the same emulator):

| Game | Underruns before | after | Pictures left out before | after | Frame period before | after |
|---|---:|---:|---:|---:|---:|---:|
| MMC1 board, CHR-RAM, a light title sequence | 136 | 5 | 5 | 22 | 16.709 ms | 16.640 ms |
| UxROM board, CHR-RAM | 8 | 8 | 27 | 27 | 16.641 ms | 16.641 ms |
| CNROM board | 1 | 1 | 21 | 21 | 16.624 ms | 16.624 ms |

The five left on the MMC1 board are in the first 12 frames, around power-on uploads that take 38 to 47 ms each. The UxROM board's are in or just after uploads of 22 to 33 ms. The work a frame is unchanged. Proof: with the reference game's fixed input, 3,600 guest frames, the guest digest, the checkpoints, the final picture and the 4,791,340-byte WAV are identical to the tree before the change, both with the show check and without it (where 12 pictures are left out), and with the show check every frame's picture hash is identical. The hot spans are unchanged: shipped 16,336, trace 16,304, record 16,288 bytes.

## The wait-loop test reads the first byte first

Every taken `BNE -6` is tested for the `LDA $2002 / INX / BNE` wait, which the core runs as a batch (`c65_bne_shape`). The test asked for the time before it looked at the loop's first byte. That code lies on the I-cache sets of the bus write's hot lines, and the common name-table fill, `STA $2007 / DEX / BNE`, also ends in `BNE -6`: every turn of a fill threw the write path out of the cache and was thrown out by it. The first byte is now read before the time, and a loop that is not the wait leaves at once.

What is recognised has not changed. A loop was taken, and is taken, when all of these hold: idle batching on, X above 0, more than 12 cycles left, PC in `$8000`-`$FFFA` with the six bytes in one 8 KB slot, the time before the status deadline, and the bytes `AD 02 20 E8 D0 FA`. Each test only reads (the scratch words the time and the pointer leave are set again by whoever uses them), so their order cannot change the set.

Measured (2026-12-22, the console record cartridge, no input, before and after in the same emulator): the CNROM game's four fill frames 29.9, 26.9, 29.7 and 26.9 ms -> 21.5, 19.7, 21.7 and 19.7; the UxROM game's six name-table fills 18.9 to 28.0 ms -> two under 16.64 and 17.8 to 23.7; underruns 1 -> 0 and 8 -> 7. In the record cartridge only, the reference game's fill frame went from 19.6 to 21.9 ms: there the armed store lies in the cold part, which moved onto more of the name-table store's cache sets. The shipped cartridge keeps that store in the hot span, where nothing moved. The next section removes most of either.

Proof, against the parent: the guest digest, every shown picture's hash, the checkpoints, the final picture and the WAV identical for the reference game (fixed input, 3,600 guest frames), the CNROM and the UxROM game (no input, 4,050 guest frames each). Hot spans unchanged: shipped 16,336, trace 16,304, record 16,288 bytes.

## The fill loop as a batch

A game that clears its name tables with rendering off runs `STA $2007 / DEX / BNE` (or `DEY`; since 2026-12-23 also `INX` and `INY`), one byte a turn, 2,000 to 3,000 turns in a frame. The core now recognises that loop when its branch is taken (`c65_bne_shape`, which every taken `BNE -6` already reaches) and runs n whole turns at once (`unit/fillbatch.n64`, in the cold part: no hot byte). The first turn, the last turn and everything around the loop run one instruction at a time as before.

**What it takes.** The six bytes `8D 07 20 CA D0 FA` or `8D 07 20 88 D0 FA` in one 8 KB PRG slot, read through the bank mapped now (the loop's only write is to `$2007`, which cannot remap it); condition C of the `$2007` burst, proven once for the batch; and a mapper module whose PPU-bus notice does nothing for these writes: the MMC3's (A12 low before and after, MapA12 = 0) or one that is a plain return. The modules with a notice of their own (the MMC5, the name-table-ROM board, the MMC1, the MMC3 variants) are not taken.

**Why the guest cannot tell n turns from n single turns.**

1. *Registers and flags.* A does not change. The counter falls by n and N and Z are the last decrement's; C, V, D, I and S are not touched by the loop. The batch always ends with the branch taken: n is at most the counter less one, so PC is the loop's top and the ordinary dispatch runs the last turn and its not-taken branch.
2. *Cycles.* A turn is STA 4, DEX or DEY 2, taken branch 3: 9 cycles. When the address after the branch lies on another page than the loop's top the taken branch costs one more, on every turn (both addresses are fixed), so the turn is 10; the recogniser compares the two pages, as the branch handler does. The clock moves n x 9 or n x 10. `STA abs` has no page-crossing cycle. The instruction count moves 3n.
3. *The PPU's address.* The increment is 1 or 32 by PPUCTRL bit 2, which only a `$2000` write changes. n is bounded so that v after the last write is still below `$3000`, so every write and every increment of the batch is in `$2000`-`$2FFF`: no wrap, no `$3000` mirror, and the step from `$3EFF` to the palette cannot be inside. The write that would take v to `$3000` is left to the single path.
4. *Mirroring.* Each write goes to the CIRAM page the table shows (`MapNtSlots`, read for each 1 KB table the batch enters), whatever mode set it: horizontal, vertical, either single screen, four-screen or the per-slot form. Nothing in the loop can change it. Every table that shows that page gets the byte in the `Nt` image; `Nt` equals CIRAM through the slots at every moment, so a byte that does not change is written there with the value it has.
5. *The value, the open bus, the read buffer.* The byte is A on every turn. The CPU's open bus ends as the branch's offset byte, `$FA`, the PPU's as A, the access phase as the STA's. A write does not touch the `$2007` read buffer or the address toggle, so neither does the batch.
6. *Nothing becomes due inside.* Interrupts, DMC stalls, the catch-up of the APU and the PPU and the frame's end are acted on where a CPU window ends, and nowhere else: `c65_next` leaves for `c65_wend` when Left is 0 or less. The window's length was fixed when it opened (`u_mappercpubudget`: at most 128 cycles, less up to a DMC fetch; then capped at the NMI's and the frame end's due cycle). n is at most (Left - 1) / T with Left taken after the branch that starts the batch, so Left is at least 1 after the last turn and was above 0 at every instruction boundary before it. The window therefore ends at the same instruction and the same cycle as without the batch. Condition C is what makes the single writes of the span not end the window either: rendering and NMI off, no interrupt pending or possible, no DMC fetch. Each of its terms changes only at a device access or a sync, and the batch has neither.
7. *What a single write updates.* CIRAM; one entry in the RSP's name-table log for each byte that changed, the log's room counted down for each and going on below zero when it is full, as before; the aliases; the two host caches; PpuBus. The band cut: with rendering off `u_ppucut` cuts only when v is in the palette or moves into it, and here neither v nor v plus the increment ever is, so it does nothing for the first write and nothing for the n-th.

**The batch and the armed store.** On the MMC3 the first turn's write arms the armed store (above). The batch reads none of its state and proves condition C itself; after it, the last device access is still a `$2007` write that met C with v left in a name table and nothing has synced, which is all the armed word asserts, so it stays armed and the last turn's write takes the lean store.

**The checking build.** Its digest folds every instruction (registers, flags, cycle, bus) and every device write. A batch runs none of them one at a time, so in that build it folds them: the branch that started it, then for each turn the write, the STA, the decrement and the branch, in that order, with the values and the cycle each would have had. An event is filed under the slice of guest time its own cycle belongs to, so a slice that ends inside a batch closes at the same event as before. The registers are then put back and the batch computes its own results, which the next instruction's fold and every later one contain: a wrong count, cycle, address or flag shows from that slice on. The checking build prints how many batches ran and the turns they covered.

Measured (2026-12-22, the console record cartridge, no input, 4,200 fields; "before" is the tree with the section above):

| Game | Fill frames before | after | Frames over 16.64 ms before | after | Underruns before | after |
|---|---|---|---:|---:|---:|---:|
| CNROM board | 21.5, 19.7, 21.7, 19.7 ms | at most 11.2, 11.2, 9.5, 8.4 ms | 4 | 0 | 0 | 0 |
| UxROM board, name tables | 22.3, 23.7, 17.8, 19.2 ms | 17.4 ms for the second, the others under 16.64 | 32 | 28 | 7 | 7 |
| Reference game | 21.9, 21.2 ms | under 12, 16.6 ms | 3 | 0 | 0 | 0 |

"At most" is the worst work of the frame's second, which the record keeps when a frame is not over budget. The UxROM board's other frames over budget are its pattern-table uploads, which no batch takes. As first built the batch made most of them slower, by up to 2.9 ms: the next part.

Proof, against the tree with the section above: the guest digest, every shown picture's hash, the checkpoints, the final picture and the WAV identical for the reference game (fixed input, 3,600 guest frames: 780 batches, 9,765 turns), the CNROM game (no input, 4,050 guest frames: 806 batches, 9,684 turns) and the UxROM game (the same: 1,057 batches, 12,095 turns). Hot spans unchanged: shipped 16,336, trace 16,304, record 16,288 bytes.

**The test of the rarer forms.** The three games run the loop with increment 1 and 9-cycle turns only. `tests/make_fill_test.py <out.nes> [--vertical]` writes a cartridge of our own (NROM, hand-written 6502, either fixed mirroring) for the rest: 36 numbered sections - DEX and DEY; the counter starting at 0, 1, 2 and every value from 3 to 40; increment 32; a branch that crosses a page and the two placements just beside it; v reaching `$3000` and running through `$3EFF` into the palette; the same bytes again; a `$2002` read between two fills; the frame's edge inside a fill with NMI off, with NMI on and with an NMI that switches itself off; the APU's frame interrupt possible, a DMC sample playing and rendering on (no batch); and the near misses (INX, INY, a NOP more, BPL, STX, `$2006`, a mirror of `$2007`, the loop in RAM, the loop over the end of an 8 KB slot). Each section leaves a marker byte where the PPU's address ended, a sum over `$2000`-`$2FFF` read back, the read buffer, the flags and the counters, in RAM and at the end on the screen.

The checking build prints the batches by kind (`NES FILL KINDS`, `NES FILL ENDS`: batches, then turns). On the test, 400 guest frames, the same for both mirrorings: 1,289 batches, 15,482 turns - increment 1: 1,278 / 15,370, increment 32: 11 / 112; 9-cycle turns: 1,240 / 14,926, 10-cycle: 49 / 556; DEX: 1,138 / 13,887, DEY: 151 / 1,595; ended by the window: 1,182 / 14,747, by the counter: 106 / 729, by v's bound: 1 / 6; with Left = 1 after it, the least there can be: 4 / 35. Guest digest, every shown picture, the final picture and the WAV are identical to the tree without the batch.

**A loop the batch does not take.** The same loop fills pattern tables, so an upload brings hundreds of its turns a frame to the recogniser, all refused. As first built each refusal ran the batch's tests, which lay on the I-cache sets of the bus's write path (`nes_mmc3_bus_write`, `u_ppuwrite`), and threw it out every turn. Two changes: `c65_bne_shape` asks at once whether v is in a name table, on lines it already took, and refuses a pattern-table fill there; and the batch is placed at 12416 modulo 16 KB, on the sets of the device reads, which a loop of writes never runs.

Measured (2026-12-22, the shipped cartridge unmodified, the UxROM game without input, one run each; the emulator counts the cache misses by the word `WorkerFrames`, so a frame lies between the same two guest cycles in each build). Cache-miss time of the first upload frames, ms:

| Guest frame | Without the batch | As first built | Now |
|---|---:|---:|---:|
| 5 | 9.99 | 12.05 | 10.00 |
| 6 | 11.03 | 13.53 | 11.01 |
| 7 | 11.53 | 14.13 | 11.52 |
| 8 | 10.91 | 13.53 | 10.90 |
| 9 | 9.62 | 10.69 | 9.63 |

The CPU's working time over the same 53 guest frames: 729.7, 738.8, 720.0 ms. In the record cartridge, whose layout differs, the upload frames are -0.3 to 2.4 ms below the first build (median 1.3) and between 0.8 below and 0.9 ms above the tree without the batch (median 0.5 above). Underruns there 7, 7, 4; the CNROM and the reference game keep no frame over 16.64 ms.

Proof, against the tree without the batch: the three games as above and both images of the test, every digest, picture hash, final picture and WAV identical, with the same batches and turns by kind. Hot spans unchanged.

## The upload path's cache sets

A guest loop that writes `$2007` with rendering off runs the same host lines once a write, about 2,000 times a frame. The VR4300's caches are direct-mapped (16 KB of 32-byte lines for code, 8 KB of 16-byte lines for data, 512 sets each), so two of those lines on one set throw each other out at every write. In the shipped cartridge five pairs did, 13 ms of an MMC1 game's 47 ms upload frame and 7 ms of a UxROM game's; the record cartridge, laid out otherwise, showed only part of it. Only places changed here, no logic.

| What shared a set | Set | Now |
|---|---|---|
| `c65_wend` (the window's end) and `ppu_cut_off` | I 291-295 | `ppu_cut_off` on sets 52-55 |
| the `$8D` opcode's slot and `NesChrPairAt` | I 149 | the CHR store and the pair word (`u_mapperchrwrite`, `u_neschrpairat`) on sets 14-36 |
| the time advance and `c65_bne_shape` | I 329 | its head on sets 48-51 |
| the stack and `MapChrSlots` | D 492-493 | every variable 832 bytes further from the stack (`nes.n64`, "THE VARIABLES' PLACE") |
| `NesMmc3Bias` and `BgCacheAddr` | D 365 | `BgCacheAddr` in front of the variables |

`unit/upload.n64` holds the three moved pieces of code, after the cold slot, and says who else runs those sets: the mapper module's middle and end, which no CHR-RAM board but MMC3's own few runs in an upload. The holes they left are filled to the byte, so the unit's other addresses stand; the hot span is untouched. The compiler packs the procedures around the unit by size and set, so those did move. No variable moved against another one but `BgCacheAddr`.

**The guard.** `cache_sets.py` lists 19 routines and 19 variables of the loop, each with its reason, and computes their sets from a build's symbol file; `build.py` runs it on every unit build (shipped, checking, record) and refuses one in which two of them, or one and the stack, share a set, naming both and the set. On the tree before this it refuses all three. The checking builds without input keep one clash, `NesMmc3Bias` with `C65Value`: the trace's own variables cause it, and those builds time nothing.

Measured (2026-12-22, the shipped cartridge unmodified, no input, one run a game and build, misses counted between the same two guest cycles). Cache-miss time, ms:

| Frames | Before | After |
|---|---|---|
| MMC1 game, uploads, frames 4-7 | 21.8, 19.9, 20.9, 19.5 | 4.0, 3.2, 3.4, 2.2 |
| UxROM game, uploads, frames 5-9 | 10.0, 11.0, 11.5, 10.9, 9.6 | 3.2, 3.6, 3.6, 3.6, 2.5 |
| Reference game, fill, frames 9-12 | 1.21, 2.72, 3.56, 1.54 | 1.01, 1.73, 3.13, 1.29 |
| CNROM game, fill, frame 4 | 2.98 | 1.49 |
| Ordinary frames, mean: reference, CNROM, MMC1, UxROM | 1.48, 0.85, 0.97, 0.81 | 1.38, 0.84, 0.85, 0.77 |

A pattern-table write costs 1,344 cycles instead of 2,207 on the MMC1 board and 1,750 instead of 2,529 on the UxROM board, all in. In the record cartridge the MMC1 game's frames 4-7 went from 39.8, 38.8, 37.6, 46.7 to 34.0, 33.6, 31.7, 38.1 ms and its underruns from 5 to 4, its mean work up by 0.13 ms; the UxROM game's worst frame from 33.4 to 28.5 ms, its underruns from 4 to 0.

Proof: the reference game (fixed input, 3,600 guest frames), the CNROM and UxROM games (4,050) and both images of `tests/make_fill_test.py`: guest digest, every shown picture, checkpoints, final picture, WAV and the batches by kind identical. The stand-alone demo cartridge is byte for byte the one before.

When the emulator stops (a bad opcode or a worker error) the whole screen turns red. It was meant to from the start, but the colour was a tenth of full red, nearly black; since 2026-12-22 it is full red (`NesShowStopped`, `show.n64`).

## Pattern writes on the burst: the argument

This is what a `$2007` write below `$2000` (CHR-RAM) may stop doing at once, why the guest cannot tell, and what stays as it is. Step B1 is built (`nes_pattern_write`, `unit/upload.n64`); step B2 is "a window's end passed behind a single write", below. The tests and the digest it will be held to are below.

**What it was expected to be worth** (shipped cartridge, after the cache sets above; cycles a write by routine from the profile, the gains reasoned; what B1 gave is at the end):

| Cycles a write | MMC1 board | UxROM board |
|---|---:|---:|
| all in, today | 1,344 | 1,750 |
| the sync: `u_workeradvance`, APU, PPU (its line and draw steps included) | 239 | 257 |
| the band's cut test and its entry | 43 | 44 |
| the notice, the synced path's frame, the register's dispatch | ~39 | ~39 |
| the window end's two limits, computed again after every sync | 55 | 48 |
| the new condition | -25 | -25 |
| **step B1: no sync, the window's end kept** | **~350** | **~360** |
| **step B2: the window re-opened in place** (205 -> ~45) | **~160** | **~160** |

At 93.75 cycles a microsecond: MMC1, 2,117 writes a frame, 30.4 ms today, B1 -7.9, B2 -3.6: 18.8 ms. UxROM, 1,180 writes, 22.0 ms, B1 -4.6, B2 -2.0: 15.4 ms.

**The idea.** A device that lags is nothing new. Guest code that touches no device leaves the PPU and the APU where they were; every access brings them to itself first, and every window's end brings them as far as their limits ask (`NesMmc3RenderLimit`: lines 224, 240, 241 and the frame's end; `NesMmc3ApuLimit`: the next event that can raise the frame interrupt). So the only question is whether the pattern write itself may happen before the lagging advance instead of after it. Then the write needs no sync, and the window can end after it exactly as today, by today's code.

**The condition**, asked at every write; nothing is remembered from one write to the next, so there is no burst to end:

1. inside a CPU window, `$2007` or a mirror, v below `$2000`;
2. rendering off (PPUMASK bits 3-4 clear); NMI off and none pending; NTSC;
3. no DMC sample playing (`DmcBytes` = 0); no line of the picture held back (`U_LIVE` = 0, "Drawing still outstanding" below);
4. a board whose PPU-bus notice and PPU ticks both do nothing. By mapper number: 0, 2, 3, 7, 11, 66 (`modules/discrete.n64`) and 8, 13, 34, 41, 71, 79, 113, 144, 228, 232 (`modules/board.n64`; its 68, the name-table ROM board, is not among them). The list is in the code (`nes_pattern_boards`), and `build.py` refuses a build in which it is not exactly the modules whose two slot entries are plain returns. And mapper 1, the MMC1, while `MapIrqEnable` is 0.

*`MapIrqEnable` on the MMC1.* The board has no interrupt. Its module uses the word as the scheduler's gate for one thing (`modules/mmc1.n64`, `mmc1_update`): it is 1 exactly while the PRG is larger than 256 KB, the CHR mode is 4 KB and the two CHR registers differ in bit 4 - the only state in which the PPU's address line A12 picks the PRG half. Both of the module's PPU entries, the ticks and the notice, begin by testing that word and return at once when it is 0; so 0 is the statement that they do nothing, taken from the word they themselves ask. It changes only at a write to the board's registers, which brings every device to itself.

The frame interrupt is not in it, pending or not, I set or clear.

**Each thing a pattern write does today.**

- *The sync.* The advance over the skipped stretch reads PPUMASK, PPUCTRL, OAM and v, and writes the line, the dot, the status, the frame count, the APU's counters. With rendering off it moves no v, and it reads no CHR except for a line it began with rendering on and has not handed over (point 3's `U_LIVE`). It copies v into two records (a line's v at dot 0, a band's first v), which are used only while v addresses the palette, or with rendering on; v is below `$2000` before the write and below `$2020` after it, and PPUMASK and `$2006` writes sync. The write reads v, PPUCTRL and the CHR banks, which no advance changes with rendering off. So, with no such line, the two commute. *How late:* until the next other access, or the first window's end past a limit - as late as code that touches no device is today: at most line 224 for the PPU, never past the frame interrupt's due for the APU.
- *The horizons.* A sync sets `NesStatusHorizon` and `NesCpuHorizon` to -1; a window's end skips its catch-up while one is ahead. The write must still set both to -1, or a poll before it would hide the frame interrupt from the next window ends. This is the one duty of the sync that cannot be dropped.
- *The window's end.* Kept in B1: Left = 0, `c65_wend` runs. In B2 it is re-opened in place, below.
- *The band's cut test* (`ppu_cut_off`). With rendering off a cut is due only when v moves into, out of or within the palette. From below `$2000`, plus 1 or 32, it cannot. Not needed.
- *The register write.* `PpuBus`, the two host caches, v + 1 or 32: kept, written directly. `PpuBus`, the open-bus latch, is a plain value here: it has no time and no decay. It is written by a register write and by a register read, read by a register read (`$2002`'s low five bits, the palette's top two bits, the write-only registers) and by the poll batch's compare; nothing in the PPU's or the APU's advance touches it. So the write and the advance commute on it. (If the latch is ever given a decay, its time must be the write's own cycle, not the sync's.)
- *The CHR store and the pair word.* Kept, at once, for each changed byte. The pair word waits for the show's queued jobs first (`NesShowDrain`), as today: those jobs belong to bands closed before rendering went off, and closing them was a synced PPUMASK write. (The line on which rendering went off is not among them; it is `U_LIVE`'s.)
- *The notice.* A plain return on the boards of 4.
- *The bus.* `NesOpenBus`, `AccessPhase`: kept.

**The frame's hand-over.** A frame is over for the host in three steps, and only the first two move, by less than a window. (1) The PPU's advance passes line 240: the last band is closed and the picture handed on (`NesShowFrameEnd`). (2) It passes the last line: `WorkerFrames` + 1. (3) The window's end sees `WorkerFrames` changed and leaves for the host (`c65_wend_frame`). Step 3 is at a window's end today too, never at the write, and it is the same window's end: the window is capped at the frame's due, and the catch-up at that end passes the wrap, since `NesMmc3RenderLimit` lies before it. So the host sees the same frame count at the same instruction. Steps 1 and 2 run inside the advance; whether the write or the window's end right behind it asks for that advance, it passes the same lines in the same order with the same state.
- *The picture:* its bands were closed by synced writes, or are bands with rendering off, which show the backdrop alone. The pattern bytes a queued band reads are safe as before: a write that changes a pair word waits for the queued jobs first.
- *The sound:* the samples are made from the log of APU writes and frame steps, each entry with its own cycle, and a sample is counted when the APU's clock has passed it. The check points inside the advance (every 16 lines) may count a sample or two sooner or later, so a job for the RSP can be cut elsewhere; the samples and the AI's blocks of 512 are the same bytes.
- *What may differ:* on the shipped cartridge a picture is left out when the sound's reserve is low, and that is decided by the host's clock. Any change of speed can move it; this one too.

**The pending frame interrupt: why the same instruction.** Interrupts are taken only at a window's end, and CLI, PLP and RTI end a window at once only for the mapper's interrupt (`c65_irq_check`). A frame interrupt pending when I is cleared is therefore taken at the end of the window then open. That window began at the end of the last device access and is 128 cycles long, or shorter by the NMI's or the frame's due, rounded up to an instruction. In B1 every pattern write still ends its window at the same instruction; the next window's length is computed by the same code from the same inputs (the module's constant 128, the dues, which only a sync in a new frame, a PPUCTRL write or a status read changes). So by induction every window begins and ends where it did, and the interrupt with it. The cases of the test, one by one:

- *Pending through the upload, then CLI, PLP or RTI after any number of cycles:* the flag was set before; nothing sets or clears it; the grid is the same.
- *Due inside the upload, I clear.* Today the write whose cycle is at or after the due syncs the APU, the flag rises, and the window's end after that instruction takes it. In B1 the same window's end finds its cycle at or after `NesMmc3ApuLimit` (the due), runs the APU to it and finds the flag. A due between the write's cycle and the instruction's end was found by the window's end already. If the due falls between two writes, neither ends a window early for it, today or then. The limit is the same number however late it is computed: the APU's clock plus what is left to the step, and both move together.
- *Due inside, I set, CLI after:* the two above.
- *CLI, some instructions, then a pattern write:* the write ends the window and the interrupt is taken behind it, because the window's end is today's own.
- *NMI:* outside the condition (2).

**B2, a window's end passed behind a single write.** It is the copy batch's rule ("The copy loop as a batch", the table of what makes `c65_wend` do nothing) asked at every pattern write that no batch takes: a write of a loop that is not a form, the first write before one, the last. *Exactly the batch's rule with n = 1?* For the end that is passed, yes: the same questions with the same answers, e the cycle behind the store. Two things differ:

- *What follows is not known.* The batch passes e(k) and knows that a store will close the window it opens there, before 128 cycles are over. Behind a single write anything may come. Nothing is needed for it: the window opened in place is a real one, 128 cycles from e, with the core running in it. It ends at the first instruction boundary at or behind e + 128, or at the next device access that closes it, by the core's own test (`blez a2`) and by `c65_wend` or the next write. So the rule bounds the end that is passed and nothing else; the condition that the due lies 128 cycles or more behind e is what makes the window a full one, today and here.
- *What the instruction behind the write sees.* `Left`, `Budget` and `NesRunStart` as `c65_wend` would leave them: 128, 128 and e. The write path returns before the store's own cycles are counted off, so it hands back `Left` = 128 + 4, and the store takes its 4. This needs the store to be a 4-cycle one: STA, STX or STY absolute, which are the writes with `AccessPhase` = 3. The others - `abs,X`, `(zp),Y`, the read-modify-write instructions with their two writes - keep today's end. Then the next end falls where the test of the same `Left` at the same boundaries puts it: at the same cycle and PC.

*What `c65_wend` does besides, and who would miss it.* It publishes A, X, Y and the flags; those globals are read at an interrupt, a stop, the frame's hand-over and the wait loops, each behind a real end, which publishes. It clears the armed burst: the write has done so. It leaves the fetch region: so does this.

*The judge:* the same routine at each end passed, one grid event with it. *The cost:* sixteen loads and the look-up of the wait-loop rule, for the ~200 cycles of a window's end. *Not taken:* the name-table writes whose end is kept. The rule would hold for them word for word; it is a step of its own.

**What stays outside, and why.**

- *Rendering on*, also in vertical blank: the raster fetches from v and CHR and moves v; the pre-render line reloads it. Not argued.
- *NMI on.* For NTSC the same reasoning holds (the edge's cycle is computed back from the dot, whenever the PPU is brought there, and the window is capped at its due), but it is a second proof; left out of B1.
- *PAL.* Neither the NMI nor the frame's end is predicted there: they are found when a sync passes them, so fewer syncs move them.
- *A DMC sample playing:* its fetches stall the CPU and are found by syncs. Not argued.
- *MMC3 and its variants, with CHR-RAM:* v going through `$1000` clocks the counter, with a filter on how long the line was low. *MMC2, MMC5, the name-table ROM board:* their notice acts on the address. *The CPU-cycle interrupt boards:* their counter runs in the PPU ticks. *MMC1's split state:* the PRG bank follows v's bit 12.
- *v at `$2000` and above:* the name-table burst has its own condition and is not changed. A write that takes v from `$1FFF` to `$2000` is inside; the next one is judged by that other rule.

**The grid digest.** The checking build folds the guest cycle and PC of every window the core opens or ends and of every interrupt taken into one number, and prints it once a guest frame (`NES GRID frame events digest`, `cputrace.n64`). B1 and B2 must leave every line the same. A change that ends other windows would still pass the guest digest as long as no interrupt was near; it cannot pass this one.

**The tests.** `tests/make_upload_test.py <out.nes> [--board 1|2|4] [--vertical]` writes MMC1, UxROM and MMC3 cartridges of our own with CHR-RAM: the upload loops, their start at each of 15 cycles, writes further apart than a window; the frame interrupt pending through an upload and then CLI, PLP and RTI 0-95 NOPs later at both parities, CLI and then a write 0-40 NOPs later, the interrupt due inside an upload at 15 phases with I clear or set; NMI inside an upload at 15 phases, its handler counting, writing `$2007` or reading `$2002`; v through `$1FFF`, `$2FFF`, `$3EFF` and `$3FFF`, increment 32, the mirroring read back through the other tables; `$2007` and `$2002` reads, a bank switch, OAM DMA, a pad strobe, an APU write between two writes; a DMC sample; rendering on in vertical blank and on visible lines, off on the same lines, and switched off and on inside a picture whose tiles are rewritten; MMC1's CHR banks swapped between uploads; MMC3's counter at 0-3 with v going through `$1000`. The program checks its own sums and interrupt counts and shows the number of bad sections; where each interrupt was taken is the digests' to say.

**The references** (2026-12-22, before any change to a pattern write; the last line of each run, equal lines before it):

| Run | Guest frames | Events | Grid digest |
|---|---:|---:|---|
| the reference game, fixed input | 3,600 | 782,335 | F4C53B8D301E7765 |
| the CNROM game, no input | 4,050 | 858,297 | CD85EF90223E1082 |
| the UxROM game, no input | 4,050 | 1,059,000 | AE88C7AC4250BEFC |
| the MMC1 game, no input | 4,050 | 484,483 | E10C2E12ECC8F143 |
| `make_fill_test.py`, both mirrorings | 400 | 220,944 | 8B67AE230FD1CF9B |
| `make_upload_test.py --board 2`, both | 400 | 171,840 | 0302BC2381A465CA |
| `--board 1`, both | 400 | 172,797 | F98C65708A25BA29 |
| `--board 4`, both | 400 | 173,807 | E8EC84A497ABEC58 |

Every upload image ends with 0 bad sections. The mirroring changes the guest digest, not the grid. With the grid digest added, the guest digest, pictures, final picture and WAV of the three games and the fill images are the ones before it, and the shipped and the record cartridges are byte for byte the same.

**Step B1 as built** (2026-12-23). Twelve checking runs against the references above: guest digest, every shown picture, final picture, WAV and every line of the grid digest identical, the upload images with 0 bad sections. The checking build prints how the pattern writes went (`NES PATTERN WRITES`):

| Run | Without the sync | of them, an interrupt waiting | Refused: rendering | NMI | DMC | board |
|---|---:|---:|---:|---:|---:|---:|
| `make_upload_test.py --board 2`, both | 43,716 | 15,969 | 71 | 34,575 | 256 | 0 |
| `--board 1`, both | 43,844 | 15,968 | 71 | 34,575 | 256 | 0 |
| `--board 4`, both | 0 | 0 | 71 | 34,575 | 256 | 44,484 |
| the MMC1 game | 10,752 | 10,752 | 0 | 0 | 0 | 0 |
| the UxROM game | 38,592 | 0 | 0 | 0 | 0 | 0 |
| the fill images, the CNROM and the reference game | 0 | 0 | 0 | 0 | 0 | 0 |

Measured on the shipped cartridge from outside, one run a game and build: a pattern write costs 930 cycles instead of 1,344 on the MMC1 board and 1,320 instead of 1,750 on the UxROM board, all in. Ordinary frames and the fills are unchanged. In the record cartridge the MMC1 game's upload frames 3-7 went from 24.0, 34.0, 33.6, 31.7, 38.1 to 19.1, 22.3, 21.9, 22.7, 31.6 ms and its underruns from 4 to 1; the UxROM game's frames over 16.64 ms from 25 to 12, its worst frame from 28.5 to 21.9 ms, no underrun before or after. Hot span: 16 bytes more (shipped 16,352, 32 to spare).

**Drawing still outstanding when a write comes** (2026-12-23). The first form of this argument said that with rendering off the advance reads no CHR. That is wrong for drawing the PPU has started and not finished, and `tests/make_decode_test.py` showed it: with rendering switched off at dots 1-255 of a line and v set before its dot 256, the line was drawn with the tiles written after it. The guest saw nothing; the picture was wrong on that line. All that can be outstanding, from the source:

| Drawing | It reads the tiles | How the write knows |
|---|---|---|
| a line cut at dots 1-255, drawn by its own record (`NesSegFirst`): background and sprites | pairs and empty-row bytes, when the RSP and the RDP run the job queued at the PPU's dot 256 (`NesSegPublish`) | `U_LIVE` = 1 from the first cut until the next visible line begins |
| a line cut there with no record free, drawn by the old renderer into a slot | the CPU's rows: its sprites and the spans up to the cut at the cut (`NesFbCatchUp`), the spans behind it as the PPU passes them, with the PPUMASK of then | `U_LIVE` = the slot's address, as long |
| a line of a band that has no record (`U_LIVEBAND`), drawn the same way | its sprites at the line's start, its spans as the PPU passes them; the PPUMASK write brings the PPU to itself first | `U_LIVE`, the same |
| bands closed, their jobs not run or their words not drawn | pairs and empty-row bytes | `NesShowBusy`: set when a job is queued, cleared by the drain; `NesChrPairAt` drains before it changes either |
| the band open when rendering goes off | as above | the PPUMASK write closes and queues it, before the line it falls on or behind a finished one |
| the band open while rendering is off | empty-row bytes only, and draws no tile with them | nothing to know |
| sprite 0's row and the background under it | the CPU's rows, at a line's start and as spans pass, only with the layer on | none is read with rendering off; the row kept from the line's start is a copy |
| the checking builds' twin | the CPU's rows, when a band closes or a split line is handed over | the PPUMASK write; `U_LIVE` |

The CHR store itself does not wait for the drain, and need not: it writes the CHR image, the decoded table and the windows, which only the CPU reads, and no CPU reader is in the list but under `U_LIVE`. The RSP and the RDP read the pairs and the empty-row bytes alone, and those are written behind the drain. But the drain can wait only for what is queued; a line held back is not, so the drain alone was not enough.

So the condition is `U_LIVE` = 0. It is not 0 whenever a line is held back, and a little longer: until the next visible line begins, so also over the rest of the line, and from a cut on line 239 through the vertical blank. In that time writes are synced as they always were, which is slower and never wrong. `NesSegOn` would be 0 already behind dot 256, but does not see the old renderer's lines; those are drawn before the write, but to rest on that for one word less was not worth it. A write refused here goes on to the sync: the PPU passes dot 256, the line is queued, and the pair word waits until it is drawn. A write that itself falls before dot 256 of such a line changes the tile before the line is drawn, as it did before B1.

**B1 with that condition** (2026-12-23). Sixteen checking runs - the four decode images against their references from before B1 (below), the four games, the two fill and the six upload images - are identical in the guest digest, every shown picture, the final picture, the sound and every line of the grid digest, with 0 bad sections. The writes refused for a line held back (`LINE` in `NES PATTERN WRITES`; `NES PATTERN LINE frame count` names the frames):

| Run | Without the sync | Refused: a line held back | of them, in the sections that showed the fault |
|---|---:|---:|---:|
| `make_decode_test.py --board 2` | 33,284 | 44 | 24 |
| `--board 1` | 34,012 | 52 | 32 |
| `--board 4` (all other writes refused for the board) | 0 | 58 | 36 |
| `--board 13` | 34,018 | 46 | 24 |
| the games, the fill and the upload images | as in the table above | 0 | 0 |

It costs two loads and a branch, ~6 cycles in the pattern write itself. On the shipped cartridge, all in and on the same upload pictures as above, a write takes 937 cycles instead of 930 on the MMC1 board and 1,333 instead of 1,320 on the UxROM board. The hot spans are as before: shipped 16,352 bytes (32 to spare), record 16,304 (80). `NesUnitBase` is on the list of the upload path's cache sets.

## The decode deferred: the argument

A byte written into CHR-RAM was decoded at once, so a tile was decoded once for each of its 16 bytes to be right once. This is what may wait, for whom it must be done, and how the code knows. (2026-12-23: the readers listed again from the source, and the plan changed from a list of tiles to ONE waiting tile; why is under "What bounds it".)

**What a changed byte produces** (`unit/chrwrite.n64`, `unit/chrpair.n64`): (1) the byte in the CHR image, (2) the byte in each 1 KB window that shows its bank (`NesMapChr`), (3) the decoded row (`NesDecodedBase`), (4) the row in each window that shows the bank (`NesMapPattern`), (5) the row's CI4 word in the tile pairs, uncached (`NesChrPairBase`), (6) the tile's empty-row byte, uncached (`NesChrMaskBase`), (7) the row serials of the old renderer (`NesVideoSerial`, `NesVideoReset`); and before 5 and 6 a wait for the show's queued jobs (`NesShowDrain`). **1 stays at once. 2 to 7 and the wait are put off.**

**The rule.** One tile may wait: its place in the CHR image and one bit for each of its rows that changed (`NesChrPendTile`, `NesChrPendRows`). It is brought up to date - THE FLUSH, `u_chrflush` - at the first of:

1. a changed byte in another tile (before that tile starts to wait);
2. a PPUMASK write that sets bit 3 or 4, before the write is applied and before the band cut it makes;
3. a `$2007` read, before it reads (2 is late too);
4. the write itself, when rendering is on or a line is held back (`U_LIVE` not 0): then the row is decoded at once, as before;
5. line 240, before the frame's last band is queued, if the show has nothing left to draw (`NesShowBusy` = 0; `ppu_cut_last`): no reader asks for it, it saves a wait - see "What bounds it".

So a tile waits only while PPUMASK bits 3 and 4 are both clear, and at most one does.

**How the readers were found.** Not from memory: the names of everything 2 to 7 are stored in (`NesMapChr`, `NesDecodedBase` / `Decoded`, `NesMapPattern`, `NesChrPairBase` / `NesChrPairs`, `NesChrMaskBase` / `NesChrMask`, `NesVideoSerial`, `NesVideoReset`), the pointers derived from them (`NesMmc3ChrBias`, `NesMmc3PatternBias`, `NesChrWindow`, `Pattern`, the RSP program's `nb_mask` and `nb_pair`) and the two procedures (`PpuDecode`, `NesChrPairAt`) were searched for in every one of the port's 121 source files, by the commit's own list of them; each place that is not a comment was then read. Those the runtime cartridge's build contains:

| Reader (where) | Reads | The call that has flushed before it reads |
|---|---|---|
| the RSP: a band's empty-row bytes (`rspband.n64rsp`: steps A, B, X, XS, S) | 6 | the job is queued by `NesShowBand`. It uses the bytes only of layers that are on (PPUMASK bits 3, 4 of the record or of the segment); a band or segment with one on has lines or spans behind the PPUMASK write: flush 2. With both off it takes them and draws nothing |
| the RSP: a pair's row (step Q, the front sprites under the priority rule) | 5 | the same, sprites on |
| the RDP: the pairs, loaded by the words the band job wrote (`nb_pair`) | 5 | the same. TMEM may hold a pair across bands of a frame; the flush's drain starts the frame's RSP state again, as a write's does |
| a split line's record and its segments (`NesSegPublish`) | 5, 6 | a segment with rendering on: flush 2. A line held back from before rendering went off: nothing waits (it was on), and 4 keeps it so until the line is queued |
| the show's drain, the frame's hand-over, the words' list (`NesShowDrain`, `NesShowFrameEnd`, `NesShowPoll`) | none | they run or pass on the jobs above and read no tile themselves; the flush calls the drain first, so a job queued before it reads the old tile |
| sprite 0's row (`ppu_s0_row`) | 4 | reached only with PPUMASK bit 4 set, at a line's start: flush 2 |
| the background under it (`ppu_tile_opacity`) | 4 | only with bit 3 set: flush 2 |
| the old renderer on fallback lines: `NesPackedBgTile`, `NesMmc3BatchTile`, `NesExgBgTile` (`ppu.n64`), the sprite row (`sprites.n64`) | 4, 3 | bits 3 and 4 as in the band jobs. A line's first cut draws `[0, dot)` with the state before the write; when that was rendering off it reads no tile, and the flush came before the cut |
| a CHR bank switch (`MapperChr`; `mmc3_registers.n64`, `mmc3_chr_ram`) | 1, 3 | none is needed: it copies 1, which is never late, and the waiting tile's old rows from 3. The flush writes the tile's bytes and rows into every window that shows its bank THEN. No reader can come between |
| a `$2007` read (`PpuRead`) | 2 | flush 3 |
| the row serials (`mappedrows.n64`, the old renderer's kept rows) | 7 | not used where the RDP draws; raised at each flush |
| the check of the pairs, the empty-row bytes' and the pairs' first build (`chrpairs.n64`) | 3, 5 | at the load only, before the guest runs |
| the emitter's twin (`twin.n64`), the PPU check (`unit/ppu_check.n64`) | 3, 4 | not in this build: the builds without the RDP show keep the decode at once |

The others the search found belong to builds that keep the decode at once (`mapper_windows.n64`, `mmc1.n64`, `mapper_mmc3_update.n64`, `mmc2_video.n64`, `mmc5_video.n64`, `visible.n64`, `tiles.n64`: the per-mapper cores) or read 1 alone (the name-table ROM boards). The record cartridge folds no CHR. There is no save state; the battery save holds work RAM only. PPUMASK itself is stored at one place, `nes_ppu_mask_store`; a write ignored in the power-up warm-up does not reach it, and does not flush.

**Why nothing else can come between.** Everything that reads needs PPUMASK bit 3 or 4, or is flush 3. A waiting tile and a held line can both exist only if the line began with rendering off (it was cut by a move of v through the palette): such a line shows no tile. TQROM's mixed CHR (119) needs no exception: the store refuses its ROM banks first, as before, and the tile's place is the image's.

**What bounds it.** One tile, about 450 cycles, 5 microseconds. The plan before this one kept a list of up to 512 tiles (3.3 ms; 1,024 on the CPROM, 6.6 ms), to be done at the PPUMASK write that turns rendering on and, so that this frame would not be a new worst one, at each frame's hand-over when the show had no job queued. *Behind the hand-over that moment does not exist:* a frame with rendering off still queues its one backdrop band at line 240, `NesShowBusy` is set by every queued job, and only a drain clears it. A list due at the PPUMASK write would have fallen due whole:

| | MMC1 game | UxROM game |
|---|---|---|
| frames that upload (record cartridge, work) | 3-7: 19.1, 22.3, 21.9, 22.7, 31.6 ms | 5-8: 18.2, 15.7, 19.3, 15.4 ms; later 654-661 and others |
| rendering goes on | in frame 7 or 8, right behind the upload (first new picture: 8) | after the upload; the first new picture is 10 |
| tiles a list would hold there | all 512: 8,192 bytes in five frames | up to 512 |
| the list's flush in that frame | +2.5 to 3.3 ms, in or beside the worst frame of the run | +2.5 to 3.3 ms |
| one waiting tile | +0.005 ms | +0.005 ms |

A hand-over that waited for the show would have carried ~130 tiles a frame (2,117 / 16), 0.6 ms, and left as many for the frame that turns rendering on. With one tile waiting there is nothing to carry, nothing to size by the board, and the frames that write pay as they write.

*The wait for the drain* is the larger cost. The last tile of an upload is flushed by the PPUMASK write, and if a band was queued since the last drain, that write waits until everything queued is drawn. Just before the frame's own band is queued the show IS idle when the frame has drained, as a frame that uploads has: flush 5 takes the tile there, without a wait. An upload that ends in a frame with no flush of its own still leaves its last tile, and the drain, to the PPUMASK write.

*What the single tile gives up:* a loop that visits tiles in turn (increment 32, or byte by byte over several tiles) flushes at every write. Because only the changed rows are decoded, such a write costs about what it costs today. A list would have saved there too; no upload measured does it.

**The window's byte.** "No other window shows the bank" can be argued on a board without CHR banks (its eight windows are eight banks) but not on MMC1 or MMC3, whose registers may show one bank twice at any time; it would need a word kept at every bank switch. It is not needed: 2 is put off with the rest, since its only reader is the `$2007` read, and the walk over the eight windows is done once a tile.

**What it is worth** (the estimate before the code: cycles a write on the shipped cartridge by routine, after B1 with its mend; the new costs reasoned):

| Cycles a write | MMC1 board | UxROM board |
|---|---:|---:|
| all in, today | 937 | 1,333 |
| the CHR store and the pair word, today | 232 | 258 |
| kept: compare, one store, the tile's row bit | ~30 | ~30 |
| the flush, spread over a tile's 16 writes | ~28 | ~28 |
| **saved** | **~174** | **~200** |

**As built** (2026-12-23; `unit/chrdefer.n64`). Sixteen checking runs - the four decode images, the four games, the two fill and the six upload images - are identical to the references in the guest digest, every shown picture, the final picture, the sound and every line of the grid digest, with 0 bad sections. The checking build's counts (`NES CHR TILES`):

| Run | Tiles that waited | Rows at once: rendering on | line held back | Flushed for: another tile | rendering on | a `$2007` read | line 240 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `make_decode_test.py --board 2` | 1,630 | 192 | 28 | 1,516 | 106 | 26 | 19 |
| `--board 1` | 1,677 | 192 | 32 | 1,549 | 119 | 26 | 19 |
| `--board 4` | 1,677 | 192 | 36 | 1,549 | 119 | 26 | 19 |
| `--board 13` | 1,677 | 192 | 28 | 1,549 | 119 | 26 | 19 |
| `make_upload_test.py --board 2`, both | 403 | 76 | 1 | 350 | 4 | 77 | 11 |
| `--board 1`, both | 411 | 76 | 1 | 357 | 4 | 77 | 11 |
| `--board 4`, both | 423 | 76 | 1 | 366 | 4 | 80 | 11 |
| the MMC1 game | 653 | 0 | 0 | 571 | 80 | 0 | 5 |
| the UxROM game | 2,275 | 0 | 0 | 2,071 | 202 | 0 | 23 |
| the fill images, the CNROM and the reference game | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

(Flushes can outnumber the tiles: a tile flushed and written again waits again without being counted anew.) No board is refused, a bank switch needs no flush, and the largest flush is one tile.

The shipped cartridge, cycles a write on upload pictures 3-6 (MMC1) and 4-6 (UxROM), the sleep left out:

| | MMC1 before | after | UxROM before | after |
|---|---:|---:|---:|---:|
| the CHR store and the pair word; now the byte and the flush | 239 | 87 | 260 | 94 |
| the window's end | 207 | 199 | 209 | 201 |
| the guest's loop | 150 | 147 | 400 | 381 |
| call-out, bus, sync, the write without the sync | 236 | 229 | 253 | 252 |
| drain, show | 18 | 20 | 38 | 44 |
| the rest of the frame | 88 | 93 | 174 | 177 |
| **all in** | **937** | **774** | **1,333** | **1,148** |

The record cartridge against B1's before its mend: the MMC1 game's upload frames 3-7 from 19.1, 22.3, 21.9, 22.7, 31.6 to 18.0, 17.8, 17.7, 19.8, 30.0 ms, underruns from 1 to 0, frames over 16.64 ms 6 and 6; the UxROM game's frames over 16.64 ms from 12 to 7, its worst from 21.9 to 19.1 ms, no underrun. Ordinary frames are unchanged. *What it costs:* in the UxROM game the frame that turns rendering on waits for the drain at four screen changes (frames 14, 666, 2332 and 2987: up to 8.6 ms of work, 7.8 instead of 5.4 in the last). Hot spans as before: shipped 16,352 bytes (32 to spare), record 16,304 (80).

**The tests.** `tests/make_decode_test.py <out.nes> [--board 1|2|4|13]` (UxROM, MMC1, MMC3, CPROM) shows about a hundred different pictures: tiles rewritten and drawn in the same frame by background, by sprites and by both; rewritten twice; rewritten and put back; single bytes and planes; rows emptied and filled; one tile of a pair; increment 32; rewritten inside a picture with rendering switched off and on, at eight places and twice in a picture, tiles in use above and below; PPUMASK writes that do not turn rendering on; on and off inside vertical blank; drawn after three frames that show nothing; the whole 8 KB; under a pending frame interrupt, with NMI on; read back through `$2007` before the draw; vertical-blank writes with rendering left on, in turn with it off; 8 x 16 sprites; sprite 0's hit after its tile or the background's was emptied or filled; a PRG bank switched inside a tile; and on the three boards with CHR banks: the bank switched away and back between the write and the draw, one tile through both pattern tables, a switch inside the picture; and on every board rendering switched off early on a line whose left end shows the tiles rewritten right behind it. The references, taken on the code before B1 (400 guest frames; the pictures' digest is the first 16 digits of the SHA-256 of the run's `NES PIC` lines):

| Board | Events | Grid digest | Pictures | Bad sections | Pictures wrong with B1 before its mend |
|---|---:|---|---|---:|---|
| 2 | 117,055 | 23E67D93956863CA | 42CE60269C0CE2CD | 0 | 161-168 |
| 1 | 116,428 | D27FC389492368AA | C9D6B1C709137A40 | 0 | 173-176, 178-185 |
| 4 | 116,658 | 12855E27C77AFEAC | DDC0176AF5B0E58D | 0 | none (B1 leaves the board alone) |
| 13 | 115,665 | FA1EBBDA39801F54 | D726A160CE089820 | 0 | 180-187 |

With that first B1 the guest digest, the grid digest and the sound of all four were the same; only those pictures differed.

## The copy loop as a batch: the argument

Not built yet. An upload is a loop of a load through an index, `STA $2007`, a step, a count and a branch, one byte a turn. This is what n turns of it at once would have to leave exactly as they are.

**The fifth upload frame is not an upload frame.** The MMC1 game's frames 3-7 take 18.0, 17.8, 17.7, 19.8 and 30.0 ms on the record cartridge. Frames 3-6 hold pattern writes and nothing else (~2,100 a frame, one every 14 cycles). Frame 7 ends the upload and clears the name tables: 1,110 name-table writes (the record's count for that frame) take 13.9 ms, ~1,170 cycles each, more than a pattern write; at most ~1,400 pattern writes fit beside them (29,781 cycles less 1,110 turns of 9, by 14) and take the other half. 1,020 of the 1,110 are turns of a fill loop: the fill batch is asked at every one and refuses every one, because the frame interrupt is pending with I set, which its condition C excludes (and, found later, because the loop counts up, `STA $2007 / INX / BNE`, which the batch did not know); so does the burst, and each write brings every device to itself. The game never stops the frame interrupt. (From the shipped cartridge's profile by picture: `c65_fill_batch` entered 1,020 times, `c65_fb_module` never; `nes_mmc3_ppu_synced` 1,121 times; `u_mapperchrput` 340 times in that picture.) Rendering goes on after it, in frame 8. A copy batch takes ~8 ms off this frame; the rest needs the same step for name-table writes that B1 was for pattern writes. See "What it is worth".

**The grammar.** By a static search of 857 cartridges, 224 of them with CHR-RAM: loops with one load through an index, one `STA $2007`, one or two index steps, at most one compare or memory counter, one branch back. 212 of the 224 hold at least one (805 of all). "Holds" does not say which loop carries the patterns. Each row: cartridges with CHR-RAM (all), alone and together with the rows above.

| Form (`(zp),Y`, `abs,X` or `abs,Y`; load, store, then) | Alone | Together | Taken |
|---|---:|---:|---|
| INX or INY / BNE | 77 (194) | 77 (194) | yes |
| INX DEY or INY DEX / BNE | 159 (488) | 177 (556) | yes |
| INX CPX # or INY CPY # / BNE | 129 (418) | 198 (688) | yes |
| the same / BCC | 40 (175) | 202 (725) | yes |
| DEX or DEY / BNE or BPL | 46 (107) | 205 (745) | yes |
| INX DEY or INY DEX / BPL | 25 (88) | 206 (748) | yes |
| CPX or CPY with a zero-page byte | 17 (82) | 206 (757) | no: adds none with CHR-RAM |
| DEC zp as the counter | 28 (91) | 206 (759) | no: writes the zero page, where the pointer lies |
| `zp,X` as the load | 29 (97) | 206 (765) | no: adds none with CHR-RAM |
| a step before the load or the store, or the store first | 61 (251) | 212 (805) | no: six cartridges more, another shape of the state |

A turn of a taken form is 13 to 16 cycles, one more when the branch crosses a page and one more when the load does. Also outside: two stores a turn, two steps of the index, a call in the loop, a store by a mirror of `$2007`.

**The UxROM game's loop is not in it.** `LDA (zp),Y / LDX zp / BPL +3 / JSR / STA $2007 / CPY zp / BEQ +3 / INY / BNE`: the call turns the byte's bits round when a flag in the zero page is set. With the flag clear a turn is 25 cycles, and 1,180 writes a frame are just that. No other cartridge of the 857 holds it. It could only be a form of its own.

**Where the batch would hang.** Not on the branch, where the fill batch hangs (`c65_bne_shape`: hot code, and there are 32 bytes left), but on the pattern write itself (`nes_pattern_write`). There B1's condition has just been proven; no other loop pays anything; and the batch begins and ends at the same place, right behind a store. The write that is there is done as today. Then the bytes at PC are read: a step first, else no batch (~5 cycles a write); then the steps, the compare, the branch, whose target must be the load, and behind the load the `STA $2007` that ends where PC stands. All of it in `$8000`-`$FFFF`, in PC's 8 KB slot, through the bank mapped now. The n turns that follow are run as: steps, branch taken, load, store. After the last store the core goes back to its own `nes_mmc3_bus_write_close` and `c65_wend`.

**The window grid: why the fill batch's cut cannot serve.** A name-table write under condition C ends no window; so the fill batch may run while `Left` stays above 0, and every window ends where it did. A pattern write ends the window at every store. The grid of an upload is one window end behind each STA and nothing else, since a turn (at most 18 cycles) is shorter than a window (128). The fill batch's cut would allow no turn at all. So this batch must pass window ends, and the rule is:

> Every window end the batch passes is one at which today's code would do nothing but open the next window of 128 cycles. The last one is not passed: today's code does it.

With e(0) the cycle behind the write that is there and e(k) behind the k-th store after it, the ends passed are e(0) to e(n - 1). What `c65_wend` does at one, and what makes it nothing:

| `c65_wend` | Nothing when | Asked |
|---|---|---|
| the catch-up of the PPU (lines 224, 240, 241, the frame's end) | e <= `NesMmc3RenderLimit` | bounds n |
| the catch-up of the APU: the frame interrupt's due | e < `NesMmc3ApuLimit` | bounds n |
| the DMC's stalls | no sample plays (B1), `WorkerDmcCycles` = `NesSeenDmc` | once |
| an NMI edge waiting | NMI off, none pending (B1) | once |
| an interrupt with I clear | none pending, or I set | once: nothing in the batch raises one, no catch-up being due, or changes I |
| a guest frame to hand over, a stop | `WorkerFrames` = `NesDeliveredFrame`, not stopped | once: `WorkerFrames` changes in a catch-up only |
| the next budget | 128: the module's constant on the boards of the list and on MMC1 with `MapIrqEnable` = 0, no sample playing | once |
| ... capped at the NMI's or the frame's due | e + 128 <= the earlier of `NesNmiDue`, `NesFrameDue` | bounds n |
| a stall (OAM DMA) added | `NesStall` = 0 | once |
| the wait-loop rule at PC | none for the address behind the STA: the same address at every end | once |

Both limits must be known (not -1); behind a sync they are not, and the write that finds them so is left to today's code, whose window end computes them. The limits and the dues change in a catch-up, a sync or a register write only, and the batch has none. The bounds rise with e, so the last end passed decides for all.

*What each passed end leaves:* `CpuCycles`, `WorkerClock` and `NesRunStart` = e, both horizons -1, a window of 128. The last ones are overwritten by the last real end but for what it reads: the batch leaves `NesRunStart` = e(n - 1), `Budget` = the cycles from there to the last store less its four, `Left` = 0, `CpuInWindow` = 1. That is the state of a single turn at that point, so the last end finds e(n) by its own sum, and everything due by then - an interrupt falling due in the last turn, line 240 - is acted on there, at the cycle and PC it is today. An interrupt pending with I set stays pending; the window open when a CLI follows is the one opened at the last real end.

*The judge.* The grid digest folds one event a window end. In the checking build the batch folds the ends it passes itself, with the cycle and PC it computed; a wrong count, cycle or missing end differs there at once. That a passed end was truly void it cannot show by a fold of its own, so the checking build also asks, at each, every condition of the table again from the variables, and stops the cartridge if one fails; and what a wrongly passed end would have done (an interrupt, a frame, the PPU's lines) then comes late, which every later event contains.

**What n turns must leave, point by point.**

1. *A* is the last byte loaded. *X and Y:* each step n times, modulo 256. *N and Z:* from the last instruction of the turn that sets them, but the batch ends behind a store, so they are the load's: N and Z of the last byte. *C* is the last compare's (of the turn before the last load), and unchanged without one. V, D, I, S are not touched. The branch is taken n times: n is at most the turns after which it would not be, counted from the register or the compare as it stands: r - 1 for a counter r (0 counts 256) under BNE; ((# - index) modulo 256) - 1 for a compare under BNE; # - index - 1, when the index is below #, under BCC; r for a down-counter below `$80` under BPL. The leaving turn is the ordinary dispatch's.
2. *Cycles.* The load 4 (`abs`) or 5 (`(zp),Y`), one more when the base's low byte plus the index passes 255; the store 4; a step or compare 2 each; the branch 3, or 4 when the instruction behind it lies on another page than the load. The branch's extra is the same on every turn. The load's begins at one turn, or ends where the index wraps: n is cut there, and the next batch has the other length. Cycles are then n times one number. The instruction count moves n times the turn's.
3. *The source.* The pointer is read once, its high byte at (zp + 1) and 255; the loop writes no zero page. The address is taken modulo 65,536. Taken: `$8000`-`$FFFF`, through the bank of each 8 KB slot, n cut at the slot's end; `$0000`-`$1FFF`, n cut at each 2 KB mirror's end. Everything else is refused, below. No bank can change: the loop's only store is `$2007`. The loop cannot change its source or itself for the same reason.
4. *The PPU's address, the read buffer, the latches.* v + n times 1 or 32, by PPUCTRL bit 2; n is cut so that every write has v below `$2000`. The `$2007` read buffer and the address toggle are not touched. `PpuBus` = the last byte. The two host caches -1.
5. *The CPU's bus.* `NesOpenBus` = the last byte stored, `AccessPhase` = the STA's 3, as behind any store. The load's own values of both are overwritten by the store of its turn.
6. *The bytes*, in order, each by `u_mapperchrput` as today: the compare, the store, the waiting tile, its flush when another tile begins, the drain in that flush. A flush reads nothing of the CPU's or the devices' clocks. *Per run, not per byte:* the board (`NesPatternBoard`, a constant of the cartridge; `MapIrqEnable`, a mapper write), rendering, NMI, the sample (register writes and catch-ups), `U_LIVE` (set by a cut, cleared by the PPU's advance), `ChrWritable` (the cartridge's), the CHR banks (a mapper write). None of those can happen between two stores of the batch.
7. *The devices.* They lag, as behind any B1 write, and no longer than today: a passed end moves no device either. The PPU is brought on at the same window end as today, since the batch cannot pass `NesMmc3RenderLimit`; so the lines, the frame's hand-over and the sound's cadence come at the same guest cycle.

**What ends or refuses a batch.** *Refuses*, before anything is changed; the turn runs as today:

| | Why |
|---|---|
| any refusal of B1: rendering on, a line held back, NMI on or pending, a sample playing, PAL, the board | the write itself is on the synced path then and never comes to the test |
| an interrupt pending with I clear | it is taken behind this very store |
| a limit unknown; fewer than two turns before a bound | nothing to gain, or nothing proven |
| the loop not whole in PC's 8 KB slot, or in RAM or work RAM | its bytes could lie in another bank or be changed by the program; code in RAM is the one that has self-modified operands |
| the source at `$2000`-`$7FFF` | a register read acts on a device and ends a window (it is the call-out in the core); expansion space and disabled work RAM answer the open bus; enabled work RAM would be possible (97 of ~4,100 absolute sources) and is left out |
| a counter or an increment in memory | the loop writes the zero page, perhaps its own pointer |
| an index step missing, two of one index, a compare of the register that is not stepped | not the grammar |

*Ends* it, at the turn before: the frame interrupt's due; the PPU's lines 224, 240, 241; 128 cycles before the frame's or the NMI's due; the last turn; v reaching `$2000`; the index's page crossing or wrap; the end of the source's 8 KB slot or 2 KB mirror. NMI due cannot arise: with NMI off there is none, and the flag's line is the PPU's. The loop copying the bytes it is made of is no case: they are ROM.

**What it shares with the fill batch:** the reading of the loop through the bank mapped now, the counter's rule, the branch's page, the folds of the trace. The six-byte fill with v below `$2000` (it clears patterns; 190 of the 224 cartridges hold the bytes) fits here with no load: 9 or 10 cycles, A constant.

**What it is worth** (cycles a write, all in, on the shipped cartridge after the deferred decode; the last column reasoned):

| | MMC1 | with the batch | UxROM | with a form of its own |
|---|---:|---:|---:|---:|
| the guest's loop | 147 | ~20 | 381 | ~25 |
| call-out and back | 78 | - | 78 | - |
| the window's end | 199 | - | 201 | - |
| the bus write | 80 | - | 104 | - |
| the sync's rest, the write without the sync | 71 | ~2 | 70 | ~3 |
| the byte | 36 | 36 | 35 | 35 |
| the tile's flush | 51 | 51 | 59 | 59 |
| drain, show | 20 | 20 | 44 | 44 |
| the rest of the frame | 93 | 93 | 177 | 177 |
| **all in** | **774** | **~222** | **1,148** | **~343** |

(~20 is a load from the source, the step, the loop of the batch itself; ~2 is ~400 cycles of recognising and bounding, once in ~200 turns.) MMC1, 2,117 writes a frame: 17.5 ms to ~5.0. UxROM, 1,180: 14.4 ms to ~4.3, only with its own form; as the grammar stands the UxROM game gains nothing.

The MMC1 game's frame 7: 30.0 ms, less ~8.3 (1,400 pattern writes at 552 less) = ~21.7. Still over. The 1,110 name-table writes with the interrupt pending are 13.9 ms; the same argument - the write and the lagging advance commute, the horizons to -1, the window's end kept - and the same cut would serve them, by the fill batch's own store: ~13 ms less, ~8 in all. This is not in the order for the copy batch; without it frame 7 stays over the budget. 71 of the 224 cartridges with CHR-RAM show no write that stops the frame interrupt.

**The tests.** `tests/make_copy_test.py <out.nes> [--board 1|2|4]`, 67 sections. MMC3 is there for the refusal.

| Point | Sections |
|---|---|
| each of 20 taken forms (load, steps, branch), begun at 15 cycles, 40 turns with the source's page crossed inside | 01-14 |
| 1 to 20 turns by DEX, DEY and BPL | 15-17 |
| a page of 256; eight pages through the frame's lines and end, 4 phases | 18, 19 |
| the index wrapping, with a compare and with its own counter | 1A, 1B |
| increment 32; v through `$1FFF`; the same bytes again | 1C-1E |
| the source over a slot's end, from the switched to the fixed bank, in another bank, by a pointer at `$FF` / `$00` | 1F-22 |
| the source in RAM, its mirror, over the mirrors' edge | 23-25 |
| the source reaching the PPU's registers, `$5FF8`-`$6007`, the loop's own bytes | 26-28 |
| the branch over a page at 15 phases; the loop over a slot's end; in RAM, its operand changed between runs and by itself | 29-2C |
| INC and DEC of the pointer, DEC zp, CPY zp, a step first, the store first, a mirror of `$2007`, two stores, two steps, one turn under BCC and BPL | 2D-31 |
| the UxROM game's shape, its call taken and not, at 15 phases | 32, 33 |
| the interrupt pending through 13-, 14- and 15-cycle loops, then 0-95 NOPs and CLI, PLP, RTI | 34-37 |
| falling due inside: I clear, acknowledged or masked by the handler; I set and CLI after; with pages crossed; 15 phases | 38-3B |
| NMI at 15 phases; vertical blank passed with NMI off, the flag read behind the copy; a sample playing | 3C-3E |
| name-table writes with the interrupt pending, by the fill and by a copy, then 0-47 NOPs and CLI; the interrupt due inside a fill | 3F-41 |
| rendering on; a line held back, at 8 places | 42, 43 |

The references, on the code as it is (400 guest frames; pictures as for the decode test):

| Board | Events | Grid digest | Pictures | Bad sections | Pattern writes without the sync (an interrupt waiting) |
|---|---:|---|---|---:|---:|
| 2 | 219,587 | C7D407E81E3451C5 | 15CC239C10CCDF81 | 0 | 87,222 (22,060) |
| 1 | 220,070 | FA38E22C31A14B6E | 3A743FA9C9C30B83 | 0 | 87,222 (22,059) |
| 4 | 220,042 | B4B46ED0A3CCAE54 | 186C77CA02D1D1AE | 0 | 0 |

## Name-table writes with the frame interrupt pending: the argument

A game that never stops the APU's frame interrupt and keeps I set has it pending for good. Its name-table writes take the synced path, ~1,170 cycles each, and the fill batch refuses its fills. This is why they need not. **No window end moves: the grid digest stays what it is, and no reference changes.**

**Condition C as it stands** (`unit/write.n64`), for a `$2007` write in a name table. A write that meets it is applied with no sync *and ends no window*.

| Part | Why it is there |
|---|---|
| inside a CPU window | the time of the write is the window's |
| rendering off | the raster would read v and the name tables, and move v |
| NMI off, no edge waiting | an NMI is taken at a window's end: which end must not matter |
| `MapIrq` = 0, `WorkerIrq` = 0 | the same for an interrupt already up: **a pending frame interrupt fails here** |
| `ApuInhibit` or `ApuFive` | no frame interrupt can come up: **a game that never stops it fails here too, before the first one and after every acknowledgement** |
| no sample playing | its fetches stall the CPU at a window's end |
| `MapA12` = 0, v and v + the increment in `$2000`-`$2FFF` | the write moves no A12; the PPU-bus notice does nothing |

The two interrupt parts are not about the write. They pay for the window that is *not* ended: with no interrupt possible it cannot matter where windows end. They say nothing against leaving out the sync.

**So: leave out the sync, keep the window's end.** That is B1 for name tables (`nes_name_write`). Where C holds, nothing changes: no sync, no end. Where C fails, and only for an interrupt part, the write is applied as the burst applies it, both horizons are set to -1 as the sync would have set them, and the window is closed by today's `nes_mmc3_bus_write_close` and `c65_wend`. Everything else goes on to the sync as before.

*The grid today* across a stretch of such writes: the sync, the write, `Left` = 0, so one window end behind every store, then a window of 128 (or up to a due). *After:* the same end by the same code at the same cycle and PC, and the next window's length from the same constant and the same dues. The events of the stretch are the same events.

**Why the sync may be left out:** for the reasons of "Pattern writes on the burst", which nowhere use that v is below `$2000` except for v and CHR. For a name table instead:

- *The advance reads no name table and no v with rendering off* - what the burst rests on already. v stays outside the palette, so no backdrop and no band cut depends on it.
- *What is held back or queued when the write comes.* A band shows tiles only if rendering was on; it was closed and queued by the PPUMASK write that turned it off. Its name-table bytes are the RSP's image as of the queue's place, and the write's own entry goes into the log behind it. A line cut at dots 1-255 has its name-table bytes copied into its segments when they are drawn; every draw with rendering on came before that PPUMASK write, which syncs. A band with rendering off reads none. So, other than for a tile's pattern (B1's hole), a held line takes nothing from a later name-table write. The new path asks `U_LIVE` = 0 all the same: the case is rare, a refusal is today's path, and there is then one rule for both kinds of write.
- *The log's room* is counted by writes and by queued bands, not by time. A band queued by the advance before the write or behind it has rendering off and does not touch the log.
- *The horizons*, *the frame's hand-over*, *the sound*: as there.
- *Which boards:* those of B1's list, and MMC1 with `MapIrqEnable` = 0. Their notice and PPU ticks do nothing, and their window is the constant 128. MMC3 is not among them: the window's length there comes from the counter's clock, which the sync moves.

**The pending interrupt with I set.** The flag is up; the APU keeps it up until `$4015` is read or `$4017` written, both device accesses of their own. A name-table write neither reads nor changes it. It is taken at a window's end with I clear, and nowhere else.

- *What could clear I.* CLI, PLP and RTI. Between two single writes any of them may stand: they run by the ordinary dispatch in the ordinary window, and the interrupt is taken at that window's end. That window was opened at the last write's end and is 128 long, today and after, so the instruction is the same. In a batch none can stand: the loop is STA, DEX or DEY, BNE.
- *The first CLI, PLP or RTI behind a batch:* the window open there is the one opened behind the last store, by the ordinary dispatch or as a passed end leaves it (below): the same start, the same 128.
- *I clear.* An interrupt pending with I clear at a write is taken at that write's window end. The single write is refused then (the synced path, today's), and so is the batch.

**An interrupt that falls due inside a stretch.** *Single writes:* as in B1. The window's end behind the write whose instruction reaches the due finds its cycle at or past `NesMmc3ApuLimit`, runs the APU to it and sees the flag: today the write's own sync raised it, and the same end took it. *The batch* stops before it, by the rule of the copy batch:

**The fill batch with the window's ends kept.** Where C holds the batch stays as it is: no store ends a window, and `Left` bounds it. Where only an interrupt part fails, every store ends a window, and the batch may pass an end only if today's code would do nothing there but open the next 128 cycles ("The copy loop as a batch", the table). It hangs on the branch, so it begins behind a BNE and ends behind one, and passes every end of its n stores; e(k), the cycle behind the k-th store, for k = 1 to n. The turn whose end is not void is not in the batch: the ordinary dispatch runs it, and its end is today's.

- Bounds on n: e(n) <= `NesMmc3RenderLimit`; e(n) < `NesMmc3ApuLimit`; e(n) + 128 <= the earlier of `NesNmiDue` and `NesFrameDue`; the counter's last turn left out; v below `$3000` behind the last write. e(k) = now + 4 + (k - 1) x T, with now the cycle behind the BNE and T = 9 or 10.
- Asked once: B1's condition and board; both limits known; `WorkerDmcCycles` = `NesSeenDmc`; `WorkerFrames` = `NesDeliveredFrame`; not stopped; `NesStall` = 0; no interrupt pending, or I set; no wait-loop rule at the address behind the STA.
- Left behind: `CpuCycles` = `WorkerClock` = `NesRunStart` = e(n), both horizons -1, `Budget` = `Left` = 128 at e(n), and the T - 4 cycles of DEX and BNE counted off. That is the state behind an ordinary turn.

**The judge.** The grid digest folds every window end. In the checking build the batch folds the ends it passed, each with its own cycle and PC, and at each one asks every condition of the table again, from the variables and by the scheduler's own routines (the budget, the wait-loop rule). One that fails stops the cartridge with its number (`NES STOP ... WORKER 41` to `51`). So every line of the grid digest must equal its reference, in every run.

**The fill that counts up.** The game this step was measured for clears its name tables by `STA $2007 / INX / BNE`. 66 of the 224 cartridges with CHR-RAM hold that loop or the one with INY (217 of all 857; DEX or DEY: 190 and 675; either: 201 and 746). It is the same loop: six bytes, 9 or 10 cycles, A and C untouched, N and Z from the index. Only the turns left differ: BNE is taken while the index is not 0 after the step, so 255 - index more times, where a counter down gives index - 1. The batch takes 256 - index as its counter, leaves the last turn to the dispatch as before, and steps the index up by n; it never wraps. The fill test had both loops among its near misses; they are batches now, and its references stay.

**The order of the questions.** A refused write must cost an ordinary frame nothing: a game's palette and its name-table updates come here on every frame while its frame interrupt is up. So v, then rendering and NMI, are asked first, beside the way out. `MapA12` is not asked by the single write: on these boards nothing reads it.

**What it does not take:** MMC3 and the boards outside the list with the interrupt pending; a sample playing; NMI on; I clear; the MMC1's fills where C holds (the batch asks there for a module whose notice is a plain return, which the MMC1's is not; the armed store is the MMC3's too).

**As built** (2026-12-23; `nes_name_write` in `mmc3_registers.n64`, `unit/fillbatch.n64`). Nineteen checking runs - the three copy, four decode, six upload and two fill images and the four games - are identical to their references in the guest digest, every shown picture, the final picture, the sound and **every line of the grid digest**, with 0 bad sections. The judge stopped none. To see that it can, a build whose bound for the frame interrupt was set 40 cycles too far was run once on the UxROM copy image: it stopped in guest frame 202 with `WORKER 42`, the number of that bound.

| Run | Single writes, the window's end kept (the interrupt waiting) | Fill turns in batches | of them, ends passed and asked | Refused |
|---|---:|---:|---:|---|
| the MMC1 game | 4,462 (4,462) | 1,014 in 5 batches | 1,014 | 129,216: the palette |
| `make_copy_test.py --board 2` | 2,210 (2,016) | 20,514 | 13,150 | 0 |
| `--board 1` | 2,211 (2,016) | 13,149 | 13,149 | 0 |
| `--board 4` | 0 | 7,368 | 0 | 15,360 the board, 32 a line held back |
| `make_fill_test.py`, both | 2 (0) | 15,966 | 254 | 100 rendering, 6,884 NMI, 256 a sample |
| the decode and upload images | 0 | 0 or ~7,370 | 0 | at most 17 rendering, 80 a line held back, 50 the board |
| the CNROM game | 0 | 9,684 | 0 | 35,553 rendering |
| the reference game | 0 | 9,765 | 0 | 95,466 NMI, 32 a line held back |
| the UxROM game | 0 | 12,095 | 0 | 0 |

No run brought a write with the interrupt pending and I clear.

The MMC1 game's frame 7 on the record cartridge: 30.0 ms to **17.7**; frame 331, another clear, 20.6 to 19.7. Its other frames and the UxROM game's are unchanged, ordinary frames within 0.03 ms on the shipped cartridge. Hot spans as before: shipped 16,352 bytes (32 to spare), record 16,304 (80).

*One underrun came back* in the MMC1 game (0 to 1, frame 7). The 1,110 syncs of the old path also made and handed on the frame's sound as it went; now it comes at the next sync, as in every frame of pattern writes since B1. After frames 3-6, each over budget, 330 samples are left (16.5 ms), and frame 7 takes 17.7. The samples are the same; they come late once. It ends when those frames fit, which is the copy batch's.

## The copy batch, before the code: the sound, and what the name-table step taught

**Who hands the sound on.** `DisplayWaitLine` (`host.n64`), called by the PPU's advance at the start of every 16th line, and `DisplayFrame` at line 239. It does three things: `NesApuCount` counts the samples whose cycle the APU's clock has passed (`ApuProduced`); at lines 64, 128, 192 and 239 `NesSynJobPoll` starts the RSP's job that renders them, or takes the end of the last; `HostQueueAudio` gives the AI a rendered block of 512 when it has room. All three need the APU's clock and its log up to date and nothing else: not the line, not the dot, not v. That they hang on the PPU's lines is only a cadence. So a stretch in which the PPU is not brought on hands no sound on, until the window end that passes line 224 runs all its lines at once: then the job is started, and its block can be queued at the next call that finds it done. That is the late block of frame 7.

**A hand-on in the middle of such a stretch: the proposal.** At a window end the batch passes, or one that is kept, with the cycle e and nothing due:

    If e - NesMmc3ApuClock >= 1,820 (16 lines) And a block is short (HostAudioReady And NesSynDone - HostPcmRead < 512 + 512)
      ApuAdvance(e - NesMmc3ApuClock) : NesMmc3ApuClock = e : NesApuCount() : NesSynJobPoll() : HostQueueAudio(ApuProduced)
    EndIf

*The guest sees nothing of it.* What the APU's advance changes, and why two pieces give what one gives:

- The frame clock, its step, the `$4017` reset's count, `NesApuQuiet`: sums and events at fixed values. The segment path cuts the interval at every event itself; a cut elsewhere adds a segment without one.
- The length counters and the log's entries: made at the events, each with its own cycle.
- The DMC's timer and bit count: a sum and a count of edges. No sample plays here, so no byte is taken and no cycle stolen.
- The frame interrupt: raised at an event at `NesMmc3ApuLimit`. e lies before it, so none is raised early. The limit is the clock plus what is left to the step; both move together, so it stays the number it was.
- `WorkerIrq`: published again from the same flags.

The guest reads the APU at `$4015` and through `WorkerIrq` only, and every read, like every write, brings it to its own cycle first. The advance is cut at every access today, wherever the guest makes one; no code may depend on where. `ApuProduced` counts samples by cycle: the same sample numbers. The rest is the host's. The PPU is not touched, so the lines keep their work, and find less of it.

*It is not built in this step unless a record run still shows an underrun with the copy batch in.*

**What the name-table step showed about "What n turns must leave":**

- *N and Z* are the load's in a copy. In the six-byte fill, which has no load, the last instruction to set them is the step: they are the register's. That is the only difference for a fill with v below `$2000`; its value is A on every turn, it has no source to cross or run out of, and a turn is 9 or 10 cycles. It rides with the copy under the same rule, with INX, INY, DEX or DEY and BNE.
- *A counter up* leaves 255 - r turns behind the present one. The six forms have it already (the index as its own counter).
- *The dues* are asked themselves, not `NesNmiCapAt`, which is 514 cycles more careful and would leave 45 turns a frame to the dispatch.
- *PC's slot:* the bytes read lie up to six before and eight behind the address behind the STA. A loop with one of those outside the 8 KB slot is refused, even if the loop itself would fit.
- *The window's end the batch starts behind,* e(0), is not today's any more once a turn follows in the batch: it is passed like the others and asked like them.
- *What is asked at every write of a loop that is no batch* must be one byte: the one behind the store, which has to be a step.

## The copy batch as built

(2026-12-23; `unit/copybatch.n64`, entered from `nes_pattern_write`.) The six forms and the six-byte fill into patterns, by the argument above. Twenty-one checking runs - the nineteen of the last step and two images of new sections - are identical to their references in the guest digest, every shown picture, the final picture, the sound and every line of the grid digest, with 0 bad sections. The judge asked every condition again at 515,676 passed window ends of the copy batch and stopped none. In a control build with the bound for the frame interrupt broken it stopped the cartridge in the second guest frame (`WORKER 49`: with no interrupt possible that bound is the largest number there is, the broken one ran over it, and the batch passed the frame's end).

| Run | Runs | Turns | Ended by the last void end | the loop | page or wrap | v | Refused: not a form | few turns | source | no void end |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| the MMC1 game | 51 | 8,091 | 19 | 32 | 0 | 0 | 2,560 | 0 | 0 | 50 |
| the UxROM game | 1,633 | 7,530 | 6 | 1,627 | 0 | 0 | 28,953 | 426 | 0 | 50 |
| `make_copy_test.py --board 2` | 1,826 | 83,017 | 250 | 977 | 597 | 2 | 1,680 | 54 | 16 | 629 |
| `--board 1` | 1,829 | 83,015 | 252 | 978 | 597 | 2 | 1,680 | 51 | 16 | 631 |
| `--board 2 --more` | 307 | 33,065 | 72 | 189 | 45 | 1 | 4,442 | 13 | 0 | 159 |
| `--board 1 --more` | 308 | 33,053 | 72 | 189 | 46 | 1 | 4,442 | 15 | 0 | 168 |
| the decode images, boards 2, 1, 13 | 264-277 | ~33,300 | 39 | 224-237 | 1 | 0 | 60 | 6 | 0 | 138-141 |
| the upload images, boards 2, 1 | ~850 | ~42,000 | ~128 | ~718 | 2 | 2 | 640 | ~26 | 0 | ~258 |
| MMC3 images, the fill images, the CNROM and the reference game | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

The MMC1 game's runs are all of one form, `(zp),Y / INY / BNE`. The UxROM game's 28,953 are its own loop, not a form; what it has batched is fills. Every form was taken on both boards: by the copy images 467, 469, 91, 290, 90, 95 and 280 runs in the table's order (INi BNE; INi DEr BNE; BPL; INi CPi BNE; BCC; DEi BNE; BPL), and 44 fills. Never refused by the questions asked once: a stall, a stop, a frame waiting, an interrupt with I clear, a wait-loop rule. No run was cut by the end of the source's slot either; the loop or the page came first.

**New sections:** `make_copy_test.py --more` (19): the fills by all four steps at 15 phases, of 1 to 256 turns, with increment 32, out of the pattern tables; a compare behind the index; counters of 0, `$7F` and `$80` under BPL; the index wrapping at the first step; a page crossed downwards; the source leaving a slot downwards; the zero page as the source; loops on the first and the last bytes of a slot (refused); eight pages with the interrupt up; the interrupt due inside a fill; C, V and D across a copy. References from the code before this step:

| Board | Events | Grid digest |
|---|---:|---|
| 2, `--more` | 135,327 | 4C875DEE275FF969 |
| 1, `--more` | 135,346 | 2DF8AF2E7C573CF5 |

**The shipped cartridge**, cycles a write, the sleep left out, on the pictures used before (3-6 and 4-6):

| | MMC1 before | after | UxROM before | after |
|---|---:|---:|---:|---:|
| the guest's loop, call-out, window's end, bus, sync, the write | 575 | 50 | 834 | 594 |
| the copy batch | - | 21 | - | 87 |
| the byte, the flush | 87 | 80 | 94 | 92 |
| drain, show; the rest of the frame | 112 | 114 | 221 | 216 |
| **all in** | **774** | **265** | **1,148** | **990** |

**The record cartridge**, against the build before the name-table step:

| | MMC1 game | UxROM game |
|---|---|---|
| Upload frames, ms | 3-7: 18.0, 17.8, 17.7, 19.8, 30.0 to 15.9, 7.0, 7.3, 8.5 and no event | 5-8: 16.4, 13.6, 17.4, 13.8 to 15.4, 12.5, 15.9, 12.4 |
| Underruns | 0 to **0** (1 with the name-table step alone) | 0 to 0 |
| Frames over 16.64 ms | 6 to 1 (331: 19.6) | 7 to 5 |
| Worst frame, ms | 30.0 to 19.6 | 19.1 to 18.2 |
| Mean work, ms | 5.10 to 5.09 | 6.85 to 6.85 |

So the hand-on of the sound proposed above is not built. Six frames of the UxROM game with work of 13 to 15 ms are 0.3 to 1.2 ms longer than they were (3019, 3235, 3455, 3895, 4027, 4115); their neighbours took that long before. Not followed up: none is over the budget.

**The code behind the unit.** As first built the batch's 1.7 KB moved some 950 procedures behind the hot unit to other I-cache sets: ordinary frames cost 0.08 ms more in both games, and frames of the UxROM game that play a sample up to 3.8 ms (4015: 17.3 to 21.0). An alignment behind the batch puts the unit's end where it was, modulo 16 KB; it costs 16 KB of RDRAM. The checking builds do not have it, and their images are byte for byte the ones the runs above were made with.

## The window's end behind a single write, as built

(2026-12-23; `unit/passend.n64`.) Twenty-three checking runs - the twenty-one of the copy batch and two images of new sections - are identical to their references in the guest digest, every shown picture, the final picture, the sound and every line of the grid digest, with 0 bad sections. 110,342 ends were passed singly; the judge asked every condition again at each and stopped none. In a control build that took a due 100 cycles too near for far enough it stopped the cartridge with the number of that condition, 49.

| Run | Passed singly | Refused: not a 4-cycle store | an interrupt with I clear | the PPU's lines | the APU's due | the NMI's or the frame's due | a wait-loop rule |
|---|---:|---:|---:|---:|---:|---:|---:|
| the UxROM game | 29,184 | 0 | 0 | 146 | 0 | 99 | 0 |
| the MMC1 game | 2,560 | 0 | 0 | 13 | 4 | 33 | 0 |
| `make_copy_test.py --single`, boards 2, 1 | 31,956, 31,979 | 255 | 0 | 202, 181 | 60 | 185, 181 | 15 |
| `--more`, boards 2, 1 | 4,419, 4,421 | 0 | 0 | 59, 63 | 4 | 132, 137 | 0 |
| `make_copy_test.py`, boards 2, 1 | 1,717, 1,718 | 0 | 0 | 181, 174 | 21 | 460, 465 | 0 |
| the upload images, boards 2, 1 | 549 | 0 | 41 | 140 | 20 | 174, 172 | 0 |
| the decode images, boards 2, 1, 13 | 64 | 0 | 0 | 27-32 | 0 | 111-113 | 0 |
| MMC3 images, the fill images, the CNROM and the reference game | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

The UxROM game's own loop, 28,953 writes no batch takes, is in its first row. **New sections:** `make_copy_test.py --single` (15): STX and STY; stores of 5 and 6 cycles and the read-modify-write instructions on `$2007`; one write with the interrupt up, then 0-95 NOPs and CLI, PLP or RTI at both parities; a wait loop and a poll right behind a write; OAM DMA on either side of one; the loop that is no form with the interrupt due inside it, through a whole frame, and out of the pattern tables; two writes 100 to 157 cycles apart. References from the code before the copy batch: board 2, 128,847 events, 900DD945B790335D; board 1, 128,649, D109F4B85F130B17.

The UxROM game on the shipped cartridge, pictures 4-6, cycles a write without the sleep: 991 to **937**. The window's end 122 to 48, the new end 39, the bus and the call-out 96 to 81. Of the 937 the guest's own loop is now the largest part by far (304), then the rest of the frame (169), the look-up and the short fills of the copy batch (87) and the tile's flush (59). The MMC1 game, whose loop is a form, is unchanged. Record cartridge: no underrun in either game; the UxROM game's upload frames 5-8 from 15.4, 12.5, 15.9, 12.4 to 14.7, 11.9, 15.3, 11.9 ms and 654-661 at most 17.2; frames over 16.64 ms 5 before and after, of them one an upload (659: 17.2).

**The guard for the code behind the unit** (`cache_sets.py`, run by `build.py` for the shipped and the record cartridge). The invariant: the first code behind the hot unit lies 2,112 bytes past a multiple of 16 KB, and 23 procedures that an ordinary frame runs there begin on the I-cache sets they had when those frames were measured. The alignment in `unit/upload.n64` holds the first part by itself, whatever is in front of it; the second can be broken by a change of the code behind, of the compiler's order or of the library. A build that breaks it is refused with every procedure that moved, its set and the one it was measured on. Seen to refuse: a compile without the alignment.

*The 16 KB could be nothing at all.* The unit's front has an alignment of its own (`CpuRunPin`), and 15,556 bytes of it are empty in both cartridges. The copy batch and this end are 1,896 bytes and are entered and left by jumps; placed there they would move nothing behind the unit, and the padding could go. Done in the step after this one, below.

**Two times that had been called shifts, traced.** *The power-on picture, 3.1 ms longer:* the cartridge's boot loader reads the image, 16,384 bytes more since the padding, at 5.3 MB a second. Once, before the first guest frame. *Frames 3019, 3235, 3455, 3895, 4027 and 4115 of the UxROM game, 0.3 to 1.2 ms longer:* each writes patterns and waits until the RDP has drawn the picture before. In the older run the frame in front of five of them had been shown a field late (their period 37 ms, not 21), so the drawing had a start and the wait was 0.8 to 1.1 ms shorter. The late field comes about every 220 frames in both runs, at other frames (3055, 3275, 3495, 3935): the game's 60.1 frames against the display's 59.8. The sixth, 4027, and every one of the 220 frames of that kind were 0.19 ms longer in earnest: the test of the byte behind the store, at each write of a loop that is no form. Passing the end behind those writes gives back 0.07 of it.

## The code in front of the unit, and the 16 KB back

(2026-12-23; `unit/front.n64`.) Places only: no instruction of the path changed but the addresses in it. The copy batch, the end passed behind a single write and the question for the board (`unit/board_ask.n64`) lie in the space `CpuRunPin` leaves in front of `cpurun`. The alignment behind the unit stays, to the same 2,112 bytes past 16 KB, and fills 16 bytes instead of 16,332. The shipped image is 401,552 to 385,168 bytes, the record cartridge's 418,208 to 401,824.

**What else runs on the new sets** (from the shipped cartridge's profiles, upload pictures of both games). Sets 225 on, the end and the board's question: nothing of an upload. Sets 426-478, the copy batch: `ppu_begin_row` once every 16 lines, the RSP queue once a job, the APU's hand-over - 0.07 lines shared a write in either game. On sets 67-119, behind the unit, the batch had shared 0.21 lines a write in the MMC1 game and 0.97 in the UxROM game, whose loop is no form, with that loop's opcode slots.

**The guard** (`cache_sets.py`). The invariant for the code behind is as it was: 2,112 bytes past 16 KB, and the 23 procedures on their measured sets. New: the alignment may fill 256 bytes at most, so a unit that outgrows the offset is refused and not sent 16 KB further; and the batch's own lines are held against the write path's. Three pairs are excepted by name (`APART`): `u_ppucut`, `u_ppuregwrite` and `nes_ppu_write_data` run for a write that is synced, the batch is asked by one that is not. Seen to refuse: the layout of the step before, by its 16,332 bytes. The checking builds are still not held to the 23 sets.

**The same machine:** the CNROM, the UxROM, the MMC1 and the reference game and one copy image for each of boards 1, 2 and 4 - guest digest, every shown picture, the final picture, the sound and every line of the grid digest identical, every batch and refusal count as in the build before, the judge silent. The reference core builds; the demo cartridge is byte for byte the same. Hot spans as before: shipped 16,352 bytes (32 to spare), record 16,304 (80).

| Shipped cartridge | MMC1 before | after | UxROM before | after |
|---|---:|---:|---:|---:|
| Cycles a pattern write, the sleep left out | 265 | **262** | 937 | **880** |
| of them the copy batch | 21 | 18 | 87 | 57 |
| of them the guest's loop | 14 | 14 | 304 | 275 |
| Ordinary pictures from the 30th, mean ms (9 and 243 of them) | 2.953 | 2.946 | 4.886 | 4.885 |
| The power-on picture, ms | 162.0 | 158.9 | 162.0 | 158.9 |

Pictures more than 0.25 ms longer: the one after the power-on picture (0.28 and 0.24 of 488 and 278 ms), and two groups in which the same work falls on other pictures (UxROM 10-14: 27.49 ms in all before, 27.51 after; 166-167 now, 206-207 before; MMC1 10-11 now, 27-28 before).

Record cartridge, the MMC1 game: no underrun, one frame over 16.64 ms (331: 19.6 to 19.4), mean work 5.09 and 5.09 ms, upload frames 3-6 from 15.9, 7.0, 7.3, 8.5 to 15.1, 7.0, 7.3, 8.5. The UxROM game, 4,140 guest frames: no underrun, five frames over 16.64 ms as before (659, 3999, 4007, 4011, 4015: 17.2, 16.9, 18.1, 18.2, 17.3 to 17.0, 16.8, 18.0, 18.1, 17.3), mean work 6.84 and 6.84 ms (6.842, 6.835), upload frames 5-8 from 14.7, 11.9, 15.3, 11.9 to 14.4, 11.3, 14.7, 11.4. Four frames are 0.9 to 1.6 ms longer (3055, 3275, 3495, 3935: at most 15.3) and five 0.9 to 1.2 ms shorter (3019, 3235, 3455, 3895, 4115): the field shown late, at other frames again.

*This one record run was made on the N64 emulator's serial RSP path.* Its threaded path, which every other run here used, stops on this cartridge at field 2,378 of 4,200, twice at the same instruction: a fault of the emulator, under repair. To guest frame 2,280, where the stopped run's record ends, the two records are the same word for word in every second's entry, every event and every picture hash. The figures of the full run stand to be confirmed by a threaded run once the emulator is repaired.

## What the upload steps left open

**Refusals that never fired.** The copy batch's questions asked once a run: a stall, a stop, a frame waiting, an interrupt with I clear, a wait-loop rule. The end behind a single write: a stall, a stop, a frame waiting (I clear and the wait-loop rule have fired in the test images). A name-table write with the interrupt pending and I clear. No copy was ever ended by its source's slot. Of the judge's numbers only 42 and 49 have been seen to fire in a control build.

**Not exact, and not changed here.** A write that lands before dot 256 of a held-back line still shows on that line. A frame interrupt pending at a CLI is taken up to ~128 cycles late, where the 6502 takes one instruction. The PPU's bus latch does not decay.

**Not taken by a batch, or still synced.** MMC1's fills where condition C holds: the fill batch asks for a module whose notice is a plain return, and the armed store is MMC3's only. Loops over the first or last bytes of a slot, code in RAM, sources at `$6000`-`$7FFF`, CPX or CPY with the zero page, DEC counters in the zero page, a step before the load or the store. The UxROM game's own loop, by decision. MMC3 and its variants, MMC2, MMC5, board 68, the boards with an interrupt that counts CPU cycles, PAL, NMI on, a sample playing, rendering on (in vblank too). Stores other than the 4-cycle absolute ones, name-table writes whose window end is kept and the copy batch's last store go to the scheduler's end as before.

**Argued, not built.** Handing the sound on where a window's end is passed or kept: neither game's record has an underrun.

**What is left over the budget.** The drain at line 240 in the frame that turns rendering on (UxROM 14, 666, 2332, 2987: up to 8.6 ms of work). The wait for the picture before in frames that animate patterns (3999-4015: up to 18.1 ms). The guest's own loop instructions, 275 cycles a write in the UxROM game.

**Room.** 32 bytes of the hot span in the shipped cartridge, 80 in the record cartridge. In front of the unit some 13.6 KB, in pieces.
