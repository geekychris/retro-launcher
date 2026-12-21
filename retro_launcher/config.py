# SPDX-License-Identifier: MIT
"""Settings: the defaults, the TOML file that overrides them, and how a
platform's command templates turn into argument lists.

Templates are split into words first (shell rules, so quote a word with
spaces) and each word is then expanded, so a path with spaces in a
[platforms.X.paths] entry stays one argument. In a word:

  {name}        a path from the platform's [paths] table, or one of
                {home} {python} {config_dir} (paths can use each other)
  {helper}      as a whole word: python -m retro_launcher.hooks
  ?fullscreen:  word prefix: keep the word only when the emulator is set to
                run fullscreen (?windowed: for the opposite)

Each platform also has a [workbench] table for Power Engineer mode: the
developer tools that go with the machine (its devbench web UI, MCP endpoint,
debugger). `url` is checked to tell whether the workbench is up, `start` is
the command that brings it up (empty: launching the machine does), and each
`links` entry is "Label|kind|target", kind being open (a browser), copy (to
the clipboard) or run (a command, through your login shell).
"""
import copy
import os
import shutil
import sys

from . import systems, tomlio
from .procs import split, with_login_path

APP = "retro-launcher"
MAC = sys.platform == "darwin"
WINDOWS = sys.platform.startswith("win")
HOME = os.path.expanduser("~")
FROZEN = getattr(sys, "frozen", False)      # a PyInstaller build


def python_exe():
    """A Python for scripts the launch steps run ({python})."""
    if not FROZEN:
        return sys.executable
    return shutil.which("python3") or shutil.which("python") or "python3"


def helper_argv():
    """{helper}: this program's hooks commands."""
    if FROZEN:
        return [sys.executable, "--hooks"]
    return [sys.executable, "-m", "retro_launcher.hooks"]


def config_dir():
    if WINDOWS:
        return os.path.join(os.environ.get("APPDATA", HOME), "RetroLauncher")
    if MAC:
        return os.path.join(HOME, "Library", "Application Support", "RetroLauncher")
    return os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.join(HOME, ".config")), APP)


def default_config_path():
    return os.path.join(config_dir(), "config.toml")


# Where the sister projects live (one folder holding amiga_mcp,
# atari_st_games, hatari_augmented and 3do_dev); override with
# RETRO_PROJECTS or in the config.
PROJECTS = os.environ.get("RETRO_PROJECTS", "~/code/claude_world")


def defaults(projects=None):
    """The built-in settings, with one [platforms] table per discovered
    system descriptor (see systems.py), in their `order`."""
    return _defaults(systems.discover(projects or PROJECTS)[0])


def _defaults(platforms):
    return {
        "general": {
            "fullscreen": True,
            "boot_to_selector": True,
            "while_playing": "background",
            "stop_others_on_launch": False,
            "autostart": "",
            "projects": PROJECTS,
            "engineer_mode": False,
        },
        "platforms": platforms,
    }


COMMENTS = {
    "general": """Retro Launcher settings. Edit here or in the launcher (press C).
fullscreen          the launcher itself fills the screen
boot_to_selector    default for every platform: boot straight into the
                    platform's own game selector
while_playing       "background": this menu stays open behind the emulator;
                    "hide": it disappears until the emulator quits
autostart           a platform key (amiga68k, amigaos4, atari, 3do,
                    spectrum, a8, c64, lynx, ...) to launch as soon as
                    the launcher opens; "" for none
projects            folder holding amiga_mcp, atari_st_games, ...
                    ({projects} in the paths below); each project in it
                    with a retro-launcher.toml adds or changes a machine
engineer_mode       Power Engineer mode: the menu also shows each machine's
                    developer workbenches (P toggles it)""",
    "platforms": """Each machine comes from a system descriptor (a built-in one,
~/.config/retro-launcher/systems/*.toml, or a project's retro-launcher.toml);
the launcher's settings screen shows where (Power Engineer mode: Systems).
[platforms.KEY] here holds only what you changed; the rest follows the
descriptor. A new KEY adds a machine of your own.
Command words: {name} = a [paths] entry, {helper} = python -m
retro_launcher.hooks, ?fullscreen:WORD = WORD only when
emulator_fullscreen is on (?windowed: the opposite).
boot_to_selector: "default" (follow [general]), "on" or "off".
prepare_*: commands run, in order, before the emulator starts.
process_match: text in a running process's command line that means
this emulator is already running.
build_command: what builds the games or the emulator (a command or a
list); build_paths: the [paths] it makes. When one is missing the card
says "Not built" and B builds it (Shift+B rebuilds any time).
[workbench]: Power Engineer mode. url = checked to see whether it's up;
start = command that brings it up ("" = launching the machine does);
links = "Label|kind|target", kind open (browser), copy (clipboard) or
run (a command, through your login shell).""",
}


def merge(base, over):
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = v
    return out


def diff(base, cur):
    """What `cur` changes in `base`: tables key by key, other values whole."""
    out = {}
    for k, v in cur.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            d = diff(base[k], v)
            if d:
                out[k] = d
        elif k not in base or base[k] != v:
            out[k] = copy.deepcopy(v)
    return out


def _order(p):
    o = p.get("order", systems.DEFAULT_ORDER)
    return o if isinstance(o, (int, float)) and not isinstance(o, bool) else systems.DEFAULT_ORDER


class Config:
    def __init__(self, path=None):
        self.path = path or default_config_path()
        self.error = ""
        mine = {}
        exists = os.path.exists(self.path)
        if exists:
            try:
                mine = tomlio.load(self.path)
            except Exception as e:  # a broken file shouldn't stop the launcher
                self.error = "%s: %s" % (self.path, e)
        # the projects folder decides which project descriptors are found
        projects = (mine.get("general") or {}).get("projects") or PROJECTS
        platforms, self.systems, self.problems = systems.discover(projects)
        self.base = _defaults(platforms)
        self.data = merge(self.base, mine)
        if exists:
            # replaced by while_playing
            if self.general.pop("minimize_on_launch", None) is not None:
                self.save()
        else:
            self.save()

    @property
    def general(self):
        return self.data["general"]

    def platform(self, key):
        return self.data["platforms"][key]

    def keys(self):
        """Platform keys in menu order: each one's `order`, then as found."""
        ps = self.data["platforms"]
        return sorted(ps, key=lambda k: _order(ps[k]))

    def default_platform(self, key):
        """A copy of the descriptor's settings for `key` (None for a machine of your own)."""
        p = self.base["platforms"].get(key)
        return copy.deepcopy(p) if p is not None else None

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        # only what differs from the descriptors, so a descriptor that changes
        # later (a project's retro-launcher.toml, say) still takes effect
        out = {k: v for k, v in self.data.items() if k != "platforms"}
        out["platforms"] = diff(self.base["platforms"], self.data["platforms"])
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(tomlio.dumps(out, COMMENTS))
        os.replace(tmp, self.path)

    def reset(self):
        self.data = copy.deepcopy(self.base)

    # ---- expansion ----

    def variables(self, key):
        p = self.platform(key)
        v = {"home": HOME, "python": python_exe(), "config_dir": config_dir(),
             "projects": self.general.get("projects", PROJECTS)}
        v.update({k: str(x) for k, x in p.get("paths", {}).items()})
        return v

    def expand(self, key, text, variables=None, depth=0):
        v = variables or self.variables(key)
        out, i = [], 0
        while i < len(text):
            c = text[i]
            if c == "{":
                j = text.find("}", i)
                name = text[i + 1:j] if j > 0 else ""
                if name in v and depth < 8:
                    out.append(self.expand(key, v[name], v, depth + 1))
                    i = j + 1
                    continue
            out.append(c)
            i += 1
        s = "".join(out)
        if s.startswith("~"):
            s = os.path.expanduser(s)
        return s

    def selector_mode(self, key):
        b = str(self.platform(key).get("boot_to_selector", "default")).lower()
        if b in ("on", "true", "yes", "1"):
            return True
        if b in ("off", "false", "no", "0"):
            return False
        return bool(self.general.get("boot_to_selector", True))

    def argv(self, key, template, fullscreen):
        v = self.variables(key)
        out = []
        for word in split(template):
            if word.startswith("?fullscreen:"):
                if not fullscreen:
                    continue
                word = word[len("?fullscreen:"):]
            elif word.startswith("?windowed:"):
                if fullscreen:
                    continue
                word = word[len("?windowed:"):]
            if word == "{helper}":
                out += helper_argv()
                continue
            out.append(self.expand(key, word, v))
        return out

    def plan(self, key, selector=None):
        """Everything needed to launch platform `key`: (prepare, argv, cwd, env)."""
        p = self.platform(key)
        sel = self.selector_mode(key) if selector is None else selector
        fs = bool(p.get("emulator_fullscreen"))
        which = "selector" if sel else "plain"
        prepare = [self.argv(key, s, fs) for s in p.get("prepare_" + which, [])]
        argv = self.argv(key, p.get(which + "_command", ""), fs)
        env = dict(os.environ)
        # the helper must be importable whatever the cwd
        pkg_parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        env["PYTHONPATH"] = pkg_parent + os.pathsep + env.get("PYTHONPATH", "")
        tables = [p.get("env", {})] + ([p.get("env_fullscreen", {})] if fs else [])
        for t in tables:
            for k, val in t.items():
                env[k] = self.expand(key, str(val))
        cwd = self.expand(key, p.get("cwd", "")) or None
        return prepare, argv, cwd, env

    def label(self, key, selector):
        p = self.platform(key)
        text = p.get("selector_label" if selector else "plain_label", "")
        v = self.variables(key)
        if not selector and "{game}" in text and "game" in v:
            return text.replace("{game}", os.path.basename(self.expand(key, v["game"])))
        return self.expand(key, text, v)

    def check_paths(self, key):
        """[(name, expanded, exists)] for every [paths] entry that looks like a path."""
        out = []
        for name, raw in self.platform(key).get("paths", {}).items():
            val = self.expand(key, str(raw))
            if "/" not in val and "\\" not in val:
                # a plain word: a program on PATH, or a setting like "ste"
                out.append((name, val, True if shutil.which(val) else None))
                continue
            path = val
            cwd = self.expand(key, self.platform(key).get("cwd", ""))
            if not os.path.isabs(path) and cwd:
                path = os.path.join(cwd, path)
            out.append((name, val, os.path.exists(path)))
        return out

    # ---- building what's missing ----

    def build_steps(self, key):
        """The build_command as a list of templates (empty: none set)."""
        cmd = self.platform(key).get("build_command") or []
        steps = [cmd] if isinstance(cmd, str) else list(cmd)
        return [s for s in steps if str(s).strip()]

    def build_plan(self, key):
        """(steps [argv], cwd, env) for the machine's build, or None if it has none."""
        steps = self.build_steps(key)
        if not steps:
            return None
        _, _, cwd, env = self.plan(key, True)
        p = self.platform(key)
        bcwd = self.expand(key, p.get("build_cwd", "")) if p.get("build_cwd") else None
        return [self.argv(key, s, False) for s in steps], bcwd or cwd, with_login_path(env)

    def unbuilt(self, key):
        """The build_paths that are missing, when the machine has a build_command
        ([] when it's built, or can't be built from here)."""
        if not self.build_steps(key):
            return []
        names = self.platform(key).get("build_paths")
        checks = self.check_paths(key)
        if names is not None:
            checks = [c for c in checks if c[0] in names]
        return [n for n, _, ok in checks if ok is False]

    # ---- Power Engineer mode ----

    def workbench(self, key):
        """(health url, start argv or None) for a platform's developer workbench."""
        wb = self.platform(key).get("workbench", {}) or {}
        url = self.expand(key, str(wb.get("url", "")))
        start = str(wb.get("start", "")).strip()
        return url, (self.argv(key, start, False) if start else None)

    def workbench_links(self, key):
        """[(label, kind, target)] with the target expanded; kind is open, copy or run.
        A run target comes back as an argument list."""
        out = []
        for entry in (self.platform(key).get("workbench", {}) or {}).get("links", []):
            parts = [x.strip() for x in str(entry).split("|", 2)]
            if len(parts) != 3 or parts[1] not in ("open", "copy", "run"):
                continue
            label, kind, target = parts
            if kind == "run":
                out.append((label, kind, self.argv(key, target, False)))
            else:
                out.append((label, kind, " ".join(self.expand(key, w) for w in target.split(" "))))
        return out
