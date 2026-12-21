<p align="center"><img src="docs/images/icon-256.png" width="128" alt="Retro Launcher icon"></p>

# Retro Launcher

A full-screen front end that boots retro machines, each straight into its
own game selector. Every machine is a small TOML file, a *system descriptor*,
so adding one needs no code (see [Writing a system descriptor](#writing-a-system-descriptor)).
These come with it:

| Machine | Emulator | Boots into (default) | Plain boot |
|---|---|---|---|
| Classic Amiga (68k, AmigaOS 3.x) | FS-UAE (AmiKit) | `DH2:Dev/launcher`, the GadTools game launcher | Workbench |
| AmigaOS 4.1 (PowerPC) | QEMU `sam460ex` | `DH1:launcher`, the same launcher built for OS4 | Workbench |
| Atari ST / STE / Falcon | Hatari | `C:\LAUNCHER.PRG`, the ST launcher | the GEM desktop |
| 3DO | Opera core, via `tdo` | the Arcade disc (every game) | one game disc |
| ZX Spectrum | ZEsarUX, via spectrum_dev's `zx` | the arcade SD card: NextZXOS and a menu of every game | 48K BASIC |
| Atari 8-bit | Atari800, via a8dev's `a8` | the arcade disk's menu, on a 130XE | a 130XE, no cartridge |
| Commodore 64 | VICE x64sc core, via c64_dev's `c64` | arcade disk 1's menu | the BASIC prompt |
| Atari Lynx | Handy, via lynxdev's `lynx` | the arcade menu (in a terminal window), each game in a window | the emulator, no cartridge |

It runs on macOS, Linux and Windows (Python 3.9+ and pygame-ce), and can be
driven with a keyboard, a mouse or a gamepad.

![The main menu](docs/images/menu-amiga68k.png)

## What it does

* **One screen for every machine.** Each machine has a card that shows
  screenshots from its games, what it will boot into, and whether its
  emulator is running.
* **Boots into the game selector by default.** Press B on a card to switch
  that machine to a plain desktop boot instead. Shift+Enter does the other
  boot mode once.
* **Knows what's already running.** The launcher spots an emulator even if
  you started it yourself. Pressing Enter on a running machine brings its
  window to the front instead of starting a second copy.
* **Stays out of the way.** While you play, the menu waits in the background,
  or hides if you prefer. It comes back to the front when the emulator quits.
* **Everything can be changed.** The settings screen (C) covers paths,
  commands, the steps run before each boot, fullscreen and labels. All of it
  is saved to one TOML file that you can also edit by hand.
* **Logs every launch.** L shows the output of the last launch. The settings
  screen can preview the exact commands a launch will run.
* **Power Engineer mode.** P adds each machine's developer workbench to the
  menu: the AmigaDevBench web UIs and MCP endpoints, the FS-UAE debugger,
  the QEMU monitor, Hatari's debugger GUI and agent, the 3DO DevBench, and
  the Spectrum, Atari 8-bit, C64 and Lynx DevBenches with their arcades and
  MCP endpoints. O (or a click) opens one, starting it first if it's down.
  V lists every system descriptor, where it came from and what's wrong
  with it.
* **Pluggable.** A project that has a `retro-launcher.toml` at its root,
  in the projects folder, adds its machine to the menu by itself.

## Quick start

```sh
git clone https://github.com/geekychris/retro-launcher.git
cd retro-launcher
./run.sh                    # macOS / Linux: makes .venv and installs pygame-ce on the first run
run.bat                     # Windows
```

Then press **C** and point the paths at your emulators. Each path shows ✓ when
it exists and ✗ when it doesn't. The defaults assume the sister projects
below are checked out side by side in `~/code/claude_world`. Change
**General → Projects folder** (or set `RETRO_PROJECTS`) if yours are
somewhere else.

```sh
./run.sh --windowed         # in a window this time
./run.sh --launch 3do       # boot a machine as soon as the menu opens
./run.sh --print amigaos4   # print the commands a launch would run (add --plain for the other mode)
./run.sh --systems          # every machine: where its descriptor came from, the commands it resolves to
./build-app.sh              # a stand-alone app: dist/Retro Launcher.app (macOS) or dist/retro-launcher/
```

Each machine's development environment also has a start-here script in
`bin/`: `devbench-amigaos4` (and `-amiga68k`, `-atari`, `-3do`, `-spectrum`,
`-a8`, `-c64`, `-lynx`) checks every
part is installed, starts the emulator and its devbench, and lists the
addresses to connect to. `retro-start-all` and `retro-stop-all` do every
machine. See [Start-here scripts](docs/start-here.md).

## Bringing every machine up to date

One command pulls every repository the machines use and builds whatever is
missing:

```sh
bin/retro-update-all --dry-run      # what it would pull and build; changes nothing
bin/retro-update-all                # pull, then build only what is missing
bin/retro-update-all --force --only a8,lynx   # rebuild these two whatever their state
retro update --install-app          # the same; also reinstall the Mac app if the launcher moved
```

The repositories come from the system descriptors (every path a machine names,
walked up to its git checkout inside the projects folder), so a new descriptor
is picked up on its own. A repository is pulled (`git pull --ff-only` and its
submodules) only when it is on its default branch with no uncommitted changes
and hasn't diverged; otherwise it is left exactly as it is, the reason is
printed, and its machine is built from what is checked out. Nothing is ever
stashed, reset or switched. Each build logs to
`<settings folder>/logs/<machine>-update.log`, a failed build doesn't stop the
others, and the run ends with a table (machine, repositories, pull, build,
time) and exit status 1 if anything failed. Details in
[Start-here scripts](docs/start-here.md#bringing-everything-up-to-date).

## Controls

| Key | Mouse | Gamepad | Does |
|---|---|---|---|
| ← → (A/D, Tab), 1–9 | wheel, click a card | d-pad / left stick | choose a machine |
| Enter / Space | click the selected card | A | launch it, or switch to it when it's running |
| Shift+Enter | | | launch it in the other boot mode, this time only |
| B | click the boot line | X | toggle game selector ↔ plain boot (saved); on a NOT BUILT card, build it |
| Shift+B | | | rebuild the machine's games / emulator (its `build_command`) |
| S, then S again | | B | stop the emulator (also one started elsewhere) |
| L | | Y | the last launch's log |
| C | | Start | settings |
| F | | | launcher fullscreen on/off |
| P | | | Power Engineer mode on/off |
| O | click a workbench row | | open the machine's workbench (starting it if it's down) |
| V | | | Power Engineer mode: the Systems view (every descriptor, its source, problems) |
| Esc / Q | | | quit (emulators keep running) |

## Documentation

| Guide | What's in it |
|---|---|
| [User guide](docs/user-guide.md) | The menu, statuses, boot modes, switching to a running machine, the settings screen |
| [Configuration](docs/configuration.md) | `config.toml`: every setting, command templates, adding your own machine |
| [ADR 0001: system descriptors](docs/adr/0001-system-descriptors.md) | Why machines are TOML descriptors, where they're found, how they override each other |
| [The machines](docs/machines.md) | What each machine boots, how the selector boot is chosen, one-time setup, fullscreen |
| [How it works](docs/how-it-works.md) | Modules, the launch lifecycle, process detection, window switching on each OS |
| [Start-here scripts](docs/start-here.md) | `devbench-<machine>`: check, start and connect to one machine's devbench; `retro-start-all`, `retro-stop-all`; `retro-update-all` pulls and builds everything |
| [Building and packaging](docs/building.md) | Running from source, stand-alone apps, the icon and doc screenshots |
| [Troubleshooting](docs/troubleshooting.md) | MISSING and FAILED cards, windows that don't come forward, per-OS notes |

## Screenshots

| | |
|---|---|
| ![AmigaOS 4 selected](docs/images/menu-amigaos4.png) | ![Atari selected](docs/images/menu-atari.png) |
| Each card cross-fades through screenshots of that machine's games | The footer follows the selection; a running machine's Enter switches to it |
| ![Plain boot](docs/images/menu-plain-boot.png) | ![Settings](docs/images/settings-amigaos4.png) |
| B switches a machine to a plain boot | Settings: every path shows what it expands to, with ✓ or ✗ |
| ![Power Engineer mode](docs/images/engineer-amigaos4.png) | ![The Atari's workbench](docs/images/engineer-atari.png) |
| Power Engineer mode (P): every machine's workbench state, and the selected one's tools | Click a row to open, copy or run it; O opens the first |
| ![The OS4 game launcher](docs/images/machine-amigaos4-launcher.png) | ![The Atari ST launcher](docs/images/machine-atari-launcher.png) |
| The game selector inside AmigaOS 4.1 | The game selector inside the Atari ST |

## Sister projects

The machines, their game selectors and the games come from these
repositories:

* [amiga_mcp](https://github.com/geekychris/amiga_mcp): the Amiga
  cross-development setup and the OS4 QEMU start script. Its
  [amiga_games](https://github.com/geekychris/amiga_games) submodule has the
  Amiga game launcher for 68k and OS4.
* [atari_st_games](https://github.com/geekychris/atari_st_games): the Atari
  games, the ST launcher and `make_drive.py`, which builds and boots its
  drive.
* [hatari](https://github.com/geekychris/hatari) (checked out as
  `hatari_augmented`): Hatari with an agent API.
* [3do-dev](https://github.com/geekychris/3do-dev) (checked out as
  `3do_dev`): the 3DO toolchain, the `tdo` runner and the Arcade disc.
* [spectrum-dev](https://github.com/geekychris/spectrum-dev) (checked out
  as `spectrum_dev`), [a8dev](https://github.com/geekychris/a8dev),
  [c64_dev](https://github.com/geekychris/c64_dev) and
  [lynxdev](https://github.com/geekychris/lynxdev): the ZX Spectrum,
  Atari 8-bit, C64 and Lynx kits, each with its emulator, DevBench, MCP
  server, games and arcade. Each has its own `retro-launcher.toml`.

None of them is needed to run the launcher itself. Any emulator can be put
behind a card; see below.

## Writing a system descriptor

Each machine on the menu is a TOML file. The launcher reads them from three
places, and a later one overrides an earlier one with the same key:

1. **built in**: `retro_launcher/systems/*.toml`, shipped inside the app;
2. **yours**: `~/.config/retro-launcher/systems/*.toml` (on every OS;
   `RETRO_SYSTEMS_DIR` changes it);
3. **a project's**: `retro-launcher.toml` at the root of any project in the
   projects folder (General → Projects folder, default `~/code/claude_world`).

An override is merged into what came before: tables key by key, other values
whole. So `~/.config/retro-launcher/systems/3do.toml` holding only
`[paths]` `scale = "2"` changes that one setting. Your `config.toml` (the
settings screen) still has the last word, and it keeps only what you changed,
so a descriptor that changes later still takes effect.

A descriptor has the fields of a `[platforms.KEY]` table
([Configuration](docs/configuration.md#platformskey)), plus `key` (default:
the file's name, or the project folder's) and `order` (its place on the menu,
lowest first; the built-ins use 10–80). The C64's, from
[c64_dev](https://github.com/geekychris/c64_dev/blob/main/retro-launcher.toml):

```toml
key = "c64"
order = 70
title = "Commodore 64"
subtitle = "6510  ·  VICE x64sc core  ·  c64dev"
accent = "#7c8cff"
selector_label = "Arcade disk 1 menu ({disk})"
plain_label = "BASIC prompt"
cwd = "{root}"
selector_command = "{c64} run --disk {disk}"     # boot into the game selector
plain_command = "{c64} run"                      # the plain machine
process_match = "-m c64dev.cli run"              # text in a running emulator's command line

[paths]                    # {name} in any command; ✓/✗ on the card and the settings screen
root = "{here}"            # {here}: the folder holding this file
c64 = "{root}/c64"
core = "{root}/emulator/build/vice_x64sc_libretro.dylib"
disk = "{root}/build/arcade/c64dev-arcade-1.d64"

[workbench]                # Power Engineer mode
url = "http://127.0.0.1:3664/"                   # up when this answers
start = "{c64} devbench --port 3664"             # how to bring it up
match = "-m c64dev.cli devbench"                 # the running devbench, for bin/retro's stop
links = [
    "DevBench web UI|open|http://127.0.0.1:3664/",
    "MCP endpoint for Claude (HTTP)|copy|http://127.0.0.1:3664/mcp",
]
```

Required: `title`, `process_match`, and `selector_command` or
`plain_command`.

**Building what's missing.** A descriptor can say how to build its game
selector and emulator, so a fresh checkout shows **NOT BUILT — press B to
build** instead of failing when it is launched:

```toml
build_command = ["{root}/scripts/build-emulator.sh", "{c64} arcade"]  # one command, or a list run in order
build_cwd = "{root}"                                                 # optional; default: cwd
build_paths = ["core", "disk"]       # the [paths] the build makes; one missing = NOT BUILT
```

B (or Enter, which then launches once the build succeeds) runs it with the
log's last line and a progress bar on the card; L shows the whole log
(`logs/<key>-build.log`), Shift+B rebuilds any time, and
`./run.sh --build KEY` (or `bin/retro build KEY`) runs it in a terminal.
Builds get your login shell's `PATH`, so Homebrew, Docker and cmake are found
when the app is started from the Finder. Every built-in machine has one; see
[Configuration](docs/configuration.md#building-whats-missing). Two value forms help a descriptor travel between machines:
`{ mac = "...", windows = "...", linux = "...", default = "..." }` picks by OS,
and `{ which = ["fs-uae", "~/.amiga-devbench/fs-uae", "/opt/homebrew/bin/fs-uae"] }`
is the first candidate that exists, else the program found on `PATH`. A file
can also hold several machines, as `[systems.KEY]` tables.

Card art comes from `artwork` (a folder of PNG/JPG; `{here}` and the paths
work in it), else the built-in `assets/<key>/`, else a title card is drawn in
the machine's accent colour.

A descriptor that doesn't parse, has a field of the wrong type or misses a
required one is skipped and reported, never fatal: in the Systems view (P,
then V) and by `./run.sh --systems`, which also prints the commands every
machine resolves to, the paths that don't exist and the machines that aren't built. Unknown fields are
warnings. `bin/retro` drives every described machine too (`retro machines`,
`retro here c64 devbench`, `retro down c64`). The design is in
[ADR 0001](docs/adr/0001-system-descriptors.md).

## License

MIT. See [LICENSE](LICENSE).
