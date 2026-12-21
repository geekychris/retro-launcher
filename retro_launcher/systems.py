# SPDX-License-Identifier: MIT
"""System descriptors: each machine on the menu is a TOML file.

They are found in three places, each overriding the one before by key:

  1. built in        retro_launcher/systems/*.toml (shipped with the app)
  2. yours           ~/.config/retro-launcher/systems/*.toml
                     ($RETRO_SYSTEMS_DIR changes it)
  3. a project's     <projects folder>/<project>/retro-launcher.toml

A file holds one system (its fields at the top level) or several (a
[systems.KEY] table each). The fields are those of a [platforms.KEY] table
in config.toml (see docs/configuration.md), plus:

  key     the system's key (default: the file's name, or the project folder's)
  order   where it sits on the menu, lowest first (default 1000)

and, to build what the game selector needs when it isn't there:

  build_command  a command, or a list run in order, that builds the games
                 and/or the emulator (same template rules as the others)
  build_cwd      the folder it runs in (default: cwd)
  build_paths    the [paths] names the build produces; when one is missing
                 the card says "Not built" (default: every path)

A value can depend on the OS, { mac = "...", windows = "...", linux = "...",
default = "..." }, or be the first path that exists, { which = ["program",
"candidate", ...] } (else the program found on PATH, else its name).
{here} in any value is the folder holding the descriptor.

An override is merged into what came before (tables key by key, values
whole), so a file can change one path of a built-in system. A descriptor
that doesn't parse or whose result is incomplete is reported (the Systems
view in Power Engineer mode, `--systems`) and skipped; it never stops the
launcher.
"""
import copy
import glob
import os
import shutil
import sys

from . import tomlio

HERE = os.path.dirname(os.path.abspath(__file__))
BUILTIN_DIR = os.path.join(HERE, "systems")
PROJECT_FILE = "retro-launcher.toml"
DEFAULT_ORDER = 1000

MAC = sys.platform == "darwin"
WINDOWS = sys.platform.startswith("win")
OS_NAME = "mac" if MAC else "windows" if WINDOWS else "linux"
VARIANT_KEYS = {"mac", "windows", "linux", "default"}

# field -> type; "strs" is a list of strings, "table" a table of strings
FIELDS = {
    "key": str, "order": int, "enabled": bool,
    "title": str, "subtitle": str, "accent": str,
    "selector_label": str, "plain_label": str,
    "emulator_fullscreen": bool, "boot_to_selector": (str, bool), "cwd": str,
    "artwork": str,
    "selector_command": str, "plain_command": str,
    "prepare_selector": "strs", "prepare_plain": "strs",
    "process_match": str,
    "build_command": "cmds", "build_cwd": str, "build_paths": "strs",
    "paths": "table", "env": "table", "env_fullscreen": "table",
    "workbench": dict,
}
WORKBENCH_FIELDS = {"url": str, "start": str, "match": str, "links": "strs"}
REQUIRED = ("title", "process_match")


def user_dir():
    d = os.environ.get("RETRO_SYSTEMS_DIR")
    return os.path.expanduser(d or "~/.config/retro-launcher/systems")


def which(name, *candidates):
    for c in candidates:
        if c and os.path.exists(os.path.expanduser(c)):
            return os.path.expanduser(c)
    return shutil.which(name) or name


class System:
    """Where one system's definition came from, and what is wrong with it."""

    def __init__(self, key, origin, path):
        self.key, self.origin, self.path = key, origin, path
        self.layers = [(origin, path)]     # every file that contributed, in order
        self.errors = []                   # it was skipped (or this layer was)
        self.warnings = []                 # loaded, but something looks wrong

    @property
    def broken(self):
        return bool(self.errors)

    @property
    def dir(self):
        return os.path.dirname(self.path) if self.path else ""

    def describe(self):
        return " → ".join("%s (%s)" % (o, short(p, o)) for o, p in self.layers)


def short(path, origin=""):
    """A path for people: a built-in file by name, the home folder as ~."""
    if origin == "built-in":
        return os.path.basename(path)
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path.startswith(home + os.sep) else path


def resolve(value, here):
    """OS variants and which-lookups, and {here}, all the way down."""
    if isinstance(value, dict):
        keys = set(value)
        if keys and keys <= VARIANT_KEYS:
            pick = value.get(OS_NAME, value.get("default", ""))
            return resolve(pick, here)
        if keys == {"which"} and isinstance(value["which"], list) and value["which"]:
            names = [resolve(x, here) for x in value["which"]]
            return which(*names)
        return {k: resolve(v, here) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve(x, here) for x in value]
    if isinstance(value, str) and here and "{here}" in value:
        return value.replace("{here}", here)
    return value


def _type_ok(v, t):
    if t == "cmds":     # one command, or a list of them run in order
        return isinstance(v, str) or _type_ok(v, "strs")
    if t == "strs":
        return isinstance(v, list) and all(isinstance(x, str) for x in v)
    if t == "table":
        return isinstance(v, dict) and all(isinstance(x, (str, int, float, bool)) for x in v.values())
    if t is int:
        return isinstance(v, int) and not isinstance(v, bool)
    return isinstance(v, t)


def check_fields(d):
    """(errors, warnings) for one descriptor's fields (after resolve)."""
    errors, warnings = [], []
    for k, v in d.items():
        t = FIELDS.get(k)
        if t is None:
            warnings.append("unknown field %r (ignored by the launcher)" % k)
        elif not _type_ok(v, t):
            errors.append("%s: expected %s, got %r" % (
                k, {"strs": "a list of strings", "table": "a table of strings",
                     "cmds": "a string or a list of strings"}.get(
                    t, getattr(t, "__name__", "a string")), v))
    wb = d.get("workbench")
    if isinstance(wb, dict):
        for k, v in wb.items():
            t = WORKBENCH_FIELDS.get(k)
            if t is None:
                warnings.append("unknown field workbench.%s" % k)
            elif not _type_ok(v, t):
                errors.append("workbench.%s: wrong type (%r)" % (k, v))
        for link in wb.get("links", []) if isinstance(wb.get("links"), list) else []:
            parts = [x.strip() for x in str(link).split("|", 2)]
            if len(parts) != 3 or parts[1] not in ("open", "copy", "run"):
                errors.append("workbench link %r: expected Label|open|url, Label|copy|text "
                              "or Label|run|command" % link)
    # (only when this file has its own [paths]: an override may lean on the base's)
    paths = d.get("paths") if isinstance(d.get("paths"), dict) else None
    builds = d.get("build_paths", [])
    for name in builds if paths is not None and _type_ok(builds, "strs") else []:
        if name not in paths:
            warnings.append("build_paths: %r is not in [paths]" % name)
    return errors, warnings


def check_complete(d):
    errors = ["missing %s" % k for k in REQUIRED if not d.get(k)]
    if not d.get("selector_command") and not d.get("plain_command"):
        errors.append("missing selector_command and plain_command (one is needed)")
    return errors


def merge(base, over):
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def read_file(path, default_key):
    """[(key, fields)] from one descriptor file. Raises on a parse error."""
    data = tomlio.load(path)
    if isinstance(data.get("systems"), dict) and "title" not in data:
        out = []
        for k, v in data["systems"].items():
            if isinstance(v, dict):
                out.append((str(v.get("key", k)), v))
        return out
    return [(str(data.get("key", default_key)), data)]


def sources(projects):
    """[(origin, path, default key)] in override order."""
    out = [("built-in", p, os.path.splitext(os.path.basename(p))[0])
           for p in sorted(glob.glob(os.path.join(BUILTIN_DIR, "*.toml")))]
    out += [("user", p, os.path.splitext(os.path.basename(p))[0])
            for p in sorted(glob.glob(os.path.join(user_dir(), "*.toml")))]
    if projects:
        root = os.path.expanduser(projects)
        for p in sorted(glob.glob(os.path.join(root, "*", PROJECT_FILE))):
            out.append(("project", p, os.path.basename(os.path.dirname(p))))
    return out


def discover(projects):
    """(platforms {key: fields}, systems {key: System}, problems [System]).

    platforms is ordered by `order`, then by key. problems are files that
    contributed nothing: they didn't parse, or had no usable system."""
    platforms, systems, problems = {}, {}, []
    for origin, path, default_key in sources(projects):
        try:
            entries = read_file(path, default_key)
        except Exception as e:      # a bad file must never stop the launcher
            bad = System(default_key, origin, path)
            bad.errors.append("doesn't parse: %s" % e)
            problems.append(bad)
            continue
        here = os.path.dirname(os.path.abspath(path))
        for key, raw in entries:
            fields = resolve(raw, here)
            fields.pop("key", None)
            errors, warnings = check_fields(fields)
            merged = merge(platforms.get(key, {}), fields) if not errors else None
            if merged is not None:
                errors += check_complete(merged)
            if errors:
                bad = System(key, origin, path)
                bad.errors, bad.warnings = errors, warnings
                if key in systems:
                    systems[key].warnings.append("%s override %s skipped: %s" % (
                        origin, path, "; ".join(errors)))
                problems.append(bad)
                continue
            merged.setdefault("order", DEFAULT_ORDER)
            platforms[key] = merged
            if key in systems:
                s = systems[key]
                s.origin, s.path = origin, path
                s.layers.append((origin, path))
                s.warnings += warnings
            else:
                s = System(key, origin, path)
                s.warnings = warnings
                systems[key] = s
    keys = sorted(platforms, key=lambda k: (platforms[k].get("order", DEFAULT_ORDER), k))
    return {k: platforms[k] for k in keys}, {k: systems[k] for k in keys}, problems
