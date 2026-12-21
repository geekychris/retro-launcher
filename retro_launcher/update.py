# SPDX-License-Identifier: MIT
"""Bring every machine up to date: pull the repositories its descriptor points
into, then build what's missing (bin/retro-update-all, `retro update`,
`python -m retro_launcher --update-all`).

The repositories come from the descriptors, not a list: every [paths] entry,
cwd and build_cwd, and every absolute path in the build_command, is walked up to
the repository holding it (`git rev-parse --show-toplevel`; a submodule counts as
its superproject). Only repositories inside the projects folder count, so a
Homebrew or AmiKit path never does. Retro Launcher itself is always one.

A repository is pulled (`git pull --ff-only`, then `git submodule update --init
--recursive`) only when it is on its default branch with no uncommitted changes to
tracked files and hasn't diverged from its upstream. Otherwise it is left exactly
as it is, the reason is reported, and its machines are still built from what is
there. Nothing is ever stashed, reset, switched or discarded.

Each machine is then built with its build_command (the same code as --build):
only when something its build makes is missing, or always with --force. Each
build's output goes to <logs>/<machine>-update.log; a failure doesn't stop the
rest, and the exit status is 1 when anything failed.
"""
import argparse
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from . import config as cfgmod

LAUNCHER_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_BRANCHES = ("main", "master")
GIT_ENV = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="true", LC_ALL="C")
FETCH_TIMEOUT = 300


def logs_dir():
    return os.path.join(cfgmod.config_dir(), "logs")


# ---------------------------------------------------------------- git

def git(repo, *args, timeout=60):
    """(exit code, stdout+stderr stripped) of git in `repo`; never raises."""
    try:
        p = subprocess.run(["git", "-C", repo] + list(args), stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           env=GIT_ENV, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    return p.returncode, p.stdout.decode("utf-8", "replace").strip()


def nearest_dir(path):
    """The path itself if it's a folder, else the nearest folder above it that exists."""
    p = os.path.abspath(path)
    while p and not os.path.isdir(p):
        parent = os.path.dirname(p)
        if parent == p:
            return None
        p = parent
    return p


def repo_root(path, projects=None):
    """The git checkout `path` belongs to, or None.

    With `projects`, the outermost checkout below the projects folder on the way up
    from `path` as written: a vendored clone (third_party/...), a submodule or a
    symlinked build folder counts as the project holding it, not as a repository of
    its own. Without, the checkout git itself reports (a submodule's superproject)."""
    d = nearest_dir(path)
    if not d:
        return None
    if projects:
        top = os.path.abspath(os.path.expanduser(projects))
        best, p = None, d
        while inside(p, top) and os.path.normpath(p) != os.path.normpath(top) \
                and os.path.realpath(p) != os.path.realpath(top):
            if os.path.exists(os.path.join(p, ".git")):
                best = p
            parent = os.path.dirname(p)
            if parent == p:
                break
            p = parent
        if best:
            rc, out = git(best, "rev-parse", "--show-toplevel")
            return os.path.normpath(out) if rc == 0 and out else None
    rc, top = git(d, "rev-parse", "--show-toplevel")
    if rc or not top:
        return None
    while True:      # a submodule is updated with its superproject
        rc, sup = git(top, "rev-parse", "--show-superproject-working-tree")
        if rc or not sup:
            return os.path.normpath(top)
        top = sup


def inside(path, folder):
    """path is folder or below it, as written or with symlinks resolved."""
    for p, f in ((os.path.abspath(path), os.path.abspath(folder)),
                 (os.path.realpath(path), os.path.realpath(folder))):
        if p == f or p.startswith(f.rstrip(os.sep) + os.sep):
            return True
    return False


def machine_paths(cfg, key):
    """Every absolute path machine `key`'s descriptor names: [paths], cwd, build_cwd
    and the words of its build_command. The Python running us is left out."""
    p = cfg.platform(key)
    out = []
    for name, raw in (p.get("paths") or {}).items():
        out.append(cfg.expand(key, str(raw)))
    for field in ("cwd", "build_cwd"):
        if p.get(field):
            out.append(cfg.expand(key, str(p[field])))
    plan = cfg.build_plan(key)
    if plan:
        for argv in plan[0]:
            out += argv
    py = cfgmod.python_exe()
    seen, paths = set(), []
    for x in out:
        if x and os.path.isabs(x) and x != py and x not in seen:
            seen.add(x)
            paths.append(x)
    return paths


def discover(cfg, keys=None):
    """({machine: [repo root, ...]}, {path outside the projects folder: machine}).

    The repositories each machine's paths point into, in first-seen order."""
    projects = os.path.expanduser(str(cfg.general.get("projects", cfgmod.PROJECTS)))
    cache, repos, ignored = {}, {}, {}
    for key in keys or cfg.keys():
        found = []
        for path in machine_paths(cfg, key):
            d = nearest_dir(path)
            if d is None:
                continue
            if d not in cache:
                cache[d] = repo_root(d, projects) or repo_root(d)
            top = cache[d]
            if not top:
                continue
            if not inside(top, projects):
                ignored.setdefault(top, key)
                continue
            if top not in found:
                found.append(top)
        repos[key] = found
    return repos, ignored


class RepoResult:
    """What happened to one repository: status is pulled, up to date, skipped,
    failed or would pull / would skip (a dry run)."""

    def __init__(self, path, status, reason="", detail=""):
        self.path, self.status, self.reason, self.detail = path, status, reason, detail

    @property
    def name(self):
        return os.path.basename(self.path)

    @property
    def moved(self):
        return self.status == "pulled"

    def text(self):
        return self.status + (" (%s)" % self.reason if self.reason else "")


def default_branch(repo):
    """The remote's default branch (origin/HEAD), else main or master if one exists."""
    rc, ref = git(repo, "symbolic-ref", "--short", "-q", "refs/remotes/origin/HEAD")
    if rc == 0 and ref:
        return ref.split("/", 1)[1] if "/" in ref else ref
    for b in DEFAULT_BRANCHES:
        if git(repo, "rev-parse", "-q", "--verify", "refs/heads/" + b)[0] == 0:
            return b
    return None


def check(repo):
    """Why `repo` mustn't be pulled (a RepoResult with status skipped), or None.
    Looks only at local state."""
    rc, branch = git(repo, "symbolic-ref", "--short", "-q", "HEAD")
    if rc or not branch:
        return RepoResult(repo, "skipped", "detached HEAD")
    default = default_branch(repo)
    if branch != default and not (default is None and branch in DEFAULT_BRANCHES):
        return RepoResult(repo, "skipped", "on branch %s, not %s" % (branch, default or "main"))
    rc, dirty = git(repo, "status", "--porcelain", "--untracked-files=no")
    if rc:
        return RepoResult(repo, "failed", "git status: " + dirty)
    if dirty:
        n = len(dirty.splitlines())
        return RepoResult(repo, "skipped", "uncommitted changes in %d file%s" % (n, "" if n == 1 else "s"))
    if not target(repo, branch):
        return RepoResult(repo, "skipped", "%s has no upstream branch" % branch)
    return None


def target(repo, branch=None):
    """(remote, branch) to pull from: origin's branch of the same name when there is
    one (a fork's main may track the project it was forked from: we follow origin),
    else the branch's upstream; None if neither."""
    if branch is None:
        rc, branch = git(repo, "symbolic-ref", "--short", "-q", "HEAD")
        if rc or not branch:
            return None
    if git(repo, "rev-parse", "-q", "--verify", "refs/remotes/origin/" + branch)[0] == 0:
        return "origin", branch
    rc, up = git(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if rc or "/" not in up:
        return None
    remote, rbranch = up.split("/", 1)
    return remote, rbranch


def ahead_behind(repo, tgt):
    """(local commits, upstream commits) between HEAD and remote/branch."""
    rc, out = git(repo, "rev-list", "--left-right", "--count", "HEAD...%s/%s" % tgt)
    if rc:
        return None
    a, b = out.split()
    return int(a), int(b)


def update_repo(repo, dry_run=False, log=None):
    """Pull one repository if that's safe; a RepoResult either way."""
    def note(text):
        if log:
            log.write(text + "\n")
            log.flush()
    skip = check(repo)
    tgt = target(repo)
    if dry_run:
        if skip:
            return RepoResult(repo, "would skip", skip.reason)
        ab = ahead_behind(repo, tgt)
        if ab and ab[0] and ab[1]:
            return RepoResult(repo, "would skip", "diverged: %d local, %d upstream commits, "
                              "as of the last fetch" % ab)
        if ab and ab[1]:
            return RepoResult(repo, "would pull", "%d new commits as of the last fetch" % ab[1])
        return RepoResult(repo, "would pull", "on its default branch, clean")
    # fetch even when we won't pull: it moves only remote-tracking refs, and says how far behind
    remote = tgt[0] if tgt else "origin"
    rc, out = git(repo, "fetch", "--quiet", "--prune", remote, timeout=FETCH_TIMEOUT)
    note("$ git fetch %s   (in %s)\n%s" % (remote, repo, out))
    if skip:
        if skip.status == "skipped" and rc == 0 and tgt and "diverged" not in skip.reason:
            ab = ahead_behind(repo, tgt)
            if ab and ab[1]:
                skip.reason += "; %d upstream commit%s not pulled" % (ab[1], "" if ab[1] == 1 else "s")
        return skip
    if rc:
        return RepoResult(repo, "failed", "fetch failed: " + (out.splitlines() or ["?"])[-1])
    ab = ahead_behind(repo, tgt)
    if ab is None:
        return RepoResult(repo, "failed", "can't compare with %s/%s" % tgt)
    ahead, behind = ab
    if ahead and behind:
        return RepoResult(repo, "skipped", "diverged: %d local and %d upstream commits" % ab)
    if behind:
        rc, out = git(repo, "pull", "--ff-only", "--no-rebase", "--recurse-submodules=no",
                      tgt[0], tgt[1], timeout=FETCH_TIMEOUT)
        note("$ git pull --ff-only %s %s\n%s" % (tgt[0], tgt[1], out))
        if rc:
            return RepoResult(repo, "failed", "pull: " + (out.splitlines() or ["?"])[-1])
        result = RepoResult(repo, "pulled", "%d commit%s" % (behind, "" if behind == 1 else "s"))
    else:
        result = RepoResult(repo, "up to date",
                            "%d local commit%s not pushed" % (ahead, "" if ahead == 1 else "s")
                            if ahead else "")
    if os.path.exists(os.path.join(repo, ".gitmodules")):
        rc, out = git(repo, "submodule", "update", "--init", "--recursive", timeout=FETCH_TIMEOUT * 2)
        note("$ git submodule update --init --recursive\n" + out)
        if rc:
            return RepoResult(repo, "failed", "submodule update: " + (out.splitlines() or ["?"])[-1])
    return result


# ---------------------------------------------------------------- builds

class BuildResult:
    def __init__(self, key, status, reason="", log="", seconds=0.0):
        self.key, self.status, self.reason, self.log, self.seconds = key, status, reason, log, seconds

    @property
    def failed(self):
        return self.status == "failed"

    def text(self):
        return self.status + (" (%s)" % self.reason if self.reason else "")


def build_machine(cfg, key, force=False, dry_run=False, repos=()):
    """Build one machine if it needs it (always with force); a BuildResult."""
    from .__main__ import run_build, quote
    if not cfg.build_steps(key):
        return BuildResult(key, "not needed", "no build_command")
    missing = cfg.unbuilt(key)
    if not missing and not force:
        return BuildResult(key, "not needed")
    why = ("missing: " + ", ".join(missing)) if missing else "--force"
    if dry_run:
        steps, cwd, _ = cfg.build_plan(key)
        return BuildResult(key, "would build", why,
                           "\n".join("$ " + quote(s) + ("   (in %s)" % cwd if cwd else "") for s in steps))
    os.makedirs(logs_dir(), exist_ok=True)
    log = os.path.join(logs_dir(), key + "-update.log")
    t0 = time.time()
    with open(log, "w", encoding="utf-8") as f:
        f.write("retro-update-all: %s, %s (%s)\n" % (key, time.strftime("%Y-%m-%d %H:%M:%S"), why))
        for r in repos:
            f.write("  %s: %s\n" % (r.path, r.text()))
        f.write("\n")
        f.flush()
        try:
            rc = run_build(cfg, key, out=f)
        except Exception as e:      # one machine must never stop the rest
            f.write("error: %r\n" % e)
            rc = 1
        f.write("\nexit %d after %.0f s\n" % (rc, time.time() - t0))
    secs = time.time() - t0
    if rc:
        return BuildResult(key, "failed", "exit %d" % rc, log, secs)
    return BuildResult(key, "ok", why, log, secs)


# ---------------------------------------------------------------- summary

def fmt_time(s):
    if s < 0.5:
        return "-"
    s = int(round(s))
    return "%dm%02ds" % (s // 60, s % 60) if s >= 60 else "%ds" % s


def summary(rows, launcher=None, total=0.0):
    """The table: one row per machine and repository. rows: [(machine, [RepoResult],
    BuildResult)]; launcher: Retro Launcher's own RepoResult."""
    head = ("Machine", "Repository", "Pull", "Build", "Time")
    lines = []
    for key, repos, build in rows:
        b = build.text() + (" → " + short(build.log) if build.failed and build.log else "")
        t = fmt_time(build.seconds)
        if not repos:
            lines.append((key, "-", "-", b, t))
        for i, r in enumerate(repos):
            lines.append((key if i == 0 else "", r.name, r.text(), b if i == 0 else "",
                          t if i == 0 else ""))
    if launcher is not None:
        lines.append(("(launcher)", launcher.name, launcher.text(), "", ""))
    w = [max(len(head[i]), *(len(l[i]) for l in lines)) if lines else len(head[i])
         for i in range(5)]
    w[4] = 0     # last column: no padding
    fmt = lambda l: "  ".join(c.ljust(w[i]) for i, c in enumerate(l)).rstrip()
    out = [fmt(head), fmt(["-" * max(len(head[i]), w[i]) for i in range(5)])]
    out += [fmt(l) for l in lines]
    if total:
        out.append("total %s" % (fmt_time(total) if total >= 0.5 else "<1s"))
    return "\n".join(out)


def short(path):
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path.startswith(home + os.sep) else path


# ---------------------------------------------------------------- main

def parse(argv):
    ap = argparse.ArgumentParser(
        prog="retro-update-all",
        description="Pull every repository Retro Launcher's machines use (only when it is "
                    "on its default branch with no uncommitted changes), then build each "
                    "machine whose build output is missing. Ends with a table; exit status 1 "
                    "if anything failed.")
    ap.add_argument("--dry-run", "-n", action="store_true",
                    help="print what would be pulled and built, change nothing (no fetch)")
    ap.add_argument("--force", action="store_true", help="rebuild every machine, built or not")
    ap.add_argument("--only", metavar="KEYS",
                    help="only these machines, comma-separated (a8,c64); their repos only")
    ap.add_argument("--no-pull", action="store_true", help="build only, leave the repositories alone")
    ap.add_argument("--no-build", action="store_true", help="pull only")
    ap.add_argument("-j", "--jobs", type=int, default=1, metavar="N",
                    help="builds at once (default 1: some use Docker and every core)")
    ap.add_argument("--install-app", action="store_true",
                    help="when Retro Launcher itself was pulled, rebuild and reinstall the Mac "
                         "app (./build-app.sh --install, into /Applications/myapps)")
    ap.add_argument("--config", help="settings file (default: the per-user config.toml)")
    return ap.parse_args(argv)


def main(argv=None):
    a = parse(sys.argv[1:] if argv is None else argv)
    t_start = time.time()
    say = lambda *x: print(*x, flush=True)
    cfg = cfgmod.Config(a.config)
    keys = cfg.keys()
    if a.only:
        want = [k.strip() for k in a.only.split(",") if k.strip()]
        bad = [k for k in want if k not in keys]
        if bad:
            say("unknown machine: %s (%s)" % (", ".join(bad), " ".join(keys)))
            return 2
        keys = [k for k in keys if k in want]
    repos, ignored = discover(cfg, keys)
    launcher_repo = repo_root(LAUNCHER_ROOT) if not cfgmod.FROZEN else None
    every = []
    for k in keys:
        for r in repos[k]:
            if r not in every and r != launcher_repo:
                every.append(r)

    # 1. pull: Retro Launcher first (its descriptors may change), then each repository once
    results = {}
    launcher_result = None
    if a.no_pull:
        say("not pulling (--no-pull)")
    else:
        say("Pulling%s" % (" (dry run: nothing is fetched or changed)" if a.dry_run else ""))
        order = ([launcher_repo] if launcher_repo else []) + every
        os.makedirs(logs_dir(), exist_ok=True)
        with open(os.path.join(logs_dir(), "update-all.log"), "a", encoding="utf-8") as log:
            log.write("\n==== %s%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"),
                                        " (dry run)" if a.dry_run else ""))
            for r in order:
                res = update_repo(r, a.dry_run, log)
                results[r] = res
                log.write("%s: %s\n" % (r, res.text()))
                say("  %-20s %s" % (res.name, res.text()))
        launcher_result = results.get(launcher_repo)
        if launcher_result and launcher_result.moved:
            cfg = cfgmod.Config(a.config)     # the descriptors may have changed
    for top, k in sorted(ignored.items()):
        if a.dry_run:
            say("  (not a project repository, left alone: %s, from %s)" % (top, k))

    # 2. build, one machine after another unless -j
    def repo_rows(k):
        return [results.get(r) or RepoResult(r, "not pulled") for r in repos[k]]

    builds = {}
    if a.no_build:
        say("not building (--no-build)")
        for k in keys:
            builds[k] = BuildResult(k, "not built", "--no-build")
    else:
        say("")
        say("Building%s" % (" (dry run)" if a.dry_run else " (logs: %s)" % short(logs_dir())))

        def one(k):
            if not a.dry_run and (a.force or cfg.unbuilt(k)):
                say("  %-12s building..." % k)
            return build_machine(cfg, k, a.force, a.dry_run, repo_rows(k))

        if a.jobs > 1 and not a.dry_run:
            with ThreadPoolExecutor(a.jobs) as pool:
                for k, res in zip(keys, pool.map(one, keys)):
                    builds[k] = res
        else:
            for k in keys:
                builds[k] = one(k)
                if not builds[k].status.startswith("would") and builds[k].status != "not needed":
                    say("  %-12s %s (%s)" % (k, builds[k].text(), fmt_time(builds[k].seconds)))
        if a.dry_run:
            for k in keys:
                b = builds[k]
                say("  %-12s %s" % (k, b.text()))
                if b.status == "would build":
                    for line in b.log.splitlines():
                        say("      " + line)

    # 3. the Mac app, when Retro Launcher itself moved
    app_failed = False
    moved = bool(launcher_result and launcher_result.moved)
    if moved and a.install_app and not a.dry_run:
        say("")
        say("Retro Launcher changed: rebuilding the app (./build-app.sh --install)")
        rc = subprocess.run(["./build-app.sh", "--install"], cwd=LAUNCHER_ROOT).returncode
        app_failed = rc != 0
        say("  app install %s" % ("FAILED (exit %d)" % rc if rc else "done"))
    elif a.install_app and not moved:
        say("")
        say("Retro Launcher didn't change: app not reinstalled "
            "(./build-app.sh --install does it anyway)")
    elif (moved or (launcher_result and launcher_result.status == "would pull")) and not a.install_app:
        say("")
        say("Retro Launcher %s: add --install-app to reinstall the Mac app "
            "(or run ./build-app.sh --install)" % ("changed" if moved else "may change"))

    rows = [(k, repo_rows(k), builds[k]) for k in keys]
    say("")
    say(summary(rows, launcher_result, time.time() - t_start))
    failed = [k for k in keys if builds[k].failed] + \
        [r.name for r in results.values() if r.status == "failed"]
    stale = sorted({r.name for r in results.values() if r.status == "skipped"})
    if stale:
        say("")
        say("NOT UPDATED (built from what is checked out): " + ", ".join(stale))
    if failed or app_failed:
        say("")
        say("FAILED: " + ", ".join(failed + (["app install"] if app_failed else [])))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
