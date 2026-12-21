# User guide

* [The main menu](#the-main-menu)
* [Statuses](#statuses)
* [Launching a machine](#launching-a-machine)
* [Boot modes: game selector or plain](#boot-modes-game-selector-or-plain)
* [Switching to a running machine](#switching-to-a-running-machine)
* [While you play](#while-you-play)
* [Stopping an emulator](#stopping-an-emulator)
* [Logs](#logs)
* [The settings screen](#the-settings-screen)
* [Controls reference](#controls-reference)

## The main menu

![The main menu, Classic Amiga selected](images/menu-amiga68k.png)

The menu has one card per machine. The selected card is raised and outlined
in its accent colour. Behind the cards, a blurred copy of its current
screenshot fills the background. The screenshots cross-fade every few
seconds.

Each card shows:

1. **Screenshots** from that machine's games.
2. **The title**, and a subtitle with the CPU, operating system and emulator.
3. **The boot line** (▶): what the machine will boot into next time, either
   its game selector or a plain desktop. Click it to switch modes.
4. **The status pill** (see below).

The clock is at the top right. The footer lists the keys, and every footer
button can be clicked.

| | |
|---|---|
| ![AmigaOS 4](images/menu-amigaos4.png) | ![Atari](images/menu-atari.png) |
| ![3DO](images/menu-3do.png) | ![Stop confirmation](images/menu-stop-confirm.png) |

## Statuses

| Pill | Meaning |
|---|---|
| **READY** | Nothing is running and every path the machine needs exists |
| **RUNNING 3:12** | This launcher started the emulator; the time is how long it has run |
| **RUNNING (started elsewhere)** | A matching emulator process is running that this launcher didn't start: from a terminal, a script or an earlier launcher |
| **STARTING** / **PREPARING: …** | The steps before the boot are running (e.g. writing the boot flag); the pill names the program running |
| **FAILED: …** | The last launch failed or the emulator exited with an error. Press L for the log |
| **NOT BUILT (name, …) — PRESS B TO BUILD** | The machine's games or emulator haven't been built in its project yet (the `build_paths` named don't exist). The artwork says NOT BUILT too. B builds it; Enter builds it and then launches |
| **BUILDING 1:05 …** | Its build is running; the pill and the artwork show the last line of the build log, with a progress bar. L shows the log, S stops the build |
| **BUILD FAILED: …** | The build exited with an error. L shows its log; B tries again |
| **MISSING: name, …** | These paths from the machine's settings don't exist. Press C to fix them |

The running status comes from a process watcher that checks every two
seconds. See [How it works](how-it-works.md#detecting-running-emulators).

## Launching a machine

Select a card and press **Enter**, click the selected card, or press **A** on
a gamepad. Double-clicking any card launches it too.

The launcher then:

1. runs the machine's **prepare steps** for the chosen boot mode, in order
   (for the Amigas, this sets or clears the flag that decides whether the
   game selector starts);
2. starts the emulator, with its output going to the machine's log;
3. once the emulator has been up for a moment, brings its window to the
   front and leaves the menu behind it.

A toast at the top says what is starting. If a prepare step fails, the
emulator isn't started and the card shows FAILED.

`./run.sh --launch KEY` does the same as soon as the menu opens. So does
**General → Autostart machine** in the settings.

## Boot modes: game selector or plain

![A plain boot selected for the Atari](images/menu-plain-boot.png)

By default every machine boots straight into its own game selector, the menu
that runs inside the emulator. **B** (or clicking the boot line, or **X** on
a gamepad) switches the selected machine to a plain boot: Workbench, the GEM
desktop or a single 3DO game. Press B again to switch back. The choice is
saved.

**Shift+Enter** launches in the other mode once, without changing the saved
choice.

The setting behind this has three values per machine: `default` (follow
**General → Boot into game selectors**), `on` and `off`. B sets whichever
value gives the mode you asked for.

How each machine is told which way to boot is described in
[The machines](machines.md).

## Switching to a running machine

When a card says RUNNING, **Enter**, a click or **A** brings that emulator's
window to the front. The footer's first button then reads **Switch to it**.
This works for emulators the launcher didn't start too.

The launcher finds the emulator's processes: the ones the watcher matched,
plus everything started under the launch it made, since a start script's
emulator runs as a child. It then asks the operating system to activate the
first one that has a window. See
[How it works](how-it-works.md#bringing-a-window-to-the-front).

## While you play

**General → While playing** decides what the menu does once an emulator
is in front:

* **background** (default): the menu stays open, full screen, behind the
  emulator's window. It redraws gently (10 frames a second) while it doesn't
  have focus. Click it at any time to come back.
* **hide**: the menu disappears completely.

Either way, when the emulator quits, the menu comes back to the front by
itself.

## Stopping an emulator

Press **S** on a running card. The first press asks for confirmation in a
toast, since unsaved work in the emulator is lost. A second **S** stops it.
Emulators the launcher started are stopped with their whole process group
(SIGTERM, then SIGKILL after four seconds). Emulators started elsewhere are
sent SIGTERM (`taskkill` on Windows).

**General → Stop others on launch** stops every emulator this launcher
started before it starts another one.

Quitting the launcher (Esc or Q) leaves the emulators running.

## Logs

![The 3DO's log](images/menu-log.png)

Every launch writes its prepare steps, the command lines and the emulator's
output to a log per machine:

* macOS: `~/Library/Application Support/RetroLauncher/logs/<machine>.log`
* Linux: `~/.config/retro-launcher/logs/<machine>.log`
* Windows: `%APPDATA%\RetroLauncher\logs\<machine>.log`

**L** shows the last 40 lines. Any key closes it. When a build ran more
recently than a launch (or is running), L shows the build's log instead,
`<machine>-build.log` in the same folder.

## Building a machine

Every machine's descriptor can say how to build what its game selector needs
(`build_command`, see [Configuration](configuration.md#building-whats-missing)):
the Atari ST's games drive, the 3DO's Arcade disc and emulator core, the
Atari 8-bit's emulator and arcade disk, and so on. When that hasn't been done
in the project's checkout, the card says **NOT BUILT** instead of failing at
launch:

* **B** builds it; **Enter** builds it and launches when the build succeeds.
* While it builds, the card shows **BUILDING** with the time, the last line of
  the build's output and a progress bar. **L** shows the log; **S** stops it.
* **Shift+B** rebuilds a machine whatever its state (it must not be running),
  for example after pulling new games. The AmigaOS 4 launcher lives inside the
  dev hard file, where the card can't see it, so Shift+B is how to rebuild it.
* From a terminal: `./run.sh --build atari`, or `bin/retro build atari`.

## Power Engineer mode

![Power Engineer mode on the Atari ST](images/engineer-atari.png)

Press **P** to switch the menu into Power Engineer mode, and **P** again to
go back to the player's menu. The choice is saved. Each card then shows
whether that machine's developer workbench is up (**WORKBENCH UP**, **OFF**
or **STARTING**). Under the cards, a panel lists the selected machine's tools:

| Machine | Workbench |
|---|---|
| Classic Amiga | The AmigaDevBench web UI and its MCP endpoint (`localhost:3001`), and the patched FS-UAE's debugger page (`localhost:8765`) |
| AmigaOS 4.1 | The AmigaDevBench web UI and MCP endpoint (`localhost:3000`), and the QEMU monitor (`nc 127.0.0.1 2348`) |
| Atari ST | Hatari's debugger GUI (`tools/agent/hatari_gui.py`) and the Hatari agent API (`localhost:7777`) |
| 3DO | The 3DO DevBench web UI (`localhost:3330`) and its MCP server (`tdo mcp`) |
| ZX Spectrum | The DevBench web UI and its arcade (`127.0.0.1:3580`), MCP over HTTP (`/mcp`) and stdio (`zxdev-mcp`) |
| Atari 8-bit | The same for a8dev (`127.0.0.1:3680`, `a8dev-mcp`) |
| Commodore 64 | The same for c64_dev (`127.0.0.1:3664`, `c64dev-mcp`) |
| Atari Lynx | The same for lynxdev (`127.0.0.1:3690`, `lynxdev-mcp`) |

Each row is tagged with what clicking it does: **OPEN** opens it in your
browser, **COPY** puts it on the clipboard (for an MCP address or a shell
command), and **RUN** starts it. A green dot means that address answers. **O**
does the first row, the machine's main workbench.

If the workbench isn't running, O (or a click) starts it first and opens it
once it answers: an Amiga devbench comes up with its emulator
(`amiga_mcp/scripts/start.sh 68k` or `os4`), the 3DO DevBench with
`tdo devbench`, and the Atari's agent with the machine itself. The card says
**WORKBENCH STARTING** until then, and **L** shows the workbench's log below
the machine's. What each machine lists, and how it starts, is in its
`[workbench]` settings (see [Configuration](configuration.md#platformskeyworkbench)).

**V** opens the **Systems view**: every system descriptor the launcher found
(built in, yours in `~/.config/retro-launcher/systems/`, and each project's
`retro-launcher.toml`), which files each machine came from, the paths that
don't exist, and any descriptor that was skipped as broken, with the reason.

![Power Engineer mode on AmigaOS 4.1](images/engineer-amigaos4.png)

## The settings screen

Press **C** (or **Start** on a gamepad). Up/Down chooses a row, Left/Right or
Tab changes tab, Enter changes the row, and Esc goes back. The path the
settings are saved to is shown at the top. Every change is saved straight
away.

### General

![General settings](images/settings-general.png)

| Setting | |
|---|---|
| Launcher fullscreen | The menu fills the screen (F toggles it too) |
| Boot into game selectors | The default boot mode for every machine |
| While playing | `background` or `hide` (see above) |
| Stop others on launch | Starting a machine stops the others this launcher started |
| Autostart machine | Launch this machine as soon as the menu opens |
| Power Engineer mode | Show each machine's developer workbench on the menu (P toggles it too) |
| Projects folder | `{projects}`: the folder holding the sister projects. Marked ✗ if it doesn't exist |
| Open config file in editor | Opens `config.toml` in the system's editor |
| Reset everything to defaults | Press Enter twice |

### A machine's tab

![The AmigaOS 4 tab](images/settings-amigaos4.png)

| Setting | |
|---|---|
| Show on the menu | Leave a machine off the menu without deleting its settings |
| Boot into | `default`, `on` (game selector) or `off` (plain) |
| Emulator fullscreen | Turns on the `?fullscreen:` words in the commands and the `env_fullscreen` variables |
| *paths* (indented) | The machine's `[paths]`. Each row shows the template, what it expands to, and ✓ / ✗ |
| Selector command, Plain command | The emulator command for each boot mode |
| Before selector boot, Before plain boot | Prepare steps, separated by `;;` |
| Working folder | Where the commands run |
| Running-process match | Text in a process's command line that means this emulator is running |
| Title, Subtitle, Accent colour, Selector label, Plain label | How the card looks |
| Preview commands | Shows exactly what both boot modes would run |
| Show last log | The machine's last launch log |
| Reset this machine to defaults | Press Enter twice |

| | |
|---|---|
| ![Classic Amiga tab](images/settings-amiga68k.png) | ![Atari tab](images/settings-atari.png) |
| ![3DO tab](images/settings-3do.png) | ![Preview of the Atari's commands](images/settings-preview-atari.png) |

### Editing text

Enter on a text row opens an editor in place:

| Key | |
|---|---|
| ← → | move the cursor |
| Home / Ctrl+A (⌘A) | start of the line |
| End / Ctrl+E (⌘E) | end of the line |
| Backspace / Delete | delete |
| Ctrl+U (⌘U) | clear the line |
| Ctrl+V (⌘V) | paste |
| Enter | save |
| Esc | cancel |

After you save a path, its ✓ / ✗ shows whether the new value exists.

## Controls reference

| Key | Mouse | Gamepad | Does |
|---|---|---|---|
| ← → (A/D, Tab), 1–9 | wheel, click a card | d-pad / left stick | choose a machine |
| Enter / Space | click the selected card, double-click any card | A | launch, or switch to a running machine |
| Shift+Enter (or Alt+Enter) | | | launch in the other boot mode, once |
| B | click the boot line | X | toggle game selector ↔ plain boot; on a NOT BUILT card, build it |
| Shift+B | | | rebuild the machine (its `build_command`) |
| S, S | | B | stop the emulator |
| L | | Y | the last launch's log |
| C | | Start / Back | settings |
| F | | | launcher fullscreen on/off |
| P | | | Power Engineer mode on/off |
| O | click a workbench row | | (Power Engineer mode) open the workbench, starting it if it's down |
| Esc / Q | | | quit (emulators keep running) |

In the settings, the gamepad's stick and d-pad move between rows and tabs,
A changes a row and B goes back.
