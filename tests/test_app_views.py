# SPDX-License-Identifier: MIT
"""The Systems view and the generated title card, off-screen."""
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

from retro_launcher import app as appmod  # noqa: E402
from retro_launcher import config as cfgmod  # noqa: E402


def make_cfg(tmp_path, monkeypatch, user_files):
    user = tmp_path / "systems"
    user.mkdir()
    for name, text in user_files.items():
        (user / name).write_text(text)
    monkeypatch.setenv("RETRO_SYSTEMS_DIR", str(user))
    projects = tmp_path / "projects"
    projects.mkdir()
    path = tmp_path / "config.toml"
    path.write_text('[general]\nprojects = "%s"\n' % projects)
    return cfgmod.Config(str(path))


def test_systems_view_lists_sources_and_flags_broken(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path, monkeypatch, {
        "bad.toml": "title = [",
        "toy.toml": 'title = "Toy"\nplain_command = "{emu}"\nprocess_match = "x"\n'
                    '[paths]\nemu = "/no/such/emu"\n',
    })
    lines = appmod.systems_report(cfg)
    text = "\n".join(lines)
    assert lines[0] == "BROKEN (not loaded):"
    assert "✗ bad  [user]" in text and "doesn't parse" in text
    toy = [ln for ln in lines if ln.startswith("! toy")]
    assert toy and "user (" in toy[0]
    assert "missing paths: emu" in text
    assert any(ln.startswith(("✓ 3do", "! 3do")) and "built-in" in ln for ln in lines)


def test_title_card_for_a_machine_without_art(tmp_path, monkeypatch):
    pygame.init()
    pygame.display.set_mode((64, 64))
    card = appmod.title_card(appmod.Fonts(), {"title": "Toy Computer", "subtitle": "Z80 · 1983",
                                              "accent": "#40c0ff"})
    assert card.get_size() == (800, 600)
    # the accent shows up in the stripes
    assert any(card.get_at((x, 590))[2] > 150 for x in range(500, 800, 10))
