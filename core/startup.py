"""startup.py — interactive checks fired from the shell startup chain.

Three checks, each callable independently:

  startup_untracked_check  — stage tracked files; prompt about untracked.
  startup_commit_offer     — if anything is staged, save without asking; then sync_remote.
  sync_remote              — fetch; pull (merge) if behind; push if ahead; show git errors.
  startup_code_update_check — fetch ORBIT_CODE and offer to pull/merge if behind.

Carved out of ``core/commit.py`` in v0.38: these are about *shell startup*,
not about the ``orbit commit`` command itself, and were only ever called
from ``core/shell.py``. ``commit.py`` retains the git primitives and
``run_commit``; this module composes them into startup-time prompts.
"""
import subprocess
import sys
from datetime import datetime
from typing import Optional

from core.config import ORBIT_HOME as ORBIT_DIR
from core.commit import (
    _git_status,
    _git_commit,
    _git_add_all_tracked,
    _prompt_untracked,
    _can_push,
)


# ── Code update check ────────────────────────────────────────────────────────

def _code_commits_behind() -> int:
    """Fetch origin in ORBIT_CODE and return how many commits we are behind.

    Returns 0 if up-to-date, not a git repo, or on error.
    """
    from core.config import ORBIT_CODE
    code_dir = str(ORBIT_CODE)
    try:
        rc = subprocess.run(
            ["git", "rev-parse", "--git-dir"],
            capture_output=True, cwd=code_dir,
        )
        if rc.returncode != 0:
            return 0

        rc = subprocess.run(
            ["git", "fetch", "origin", "--quiet"],
            capture_output=True, cwd=code_dir,
        )
        if rc.returncode != 0:
            return 0

        result = subprocess.run(
            ["git", "rev-list", "--count", "HEAD..origin/main"],
            capture_output=True, text=True, cwd=code_dir,
        )
        if result.returncode != 0:
            return 0
        return int(result.stdout.strip())
    except (FileNotFoundError, ValueError):
        return 0


def startup_code_update_check() -> None:
    """Check for code updates in the orbit code repo and offer to pull.

    Works in two modes:
    - Separated: ORBIT_CODE != ORBIT_HOME → check origin in ORBIT_CODE
    - Combined: ORBIT_CODE == ORBIT_HOME with 'public' remote → check public remote
    """
    from core.config import ORBIT_CODE
    code_dir = str(ORBIT_CODE)

    # Separated mode: code repo is separate from data
    if str(ORBIT_CODE) != str(ORBIT_DIR):
        behind = _code_commits_behind()
        if behind == 0:
            return

        print(f"  🔄 {behind} commit{'s' if behind != 1 else ''} nuevo{'s' if behind != 1 else ''} en orbit código")
        try:
            result = subprocess.run(
                ["git", "log", "--oneline", "HEAD..origin/main"],
                capture_output=True, text=True, cwd=code_dir,
            )
            if result.returncode == 0 and result.stdout.strip():
                for line in result.stdout.strip().splitlines()[:5]:
                    print(f"      {line}")
                if behind > 5:
                    print(f"      ... y {behind - 5} más")
        except FileNotFoundError:
            pass

        print()
        if not sys.stdin.isatty():
            return

        try:
            ans = input("  ¿Actualizar código? [S/n]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return

        if ans not in ("", "s", "si", "sí", "y", "yes"):
            return

        try:
            result = subprocess.run(
                ["git", "pull", "origin", "main"],
                cwd=code_dir,
            )
            if result.returncode == 0:
                print("  ✓ Código actualizado.")
            else:
                print("  ⚠️  Error en pull. Actualiza manualmente: cd ~/orbit && git pull")
        except FileNotFoundError:
            pass
        return

    # Combined mode: ORBIT_CODE == ORBIT_HOME, check 'public' remote
    try:
        result = subprocess.run(
            ["git", "remote"],
            capture_output=True, text=True, cwd=ORBIT_DIR,
        )
        if "public" not in result.stdout.splitlines():
            return
    except FileNotFoundError:
        return

    try:
        subprocess.run(
            ["git", "fetch", "public", "--quiet"],
            capture_output=True, cwd=ORBIT_DIR,
        )
        result = subprocess.run(
            ["git", "rev-list", "--count", "HEAD..public/main"],
            capture_output=True, text=True, cwd=ORBIT_DIR,
        )
        if result.returncode != 0:
            return
        behind = int(result.stdout.strip())
    except (FileNotFoundError, ValueError):
        return

    if behind == 0:
        return

    print(f"  🔄 {behind} commit{'s' if behind != 1 else ''} nuevo{'s' if behind != 1 else ''} en orbit público")
    try:
        result = subprocess.run(
            ["git", "log", "--oneline", "HEAD..public/main"],
            capture_output=True, text=True, cwd=ORBIT_DIR,
        )
        if result.returncode == 0 and result.stdout.strip():
            for line in result.stdout.strip().splitlines()[:5]:
                print(f"      {line}")
            if behind > 5:
                print(f"      ... y {behind - 5} más")
    except FileNotFoundError:
        pass

    print()
    if not sys.stdin.isatty():
        return

    try:
        ans = input("  ¿Merge desde public? [S/n]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return

    if ans not in ("", "s", "si", "sí", "y", "yes"):
        return

    try:
        result = subprocess.run(
            ["git", "merge", "public/main", "--no-edit"],
            cwd=ORBIT_DIR,
        )
        if result.returncode == 0:
            print("  ✓ Merge desde public realizado.")
        else:
            print("  ⚠️  Error en merge. Resuelve conflictos manualmente.")
    except FileNotFoundError:
        pass


# ── Untracked + commit prompts ───────────────────────────────────────────────

def startup_untracked_check() -> None:
    """Stage tracked files and prompt to add untracked ones.

    Called early in the startup sequence so new files are staged
    before the commit prompt.
    """
    _git_add_all_tracked()
    _prompt_untracked()


def startup_commit_offer() -> None:
    """Show uncommitted changes and save (+push) them without asking.

    Same rule as ``orbit save``: no message prompt, no confirmation; the
    message is always ``sync <fecha hora>``. Called after untracked check so
    all staged files are visible. Only in a tty (never from scripts/pipes).
    """
    status = [(c, p) for c, p in _git_status() if c != "??"]
    if not status:
        sync_remote()
        return

    n = len(status)
    print(f"  📌 {n} fichero{'s' if n != 1 else ''} modificado{'s' if n != 1 else ''} sin save")
    for code, path in status[:5]:
        print(f"      {code:<2}  {path}")
    if n > 5:
        print(f"      ... y {n - 5} más")
    print()

    if not sys.stdin.isatty():
        return

    msg = f"sync {datetime.now().strftime('%Y-%m-%d %H:%M')}"

    rc = _git_commit(msg)
    if rc != 0:
        print("  ✗ Error al hacer el save.")
        sync_remote()
        return

    print(f"  ✓ Save: \"{msg}\"")

    from views.render.render import render_changed_to_cloud_background
    render_changed_to_cloud_background()

    sync_remote()


# ── Sync with origin (pull + push) ───────────────────────────────────────────

def _git(args: list) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], capture_output=True, text=True,
                          cwd=ORBIT_DIR)


def _git_error(proc: subprocess.CompletedProcess) -> str:
    """Last meaningful lines of git's output, indented for the shell."""
    text = (proc.stderr or proc.stdout or "").strip()
    lines = [l for l in text.splitlines() if l.strip() and not l.startswith("hint:")]
    return "\n".join(f"      {l}" for l in lines[-6:]) or "      (sin mensaje de git)"


def _ahead_behind() -> Optional[tuple]:
    """(ahead, behind) of HEAD vs its upstream, or None without upstream."""
    proc = _git(["rev-list", "--left-right", "--count", "HEAD...@{u}"])
    if proc.returncode != 0:
        return None
    try:
        ahead, behind = (int(x) for x in proc.stdout.split())
    except ValueError:
        return None
    return ahead, behind


def sync_remote() -> None:
    """Bring the workspace in step with origin: fetch, pull if behind, push if ahead.

    Runs at shell startup and at ``end`` whether or not there was anything
    to save, so commits made with ``orbit save`` (which never pushes) reach
    the remote. A pull is a merge (never a rebase); if it conflicts, it is
    aborted and the workspace left as it was, with git's error shown. Push
    errors are shown too, never swallowed. tty-only, like the save.
    """
    if not sys.stdin.isatty() or not _can_push():
        return
    try:
        fetch = _git(["fetch", "--quiet", "origin"])
    except FileNotFoundError:
        return
    if fetch.returncode != 0:
        print("  ⚠️  No se pudo consultar el remoto (git fetch); ni pull ni push:")
        print(_git_error(fetch))
        return

    state = _ahead_behind()
    if state is None:
        return
    ahead, behind = state

    if behind:
        pull = _git(["pull", "--no-rebase", "--no-edit"])
        if pull.returncode != 0:
            if _git(["rev-parse", "-q", "--verify", "MERGE_HEAD"]).returncode == 0:
                _git(["merge", "--abort"])
                print(f"  ⚠️  Pull con conflictos ({behind} commit"
                      f"{'s' if behind != 1 else ''} del remoto): merge abortado, "
                      "el workspace queda como estaba; ni push.")
            else:
                print("  ⚠️  Error en pull; ni push:")
            print(_git_error(pull))
            print("      Resuélvelo a mano: git pull && git push")
            return
        print(f"  ✓ Pull: {behind} commit{'s' if behind != 1 else ''} traído"
              f"{'s' if behind != 1 else ''} del remoto.")
        state = _ahead_behind()
        ahead = state[0] if state else 0

    if not ahead:
        return
    push = _git(["push"])
    if push.returncode == 0:
        print(f"  ✓ Push: {ahead} commit{'s' if ahead != 1 else ''} subido"
              f"{'s' if ahead != 1 else ''}.")
    else:
        print("  ⚠️  Error en push:")
        print(_git_error(push))
