# ADR 0002: A machine that isn't built says so, and builds on B

* Status: accepted (2026-12-21)

## Context

Launching a machine whose project hadn't built its game selector failed at
launch: the 3DO's `tdo` raised FileNotFoundError on `arcade.iso`, the Atari
8-bit's `a8` said "emulator not built", and the Atari ST's `make_drive.py
--no-build` found no drive. Each card already said MISSING, but that reads as
"fix your settings", when the fix was to run the project's own build. Build
outputs are git-ignored, so any clean checkout (or a cleanup of build folders)
puts a machine back in this state.

## Decision

* A descriptor may have **`build_command`** (one command or a list, same
  template rules as the launch commands), **`build_cwd`** (default `cwd`) and
  **`build_paths`** (the `[paths]` names the build makes; default every path).
* When a `build_paths` entry is missing, the card says **NOT BUILT — PRESS B
  TO BUILD** (in the status pill and on the artwork, so it shows however small
  the card). **B** builds; **Enter** builds and then launches; **Shift+B**
  rebuilds at any time. B still toggles the boot mode on a built card.
* The build runs in the background like a launch (a `procs.Launch` with its
  own log, `logs/<key>-build.log`). The card shows BUILDING, the elapsed time,
  the log's last line and an indeterminate progress bar; L shows the log, S
  stops it. A failed build shows BUILD FAILED until the next try.
* Builds get the **login shell's `PATH`** in front of the app's: an app started
  from the Finder has no Homebrew, Docker or cmake on its `PATH`.
* `--build KEY` runs a build in the terminal; `--systems` prints each build
  and NOT BUILT; `bin/retro build KEY` wraps `--build`.
* Every built-in descriptor has a `build_command`, using each project's own
  documented build (its `build-emulator.sh`, `<tool> arcade --image-only`,
  `make_drive.py`, ...). Two hooks help put a built program where an Amiga
  emulator finds it: `{helper} copy` and `{helper} hdf-put`.

## Consequences

* A project's `retro-launcher.toml` should carry its `build_command` too (an
  override that leaves it out inherits the built-in one, as with any field).
* A build that succeeds but leaves a `build_paths` entry missing is reported
  ("built, but still missing"), and the machine isn't launched.
* The launcher doesn't decide what a project needs beyond its build: a missing
  BIOS, ROM or Docker shows up as a failed build with its log, never as a
  download.
