# NES Emulator for Nintendo 64

## What it is

The NES Emulator is a Nintendo 64 cartridge program that plays NES games on a real Nintendo 64. You keep your own `.nes` game files on the SD card of a SummerCart64. The emulator lists them, and the game you pick runs on the N64 at full speed with its picture and sound.

It is built with **LibPureMetal64** and **PureMetal Forge**. PureMetal Forge is on the **Microsoft Store**.

The emulator contains no games. Use game files you have the right to play.

## What you need

- A Nintendo 64 (NTSC or PAL) and a controller.
- A **SummerCart64** flash cartridge with its SD card, formatted **FAT32**.
- The file `NES Emulator.z64`.
- Your NES games as `.nes` files (iNES or NES 2.0), or `.zip` files holding one game each.
- An **Expansion Pak** only for a few large games. The menu names a game that needs one when you open it.

## Setting up the SD card

1. Copy `NES Emulator.z64` to the SD card, beside your other N64 games.
2. Make a folder named `NES` at the top of the card.
3. Put your games in any folder inside `NES`, for example `NES/USA` or `NES/Japan`. Every folder directly in `NES` is read, except `NES/SAVES`.
4. If any of your games save with a battery, make their save files once on a PC (see **Battery saves**).

| On the SD card | What goes there |
|---|---|
| `NES Emulator.z64` | The emulator itself, started from the flash cartridge's menu |
| `NES/<any folder>/` | Your games: `.nes` files, or `.zip` files with one `.nes` game in each |
| `NES/SAVES/` | The battery save files, one for each game that saves |
| `NES/NESMENU.SET` | The menu's settings; the emulator makes it |

## Starting

Start `NES Emulator.z64` from the SummerCart64 menu.

At power-on and after the reset button, the **PureMetal logo** plays first:
- It flies in spinning, slams into the centre, then turns once, slowly.
- The words "Built with LibPureMetal64 and PureMetal Forge" and "PureMetal Forge is on the Microsoft Store" come up under it.
- It lasts about 18 seconds. **Press any button to skip it.**

It does not play when you come back from a game with L + R.

![The start logo](start-logo.png)

The menu then opens. After a reset, it opens on the game you played last.

## The menu

The menu has four pages, named along the top: **GAMES**, **FIND**, **SETTINGS** and **HELP**. Press **L** or **R** to move to the page on the left or the right. The row at the bottom of the screen always says which buttons do what on the page you are on.

### GAMES

Every game on the card, sorted by title.

| Button | What it does |
|---|---|
| Control Stick up / down | Scroll; push further to scroll faster |
| D-Pad up / down | One game at a time; hold to speed up |
| D-Pad left / right | A page of games at a time |
| C-Left / C-Right | Jump to the previous or next first letter |
| A | Play the game |
| Z | Open FIND |
| B | Show all games again after a FIND |
| START | Open SETTINGS |

### FIND

A letter pad for narrowing the list. Each letter you type keeps only the titles that have a word starting with what you typed. Letters that no title goes on with are dimmed.

| Button | What it does |
|---|---|
| D-Pad | Move on the letter pad; hold to keep moving |
| A | Type the letter |
| B | Delete the last letter |
| Z or START | Done: back to GAMES with the list narrowed |

### SETTINGS

| Setting | What it does |
|---|---|
| Region and revision tags | Shows or hides the tags after the titles, such as (U) or (PRG 1) |
| Expansion audio | Turns on or off the extra sound channels that some cartridges carry |

Press **up** or **down** to choose, **A** to change, and **B** or **START** to go back. The settings are kept on the SD card.

### HELP

A short reminder of where the games go and how the menu works. It also opens by itself when the card has no games, and says why (no card, no `NES` folder, no games).

## Playing

| NES controller | N64 controller |
|---|---|
| D-Pad | D-Pad or Control Stick |
| A | A |
| B | B |
| START | START |
| SELECT | Z |
| Player 1 / Player 2 | Controller 1 / Controller 2 |

The NES picture is shown in the middle of the screen. The black borders are where a TV's edges hid the NES picture.

**To go back to the menu**, hold **L + R** for half a second. The game's left border says so: HOLD L+R MENU. The reset button also goes back to the menu, after the start logo.

## Battery saves

Games that saved on a battery in their cartridge (role-playing games, for example) save to a file of their own in `NES/SAVES` on the SD card. The file has to be there before the game is played. The library cannot make it on the console.

Make the save files once on a PC, with the NES emulator's source (Python 3). Point it at the folder that holds your `.nes` files (unzip zipped games first) and at the card's `NES/SAVES` folder:

```
python n64/library.py saves "C:\My NES games" "E:\NES\SAVES"
```

- It makes an empty save file for each game that saves.
- Existing save files are never changed, so it is safe to run it again when you add games.
- Each file is named by the game's fingerprint, so a game finds its own save wherever its file is on the card.
- Most saves are 32 KB. MMC5 games use 128 KB.

When you save in the game, the SummerCart64 writes the save back to the SD card. If the menu says "Save still writing. Try again.", wait a moment before starting another game.

## Zip files

A `.zip` file holding one `.nes` game is played as it is. When you open it, the console unpacks it into memory and checks it against the zip's own checksum. Normal (stored or deflated) zip files work. Encrypted and Zip64 files do not.

## Supported games

The emulator plays NTSC NES games on these boards (iNES mapper numbers):

| Mapper | Board |
|---|---|
| 0 | NROM |
| 1 | MMC1 (SxROM) |
| 2 | UxROM |
| 3 | CNROM |
| 4 | MMC3 (TxROM) |
| 5 | MMC5 (ExROM) |
| 7 | AxROM |
| 8 | FFE F3xxx |
| 9 | MMC2 (PxROM) |
| 11 | Color Dreams |
| 13 | CPROM |
| 34 | BNROM / NINA-001 |
| 41 | Caltron 6-in-1 |
| 47 | NES-QJ (MMC3 multicart) |
| 64 | Tengen RAMBO-1 |
| 65 | Irem H3001 |
| 66 | GxROM / MxROM |
| 67 | Sunsoft-3 |
| 68 | Sunsoft-4 |
| 69 | Sunsoft FME-7 / 5B |
| 71 | Camerica / Codemasters |
| 73 | Konami VRC3 |
| 79 | NINA-03 / NINA-06 |
| 105 | NES-EVENT |
| 113 | NINA-03 / NINA-06 multicart |
| 118 | TxSROM |
| 119 | TQROM |
| 144 | Death Race |
| 228 | Action 52 |
| 232 | Camerica Quattro |

A game on any other board is refused with "This mapper or ROM format is unsupported." So are PAL-only games and NES files whose header asks for something the board cannot do.

## Messages

| The menu says | What to do |
|---|---|
| Insert a FAT32 SummerCart64 SD card. | Put the SD card in the SummerCart64; format it FAT32 |
| The NES folder is missing. | Make a folder named `NES` at the top of the card |
| No game folders in NES. / No games in the folders under NES. | Put your games in a folder inside `NES` |
| This mapper or ROM format is unsupported. | The game's board is not one of the supported ones |
| *Title* needs the Expansion Pak. | Fit an Expansion Pak to play this large game |
| Battery save file is missing. | Make the save files on a PC (see **Battery saves**) |
| Save still writing. Try again. | Wait a moment, then open the game again |
| The zip file is too large. / Game file is truncated. | Use another copy of the game file |
| Game file could not be opened. / could not be read. | Check the SD card in a PC |

A red screen that says **MEANT FOR HARDWARE ONLY** means the cartridge was started on something other than a Nintendo 64. The emulator runs on a Nintendo 64 (and the VR4300 RSP Studio emulator) only.

## About

NES Emulator for Nintendo 64, built with **LibPureMetal64** and **PureMetal Forge**.

PureMetal Forge, the compiler it is written in, is on the **Microsoft Store**.

The PureMetal logo is set in the Orbitron typeface (SIL Open Font License); the menu is set in Lato (SIL Open Font License).
