# SPDX-License-Identifier: MIT
"""System descriptors: parsing, validation, discovery and override order, the
built-in machines unchanged, and every shipped descriptor against a fake
projects tree."""
import contextlib
import io
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from legacy_defaults import LEGACY_ORDER, legacy_defaults  # noqa: E402
from retro_launcher import __main__ as cli  # noqa: E402
from retro_launcher import config as cfgmod  # noqa: E402
from retro_launcher import systems, tomlio  # noqa: E402

LEGACY = ["amiga68k", "amigaos4", "atari", "3do"]
BUILD_FIELDS = ("build_command", "build_cwd", "build_paths")
BUILD_ONLY_PATHS = {"amiga68k": {"launcher"}, "amigaos4": set(), "atari": set(), "3do": {"core"}}
NEW = ["spectrum", "a8", "c64", "lynx"]


@pytest.fixture
def env(tmp_path, monkeypatch):
    """An empty user descriptor folder and projects folder."""
    user = tmp_path / "user-systems"
    projects = tmp_path / "projects"
    user.mkdir()
    projects.mkdir()
    monkeypatch.setenv("RETRO_SYSTEMS_DIR", str(user))
    return tmp_path, user, projects


def write(path, text):
    os.makedirs(os.path.dirname(str(path)), exist_ok=True)
    with open(str(path), "w", encoding="utf-8") as f:
        f.write(text)
    return str(path)


def config(tmp_path, projects, extra=""):
    path = tmp_path / "config.toml"
    write(path, '[general]\nprojects = "%s"\n%s' % (projects, extra))
    return cfgmod.Config(str(path))


MINIMAL = '''title = "Toy"
selector_command = "{emu} --menu"
plain_command = "{emu}"
process_match = "{emu}"
[paths]
emu = "{here}/bin/emu"
'''


# ---------------------------------------------------------------- no behaviour change

def test_builtin_machines_are_exactly_the_old_hard_coded_ones(env):
    _, _, projects = env
    platforms = cfgmod.defaults(str(projects))["platforms"]
    legacy = legacy_defaults()["platforms"]
    for key in LEGACY:
        mine = dict(platforms[key])
        mine.pop("order")
        # added since (RETROKIT-36): how to build what the selector needs, and the
        # paths that build makes; everything the old code had is unchanged
        for f in BUILD_FIELDS:
            mine.pop(f, None)
        mine["paths"] = {k: v for k, v in mine["paths"].items() if k not in BUILD_ONLY_PATHS[key]}
        assert mine == legacy[key], key
    assert list(platforms)[:4] == LEGACY_ORDER


def test_builtin_machines_plan_the_same_commands(env):
    tmp, _, projects = env
    cfg = config(tmp, projects)
    old = cfgmod.Config(str(tmp / "config.toml"))
    old.data["platforms"] = legacy_defaults()["platforms"]
    for key in LEGACY:
        for sel in (True, False):
            a, b = cfg.plan(key, sel), old.plan(key, sel)
            assert a[:3] == b[:3], (key, sel)
        assert cfg.workbench(key) == old.workbench(key)
        assert cfg.workbench_links(key) == old.workbench_links(key)
        assert cfg.label(key, True) == old.label(key, True)
        assert cfg.label(key, False) == old.label(key, False)
    assert cfg.keys()[:4] == LEGACY_ORDER


def test_an_old_full_config_file_still_works(env):
    """A config.toml written by the hard-coded version holds every platform in full."""
    tmp, _, projects = env
    data = legacy_defaults()
    data["general"]["projects"] = str(projects)
    data["platforms"]["atari"]["paths"]["machine"] = "falcon"
    path = write(tmp / "config.toml", tomlio.dumps(data))
    cfg = cfgmod.Config(path)
    assert cfg.platform("atari")["paths"]["machine"] == "falcon"
    assert cfg.keys() == LEGACY + NEW
    cfg.save()      # now only the change is kept
    saved = tomlio.load(path)
    assert saved["platforms"] == {"atari": {"paths": {"machine": "falcon"}}}
    assert cfgmod.Config(path).platform("atari")["paths"]["machine"] == "falcon"


# ---------------------------------------------------------------- parsing and validation

def test_minimal_project_descriptor_resolves_here(env):
    tmp, _, projects = env
    write(projects / "toy_dev" / "retro-launcher.toml", MINIMAL)
    cfg = config(tmp, projects)
    assert "toy_dev" in cfg.keys()                       # key from the folder name
    assert cfg.systems["toy_dev"].origin == "project"
    _, argv, _, _ = cfg.plan("toy_dev", True)
    assert argv == [str(projects / "toy_dev" / "bin" / "emu"), "--menu"]
    assert cfg.platform("toy_dev")["order"] == systems.DEFAULT_ORDER
    assert cfg.keys()[-1] == "toy_dev"


def test_os_variants_and_which(env, monkeypatch):
    tmp, user, projects = env
    found = tmp / "found-emu"
    write(found, "")
    write(user / "v.toml", '''title = "V"
plain_command = "{emu}"
process_match = "x"
[paths]
emu = { which = ["no-such-program-xyz", "%s/missing", "%s"] }
fallback = { which = ["no-such-program-xyz"] }
disp = { mac = "M", windows = "W", linux = "L" }
only = { default = "D", windows = "W" }
''' % (tmp, found))
    p = config(tmp, projects).platform("v")["paths"]
    assert p["emu"] == str(found)
    assert p["fallback"] == "no-such-program-xyz"
    assert p["disp"] == {"mac": "M", "windows": "W", "linux": "L"}[systems.OS_NAME]
    assert p["only"] == ("W" if systems.OS_NAME == "windows" else "D")


@pytest.mark.parametrize("text, error", [
    ("title = [unclosed", "doesn't parse"),
    ('plain_command = "x"\nprocess_match = "x"\n', "missing title"),
    ('title = "T"\nprocess_match = "x"\n', "missing selector_command and plain_command"),
    ('title = "T"\nplain_command = "x"\n', "missing process_match"),
    ('title = "T"\nplain_command = "x"\nprocess_match = "x"\norder = "first"\n', "order: expected int"),
    ('title = "T"\nplain_command = "x"\nprocess_match = "x"\nprepare_plain = "x"\n', "prepare_plain"),
    ('title = "T"\nplain_command = "x"\nprocess_match = "x"\n[workbench]\nlinks = ["just text"]\n',
     "workbench link"),
])
def test_broken_descriptors_are_reported_not_loaded(env, text, error):
    tmp, user, projects = env
    write(user / "bad.toml", text)
    cfg = config(tmp, projects)             # must not raise
    assert "bad" not in cfg.keys()
    [bad] = cfg.problems
    assert bad.key == "bad" and bad.origin == "user" and bad.broken
    assert any(error in e for e in bad.errors), bad.errors
    assert cfg.keys() == LEGACY + NEW       # everything else still there


def test_unknown_fields_are_warnings(env):
    tmp, user, projects = env
    write(user / "w.toml", 'colour = "red"\n' + MINIMAL)
    cfg = config(tmp, projects)
    assert "w" in cfg.keys()
    assert any("colour" in w for w in cfg.systems["w"].warnings)


def test_a_file_with_several_systems(env):
    tmp, user, projects = env
    write(user / "pair.toml", '''[systems.one]
title = "One"
plain_command = "one"
process_match = "one"
order = 5
[systems.two]
title = "Two"
plain_command = "two"
process_match = "two"
''')
    cfg = config(tmp, projects)
    assert cfg.keys()[0] == "one"
    assert "two" in cfg.keys()


# ---------------------------------------------------------------- discovery and overrides

def test_override_order_builtin_then_user_then_project(env):
    tmp, user, projects = env
    write(user / "3do.toml", '[paths]\nscale = "2"\n')
    write(projects / "my3do" / "retro-launcher.toml", 'key = "3do"\ntitle = "My 3DO"\n')
    cfg = config(tmp, projects)
    p = cfg.platform("3do")
    assert p["title"] == "My 3DO"                    # project
    assert p["paths"]["scale"] == "2"                # user
    assert p["paths"]["bios"] == "panafz10.bin"      # built-in
    s = cfg.systems["3do"]
    assert [o for o, _ in s.layers] == ["built-in", "user", "project"]
    assert s.origin == "project"


def test_a_broken_override_keeps_what_came_before(env):
    tmp, user, projects = env
    write(user / "atari.toml", 'title = 7\n')
    cfg = config(tmp, projects)
    assert cfg.platform("atari")["title"] == "Atari ST · Falcon"
    assert cfg.problems and cfg.problems[0].key == "atari"
    assert any("override" in w for w in cfg.systems["atari"].warnings)


def test_order_comes_from_the_descriptor(env):
    tmp, user, projects = env
    write(user / "c64.toml", "order = 1\n")
    assert config(tmp, projects).keys()[0] == "c64"


def test_your_config_file_still_wins(env):
    tmp, user, projects = env
    write(projects / "toy" / "retro-launcher.toml", MINIMAL)
    cfg = config(tmp, projects, '[platforms.toy]\ntitle = "Mine"\n')
    assert cfg.platform("toy")["title"] == "Mine"


def test_save_keeps_only_changes_so_descriptors_still_apply(env):
    tmp, _, projects = env
    desc = write(projects / "toy" / "retro-launcher.toml", MINIMAL)
    cfg = config(tmp, projects)
    cfg.platform("toy")["accent"] = "#123456"
    cfg.save()
    saved = tomlio.load(cfg.path)
    assert saved["platforms"] == {"toy": {"accent": "#123456"}}
    write(desc, MINIMAL.replace('"Toy"', '"Toy 2"'))       # the project updates its descriptor
    cfg2 = cfgmod.Config(cfg.path)
    assert cfg2.platform("toy")["title"] == "Toy 2"
    assert cfg2.platform("toy")["accent"] == "#123456"
    cfg2.data["platforms"]["toy"] = cfg2.default_platform("toy")
    cfg2.save()
    assert tomlio.load(cfg.path)["platforms"] == {}


# ---------------------------------------------------------------- shipped descriptors

def shipped():
    return sorted(os.path.splitext(f)[0] for f in os.listdir(systems.BUILTIN_DIR) if f.endswith(".toml"))


def test_every_builtin_descriptor_is_valid(env):
    tmp, _, projects = env
    cfg = config(tmp, projects)
    assert shipped() == sorted(LEGACY + NEW)
    assert cfg.problems == []
    for k in shipped():
        assert cfg.systems[k].origin == "built-in"
        assert cfg.systems[k].warnings == [], (k, cfg.systems[k].warnings)
        assert os.path.isdir(os.path.join(ROOT, "retro_launcher", "assets", k)), "art for " + k


@pytest.mark.parametrize("key", NEW)
def test_new_descriptor_resolves_against_a_fake_projects_tree(env, key):
    tmp, _, projects = env
    cfg = config(tmp, projects)
    assert any(ok is False for _, _, ok in cfg.check_paths(key))     # nothing there yet
    for name, expanded, ok in cfg.check_paths(key):
        if ok is False:
            assert expanded.startswith(str(projects)), (name, expanded)
            if name == "root":
                os.makedirs(expanded, exist_ok=True)
            else:
                write(expanded, "")
    cfg = config(tmp, projects)
    assert all(ok is not False for _, _, ok in cfg.check_paths(key))
    for sel in (True, False):
        _, argv, cwd, _ = cfg.plan(key, sel)
        assert argv and os.path.exists(argv[0]), argv
        assert cwd and cwd.startswith(str(projects))
    url, start = cfg.workbench(key)
    assert url.startswith("http://127.0.0.1:") and start and os.path.exists(start[0])
    assert "devbench" in start
    kinds = [k for _, k, _ in cfg.workbench_links(key)]
    assert kinds.count("open") == 2 and kinds.count("copy") == 2
    assert cfg.expand(key, cfg.platform(key)["process_match"])


@pytest.mark.parametrize("key, repo", [("spectrum", "spectrum_dev"), ("a8", "a8dev"),
                                       ("c64", "c64_dev"), ("lynx", "lynxdev")])
def test_a_project_copy_of_a_shipped_descriptor_overrides_it(env, key, repo):
    """The repos carry the same descriptor with root = "{here}"."""
    tmp, _, projects = env
    with open(os.path.join(systems.BUILTIN_DIR, key + ".toml"), encoding="utf-8") as f:
        text = f.read().replace('root = "{projects}/%s"' % repo, 'root = "{here}"')
    assert 'root = "{here}"' in text
    elsewhere = tmp / "projects" / ("renamed-" + repo)
    write(elsewhere / "retro-launcher.toml", text)
    cfg = config(tmp, projects)
    assert cfg.systems[key].origin == "project"
    assert cfg.platform(key)["paths"]["root"] == str(elsewhere)


# ---------------------------------------------------------------- the command line

def test_systems_listing_prints_every_machine_and_problem(env):
    tmp, user, projects = env
    write(user / "bad.toml", "title = [")
    config(tmp, projects)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert cli.main(["--config", str(tmp / "config.toml"), "--systems"]) == 0
    text = out.getvalue()
    assert "BROKEN bad [user]" in text
    for k in LEGACY + NEW:
        assert "\n%s: " % k in "\n" + text
    assert "devbench --port 3580" in text


def test_describe_gives_shell_assignments(env):
    tmp, _, projects = env
    config(tmp, projects)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert cli.main(["--config", str(tmp / "config.toml"), "--describe", "c64"]) == 0
    text = out.getvalue()
    assert "R_WB_URL=http://127.0.0.1:3664/" in text
    assert "R_WB_START=(" in text and "devbench --port 3664)" in text
    assert "c64dev.cli devbench" in text
