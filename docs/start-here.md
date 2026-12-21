# Start-here scripts

`bin/` has a script per machine that brings up its whole development
environment in one go, plus start-all and stop-all for everything. They're
zsh scripts for macOS. Put `bin` on your PATH, or link the scripts into
`~/bin`:

```sh
for f in ~/code/claude_world/retro-launcher/bin/*; do ln -sfn "$f" ~/bin/; done
```

| Script | |
|---|---|
| `devbench-amiga68k` | Classic Amiga: FS-UAE (AmiKit) and its AmigaDevBench on :3001 |
| `devbench-amigaos4` | AmigaOS 4.1: QEMU sam460ex and its AmigaDevBench on :3000 |
| `devbench-atari` | Atari ST: Hatari with its agent API on :7777, on the ST games drive |
| `devbench-3do` | 3DO: the 3DO DevBench on :3330 and the arcade disc |
| `devbench-spectrum`, `-a8`, `-c64`, `-lynx` | ZX Spectrum (:3580), Atari 8-bit (:3680), C64 (:3664), Lynx (:3690): the DevBench and the game selector, from the machine's system descriptor. `devbench-c64 devbench` starts only the DevBench |
| `retro-start-all` | Docker, every machine, its devbench, and the Retro Launcher menu |
| `retro-stop-all` | Stops them all again (Docker keeps running) |
| `retro-update-all` | Pulls every machine's repositories and builds what's missing (`retro update`) |
| `retro` | What they all call: see `retro help` |

## A machine's script

Run with no argument, a `devbench-*` script:

1. **checks every part is installed**: the emulator, its ROMs and disks, the
   cross-compilers (in Docker, or native), the devbench, the ports. The
   Amigas use amiga_mcp's `scripts/doctor.sh` and the 3DO uses `./3do doctor`.
   Each problem comes with the command that fixes it.
2. **starts** the emulator and its devbench (anything already running is
   left alone; Docker is started if a toolchain needs it), and
3. **lists the addresses to connect to**, with a green dot on the ones that
   answer: the web UI, the MCP endpoint and the `claude mcp add` line for it,
   debugger and monitor ports, and where to deploy.

```
$ devbench-amigaos4
AmigaOS 4.1 · PowerPC · QEMU: checking the parts
  ✓ PPC cross-compiler (walkero/amigagccondocker:os4-gcc11)
  ✓ QEMU: /opt/homebrew/bin/qemu-system-ppc (11.1.2)
  ...
AmigaOS 4.1 · PowerPC · QEMU: starting
  ✓ AmigaOS 4.1: devbench and emulator up

AmigaOS 4.1 · PowerPC · QEMU: connect to
  ● DevBench web UI        http://localhost:3000/
  ● MCP (HTTP)             http://localhost:3000/mcp  claude mcp add --transport http amiga-os4 http://localhost:3000/mcp
  ● QEMU monitor (HMP)     127.0.0.1:2348  nc 127.0.0.1 2348
  ...
```

They also take a command: `devbench-atari stop`, `restart`, `check`
(exit status 1 if anything is missing), `urls` and `status`.

## Everything at once

```sh
retro status                 # what's running, with addresses
retro check                  # every machine's parts
retro urls                   # every machine's addresses
retro-start-all              # = retro up
retro-stop-all               # = retro down
retro restart atari 3do      # some of them: amiga68k (68k) amigaos4 (os4) atari 3do launcher docker
retro restart launcher       # just the menu
```

The projects are looked for in `$RETRO_PROJECTS` (default
`~/code/claude_world`): amiga_mcp, atari_st_games, hatari_augmented (or
hatari) and 3do_dev. Logs go to `~/retro/logs`, and the Amiga devbenches
also log to `~/.amiga-devbench/logs`. Machines started this way keep running
after the terminal or ssh session that started them closes, and the menu
shows them as **RUNNING (started elsewhere)**.

Docker's VM forgets its x86 emulation when it restarts, and the 3DO's
compilers need it (32-bit x86). The 3DO script and `retro up docker`
register it again each time.

## Bringing everything up to date

`retro-update-all` (also `retro update`, or `python -m retro_launcher
--update-all`) pulls every repository the machines use and then builds each
machine whose build output is missing. It exists because build folders do
disappear (on 2026-12-11 every `build` folder under `~/code/claude_world` was
deleted, and several machines silently stopped launching).

```sh
retro-update-all --dry-run           # print what it would pull and build (no fetch, no changes)
retro-update-all                     # pull, then build only what is missing
retro-update-all --force             # rebuild every machine
retro-update-all --only a8,c64       # just these machines (and their repositories)
retro-update-all --no-pull           # build only; --no-build: pull only
retro-update-all -j 2                # two builds at once (default one: some use Docker and every core)
retro-update-all --install-app       # also ./build-app.sh --install when Retro Launcher itself was pulled
```

**Which repositories.** Nothing is listed by hand: for each machine it takes
every path in its system descriptor (`[paths]`, `cwd`, `build_cwd` and the
words of `build_command`), walks up to the git checkout holding it, and keeps
those inside the projects folder. A vendored clone (`third_party/...`), a
submodule or a symlinked build folder counts as the project that holds it, and
anything outside the projects folder (Homebrew, AmiKit) is left alone. So the
Atari ST is `atari_st_games` and `hatari_augmented`, and a project's own
`retro-launcher.toml` (a worktree, say) moves its machine to that checkout.
Retro Launcher itself is always pulled first.

**When a repository is pulled.** Only when all of these hold; otherwise it is
left exactly as it is and the summary says why, and its machine is still built
from what is checked out:

| Condition | Otherwise |
|---|---|
| on its default branch (`origin/HEAD`, else main or master) | `skipped (on branch feat/x, not main)` |
| no uncommitted changes to tracked files (untracked files are fine) | `skipped (uncommitted changes in N files)` |
| not diverged from `origin/<branch>` | `skipped (diverged: N local and M upstream commits)` |

It fetches first (that only moves remote-tracking refs), so a skipped
repository also says how many upstream commits it is missing. A pull is
`git pull --ff-only origin <branch>` then `git submodule update --init
--recursive`. It follows `origin` even when the branch tracks another remote
(`hatari_augmented`'s main tracks the original Hatari). Nothing is ever
stashed, reset, switched or discarded.

**Builds** run one machine after another, with the machine's `build_command`
(the same code as `retro build`), only when something in its `build_paths` is
missing, or always with `--force` (the build scripts themselves are mostly
incremental). Each writes `<settings folder>/logs/<machine>-update.log` (on
macOS `~/Library/Application Support/RetroLauncher/logs`), and every pull is
logged to `update-all.log` there. A failed build doesn't stop the rest.

It ends with a table, and exits 1 if a build, a fetch or a pull failed:

```
Machine     Repository      Pull                                     Build         Time
----------  --------------  ---------------------------------------  ------------  ----
atari       atari_st_games  pulled (2 commits)                       not needed    -
            hatari          pulled (2 commits)
a8          a8dev           up to date                               ok (--force)  34s
lynx        lynxdev         skipped (uncommitted changes in 1 file)  ok (--force)  2s
(launcher)  retro-launcher  up to date
total 36s

NOT UPDATED (built from what is checked out): lynxdev
```

When Retro Launcher itself was pulled it suggests `--install-app`, which runs
`./build-app.sh --install` (into `/Applications/myapps`).

