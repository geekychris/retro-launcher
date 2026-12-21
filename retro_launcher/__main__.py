# SPDX-License-Identifier: MIT
"""python -m retro_launcher [--windowed] [--config FILE] [--launch KEY] [--print KEY]
                           [--systems] [--build KEY] [--describe KEY]
       python -m retro_launcher --update-all [--dry-run] [--force] [--only KEYS] ...
                           (pull every machine's repos and build what's missing;
                           --update-all --help for the rest)"""
import argparse
import shlex
import sys


def quote(words):
    return " ".join(shlex.quote(w) for w in words)


def print_systems(cfg):
    """Every machine: where its descriptor came from, and the commands it resolves to."""
    for s in cfg.problems:
        print("BROKEN %s [%s] %s" % (s.key, s.origin, s.path))
        for e in s.errors:
            print("    " + e)
    for k in cfg.keys():
        p = cfg.platform(k)
        s = cfg.systems.get(k)
        print("%s: %s  (order %s, %s)" % (k, p.get("title", k), p.get("order", "-"),
                                          s.describe() if s else "config.toml only"))
        for w in (s.warnings if s else []):
            print("    warning: " + w)
        for sel in (True, False):
            prep, argv, cwd, _ = cfg.plan(k, sel)
            mode = "selector" if sel else "plain"
            for x in prep:
                print("    %-8s prepare: %s" % (mode, quote(x)))
            print("    %-8s run: %s%s" % (mode, quote(argv), ("  (in %s)" % cwd) if cwd else ""))
        print("    match: %s" % cfg.expand(k, p.get("process_match", "")))
        url, start = cfg.workbench(k)
        if url or start:
            print("    workbench: %s  start: %s" % (url or "-", quote(start) if start else "(the launch)"))
        for label, kind, target in cfg.workbench_links(k):
            print("      %s [%s] %s" % (label, kind, quote(target) if isinstance(target, list) else target))
        bp = cfg.build_plan(k)
        if bp:
            steps, bcwd, _ = bp
            for x in steps:
                print("    build: %s%s" % (quote(x), ("  (in %s)" % bcwd) if bcwd else ""))
        missing = [n for n, _, ok in cfg.check_paths(k) if ok is False]
        if missing:
            print("    missing paths: " + ", ".join(missing))
        unbuilt = cfg.unbuilt(k)
        if unbuilt:
            print("    NOT BUILT: %s (python -m retro_launcher --build %s)" % (", ".join(unbuilt), k))


def run_build(cfg, key, out=None):
    """Run one machine's build_command; the exit code of the first failing step.

    Its output goes to this terminal, or to the open file `out` (bin/retro-update-all's
    per-machine log): the same steps either way."""
    import subprocess
    err = out or sys.stderr
    out = out or sys.stdout
    plan = cfg.build_plan(key)
    if not plan:
        print("%s has no build_command" % key, file=err)
        return 2
    steps, cwd, env = plan
    for argv in steps:
        print("$ " + quote(argv) + (("   (in %s)" % cwd) if cwd else ""), file=out, flush=True)
        try:
            if out is sys.stdout:
                rc = subprocess.run(argv, cwd=cwd, env=env).returncode
            else:
                rc = subprocess.run(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                    stdout=out, stderr=subprocess.STDOUT).returncode
        except FileNotFoundError as e:
            print("not found: %s" % (e.filename or e), file=err)
            return 127
        if rc:
            print("build step failed (exit %d)" % rc, file=err, flush=True)
            return rc
    left = cfg.unbuilt(key)
    if left:
        print("built, but still missing: " + ", ".join(left), file=err)
        return 1
    print("%s is built" % key, file=out)
    return 0


def describe_shell(cfg, key):
    """Shell assignments for bin/retro (eval): one machine's commands."""
    p = cfg.platform(key)
    url, start = cfg.workbench(key)
    wb = p.get("workbench", {}) or {}
    _, sel, cwd, _ = cfg.plan(key, True)
    _, plain, _, _ = cfg.plan(key, False)
    out = {
        "R_TITLE": "%s · %s" % (p.get("title", key), p.get("subtitle", "")) if p.get("subtitle")
        else p.get("title", key),
        "R_CWD": cwd or "",
        "R_MATCH": cfg.expand(key, p.get("process_match", "")),
        "R_WB_URL": url,
        "R_WB_MATCH": cfg.expand(key, str(wb.get("match", ""))),
    }
    for name, v in out.items():
        print("%s=%s" % (name, shlex.quote(v)))
    print("R_SELECTOR=(%s)" % quote(sel))
    print("R_PLAIN=(%s)" % quote(plain))
    print("R_WB_START=(%s)" % (quote(start) if start else ""))
    links = []
    for label, kind, target in cfg.workbench_links(key):
        links += [label, quote(target) if isinstance(target, list) else target]
    print("R_LINKS=(%s)" % quote(links))
    missing = [n + "=" + e for n, e, ok in cfg.check_paths(key) if ok is False]
    print("R_MISSING=(%s)" % quote(missing))
    print("R_UNBUILT=(%s)" % quote(cfg.unbuilt(key)))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--hooks"]:                 # the frozen app's {helper}
        from .hooks import main as hooks_main
        return hooks_main(argv[1:])
    if argv[:1] == ["--update-all"]:            # bin/retro-update-all, retro update
        from .update import main as update_main
        return update_main(argv[1:])
    ap = argparse.ArgumentParser(prog="retro_launcher",
                                 description="Full-screen launcher for retro machine emulators "
                                             "(Amiga, AmigaOS 4, Atari ST, 3DO, ZX Spectrum, "
                                             "Atari 8-bit, C64, Lynx and any you describe).")
    ap.add_argument("--config", help="settings file (default: the per-user config.toml)")
    ap.add_argument("--windowed", action="store_true", help="start in a window this time")
    ap.add_argument("--launch", metavar="KEY", help="boot this machine straight away "
                    "(amiga68k, amigaos4, atari, 3do, spectrum, a8, c64, lynx, ...)")
    ap.add_argument("--print", metavar="KEY", dest="show",
                    help="print the commands a launch would run, and exit")
    ap.add_argument("--plain", action="store_true", help="with --print: the non-selector boot")
    ap.add_argument("--systems", action="store_true",
                    help="list every machine's descriptor, where it came from and the commands "
                         "it resolves to, and exit (launches nothing)")
    ap.add_argument("--build", metavar="KEY",
                    help="run this machine's build_command here (builds its games or emulator), and exit")
    ap.add_argument("--update-all", action="store_true",
                    help="pull every repository the machines use and build what's missing "
                         "(must come first; --update-all --help lists its options)")
    ap.add_argument("--describe", metavar="KEY", help=argparse.SUPPRESS)   # bin/retro's shell form
    ap.add_argument("--keys", action="store_true", help=argparse.SUPPRESS)  # bin/retro: every key
    a = ap.parse_args(argv)
    if a.keys:
        from .config import Config
        print(" ".join(Config(a.config).keys()))
        return 0
    if a.build:
        from .config import Config
        cfg = Config(a.config)
        if a.build not in cfg.keys():
            print("unknown machine: %s (%s)" % (a.build, " ".join(cfg.keys())), file=sys.stderr)
            return 2
        return run_build(cfg, a.build)
    if a.systems or a.describe:
        from .config import Config
        cfg = Config(a.config)
        if a.describe:
            if a.describe not in cfg.keys():
                print("unknown machine: %s (%s)" % (a.describe, " ".join(cfg.keys())), file=sys.stderr)
                return 2
            describe_shell(cfg, a.describe)
        else:
            print_systems(cfg)
        return 0
    if a.show:
        from .config import Config
        cfg = Config(a.config)
        prep, argv_, cwd, _ = cfg.plan(a.show, False if a.plain else None)
        for p in prep:
            print("prepare:", " ".join(p))
        print("run:", " ".join(argv_))
        if cwd:
            print("cwd:", cwd)
        print("config:", cfg.path)
        return 0
    from .app import App
    App(a.config, windowed=a.windowed, autostart=a.launch).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
