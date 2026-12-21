# SPDX-License-Identifier: MIT
"""Small helpers the launch steps call (python -m retro_launcher.hooks ...).

Both Amiga boots start their on-machine game launcher unless a
"launcher.skip" file exists on the drive the boot script checks:

  flag on|off PATH                    a file on the host (FS-UAE shared folder)
  hdf-flag on|off HDF NAME [--xdftool X]
                                      a file inside an Amiga hardfile, via
                                      amitools' xdftool (only while the
                                      emulator using the HDF is stopped)

and two for build commands (build_command), which put a freshly built
program where the emulator will find it:

  copy SRC DST                        a file, creating DST's folder
  hdf-put HDF SRC NAME [--xdftool X]  a file into an Amiga hardfile
                                      (replacing NAME; emulator stopped)
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile


def flag(state, path):
    if state == "on":
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w") as f:
            f.write("retro-launcher: boot without the game launcher\n")
        print("created", path)
    elif os.path.exists(path):
        os.remove(path)
        print("removed", path)
    else:
        print("already absent:", path)
    return 0


def hdf_flag(state, hdf, name, xdftool):
    base = [xdftool]
    listing = subprocess.run(base + ["-r", hdf, "open", "part=0", "+", "list"],
                             capture_output=True, text=True)
    if listing.returncode:
        sys.stderr.write(listing.stdout + listing.stderr)
        return listing.returncode
    present = any(line.split()[:1] == [name] for line in listing.stdout.splitlines())
    if state == "on":
        if present:
            print("already present:", name)
            return 0
        with tempfile.NamedTemporaryFile("w", suffix=".skip", delete=False) as t:
            t.write("retro-launcher: boot without the game launcher\n")
        try:
            r = subprocess.run(base + ["-f", hdf, "open", "part=0", "+", "write", t.name, name])
        finally:
            os.unlink(t.name)
        print("wrote", name, "to", hdf)
        return r.returncode
    if not present:
        print("already absent:", name)
        return 0
    r = subprocess.run(base + [hdf, "open", "part=0", "+", "delete", name])
    print("deleted", name, "from", hdf)
    return r.returncode


def copy(src, dst):
    if not os.path.isfile(src):
        sys.stderr.write("not built: %s\n" % src)
        return 1
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    shutil.copy2(src, dst)
    print("copied", src, "->", dst)
    return 0


def hdf_put(hdf, src, name, xdftool):
    if not os.path.isfile(src):
        sys.stderr.write("not built: %s\n" % src)
        return 1
    base = [xdftool, hdf, "open", "part=0", "+"]
    listing = subprocess.run(base + ["list"], capture_output=True, text=True)
    if listing.returncode:
        sys.stderr.write(listing.stdout + listing.stderr)
        return listing.returncode
    if any(line.split()[:1] == [name] for line in listing.stdout.splitlines()):
        r = subprocess.run(base + ["delete", name])
        if r.returncode:
            return r.returncode
    r = subprocess.run(base + ["write", src, name])
    if r.returncode == 0:
        print("wrote", src, "to", hdf, "as", name)
    return r.returncode


def main(argv=None):
    ap = argparse.ArgumentParser(prog="retro_launcher.hooks", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("flag")
    f.add_argument("state", choices=["on", "off"])
    f.add_argument("path")
    h = sub.add_parser("hdf-flag")
    h.add_argument("state", choices=["on", "off"])
    h.add_argument("hdf")
    h.add_argument("name")
    h.add_argument("--xdftool", default="xdftool")
    c = sub.add_parser("copy")
    c.add_argument("src")
    c.add_argument("dst")
    hp = sub.add_parser("hdf-put")
    hp.add_argument("hdf")
    hp.add_argument("src")
    hp.add_argument("name")
    hp.add_argument("--xdftool", default="xdftool")
    a = ap.parse_args(argv)
    if a.cmd == "flag":
        return flag(a.state, a.path)
    if a.cmd == "copy":
        return copy(a.src, a.dst)
    if a.cmd == "hdf-put":
        return hdf_put(a.hdf, a.src, a.name, a.xdftool)
    return hdf_flag(a.state, a.hdf, a.name, a.xdftool)


if __name__ == "__main__":
    sys.exit(main())
