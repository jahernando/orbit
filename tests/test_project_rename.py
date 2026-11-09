"""test_project_rename.py — `orbit project rename` y su --dry-run."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from core.context import check_blocked
from core.project import run_project_rename

OLD = "⚙️viejo"
NEW = "⚙️nuevo"


def _project(type_dir: Path, name: str) -> Path:
    proj = type_dir / f"⚙️{name}"
    (proj / "notes").mkdir(parents=True)
    (proj / "project.md").write_text(f"# ⚙️{name}\n\n- Tipo: x\n- Estado: [auto]\n")
    (proj / "logbook.md").write_text(f"# Logbook — ⚙️{name}\n\n")
    (proj / "agenda.md").write_text(f"# Agenda — ⚙️{name}\n\n")
    return proj


@pytest.fixture
def ws(tmp_path, monkeypatch):
    home = tmp_path / "ws"
    type_dir = home / "⚙️gestion"
    old = _project(type_dir, "viejo")
    other = _project(type_dir, "otro")
    _project(type_dir, "viejo-2")
    cloud = tmp_path / "nube"
    cloud_proj = cloud / "⚙️gestion" / OLD
    (cloud_proj / "cloud").mkdir(parents=True)
    (old / "cloud").symlink_to(cloud_proj / "cloud")

    cfg = {"types": {"gestion": "⚙️"},
           "families": {"f": {"days": ["mon"], "projects": ["viejo", "otro"]}}}
    (home / "orbit.json").write_text(json.dumps(cfg))
    (other / "logbook.md").write_text(
        f"[x](../{OLD}/notes/a.md) [y](../{OLD}-2/b.md) [[{OLD}]] [[viejo]] "
        "[[viejo|alias]] [[viejo-2]] el viejo proyecto "
        "[z](../%E2%9A%99%EF%B8%8Fviejo/c.md)\n")

    user_home = tmp_path / "user"
    user_home.mkdir()
    monkeypatch.setenv("HOME", str(user_home))
    monkeypatch.setattr("core.config.ORBIT_HOME", home)
    monkeypatch.setattr("core.config._ORBIT_JSON", home / "orbit.json")
    monkeypatch.setattr("core.log.PROJECTS_DIR", home)
    monkeypatch.setattr("core.deliver._find_cloud_root", lambda: cloud)
    return {"home": home, "old": old, "other": other, "cloud": cloud,
            "new": type_dir / NEW, "user": user_home,
            "cloud_new": cloud / "⚙️gestion" / NEW}


def _snapshot(root: Path) -> dict:
    return {str(p): (os.readlink(p) if p.is_symlink() else p.read_bytes())
            for p in sorted(root.rglob("*")) if p.is_symlink() or p.is_file()}


def _git_init(home: Path) -> None:
    for args in (["init", "-q"], ["add", "-A"],
                 ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"]):
        subprocess.run(["git", *args], cwd=home, check=True)


class TestDryRun:
    def test_changes_nothing_and_shows_plan(self, ws, capsys):
        before = _snapshot(ws["home"].parent)
        assert run_project_rename("viejo", "nuevo", dry_run=True) == 0
        assert _snapshot(ws["home"].parent) == before
        out = capsys.readouterr().out
        assert f"{OLD} → {NEW}" in out
        assert "logbook.md" in out and "Dry-run" in out


class TestApply:
    def test_moves_dir_and_cloud(self, ws):
        assert run_project_rename("viejo", "nuevo") == 0
        assert not ws["old"].exists() and ws["new"].is_dir()
        assert ws["cloud_new"].is_dir()

    def test_cloud_symlink_repointed(self, ws):
        run_project_rename("viejo", "nuevo")
        link = ws["new"] / "cloud"
        assert link.is_symlink()
        assert link.resolve() == (ws["cloud_new"] / "cloud").resolve()

    def test_references_exact_only(self, ws):
        run_project_rename("viejo", "nuevo")
        text = (ws["other"] / "logbook.md").read_text()
        assert f"../{NEW}/notes/a.md" in text
        assert f"../{OLD}-2/b.md" in text          # otro proyecto
        assert f"[[{NEW}]] [[nuevo]] [[nuevo|alias]] [[viejo-2]]" in text
        assert "el viejo proyecto" in text         # prosa intacta
        assert "../%E2%9A%99%EF%B8%8Fnuevo/c.md" in text

    def test_own_headings(self, ws):
        run_project_rename("viejo", "nuevo")
        assert (ws["new"] / "project.md").read_text().startswith(f"# {NEW}\n")
        assert (ws["new"] / "logbook.md").read_text().startswith(f"# Logbook — {NEW}")

    def test_bare_heading(self, ws):
        (ws["old"] / "project.md").write_text("# viejo\n\n- Tipo: x\n")
        run_project_rename("viejo", "nuevo")
        assert (ws["new"] / "project.md").read_text().startswith("# nuevo\n")

    def test_families(self, ws):
        run_project_rename("viejo", "nuevo")
        cfg = json.loads((ws["home"] / "orbit.json").read_text())
        assert cfg["families"]["f"]["projects"] == ["nuevo", "otro"]

    def test_arxiv_state_key(self, ws):
        state = ws["home"] / ".arxiv-state.json"
        state.write_text(json.dumps({"projects": {OLD: {"w": 1}}}, ensure_ascii=False))
        run_project_rename("viejo", "nuevo")
        assert list(json.loads(state.read_text())["projects"]) == [NEW]

    def test_ics_and_history(self, ws):
        ics = ws["cloud"] / "calendar" / "projects"
        ics.mkdir(parents=True)
        (ics / f"{OLD}.ics").write_text("x")
        (ws["user"] / ".orbit_history-viejo").write_text("h")
        run_project_rename("viejo", "nuevo")
        assert (ics / f"{NEW}.ics").read_text() == "x"
        assert not (ics / f"{OLD}.ics").exists()
        assert (ws["user"] / ".orbit_history-nuevo").read_text() == "h"

    def test_leaves_records_and_derived(self, ws):
        history = ws["home"] / "history.md"
        panel = ws["home"] / "📊panel" / "a.md"
        panel.parent.mkdir()
        for f in (history, panel):
            f.write_text(f"[[{OLD}]]\n")
        run_project_rename("viejo", "nuevo")
        assert history.read_text() == f"[[{OLD}]]\n"
        assert panel.read_text() == f"[[{OLD}]]\n"

    def test_does_not_write_through_symlink(self, ws):
        external = ws["home"].parent / "externa.md"
        external.write_text(f"[[{OLD}]]\n")
        (ws["other"] / "notes" / "ext.md").symlink_to(external)
        run_project_rename("viejo", "nuevo")
        assert external.read_text() == f"[[{OLD}]]\n"

    def test_keeps_line_endings(self, ws):
        f = ws["other"] / "notes" / "crlf.md"
        f.write_bytes(f"[[{OLD}]]\r\n".encode())
        run_project_rename("viejo", "nuevo")
        assert f.read_bytes() == f"[[{NEW}]]\r\n".encode()

    def test_uses_git_mv(self, ws, capsys):
        _git_init(ws["home"])
        run_project_rename("viejo", "nuevo")
        assert "(git mv)" in capsys.readouterr().out
        status = subprocess.run(["git", "status", "--porcelain"], cwd=ws["home"],
                                capture_output=True, text=True).stdout
        assert sum(line.startswith("R") for line in status.splitlines()) >= 3

    def test_without_git(self, ws, capsys):
        run_project_rename("viejo", "nuevo")
        assert "(mv)" in capsys.readouterr().out

    def test_type_emoji_in_new_name_is_ignored(self, ws):
        assert run_project_rename("viejo", NEW) == 0
        assert ws["new"].is_dir()


class TestRefused:
    @pytest.mark.parametrize("bad", ["", "a b", "a/b", ".oculto", "viejo"])
    def test_bad_names(self, ws, bad):
        before = _snapshot(ws["home"].parent)
        assert run_project_rename("viejo", bad) == 1
        assert _snapshot(ws["home"].parent) == before

    def test_existing_project(self, ws):
        assert run_project_rename("viejo", "otro") == 1
        assert ws["old"].is_dir()

    def test_existing_cloud_dir(self, ws):
        ws["cloud_new"].mkdir(parents=True)
        assert run_project_rename("viejo", "nuevo") == 1
        assert ws["old"].is_dir()

    def test_legacy_filenames(self, ws):
        (ws["old"] / "viejo-logbook.md").write_text("x")
        assert run_project_rename("viejo", "nuevo") == 1
        assert ws["old"].is_dir()

    def test_rolls_back_cloud_if_dir_move_fails(self, ws, monkeypatch):
        def boom(src, dst):
            raise OSError("no")
        monkeypatch.setattr("core.project._move_project_dir", boom)
        before = _snapshot(ws["home"].parent)
        assert run_project_rename("viejo", "nuevo") == 1
        assert _snapshot(ws["home"].parent) == before

    def test_blocked_in_pinned_panel(self, monkeypatch):
        monkeypatch.setattr("core.context._pinned_name", "viejo")
        assert check_blocked(["project", "rename", "a", "b"])
