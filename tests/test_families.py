"""Tests de familias de proyectos (ADR-059): core/families.py, la hoja por
familia del secretario, el agrupado de ⏩ en `agenda.md` y en `day`, y los
callouts en el render."""

import json
from datetime import date, timedelta

import pytest

from core import families as F

TODAY = date.today()
ISO = TODAY.isoformat()
TODAY_KEY = F.DAY_KEYS[TODAY.weekday()]
OTHER_KEY = F.DAY_KEYS[(TODAY.weekday() + 1) % 7]


def _d(n: int) -> str:
    return (TODAY + timedelta(days=n)).isoformat()


FAMILIES = {
    "next": {"emoji": "🔵", "days": [OTHER_KEY],
             "projects": ["next-a", "next-pn24"]},
    "hk":   {"emoji": "🟣", "days": [TODAY_KEY], "projects": ["hk-a"]},
    "ges":  {"emoji": "⚙️", "days": [OTHER_KEY], "types": ["gestion"]},
}


@pytest.fixture
def ws(tmp_path, monkeypatch):
    """🌀 next-a, hk-a, dis-dani · ⚙️ next-pn24, usc-ges."""
    projects = {}
    for emoji, tdir, names in (
            ("🌀", "🌀investigacion", ("next-a", "hk-a", "dis-dani")),
            ("⚙️", "⚙️gestion", ("next-pn24", "usc-ges"))):
        for name in names:
            proj = tmp_path / tdir / f"{emoji}{name}"
            proj.mkdir(parents=True)
            (proj / "project.md").write_text(
                f"# {name}\n- Tipo: x\n- Estado: [auto]\n- Prioridad: media\n")
            (proj / "logbook.md").write_text(f"# Logbook — {name}\n\n")
            (proj / "agenda.md").write_text(f"# Agenda — {name}\n\n")
            projects[name] = proj
    cfg = {"types": {"investigacion": "🌀", "gestion": "⚙️"},
           "families": FAMILIES}
    (tmp_path / "orbit.json").write_text(json.dumps(cfg))
    monkeypatch.setattr("core.config.ORBIT_HOME", tmp_path)
    monkeypatch.setattr("core.config._ORBIT_JSON", tmp_path / "orbit.json")
    monkeypatch.setattr("core.log.PROJECTS_DIR", tmp_path)
    return projects


def _seed(proj, **sections):
    from core.agenda_cmds import _read_agenda, _write_agenda
    data = _read_agenda(proj / "agenda.md")
    for k, v in sections.items():
        data[k] = v
    _write_agenda(proj / "agenda.md", data)


def _fup(desc, n=-1, **kw):
    return {"desc": desc, "status": "pending", "notes": [f"⏩ {_d(n)}"], **kw}


# ── core/families.py ─────────────────────────────────────────────────────────

class TestCore:

    def test_load_in_order(self, ws):
        fams = F.load_families()
        assert [f.name for f in fams] == ["next", "hk", "ges"]
        assert fams[1].days == (TODAY.weekday(),)
        assert fams[1].label == "🟣 hk"

    def test_name_wins_over_type(self, ws):
        # next-pn24 es ⚙️ gestión pero está nombrado en next.
        assert F.family_of(ws["next-pn24"]).name == "next"
        assert F.family_of(ws["usc-ges"]).name == "ges"
        assert F.family_of(ws["hk-a"]).name == "hk"

    def test_without_family(self, ws):
        assert F.family_of(ws["dis-dani"]) is None

    def test_several_days_and_several_families_a_day(self):
        cfg = {"families": {"a": {"days": ["mon", "thu"]},
                            "b": {"days": ["mon"]}}}
        fams = F.load_families(cfg)
        monday = date(2026, 10, 19)
        assert [f.name for f in F.families_on(monday, fams)] == ["a", "b"]
        assert fams[0].days_label == "lunes y jueves"

    def test_group_order_today_first_then_rest_then_none(self, ws):
        order = F.group_order(TODAY, F.load_families())
        assert [f.name if f else None for f in order] == [
            "hk", "next", "ges", None]

    def test_no_families_block(self):
        assert F.load_families({}) == []
        assert F.problems({}) == []

    def test_problems(self, ws):
        cfg = {"types": {"investigacion": "🌀", "gestion": "⚙️"},
               "families": {
                   "a": {"days": ["lun"], "projects": ["next-a", "nope"]},
                   "b": {"days": ["mon"], "projects": ["next-a"],
                         "types": ["gestion", "ocio"]},
                   "c": {"days": ["tue"], "types": ["gestion"]}}}
        msgs = F.problems(cfg)
        assert any("días no válidos" in m for m in msgs)
        assert any("«nope» no existe" in m for m in msgs)
        assert any("«next-a» está en «a» y en «b»" in m for m in msgs)
        assert any("tipo «ocio» no existe" in m for m in msgs)
        assert any("tipo «gestion» está en «b» y en «c»" in m for m in msgs)

    def test_valid_config_has_no_problems(self, ws):
        assert F.problems() == []


# ── Hoja por familia ─────────────────────────────────────────────────────────

class TestFamilyPage:

    def test_page_content_and_folding(self, ws, tmp_path):
        from views.secretary import families as SF
        _seed(ws["hk-a"],
              tasks=[_fup("revisar PMT"),
                     {"desc": "vencida", "date": _d(-3), "status": "pending"},
                     {"desc": "sin fecha", "status": "pending",
                      "notes": [f"⏩ {_d(4)}"]},
                     {"desc": "pronto", "date": _d(5), "status": "pending"}],
              events=[{"desc": "reunión", "date": _d(2), "time": "10:00"}],
              reminders=[{"desc": "recordar", "date": _d(1), "time": "09:00"}])
        out = tmp_path / "out"
        assert SF.generate(out) == 3
        page = (out / "hk.md").read_text()
        assert "# 🟣 hk" in page and "hoy es su día" in page
        # Hoy es su día: ⏩ y ⚠️ abiertos; próximas y sin fecha plegadas.
        assert "> [!warning]+ ⏩ Por triar (1)" in page
        assert "> [!warning]+ ⚠️ Vencidas (1)" in page
        assert "> [!note]- 🗂️ Sin fecha (1)" in page
        assert "> [!note]- 📅 Próximas · 30 días (3)" in page   # pronto, reunión, ⏩
        assert "recordar" not in page                           # sin recordatorios
        assert "⏩" + _d(4)[5:] in page                          # sin fecha con ⏩ futuro
        # Enlaces un nivel más abajo que el secretario.
        assert "](../../../🌀investigacion/🌀hk-a/project.md)" in page
        assert "](../../🌀" not in page
        # Toda línea de un callout lleva su «>» (también el separador de tabla).
        assert "\n|---" not in page

    def test_other_day_folded_and_next_day(self, ws, tmp_path):
        from views.secretary import families as SF
        _seed(ws["next-a"], tasks=[_fup("x")])
        SF.generate(tmp_path / "out")
        page = (tmp_path / "out" / "next.md").read_text()
        assert "> [!warning]- ⏩ Por triar (1)" in page
        assert "próximo:" in page

    def test_type_family_collects_projects(self, ws, tmp_path):
        from views.secretary import families as SF
        _seed(ws["usc-ges"], tasks=[_fup("firma")])
        _seed(ws["next-pn24"], tasks=[_fup("memoria")])
        SF.generate(tmp_path / "out")
        ges = (tmp_path / "out" / "ges.md").read_text()
        assert "firma" in ges and "memoria" not in ges

    def test_removed_family_page_is_deleted(self, ws, tmp_path):
        from views.secretary import families as SF
        out = tmp_path / "out"
        out.mkdir()
        (out / "vieja.md").write_text("x")
        SF.generate(out)
        assert not (out / "vieja.md").exists()


# ── agenda.md ────────────────────────────────────────────────────────────────

class TestAgenda:

    def _agenda(self, tmp_path):
        from views.secretary import agenda as SA
        out = tmp_path / "agenda.md"
        SA.generate(out)
        return out.read_text()

    def test_fups_grouped_by_family(self, ws, tmp_path):
        _seed(ws["hk-a"], tasks=[_fup("hk uno"), _fup("hk dos")])
        _seed(ws["next-a"], tasks=[_fup("next uno")])
        _seed(ws["dis-dani"], tasks=[_fup("dani uno")])
        md = self._agenda(tmp_path)
        assert "> 👥 Familias: 🔵 [next](families/next.md) ⏩1" in md
        assert "🟣 [hk](families/hk.md) ⏩2" in md
        assert "> Hoy es día de 🟣 [hk](families/hk.md): ⏩2" in md
        assert "### ⏩ Por triar · ⏩4" in md
        i_hk = md.index("> [!note]+ 🟣 [hk](families/hk.md) · ⏩2")
        i_next = md.index("> [!note]- 🔵 [next](families/next.md) · ⏩1")
        i_none = md.index("> [!note]- Sin familia · ⏩1")
        assert i_hk < i_next < i_none
        assert "> | ☐ | ⏩ |  |  |  | hk uno |" in md       # filas dentro del callout

    def test_overdue_grouped_by_family(self, ws, tmp_path):
        # Una familia sin ⏩ pero con una vencida también tiene su callout.
        _seed(ws["next-a"], tasks=[{"desc": "next vieja", "status": "pending",
                                    "date": _d(-5)}])
        _seed(ws["hk-a"], tasks=[_fup("hk uno"),
                                 {"desc": "hk vieja", "status": "pending",
                                  "date": _d(-3)}])
        md = self._agenda(tmp_path)
        assert "### ⏩ Por triar · ⚠️2 vencidas · ⏩1" in md
        assert "> [!note]+ 🟣 [hk](families/hk.md) · ⚠️1 ⏩1" in md
        assert "> [!note]- 🔵 [next](families/next.md) · ⚠️1" in md
        hk = md.index("> [!note]+ 🟣 [hk]")
        assert hk < md.index("> | ☐ | ⚠️ |  |  |  | hk vieja") < md.index("> | ☐ | ⏩ |  |  |  | hk uno")
        assert "\n| ☐ | ⚠️ |" not in md                  # ya no en la tabla de Hoy

    def test_without_families_unchanged(self, ws, tmp_path):
        (tmp_path / "orbit.json").write_text(json.dumps(
            {"types": {"investigacion": "🌀", "gestion": "⚙️"}}))
        _seed(ws["hk-a"], tasks=[_fup("hk uno")])
        md = self._agenda(tmp_path)
        assert "Familias" not in md and "[!note]" not in md
        assert "Por triar (" not in md and "hk uno" in md


# ── day / day fup ────────────────────────────────────────────────────────────

class TestDay:

    def test_decidir_grouped_today_first(self, ws):
        from core import triage as T
        _seed(ws["next-a"], tasks=[_fup("n1", -2)])
        _seed(ws["dis-dani"], tasks=[_fup("d1", -3)])
        _seed(ws["hk-a"], tasks=[_fup("h1", -1)])
        dirs = list(ws.values())
        sections = T.collect(dirs, TODAY, full=False)
        rows = sections[T.DECIDIR]
        assert [r.item["desc"] for r in rows] == ["h1", "n1", "d1"]
        lines = T.format_listing("t", sections, TODAY, show_project=True)
        text = "\n".join(lines)
        assert "· 🟣 hk · hoy (1)" in text
        assert text.index("· 🟣 hk") < text.index("· 🔵 next") < text.index("· sin familia")

    def test_no_families_no_groups(self, ws, tmp_path):
        from core import triage as T
        (tmp_path / "orbit.json").write_text(json.dumps(
            {"types": {"investigacion": "🌀", "gestion": "⚙️"}}))
        _seed(ws["hk-a"], tasks=[_fup("h1")])
        sections = T.collect(list(ws.values()), TODAY, full=False)
        assert all(r.group is None for r in sections[T.DECIDIR])


# ── Render ───────────────────────────────────────────────────────────────────

class TestRender:

    def test_callouts_become_details(self):
        from views.render.render import _md_to_html
        html = _md_to_html("> [!warning]+ ⏩ Por triar (1)\n> | a |\n> |---|\n> | 1 |\n\n"
                           "> [!note]- Sin fecha\n> **x**\n\nfin")
        assert '<details class="callout callout-warning" open><summary>⏩ Por triar (1)</summary>' in html
        assert '<details class="callout callout-note"><summary>Sin fecha</summary>' in html
        assert "<table>" in html and "<strong>x</strong>" in html
        assert "<p>fin</p>" in html

    def test_plain_blockquote_untouched(self):
        from views.render.render import _md_to_html
        assert "<blockquote>" in _md_to_html("> hola")


# ── Fase B: triaje por familia (ADR-060) ─────────────────────────────────────

def _feed(monkeypatch, *answers):
    from core import triage as T
    it = iter(answers)
    monkeypatch.setattr(T, "_prompt", lambda *a, **k: next(it, "q"))
    monkeypatch.setattr(T, "_refresh", lambda n: None)


def _read(proj):
    from core.agenda_cmds import _read_agenda
    return _read_agenda(proj / "agenda.md")


def _by_desc(proj, key="tasks"):
    return {t["desc"]: t for t in _read(proj)[key]}


def _fups(item):
    from core.agenda.display import item_followups
    return [f["date"] for f in item_followups(item)]


class TestFamDate:

    def test_next_family_day_is_strictly_after_today(self, ws):
        hk = [f for f in F.load_families() if f.name == "hk"][0]
        assert F.next_family_day(hk, TODAY) == TODAY + timedelta(days=7)
        assert F.fam_date(ws["next-a"], TODAY) == TODAY + timedelta(days=1)

    def test_without_family_uses_default_shift(self, ws, tmp_path):
        assert F.fam_date(ws["dis-dani"], TODAY) == TODAY + timedelta(days=7)
        cfg = json.loads((tmp_path / "orbit.json").read_text())
        cfg["families_default"] = "+3"
        (tmp_path / "orbit.json").write_text(json.dumps(cfg))
        assert F.fam_date(ws["dis-dani"], TODAY) == TODAY + timedelta(days=3)

    def test_resolve_tokens(self, ws):
        fams, with_none = F.resolve_tokens(["@hk", "@next"])
        assert [f.name for f in fams] == ["hk", "next"] and not with_none
        fams, with_none = F.resolve_tokens(["@all"])
        assert len(fams) == 3 and with_none
        with pytest.raises(ValueError, match="no hay familia «xx»"):
            F.resolve_tokens(["@xx"])

    def test_scope_dirs(self, ws):
        from core.triage import resolve_dirs
        dirs, label = F.scope_dirs(["@next"], resolve_dirs(None))
        assert {d.name for d in dirs} == {"🌀next-a", "⚙️next-pn24"}
        dirs, _ = F.scope_dirs(["@all"], resolve_dirs(None))
        assert len(dirs) == 5                    # incluye «sin familia»


class TestBatchGrammar:

    def test_ranges(self):
        from core import triage as T
        assert T.parse_fup_batch("1-3 fam", 5, TODAY) == [([1, 2, 3], "fam")]
        assert T.parse_fup_batch("2 4-5 clean", 5, TODAY) == [([2, 4, 5], "clean")]
        assert "al revés" in T.parse_fup_batch("3-1 fam", 5, TODAY)
        assert "no hay cita 6" in T.parse_fup_batch("4-6 fam", 5, TODAY)

    def test_several_groups_in_one_line(self):
        # Antes «fam 2 3 clean …» se guardaba como descripción del ⏩.
        from core import triage as T
        assert T.parse_fup_batch("1 4-5 fam 2 3 clean", 5, TODAY) == [
            ([1, 4, 5], "fam"), ([2, 3], "clean")]
        assert T.parse_fup_batch("1 none 2 viernes 3 plan", 5, TODAY) == [
            ([1], "none"), ([2], "viernes"), ([3], "plan")]

    def test_number_inside_a_date_does_not_split(self):
        from core import triage as T
        assert T.parse_fup_batch("1 en 3 dias", 5, TODAY) == [([1], "en 3 dias")]

    def test_keyword_with_trailing_text_is_an_error(self):
        from core import triage as T
        assert "sobra" in T.parse_fup_batch("1 clean ya", 5, TODAY)
        assert "sobra" in T.parse_fup_batch("1 none luego", 5, TODAY)

    def test_iso_date_is_not_a_range(self):
        from core import triage as T
        assert T.parse_fup_batch(f"1 {_d(3)}", 2, TODAY) == [([1], _d(3))]


class TestPlan:

    def _rows(self, ws, proj, **sections):
        from core import triage as T
        _seed(ws[proj], **sections)
        return T.number_rows(T.collect([ws[proj]], TODAY, full=False))

    def test_date_moves_what_surfaces_the_item(self, ws):
        from core import triage as T
        rows = self._rows(ws, "hk-a", tasks=[
            {"desc": "vencida", "date": _d(-2), "status": "pending",
             "notes": [f"⏩ {_d(-1)}"]},
            _fup("con fup", -1)])
        plan = {r.item["desc"]: T._plan(r, _d(3), TODAY) for r in rows}
        assert plan["vencida"] == ("date", _d(3), None)
        assert plan["con fup"] == ("fup", _d(3), None)

    def test_fam_none_clean_errors(self, ws):
        from core import triage as T
        rows = self._rows(ws, "hk-a",
                          tasks=[_fup("t", -1)],
                          events=[{"desc": "ev", "date": _d(-5),
                                   "notes": [f"⏩ {_d(-1)}"]}])
        r = {x.item["desc"]: x for x in rows}
        assert T._plan(r["t"], "fam", TODAY) == ("fup", _d(7), None)
        assert T._plan(r["t"], "none", TODAY) == ("none", None, None)
        assert "no se puede dejar sin fecha" in T._plan(r["ev"], "none", TODAY)
        assert T._plan(r["ev"], "clean", TODAY) == ("clean", None, None)

    def test_batch_moves_overdue_date_and_clears_due_fups(self, ws, monkeypatch, capsys):
        from core import triage as T
        _seed(ws["hk-a"], tasks=[
            {"desc": "vencida", "date": _d(-2), "status": "pending",
             "notes": [f"⏩ {_d(-1)}"]},
            _fup("con fup", -1)])
        _feed(monkeypatch, f"1-2 {_d(3)}", "s", "q")
        T.run_loop("t", [ws["hk-a"]], full=False, show_project=False,
                   today_fn=lambda: TODAY, fup_only=True)
        out = capsys.readouterr().out
        assert "→ 📅 fecha" in out and "→ ⏩" in out
        t = _by_desc(ws["hk-a"])
        assert t["vencida"]["date"] == _d(3) and _fups(t["vencida"]) == []
        assert t["con fup"].get("date") in (None, "") and _fups(t["con fup"]) == [_d(3)]


    def test_plan_dates_task_surfaced_by_fup(self, ws):
        from core import triage as T
        rows = self._rows(ws, "hk-a",
                          tasks=[_fup("t", -1),
                                 _fup("con crono", -1, crono="cronos/crono-x.md")],
                          events=[{"desc": "ev", "date": _d(-5),
                                   "notes": [f"⏩ {_d(-1)}"]}])
        r = {x.item["desc"]: x for x in rows}
        assert T._plan(r["t"], "plan", TODAY) == ("date", ISO, None)
        assert T._plan(r["t"], "plan +1", TODAY) == ("date", _d(1), None)
        assert "ya ha pasado" in T._plan(r["t"], f"plan {_d(-1)}", TODAY)
        assert "no reconocida" in T._plan(r["t"], "plan nunca", TODAY)
        assert "no se planifica" in T._plan(r["ev"], "plan", TODAY)
        assert "crono" in T._plan(r["con crono"], "plan", TODAY)

    def test_batch_plan_sets_date_and_clears_fup(self, ws, monkeypatch, capsys):
        from core import triage as T
        _seed(ws["hk-a"], tasks=[_fup("a", -1), _fup("b", 0)])
        _feed(monkeypatch, "1-2 plan +1", "s", "q")
        T.run_loop("t", [ws["hk-a"]], full=False, show_project=False,
                   today_fn=lambda: TODAY, fup_only=True)
        t = _by_desc(ws["hk-a"])
        assert "→ 📅 fecha" in capsys.readouterr().out
        for k in ("a", "b"):
            assert t[k]["date"] == _d(1) and _fups(t[k]) == []


class TestProposal:

    def test_rules(self, ws):
        from core import triage as T
        _seed(ws["hk-a"],
              tasks=[_fup("fup reciente", -3),
                     _fup("fup viejo", -20),
                     _fup("con crono", -20, crono="cronos/crono-x.md"),
                     {"desc": "vencida reciente", "date": _d(-3), "status": "pending"},
                     {"desc": "vencida vieja", "date": _d(-20), "status": "pending"}],
              milestones=[{"desc": "hito vencido", "date": _d(-3), "status": "pending"}],
              events=[{"desc": "evento", "date": _d(-30),
                       "notes": [f"⏩ {_d(-20)}"]}])
        _seed(ws["dis-dani"], tasks=[_fup("sin familia", -2)])
        _seed(ws["next-a"], tasks=[_fup("next", -2)])
        dirs = [ws["hk-a"], ws["dis-dani"], ws["next-a"]]
        rows = T.number_rows(T.collect(dirs, TODAY, full=False))
        got = {row.item["desc"]: (op, iso)
               for _i, row, op, iso, _d_ in T.propose(rows, TODAY, 14)}
        assert got["fup reciente"] == ("fup", _d(7))
        assert got["fup viejo"] == ("none", None)
        assert got["con crono"] == ("hand", None)
        assert got["vencida reciente"] == ("date", _d(7))
        assert got["vencida vieja"] == ("none", None)
        assert got["hito vencido"] == ("hand", None)
        assert got["evento"] == ("clean", None)
        assert got["sin familia"] == ("fup", _d(7))
        assert got["next"] == ("fup", _d(1))

    def test_day_family_accepts_proposal(self, ws, monkeypatch, capsys):
        from core import triage as T
        _seed(ws["hk-a"], tasks=[_fup("reciente", -3), _fup("viejo", -20)],
              events=[{"desc": "evento", "date": _d(-30),
                       "notes": [f"⏩ {_d(-20)}"]}])
        _seed(ws["next-a"], tasks=[_fup("de next", -3)])
        _feed(monkeypatch, "", "q")             # Enter = aceptar
        assert T.run_day_families(["@hk"]) == 0
        out = capsys.readouterr().out
        assert "Propuesta (14 días" in out and "🗂️ sin fecha" in out
        t = _by_desc(ws["hk-a"])
        assert _fups(t["reciente"]) == [_d(7)]
        assert _fups(t["viejo"]) == [] and not t["viejo"].get("date")
        ev = _by_desc(ws["hk-a"], "events")["evento"]
        assert _fups(ev) == [] and ev["date"] == _d(-30)   # el evento se queda
        assert _fups(_by_desc(ws["next-a"])["de next"]) == [_d(-3)]  # otra familia

    def test_declined_proposal_changes_nothing(self, ws, monkeypatch, capsys):
        from core import triage as T
        _seed(ws["hk-a"], tasks=[_fup("reciente", -3)])
        _feed(monkeypatch, "n", "q")
        T.run_day_families(["@hk"])
        assert _fups(_by_desc(ws["hk-a"])["reciente"]) == [_d(-3)]
        assert "no se aplica nada" in capsys.readouterr().out

    def test_day_fup_family_skips_proposal(self, ws, monkeypatch, capsys):
        from core import triage as T
        _seed(ws["hk-a"], tasks=[_fup("reciente", -3)])
        _feed(monkeypatch, "q")
        T.run_day_families(["@hk"], fup_only=True)
        assert "Propuesta" not in capsys.readouterr().out

    def test_unknown_family(self, ws, capsys):
        from core import triage as T
        assert T.run_day_families(["@xx"]) == 1
        assert "no hay familia «xx»" in capsys.readouterr().out


class TestCliFamilies:

    def test_day_routing(self, ws, monkeypatch):
        import orbit
        from types import SimpleNamespace
        calls = []
        monkeypatch.setattr("core.triage.run_day_families",
                            lambda t, fup_only=False: calls.append((t, fup_only)) or 0)
        args = lambda *toks: SimpleNamespace(mode=toks[0] if toks else None,
                                             project=toks[1] if len(toks) > 1 else None,
                                             more=list(toks[2:]))
        orbit.cmd_day(args("@hk"))
        orbit.cmd_day(args("fup", "@hk"))
        orbit.cmd_day(args("@hk", "@next", "@ges"))
        assert calls == [(["@hk"], False), (["@hk"], True),
                         (["@hk", "@next", "@ges"], False)]
        assert orbit.cmd_day(args("@hk", "foo")) == 1

    def test_hint_on_family_day(self, ws, monkeypatch, capsys):
        from core import triage as T
        _feed(monkeypatch, "q")
        _seed(ws["hk-a"], tasks=[_fup("x")])
        T.run_day()
        assert "💡 Hoy es día de 🟣 hk → day @hk" in capsys.readouterr().out

    def test_ls_expands_family(self, ws, capsys):
        import orbit
        assert sorted(orbit._family_project_names(["@next"])) == ["next-a", "next-pn24"]
        assert orbit._family_project_names(["@xx"]) is None

    def test_pinned_panel_rejects_families_only_in_listing_commands(self, ws):
        from core import context
        context.pin("hk-a")
        try:
            assert "familias" in context.check_foreign(["day", "@hk"])
            assert context.check_foreign(["log", "@JAH: revisar"]) is None
        finally:
            context.clear()


class TestOldestAge:

    def test_page_and_agenda_show_oldest_fup(self, ws, tmp_path):
        from views.secretary import agenda as SA
        from views.secretary import families as SF
        _seed(ws["hk-a"], tasks=[_fup("a", -23), _fup("b", -2)])
        SF.generate(tmp_path / "out")
        assert "⏩2 (23 d)" in (tmp_path / "out" / "hk.md").read_text()
        SA.generate(tmp_path / "agenda.md")
        assert "🟣 [hk](families/hk.md) ⏩2 (23 d)" in (tmp_path / "agenda.md").read_text()
