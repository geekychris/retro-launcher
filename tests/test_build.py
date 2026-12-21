# SPDX-License-Identifier: MIT
"""build_command: "Not built" detection, the build plan, --build, the hooks it
uses, and the card's Not built -> Building -> launch path (off-screen)."""
import os
import sys
import time

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pytest  # noqa: E402

from retro_launcher import __main__ as cli  # noqa: E402
from retro_launcher import config as cfgmod  # noqa: E402
from retro_launcher import hooks, procs, systems  # noqa: E402

PY = sys.executable

# a toy machine: its "build" writes the two files the selector needs
TOY = '''title = "Toy"
selector_command = "{python} -c pass {menu}"
plain_command = "{python} -c pass"
process_match = "toy-emulator-never-running"
build_command = [
    "{python} -c \\"import os; os.makedirs('out', exist_ok=True)\\"",
    "{python} -c \\"open('out/menu.img', 'w').write('m'); open('out/emu', 'w').write('e')\\"",
]
build_cwd = "{here}"
build_paths = ["menu", "emu"]
[paths]
menu = "{here}/out/menu.img"
emu = "{here}/out/emu"
docs = "{here}/no-such-docs"
'''


@pytest.fixture
def toy(tmp_path, monkeypatch):
    user = tmp_path / "systems"
    user.mkdir()
    monkeypatch.setenv("RETRO_SYSTEMS_DIR", str(user))
    monkeypatch.setattr(procs, "_LOGIN_PATH", "")      # don't start a login shell in tests
    projects = tmp_path / "projects"
    (projects / "toy").mkdir(parents=True)
    (projects / "toy" / "retro-launcher.toml").write_text(TOY)
    path = tmp_path / "config.toml"
    path.write_text('[general]\nprojects = "%s"\n' % projects)
    return cfgmod.Config(str(path)), projects / "toy"


def test_unbuilt_lists_only_the_build_paths(toy):
    cfg, here = toy
    assert cfg.unbuilt("toy") == ["menu", "emu"]           # not "docs": the build doesn't make it
    (here / "out").mkdir()
    (here / "out" / "menu.img").write_text("x")
    assert cfg.unbuilt("toy") == ["emu"]


def test_no_build_command_never_unbuilt(toy):
    cfg, _ = toy
    cfg.platform("toy").pop("build_command")
    assert cfg.unbuilt("toy") == []
    assert cfg.build_plan("toy") is None


def test_build_paths_default_to_every_path(toy):
    cfg, _ = toy
    cfg.platform("toy").pop("build_paths")
    assert set(cfg.unbuilt("toy")) == {"menu", "emu", "docs"}


def test_build_plan_expands_steps_and_cwd(toy):
    cfg, here = toy
    steps, cwd, env = cfg.build_plan("toy")
    assert cwd == str(here)
    assert len(steps) == 2 and steps[0][0] == PY and steps[0][1] == "-c"
    assert "PYTHONPATH" in env


def test_a_single_string_build_command(toy):
    cfg, _ = toy
    cfg.platform("toy")["build_command"] = "{python} -V"
    steps, _, _ = cfg.build_plan("toy")
    assert steps == [[PY, "-V"]]


def test_login_path_goes_in_front_without_repeats(monkeypatch):
    monkeypatch.setattr(procs, "_LOGIN_PATH", "/opt/x/bin:/usr/bin")
    env = procs.with_login_path({"PATH": "/usr/bin:/bin"})
    assert env["PATH"] == os.pathsep.join(["/opt/x/bin", "/usr/bin", "/bin"])


@pytest.mark.parametrize("text, error", [
    ('build_command = 3\n', "build_command: expected a string or a list of strings"),
    ('build_paths = "menu"\n', "build_paths"),
    ('build_cwd = ["x"]\n', "build_cwd"),
])
def test_bad_build_fields_are_reported(tmp_path, monkeypatch, text, error):
    user = tmp_path / "systems"
    user.mkdir()
    monkeypatch.setenv("RETRO_SYSTEMS_DIR", str(user))
    (user / "bad.toml").write_text('title = "T"\nplain_command = "x"\nprocess_match = "x"\n' + text)
    path = tmp_path / "config.toml"
    path.write_text('[general]\nprojects = "%s"\n' % (tmp_path / "none"))
    cfg = cfgmod.Config(str(path))
    assert "bad" not in cfg.keys()
    assert any(error in e for p in cfg.problems for e in p.errors)


def test_a_build_path_not_in_paths_is_a_warning():
    errors, warnings = systems.check_fields({"build_paths": ["nope"], "paths": {"a": "/x"}})
    assert not errors and any("nope" in w for w in warnings)


def test_every_builtin_descriptor_has_a_build_command(tmp_path, monkeypatch):
    monkeypatch.setenv("RETRO_SYSTEMS_DIR", str(tmp_path / "none"))
    monkeypatch.setattr(procs, "_LOGIN_PATH", "")
    platforms, found, problems = systems.discover(str(tmp_path / "no-projects"))
    assert not problems
    for key, p in platforms.items():
        assert p.get("build_command"), key
        assert set(p.get("build_paths", [])) <= set(p["paths"]), key
        assert not found[key].warnings, (key, found[key].warnings)


def test_cli_build_runs_the_steps(toy, capsys):
    cfg, here = toy
    assert cli.run_build(cfg, "toy") == 0
    assert (here / "out" / "emu").exists() and cfg.unbuilt("toy") == []
    assert "toy is built" in capsys.readouterr().out


def test_cli_build_stops_at_a_failing_step(toy):
    cfg, here = toy
    cfg.platform("toy")["build_command"] = ["{python} -c \"raise SystemExit(3)\"", "{python} -V"]
    assert cli.run_build(cfg, "toy") == 3


def test_systems_listing_shows_build_and_not_built(toy, capsys):
    cfg, _ = toy
    cli.print_systems(cfg)
    out = capsys.readouterr().out
    assert "build: " in out and "NOT BUILT: menu, emu" in out


def test_hooks_copy(tmp_path):
    src = tmp_path / "a"
    src.write_text("x")
    dst = tmp_path / "deep" / "b"
    assert hooks.main(["copy", str(src), str(dst)]) == 0
    assert dst.read_text() == "x"
    assert hooks.main(["copy", str(tmp_path / "missing"), str(dst)]) == 1


def test_hooks_hdf_put_replaces(tmp_path):
    # a fake xdftool that logs its arguments and lists NAME as present
    log = tmp_path / "log"
    tool = tmp_path / "xdftool"
    tool.write_text("#!/bin/sh\necho \"$@\" >> %s\ncase \"$*\" in *list*) echo 'launcher 100';; esac\n" % log)
    tool.chmod(0o755)
    src = tmp_path / "launcher_os4"
    src.write_text("bin")
    if sys.platform.startswith("win"):
        pytest.skip("shell script stand-in")
    assert hooks.main(["hdf-put", "d.hdf", str(src), "launcher", "--xdftool", str(tool)]) == 0
    lines = log.read_text().splitlines()
    assert [ln.split("+ ")[1].split()[0] for ln in lines] == ["list", "delete", "write"]


# ---------------------------------------------------------------- the card

def test_card_not_built_then_build_then_launch(toy, monkeypatch):
    import pygame
    from retro_launcher import app as appmod
    cfg, here = toy
    monkeypatch.setattr(appmod.cfgmod, "config_dir", lambda: str(here / "cfgdir"))
    app = appmod.App(cfg.path, windowed=True)
    try:
        st, text = app.status("toy")
        assert st == "unbuilt" and "PRESS B TO BUILD" in text and "menu, emu" in text
        started = []
        monkeypatch.setattr(app.launches["toy"], "start", lambda *a: started.append(a))
        # Enter on a not-built card builds first (it never starts the emulator on missing files)
        app.launch("toy")
        assert app.builds["toy"].alive and not started
        assert app.status("toy")[0] == "busy" and app.status("toy")[1].startswith("BUILDING")
        deadline = time.time() + 20
        while app.builds["toy"].alive and time.time() < deadline:
            time.sleep(0.05)
        app.check_builds()
        assert app.cfg.unbuilt("toy") == []
        assert started, "launched once the build finished"
        assert "out/menu.img" in " ".join(started[0][1])
        assert os.path.exists(app.builds["toy"].log_path)
    finally:
        app.watcher.stop()
        app.health.stop()
        pygame.quit()


def test_b_key_builds_a_not_built_card_and_toggles_otherwise(toy, monkeypatch):
    import pygame
    from retro_launcher import app as appmod
    cfg, here = toy
    monkeypatch.setattr(appmod.cfgmod, "config_dir", lambda: str(here / "cfgdir"))
    app = appmod.App(cfg.path, windowed=True)
    try:
        app.sel = app.visible_keys().index("toy")
        calls = []
        monkeypatch.setattr(app, "build", lambda k, then_launch=None: calls.append(("build", k)))
        monkeypatch.setattr(app, "toggle_boot", lambda k: calls.append(("toggle", k)))
        ev = lambda mod=0: pygame.event.Event(pygame.KEYDOWN, key=pygame.K_b, mod=mod, unicode="b")
        app.menu_key(ev())
        (here / "out").mkdir()
        (here / "out" / "menu.img").write_text("x")
        (here / "out" / "emu").write_text("x")
        app.menu_key(ev())
        app.menu_key(ev(pygame.KMOD_LSHIFT))
        assert calls == [("build", "toy"), ("toggle", "toy"), ("build", "toy")]
    finally:
        app.watcher.stop()
        app.health.stop()
        pygame.quit()
