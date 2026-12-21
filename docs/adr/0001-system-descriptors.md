# ADR 0001: Machines are TOML system descriptors

* Status: accepted (RETROKIT-35, 2026-12-20)

## Context

The launcher's four machines (Classic Amiga, AmigaOS 4.1, Atari ST and 3DO)
were hard-coded: a dict in `config.py` (`defaults()`), a fixed `ORDER`, the
art folders in `app.py` (`ART_DIRS`), and the machine names in help text.
Adding the ZX Spectrum, Atari 8-bit, Commodore 64 and Atari Lynx kits, and
whatever kit comes next, meant editing the launcher each time, though each
kit already knows how to start its emulator, its game selector and its
DevBench.

## Decision

A machine is a **system descriptor**: a TOML file with the fields of a
`[platforms.KEY]` table, plus `key` and `order`.

* **Found in three places, each overriding the one before by key:** the
  built-ins shipped in the app (`retro_launcher/systems/*.toml`), the user's
  `~/.config/retro-launcher/systems/*.toml`, and a `retro-launcher.toml` at
  the root of each project in the projects folder. A kit's own repository
  can then describe it, and the launcher picks it up with no release.
* **Overrides merge** (tables key by key, values whole), the same rule
  `config.toml` already used, so a one-line file can change one path. A
  partial override that leaves the merged machine incomplete is skipped.
* **The menu order is each descriptor's `order`** (the built-ins use
  10–80); there is no list in code. Ties keep discovery order.
* **Portability is in the format, not in code:** `{ mac = ..., windows = ...,
  linux = ..., default = ... }` picks a value by OS and `{ which = [...] }`
  finds a program, which replaced the `sys.platform` branches and `_which()`
  calls in `defaults()`. `{here}` is the descriptor's folder.
* **Validation never stops the launcher.** A file that doesn't parse, a
  field of the wrong type, or a machine missing `title`, `process_match` or
  both commands is skipped and listed under BROKEN in the Systems view
  (Power Engineer mode, V) and by `--systems`. Unknown fields are warnings.
  Paths that don't exist are flagged; the card already says MISSING.
* **`config.toml` stays the last word, and now holds only the user's
  changes** under `[platforms]`. Before, saving wrote every machine in full,
  which would freeze a copy of each descriptor and hide later changes to it.
  An old full file still loads, and shrinks to its differences when it is
  next saved.
* **Art:** `artwork` (a folder; it may use `{here}` and the paths), else
  `assets/<key>/`, else a generated title card in the accent colour.
* **`bin/retro`** keeps its hand-written functions for the four original
  machines (doctor scripts, Docker, Hatari checks) and drives every other
  machine from its descriptor through `python -m retro_launcher --describe
  KEY`, which prints the resolved commands as shell variables. A descriptor
  may name its running devbench (`workbench.match`) for `retro down`.

## How "no behaviour change" is checked

`tests/legacy_defaults.py` is the old `defaults()` verbatim. The tests
compare it with the built-in descriptors field by field, and compare the
commands, environment, working folder, labels and workbench of both boot
modes for each of the four machines.

## Consequences

* A new kit needs a `retro-launcher.toml` in its repository, and, to show
  when the kit isn't checked out, a copy in `retro_launcher/systems/` (with
  `root = "{projects}/<repo>"` instead of `"{here}"`) and some art. The four
  new kits ship both; their repository copy wins when present.
* The projects folder is read once at start: a new project or a changed
  Projects folder needs a restart.
* A descriptor's commands run with the user's rights, like `config.toml`'s
  always have; a project in the projects folder is trusted the same way as
  its own scripts.
