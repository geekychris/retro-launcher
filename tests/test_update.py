# SPDX-License-Identifier: MIT
"""retro-update-all: finding the repositories from the descriptors, the rules for
when a repository is pulled or left alone (fake git repositories in tmp), the
builds, and the summary table."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from retro_launcher import config as cfgmod  # noqa: E402
from retro_launcher import procs, update  # noqa: E402

GITENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
              GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com",
              GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")


def sh(cwd, *args):
    return subprocess.run(["git"] + list(args), cwd=str(cwd), env=GITENV, check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode().strip()


def commit(repo, name="f", text="x"):
    (repo / name).write_text(text)
    sh(repo, "add", name)
    sh(repo, "commit", "-q", "-m", "change " + name)


@pytest.fixture(autouse=True)
def quiet_git(monkeypatch):
    monkeypatch.setattr(update, "GIT_ENV", GITENV)


@pytest.fixture
def remote(tmp_path):
    """A bare 'origin' with one commit on main, and a function that clones it."""
    seed = tmp_path / "seed"
    seed.mkdir()
    sh(seed, "init", "-q", "-b", "main")
    commit(seed, "README", "hello")
    bare = tmp_path / "origin.git"
    sh(tmp_path, "clone", "-q", "--bare", str(seed), str(bare))

    def clone(where):
        sh(tmp_path, "clone", "-q", str(bare), str(where))
        return where

    def push_new(name="new"):
        commit(seed, name, name)
        sh(seed, "push", "-q", str(bare), "main")
    return clone, push_new


def test_clean_default_branch_behind_is_pulled(tmp_path, remote):
    clone, push_new = remote
    repo = clone(tmp_path / "work")
    push_new("a")
    push_new("b")
    r = update.update_repo(str(repo))
    assert r.status == "pulled" and r.reason == "2 commits" and r.moved
    assert (repo / "a").exists() and (repo / "b").exists()


def test_up_to_date(tmp_path, remote):
    clone, _ = remote
    r = update.update_repo(str(clone(tmp_path / "work")))
    assert r.status == "up to date" and not r.moved


def test_untracked_files_dont_block_a_pull(tmp_path, remote):
    clone, push_new = remote
    repo = clone(tmp_path / "work")
    (repo / "scratch.txt").write_text("mine")
    push_new()
    assert update.update_repo(str(repo)).status == "pulled"
    assert (repo / "scratch.txt").read_text() == "mine"


def test_dirty_tree_is_skipped_and_left_alone(tmp_path, remote):
    clone, push_new = remote
    repo = clone(tmp_path / "work")
    (repo / "README").write_text("edited, not committed")
    push_new()
    r = update.update_repo(str(repo))
    assert r.status == "skipped"
    assert "uncommitted changes in 1 file" in r.reason
    assert "1 upstream commit not pulled" in r.reason       # it fetched, so it knows
    assert (repo / "README").read_text() == "edited, not committed"
    assert not (repo / "new").exists()
    assert sh(repo, "stash", "list") == ""                   # never stashed


def test_feature_branch_is_skipped_and_stays_checked_out(tmp_path, remote):
    clone, push_new = remote
    repo = clone(tmp_path / "work")
    sh(repo, "checkout", "-q", "-b", "feat/art-pass-2")
    push_new()
    r = update.update_repo(str(repo))
    assert r.status == "skipped" and "on branch feat/art-pass-2, not main" in r.reason
    assert sh(repo, "branch", "--show-current") == "feat/art-pass-2"
    assert sh(repo, "rev-parse", "main") != sh(repo, "rev-parse", "origin/main")   # main untouched


def test_diverged_is_skipped_and_keeps_local_commits(tmp_path, remote):
    clone, push_new = remote
    repo = clone(tmp_path / "work")
    commit(repo, "local", "mine")
    push_new()
    head = sh(repo, "rev-parse", "HEAD")
    r = update.update_repo(str(repo))
    assert r.status == "skipped" and r.reason.startswith("diverged: 1 local and 1 upstream")
    assert sh(repo, "rev-parse", "HEAD") == head


def test_local_commits_only_is_up_to_date(tmp_path, remote):
    clone, _ = remote
    repo = clone(tmp_path / "work")
    commit(repo, "local", "mine")
    r = update.update_repo(str(repo))
    assert r.status == "up to date" and "1 local commit not pushed" in r.reason


def test_detached_head_is_skipped(tmp_path, remote):
    clone, _ = remote
    repo = clone(tmp_path / "work")
    sh(repo, "checkout", "-q", "--detach")
    assert update.update_repo(str(repo)).reason == "detached HEAD"


def test_a_fork_follows_origin_not_the_project_it_tracks(tmp_path, remote):
    """hatari_augmented's main tracks upstream/main (the original Hatari): pull origin."""
    clone, push_new = remote
    repo = clone(tmp_path / "work")
    other = tmp_path / "upstream"
    other.mkdir()
    sh(other, "init", "-q", "-b", "main")
    commit(other, "unrelated")
    sh(repo, "remote", "add", "upstream", str(other))
    sh(repo, "fetch", "-q", "upstream")
    sh(repo, "branch", "-q", "--set-upstream-to", "upstream/main")
    push_new()
    r = update.update_repo(str(repo))
    assert r.status == "pulled" and (repo / "new").exists()


def test_dry_run_changes_nothing(tmp_path, remote):
    clone, push_new = remote
    repo = clone(tmp_path / "work")
    push_new()
    sh(repo, "fetch", "-q")
    head = sh(repo, "rev-parse", "HEAD")
    r = update.update_repo(str(repo), dry_run=True)
    assert r.status == "would pull" and "1 new commits" in r.reason
    assert sh(repo, "rev-parse", "HEAD") == head
    (repo / "README").write_text("dirty")
    assert update.update_repo(str(repo), dry_run=True).status == "would skip"


# ---------------------------------------------------------------- finding the repositories

TOY = '''title = "Toy {n}"
selector_command = "{emu} --menu"
plain_command = "{emu}"
process_match = "toy-{n}-never-running"
cwd = "{root}"
build_command = ["{python} -c \\"open('{root}/out.img', 'w').write('x')\\"", "{tool}/make"]
build_paths = ["img"]
[paths]
root = "%(root)s"
emu = "{root}/third_party/emu/build/emu"
img = "{root}/out.img"
core = "{root}/emulator/build/core.dylib"
other = "%(other)s/data"
tool = "%(outside)s"
amikit = "/Applications/NoSuchApp.app/Contents/Dev"
'''


@pytest.fixture
def tree(tmp_path, monkeypatch, remote):
    """projects/{alpha,beta}: alpha's descriptor points into alpha, a vendored clone in
    alpha/third_party, a symlink to beta's build folder, beta, and a repo outside."""
    clone, _ = remote
    user = tmp_path / "systems"
    user.mkdir()
    monkeypatch.setenv("RETRO_SYSTEMS_DIR", str(user))
    monkeypatch.setattr(cfgmod, "BUILTIN_DIR", str(tmp_path / "no-builtins"), raising=False)
    from retro_launcher import systems
    monkeypatch.setattr(systems, "BUILTIN_DIR", str(tmp_path / "no-builtins"))
    monkeypatch.setattr(procs, "_LOGIN_PATH", "")
    projects = tmp_path / "projects"
    projects.mkdir()
    alpha = clone(projects / "alpha")
    beta = clone(projects / "beta")
    outside = clone(tmp_path / "elsewhere")
    vend = alpha / "third_party" / "emu"
    vend.mkdir(parents=True)
    sh(vend, "init", "-q", "-b", "main")
    (beta / "emulator" / "build").mkdir(parents=True)
    (alpha / "emulator").mkdir()
    os.symlink(str(beta / "emulator" / "build"), str(alpha / "emulator" / "build"))
    (user / "toy.toml").write_text(TOY % {"root": alpha, "other": beta, "outside": outside})
    (user / "solo.toml").write_text(TOY.replace("Toy", "Solo") % {
        "root": beta, "other": beta, "outside": outside})
    cfgpath = tmp_path / "config.toml"
    cfgpath.write_text('[general]\nprojects = "%s"\n' % projects)
    return cfgmod.Config(str(cfgpath)), projects, alpha, beta, outside


def test_discovery_finds_each_machines_repos(tree):
    cfg, projects, alpha, beta, outside = tree
    repos, ignored = update.discover(cfg)
    real = lambda ps: [os.path.realpath(p) for p in ps]
    # alpha (its vendored clone and symlinked build folder count as alpha), then beta for "other"
    assert real(repos["toy"]) == real([alpha, beta])
    assert real(repos["solo"]) == real([beta])
    # a repository outside the projects folder is reported, never pulled
    assert [os.path.realpath(p) for p in ignored] == [os.path.realpath(str(outside))]


def test_discovery_skips_the_python_running_it(tree, monkeypatch):
    cfg, *_ = tree
    paths = update.machine_paths(cfg, "toy")
    assert cfgmod.python_exe() not in paths
    assert any(p.endswith("/make") for p in paths)        # build_command words count


def test_update_all_end_to_end(tree, tmp_path, monkeypatch, remote, capsys):
    cfg, projects, alpha, beta, _ = tree
    _, push_new = remote
    monkeypatch.setattr(update, "LAUNCHER_ROOT", str(tmp_path / "not-a-repo"))
    monkeypatch.setattr(cfgmod, "config_dir", lambda: str(tmp_path / "cfgdir"))
    push_new("fresh")
    sh(beta, "checkout", "-q", "-b", "feat/x")
    # toy's second build step (a missing program) fails: the rest still runs, exit 1
    rc = update.main(["--config", cfg.path])
    out = capsys.readouterr().out
    assert rc == 1
    assert (alpha / "fresh").exists()                      # alpha pulled
    assert not (beta / "fresh").exists()                   # beta on a feature branch: left alone
    assert "NOT UPDATED (built from what is checked out): beta" in out
    log = tmp_path / "cfgdir" / "logs" / "toy-update.log"
    assert log.exists() and "alpha: pulled (1 commit)" in log.read_text()
    assert "failed (exit 127) → " in out and "FAILED: solo, toy" in out
    table = out[out.index("Machine"):]
    assert "toy" in table and "solo" in table and "pulled (1 commit)" in table
    assert "skipped (on branch feat/x, not main" in table


def test_only_and_dry_run(tree, tmp_path, monkeypatch, capsys):
    cfg, projects, alpha, beta, _ = tree
    monkeypatch.setattr(update, "LAUNCHER_ROOT", str(tmp_path / "not-a-repo"))
    monkeypatch.setattr(cfgmod, "config_dir", lambda: str(tmp_path / "cfgdir"))
    rc = update.main(["--config", cfg.path, "--only", "solo", "--dry-run"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "would build (missing: img)" in out and "toy" not in out
    assert not (beta / "out.img").exists()
    assert update.main(["--config", cfg.path, "--only", "nope"]) == 2


def test_build_not_needed_unless_forced(tree, tmp_path, monkeypatch):
    cfg, projects, alpha, beta, _ = tree
    monkeypatch.setattr(cfgmod, "config_dir", lambda: str(tmp_path / "cfgdir"))
    (beta / "out.img").write_text("built")
    assert update.build_machine(cfg, "solo").status == "not needed"
    r = update.build_machine(cfg, "solo", force=True)
    assert r.status == "failed" and r.log.endswith("solo-update.log")   # make doesn't exist
    assert "$ " in open(r.log).read()


# ---------------------------------------------------------------- the summary

def test_summary_table():
    R, B = update.RepoResult, update.BuildResult
    rows = [
        ("atari", [R("/p/atari_st_games", "pulled", "3 commits"), R("/p/hatari", "up to date")],
         B("atari", "ok", "--force", "/l/atari-update.log", 75)),
        ("c64", [R("/p/c64_dev", "skipped", "on branch feat/art-pass-2, not main")],
         B("c64", "failed", "exit 2", "/l/c64-update.log", 4)),
        ("amigaos4", [], B("amigaos4", "not needed")),
    ]
    out = update.summary(rows, R("/x/retro-launcher", "up to date"), 80).splitlines()
    assert out[0].split() == ["Machine", "Repository", "Pull", "Build", "Time"]
    assert out[2].split()[:4] == ["atari", "atari_st_games", "pulled", "(3"]
    assert out[2].endswith("1m15s")
    assert out[3].split() == ["hatari", "up", "to", "date"]          # second repo: no machine
    assert "failed (exit 2) → /l/c64-update.log" in out[4] and out[4].endswith("4s")
    assert out[5].split() == ["amigaos4", "-", "-", "not", "needed", "-"]
    assert out[6].startswith("(launcher)") and out[-1] == "total 1m20s"
    widths = {len(l) for l in out[:2]}
    assert len(widths) == 1                                            # header and rule line up
