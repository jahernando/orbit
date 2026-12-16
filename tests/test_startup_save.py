"""startup_commit_offer + sync_remote: save/pull/push del arranque y `end`."""
import subprocess
import sys

import pytest


class _Tty:
    def isatty(self):
        return True


@pytest.fixture
def env(monkeypatch):
    import core.startup as st
    calls = {"commit": [], "sync": 0, "prompts": []}
    monkeypatch.setattr(st, "_git_status", lambda: [("M", "logbook.md")])
    monkeypatch.setattr(st, "_git_commit", lambda m: calls["commit"].append(m) or 0)
    monkeypatch.setattr(st, "sync_remote",
                        lambda: calls.__setitem__("sync", calls["sync"] + 1))
    monkeypatch.setattr("views.render.render.render_changed_to_cloud_background",
                        lambda: None)
    monkeypatch.setattr("builtins.input",
                        lambda p="": calls["prompts"].append(p) or "s")
    return st, calls


def test_saves_and_syncs_without_prompt(env, monkeypatch):
    st, calls = env
    monkeypatch.setattr(sys, "stdin", _Tty())
    st.startup_commit_offer()
    assert calls["prompts"] == []
    assert len(calls["commit"]) == 1 and calls["commit"][0].startswith("sync ")
    assert calls["sync"] == 1


def test_syncs_even_without_changes(env, monkeypatch):
    """Commits hechos con `save` (sin push) se suben aunque no haya nada nuevo."""
    st, calls = env
    monkeypatch.setattr(st, "_git_status", lambda: [("??", "workspace.md")])
    monkeypatch.setattr(sys, "stdin", _Tty())
    st.startup_commit_offer()
    assert calls["commit"] == []
    assert calls["sync"] == 1


def test_non_tty_does_nothing(env, monkeypatch):
    st, calls = env
    monkeypatch.setattr(sys, "stdin", open("/dev/null"))
    st.startup_commit_offer()
    assert calls["commit"] == []


# ── sync_remote against real repos ──────────────────────────────────────────

def _run(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout


def _commit(cwd, name, text):
    (cwd / name).write_text(text)
    _run(cwd, "add", name)
    _run(cwd, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", name)


@pytest.fixture
def repos(tmp_path, monkeypatch):
    """origin (bare), local clone (the workspace) and other clone (another machine)."""
    import core.startup as st
    origin = tmp_path / "origin.git"
    _run(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    seed = tmp_path / "seed"
    _run(tmp_path, "clone", "-q", str(origin), str(seed))
    _commit(seed, "a.md", "a\n")
    _run(seed, "push", "-q", "origin", "HEAD:main")
    local, other = tmp_path / "local", tmp_path / "other"
    for d in (local, other):
        _run(tmp_path, "clone", "-q", str(origin), str(d))
        _run(d, "config", "user.name", "t")
        _run(d, "config", "user.email", "t@t")
    monkeypatch.setattr(st, "ORBIT_DIR", local)
    monkeypatch.setattr(st, "_can_push", lambda: True)
    monkeypatch.setattr(sys, "stdin", _Tty())
    return st, origin, local, other


def _head(d, ref="HEAD"):
    return _run(d, "rev-parse", ref).strip()


def test_push_when_ahead(repos, capsys):
    st, origin, local, other = repos
    _commit(local, "b.md", "b\n")
    st.sync_remote()
    assert _head(origin, "main") == _head(local)
    assert "Push: 1 commit subido" in capsys.readouterr().out


def test_pull_then_push_when_diverged(repos, capsys):
    st, origin, local, other = repos
    _commit(other, "c.md", "c\n")
    _run(other, "push", "-q")
    _commit(local, "b.md", "b\n")
    st.sync_remote()
    out = capsys.readouterr().out
    assert "Pull: 1 commit traído" in out and "Push: 2 commits subidos" in out
    assert (local / "c.md").exists()
    assert _head(origin, "main") == _head(local)


def test_pull_conflict_aborts_and_reports(repos, capsys):
    st, origin, local, other = repos
    _commit(other, "a.md", "other\n")
    _run(other, "push", "-q")
    _commit(local, "a.md", "local\n")
    before = _head(local)
    st.sync_remote()
    out = capsys.readouterr().out
    assert "conflictos" in out and "CONFLICT" in out
    assert _head(local) == before
    assert (local / "a.md").read_text() == "local\n"
    assert _run(local, "status", "--porcelain") == ""


def test_push_error_is_shown(repos, capsys, monkeypatch):
    st, origin, local, other = repos
    _commit(local, "b.md", "b\n")
    _run(local, "remote", "set-url", "--push", "origin", str(origin.parent / "nope.git"))
    st.sync_remote()
    out = capsys.readouterr().out
    assert "Error en push" in out and "nope.git" in out


def test_up_to_date_is_silent(repos, capsys):
    st, origin, local, other = repos
    st.sync_remote()
    assert capsys.readouterr().out == ""
