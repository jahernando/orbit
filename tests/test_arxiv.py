"""Unit tests for core/arxiv.py — feed diario de arXiv por proyecto (ADR-050)."""

import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from core import arxiv


# ── Helpers ──────────────────────────────────────────────────────────────────

TOPICS = """\
# Temas arXiv — test

## Categorías
hep-ex, physics.ins-det
astro-ph.CO

## Autores vigilados
Gómez Cadenas

## Tema: neutrinos #neutrinos
- neutrinoless double beta
- neutrino oscillation

## Tema: detectores #detectores
- "TPC"
- liquid xenon

## Excluir
- swampland

## Ajustes
tope: 2
umbral: 1
retroceso: 3
"""


def _entry(**kw):
    base = {
        "id": "2609.00001", "title": "A paper", "summary": "Some abstract.",
        "authors": ["A. Author"], "categories": ["hep-ex"], "primary": "hep-ex",
        "published": "2026-09-10", "abs": "https://arxiv.org/abs/2609.00001",
        "pdf": "https://arxiv.org/pdf/2609.00001",
    }
    base.update(kw)
    return base


def _make_project(tmp_path: Path, name: str = "📖phys") -> Path:
    type_dir = tmp_path / "📖formacion"
    type_dir.mkdir(parents=True, exist_ok=True)
    proj = type_dir / name
    (proj / "notes").mkdir(parents=True, exist_ok=True)
    (proj / "project.md").write_text(f"# {name}\n\n📖 Formación\n")
    (proj / "logbook.md").write_text(f"# Logbook — {name}\n\n")
    (proj / "highlights.md").write_text(f"# Highlights — {name}\n\n")
    (proj / "agenda.md").write_text(f"# Agenda — {name}\n\n")
    return proj


@pytest.fixture
def feed_env(tmp_path, monkeypatch):
    """Proyecto con fichero de temas + estado aislado."""
    proj = _make_project(tmp_path)
    (proj / "notes" / arxiv.TOPICS_FILENAME).write_text(TOPICS)
    monkeypatch.setattr("core.config.ORBIT_HOME", tmp_path)
    monkeypatch.setattr("core.config._ORBIT_JSON", tmp_path / "orbit.json")
    monkeypatch.setattr("core.log.PROJECTS_DIR", tmp_path)
    monkeypatch.setattr(arxiv, "STATE_PATH", tmp_path / ".arxiv-state.json")
    return {"tmp": tmp_path, "proj": proj}


# ── Config ───────────────────────────────────────────────────────────────────

def test_parse_topics_reads_every_section():
    cfg = arxiv.parse_topics(TOPICS)
    assert cfg.categories == ["hep-ex", "physics.ins-det", "astro-ph.CO"]
    assert cfg.authors == ["Gómez Cadenas"]
    assert [t.tag for t in cfg.themes] == ["#neutrinos", "#detectores"]
    assert cfg.excludes == ["swampland"]
    assert cfg.setting("tope") == 2
    assert cfg.setting("retroceso") == 3


def test_parse_topics_derives_tag_when_absent():
    cfg = arxiv.parse_topics("## Tema: Detectores de Xenón\n- xenon\n")
    assert cfg.themes[0].tag == "#detectores-de-xenon"


def test_parse_topics_drops_themes_without_terms():
    cfg = arxiv.parse_topics("## Tema: vacío #v\n\n## Tema: lleno #l\n- algo\n")
    assert [t.tag for t in cfg.themes] == ["#l"]


def test_setting_falls_back_on_garbage():
    cfg = arxiv.parse_topics("## Ajustes\ntope: muchos\n")
    assert cfg.setting("tope") == arxiv.DEFAULTS["tope"]


# ── Coincidencia de términos ─────────────────────────────────────────────────

def test_plain_term_ignores_case_and_accents():
    assert arxiv._term_matches("reconstrucción", "Event Reconstrucción here",
                               arxiv._normalize("Event Reconstrucción here"))


def test_plain_term_needs_word_boundary():
    raw = "the axionic field"
    assert not arxiv._term_matches("axion", raw, arxiv._normalize(raw))


def test_quoted_term_is_a_strict_acronym():
    raw, norm = "A TPC detector", arxiv._normalize("A TPC detector")
    assert arxiv._term_matches('"TPC"', raw, norm)
    low = "a tpc detector"
    assert not arxiv._term_matches('"TPC"', low, arxiv._normalize(low))


# ── Puntuación ───────────────────────────────────────────────────────────────

def test_score_tags_every_matching_theme():
    cfg = arxiv.parse_topics(TOPICS)
    scored = arxiv._score_entry(
        _entry(title="Neutrinoless double beta in a TPC", summary="liquid xenon"), cfg)
    assert set(scored["tags"]) == {"#neutrinos", "#detectores"}
    # título: "neutrinoless double beta" + "TPC" (×2) · resumen: "liquid xenon" (×1)
    assert scored["score"] == 5


def test_score_zero_when_excluded():
    cfg = arxiv.parse_topics(TOPICS)
    scored = arxiv._score_entry(
        _entry(title="Neutrino oscillation and the swampland"), cfg)
    assert scored["score"] == 0
    assert scored["excluded"] == "swampland"


def test_watched_author_outweighs_a_single_term():
    cfg = arxiv.parse_topics(TOPICS)
    plain = arxiv._score_entry(_entry(title="neutrino oscillation study"), cfg)
    byauthor = arxiv._score_entry(
        _entry(title="neutrino oscillation study",
               authors=["J.J. Gómez Cadenas", "Otra"]), cfg)
    assert byauthor["score"] > plain["score"]
    assert "#autor-vigilado" in byauthor["tags"]


# ── Atom ─────────────────────────────────────────────────────────────────────

_ATOM_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"
      xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2609.01234v2</id>
    <published>2026-09-10T12:00:00Z</published>
    <title>Search for
      neutrinoless double beta decay</title>
    <summary>We report a search.</summary>
    <author><name>A. Uno</name></author>
    <author><name>B. Dos</name></author>
    <arxiv:primary_category term="hep-ex"/>
    <category term="hep-ex"/>
    <category term="physics.ins-det"/>
    <link href="http://arxiv.org/pdf/2609.01234v2" title="pdf"/>
  </entry>
</feed>
"""


def test_parse_feed_strips_version_and_folds_title():
    entries = arxiv._parse_feed(_ATOM_SAMPLE)
    assert len(entries) == 1
    e = entries[0]
    assert e["id"] == "2609.01234"
    assert e["title"] == "Search for neutrinoless double beta decay"
    assert e["authors"] == ["A. Uno", "B. Dos"]
    assert e["primary"] == "hep-ex"
    assert e["published"] == "2026-09-10"
    assert e["abs"] == "https://arxiv.org/abs/2609.01234"


def test_parse_feed_survives_broken_xml():
    assert arxiv._parse_feed("<feed>not closed") == []


def test_build_query_joins_categories_and_window():
    q = arxiv._build_query(["hep-ex", "hep-ph"],
                           datetime(2026, 9, 1, tzinfo=timezone.utc),
                           datetime(2026, 9, 8, tzinfo=timezone.utc))
    assert "cat:hep-ex OR cat:hep-ph" in q
    assert "submittedDate:[202609010000 TO 202609080000]" in q


# ── Bandeja ──────────────────────────────────────────────────────────────────

def test_prepend_creates_inbox_with_sentinel(tmp_path):
    inbox = tmp_path / "notes" / arxiv.INBOX_FILENAME
    arxiv.prepend_block(inbox, "📖phys", "## 2026-09-11\n\n- [ ] 📎 [T](u) #x")
    text = inbox.read_text()
    assert arxiv.SENTINEL in text
    assert text.index(arxiv.SENTINEL) < text.index("## 2026-09-11")


def test_prepend_puts_newest_on_top(tmp_path):
    inbox = tmp_path / "notes" / arxiv.INBOX_FILENAME
    arxiv.prepend_block(inbox, "📖phys", "## viejo\n\n- [ ] 📎 [A](u) #x")
    arxiv.prepend_block(inbox, "📖phys", "## nuevo\n\n- [ ] 📎 [B](u) #x")
    text = inbox.read_text()
    assert text.index("## nuevo") < text.index("## viejo")


def test_render_entry_carries_link_tags_and_matches():
    cfg = arxiv.parse_topics(TOPICS)
    entry = _entry(title="Neutrino oscillation", authors=["A", "B", "C", "D"])
    line = arxiv.render_entry(entry, arxiv._score_entry(entry, cfg))
    assert "- [ ] 📎 [Neutrino oscillation](https://arxiv.org/abs/2609.00001) #neutrinos" in line
    assert "+1" in line                      # 4 autores → 3 + resto
    assert "coincide: neutrino oscillation" in line


# ── Triaje ───────────────────────────────────────────────────────────────────

_INBOX = """\
# arXiv — 📖phys

<!-- orbit:arxiv-inbox -->

## 2026-09-11 · 2 artículos

- [x] 📎 [Uno](https://arxiv.org/abs/1) #neutrinos
  - 1 · hep-ex · 2026-09-10 · A. Uno
  - coincide: neutrino
- [ ] 📎 [Dos](https://arxiv.org/abs/2) #detectores
  - 2 · hep-ex · 2026-09-10 · B. Dos
"""


def test_parse_inbox_finds_marks_and_tags():
    items = arxiv.parse_inbox(_INBOX.splitlines())
    assert [i.title for i in items] == ["Uno", "Dos"]
    assert items[0].marked and not items[1].marked
    assert items[0].tags == ["#neutrinos"]


_DAYS = """\
# arXiv — 📖phys

<!-- orbit:arxiv-inbox — orbit inserta las entradas nuevas justo debajo. No borres esta línea. -->

## 2026-09-12 · 2 artículos · 30 revisados

- [ ] 🗂️ día triado
- [x] 📎 [Tres](https://arxiv.org/abs/3) #neutrinos
  - 3 · hep-ex · 2026-09-12 · C. Tres
- [ ] 📎 [Cuatro](https://arxiv.org/abs/4) #ia
  - 4 · hep-ex · 2026-09-12 · D. Cuatro

## 2026-09-11 · 2 artículos · 40 revisados

- [x] 🗂️ día triado ✅ 2026-12-16
- [x] 📎 [Uno](https://arxiv.org/abs/1) #neutrinos #relevante ✅ 2026-12-16
  - 1 · hep-ex · 2026-09-10 · A. Uno
  - coincide: neutrino
- [ ] 📎 [Dos](https://arxiv.org/abs/2) #detectores
  - 2 · hep-ex · 2026-09-10 · B. Dos
"""


def _write_inbox(proj, text=_DAYS):
    path = proj / "notes" / arxiv.INBOX_FILENAME
    path.write_text(text)
    return path


def test_parse_blocks_reads_the_day_mark():
    blocks = arxiv.parse_blocks(_DAYS.splitlines())
    assert [b.triaged for b in blocks] == [False, True]
    assert [len(b.items) for b in blocks] == [2, 2]
    assert all(b.has_mark for b in blocks)


def test_rendered_block_carries_the_day_mark():
    block = arxiv.render_block(["- [ ] 📎 [T](u) #x"], "2026-12-16", 10, 0)
    lines = block.splitlines()
    assert lines[2] == arxiv.DAY_MARK
    assert arxiv.parse_blocks(lines)[0].has_mark


def test_triaged_day_splits_into_curated_and_discarded(feed_env):
    proj = feed_env["proj"]
    inbox = _write_inbox(proj)
    res = arxiv.process_triaged(proj)
    assert res == {"days": 1, "kept": 1, "dropped": 1}

    curated = (proj / "notes" / arxiv.CURATED_FILENAME).read_text()
    assert "## 2026-09-11 · 2 artículos · 40 revisados" in curated
    assert "- 📎 [Uno](https://arxiv.org/abs/1) #neutrinos\n  - 1 · hep-ex" in curated
    assert "#relevante" not in curated and "✅" not in curated
    assert "Dos" not in curated and arxiv.CURATED_SENTINEL in curated

    dropped = (proj / "notes" / arxiv.DISCARD_FILENAME).read_text()
    assert "- [Dos](https://arxiv.org/abs/2) #detectores" in dropped
    assert "Uno" not in dropped

    left = inbox.read_text()
    assert "2026-09-11" not in left and "Uno" not in left and "Dos" not in left
    # El día sin triar no se toca, aunque tenga artículos marcados.
    assert "- [x] 📎 [Tres]" in left and "Cuatro" in left
    assert arxiv.SENTINEL in left


def test_untriaged_day_is_left_alone(feed_env):
    proj = feed_env["proj"]
    text = _DAYS.replace("- [x] 🗂️ día triado ✅ 2026-12-16", "- [ ] 🗂️ día triado")
    inbox = _write_inbox(proj, text)
    assert arxiv.process_triaged(proj)["days"] == 0
    assert inbox.read_text() == text
    assert not (proj / "notes" / arxiv.CURATED_FILENAME).exists()


def test_curated_is_linked_from_highlights_once(feed_env):
    proj = feed_env["proj"]
    _write_inbox(proj)
    arxiv.process_triaged(proj)
    _write_inbox(proj)
    arxiv.process_triaged(proj)
    hl = (proj / "highlights.md").read_text()
    assert hl.count(f"./notes/{arxiv.CURATED_FILENAME}") == 1
    # Dos triajes del mismo día → dos bloques, el último arriba: nada se pierde.
    assert (proj / "notes" / arxiv.CURATED_FILENAME).read_text().count("[Uno]") == 2


def test_day_with_nothing_marked_goes_entirely_to_discarded(feed_env):
    proj = feed_env["proj"]
    _write_inbox(proj, _DAYS.replace("- [x] 📎 [Uno]", "- [ ] 📎 [Uno]")
                            .replace(" #relevante", ""))
    res = arxiv.process_triaged(proj)
    assert res == {"days": 1, "kept": 0, "dropped": 2}
    assert not (proj / "notes" / arxiv.CURATED_FILENAME).exists()


_OLD = """\
# arXiv — 📖phys

*Marca la casilla de lo que quieras conservar y ejecuta `arxiv triage`. Escribir `#relevante` en la línea vale igual.*

<!-- orbit:arxiv-inbox — orbit inserta las entradas nuevas justo debajo. No borres esta línea. -->

## 2026-09-12 · 1 artículo · 30 revisados

- [ ] 📎 [Tres](https://arxiv.org/abs/3) #neutrinos
  - 3 · hep-ex · 2026-09-12 · C. Tres

## 2026-09-11 · 1 artículo · 40 revisados

- [x] 📎 [Uno](https://arxiv.org/abs/1) #neutrinos
"""


def test_migration_adds_the_day_mark_once(tmp_path):
    inbox = tmp_path / "arxiv.md"
    inbox.write_text(_OLD)
    assert arxiv.migrate_inbox(inbox) == 2
    text = inbox.read_text()
    assert text.count(arxiv.DAY_MARK) == 2
    assert "## 2026-09-12 · 1 artículo · 30 revisados\n\n- [ ] 🗂️ día triado\n- [ ] 📎 [Tres]" in text
    assert "Marca la casilla de lo que" not in text and "Triaje por días" in text
    # Idempotente.
    assert arxiv.migrate_inbox(inbox) == 0
    assert inbox.read_text() == text
    # La marca de un artículo no se pierde al migrar.
    assert "- [x] 📎 [Uno]" in text


def test_pending_stats_and_warning(feed_env):
    proj = feed_env["proj"]
    _write_inbox(proj)
    assert arxiv.pending_stats(proj) == {"articles": 2, "days": 1}
    assert arxiv.pending_warning(proj) is None          # aviso por defecto 100
    topics = proj / "notes" / arxiv.TOPICS_FILENAME
    topics.write_text(topics.read_text() + "aviso: 2\n")
    w = arxiv.pending_warning(proj)
    assert w and "2 artículos sin triar en 1 día" in w


def test_triage_command_processes_now(feed_env, capsys):
    proj = feed_env["proj"]
    _write_inbox(proj)
    assert arxiv.run_triage(proj.name) == 0
    out = capsys.readouterr().out
    assert "1 día triado: 1 a notes/arxiv-curated.md, 1 a notes/arxiv-descartados.md" in out
    assert "Quedan 2 sin triar en 1 día" in out


def test_startup_action_processes_triaged_days_even_on_a_quiet_day(feed_env, monkeypatch):
    proj = feed_env["proj"]
    _write_inbox(proj)
    monkeypatch.setattr(arxiv, "fetch_entries", _fake_fetch([]))
    arxiv._action_arxiv_fetch(None)
    assert (proj / "notes" / arxiv.CURATED_FILENAME).exists()


def test_plist_runs_weekdays_at_nine(monkeypatch, tmp_path):
    monkeypatch.setattr(arxiv, "ORBIT_HOME", tmp_path / "🚀orbit-ws")
    assert arxiv.launchd_label() == "com.orbit.arxiv.orbit-ws"
    xml = arxiv.generate_plist("/py", Path("/x/orbit.py"))
    import plistlib
    data = plistlib.loads(xml.encode())
    assert data["ProgramArguments"] == ["/py", "/x/orbit.py", "arxiv", "daily"]
    assert data["EnvironmentVariables"]["ORBIT_HOME"].endswith("🚀orbit-ws")
    assert sorted(d["Weekday"] for d in data["StartCalendarInterval"]) == [1, 2, 3, 4, 5]
    assert {(d["Hour"], d["Minute"]) for d in data["StartCalendarInterval"]} == {(9, 0)}


# ── Barrido ──────────────────────────────────────────────────────────────────

def _fake_fetch(entries):
    def _f(categories, since, until, **kw):
        return entries
    return _f


def test_fetch_writes_only_what_passes_the_filter(feed_env, monkeypatch):
    proj = feed_env["proj"]
    today = date.today().isoformat()
    monkeypatch.setattr(arxiv, "fetch_entries", _fake_fetch([
        _entry(id="1", title="Neutrinoless double beta", published=today,
               abs="https://arxiv.org/abs/1"),
        _entry(id="2", title="Unrelated condensed matter", published=today,
               abs="https://arxiv.org/abs/2"),
    ]))
    res = arxiv.fetch_for_project(proj, quiet=True)
    assert res["ok"] and res["written"] == 1 and res["scanned"] == 2

    inbox = (proj / "notes" / arxiv.INBOX_FILENAME).read_text()
    assert "Neutrinoless double beta" in inbox
    assert "Unrelated condensed matter" not in inbox


def test_fetch_honours_the_cap_and_reports_the_rest(feed_env, monkeypatch):
    proj = feed_env["proj"]
    today = date.today().isoformat()
    monkeypatch.setattr(arxiv, "fetch_entries", _fake_fetch([
        _entry(id=str(i), title="neutrino oscillation", published=today,
               abs=f"https://arxiv.org/abs/{i}") for i in range(5)
    ]))
    res = arxiv.fetch_for_project(proj, quiet=True)
    assert res["written"] == 2        # tope: 2 en el fichero de temas
    assert res["dropped"] == 3


def test_fetch_does_not_repeat_a_seen_paper(feed_env, monkeypatch):
    proj = feed_env["proj"]
    today = date.today().isoformat()
    monkeypatch.setattr(arxiv, "fetch_entries", _fake_fetch([
        _entry(id="1", title="neutrino oscillation", published=today,
               abs="https://arxiv.org/abs/1"),
    ]))
    assert arxiv.fetch_for_project(proj, quiet=True)["written"] == 1
    assert arxiv.fetch_for_project(proj, quiet=True)["written"] == 0


def test_network_failure_leaves_the_watermark_untouched(feed_env, monkeypatch):
    proj = feed_env["proj"]

    def _boom(*a, **kw):
        raise OSError("connection refused")

    monkeypatch.setattr(arxiv, "fetch_entries", _boom)
    res = arxiv.fetch_for_project(proj, quiet=True)
    assert not res["ok"]
    assert not (feed_env["tmp"] / ".arxiv-state.json").exists()


def test_dry_run_writes_nothing(feed_env, monkeypatch):
    proj = feed_env["proj"]
    today = date.today().isoformat()
    monkeypatch.setattr(arxiv, "fetch_entries", _fake_fetch([
        _entry(id="1", title="neutrino oscillation", published=today),
    ]))
    res = arxiv.fetch_for_project(proj, dry_run=True, quiet=True)
    assert res["written"] == 1
    assert not (proj / "notes" / arxiv.INBOX_FILENAME).exists()
    assert not (feed_env["tmp"] / ".arxiv-state.json").exists()


def test_project_without_topics_is_not_a_feed_project(feed_env):
    other = _make_project(feed_env["tmp"], name="📖otro")
    assert other not in arxiv.feed_projects()
    assert feed_env["proj"] in arxiv.feed_projects()


# ── Hook ─────────────────────────────────────────────────────────────────────

def test_action_is_registered_in_the_startup_chain():
    catalog = json.loads(
        (Path(__file__).resolve().parent.parent / "core" / "hooks_catalog.json").read_text())
    assert catalog["actions"]["arxiv_fetch"]["module"] == "core.arxiv"
    assert "arxiv_fetch" in catalog["chains"]["shell_start"]["post"]


def test_action_is_a_no_op_without_feed_projects(tmp_path, monkeypatch):
    monkeypatch.setattr("core.config.ORBIT_HOME", tmp_path)
    monkeypatch.setattr(arxiv, "STATE_PATH", tmp_path / ".arxiv-state.json")
    res = arxiv._action_arxiv_fetch(None)
    assert res["ok"] and res.get("skipped")


def test_action_runs_once_a_day(feed_env, monkeypatch):
    monkeypatch.setattr(arxiv, "fetch_entries", _fake_fetch([]))
    if date.today().weekday() >= 5:
        assert arxiv._action_arxiv_fetch(None)["msg"] == "fin de semana"
        return
    arxiv._action_arxiv_fetch(None)
    assert arxiv._action_arxiv_fetch(None)["msg"] == "ya barrido hoy"


def test_title_match_outranks_abstract_match():
    cfg = arxiv.parse_topics(TOPICS)
    in_title = arxiv._score_entry(
        _entry(title="A liquid xenon detector", summary="Nothing else."), cfg)
    in_abstract = arxiv._score_entry(
        _entry(title="A detector paper", summary="We use liquid xenon."), cfg)
    assert in_title["score"] == 2 * in_abstract["score"]


def test_companion_theme_needs_a_theme_of_its_own():
    cfg = arxiv.parse_topics(
        "## Tema: neutrinos #neutrinos\n- neutrino\n\n"
        "## Tema: IA #ia +acompaña\n- deep learning\n")
    assert cfg.themes[1].companion is True

    alone = arxiv._score_entry(_entry(title="Deep learning for solar flares"), cfg)
    assert alone["score"] == 0 and alone["tags"] == []

    paired = arxiv._score_entry(_entry(title="Deep learning for neutrino events"), cfg)
    assert set(paired["tags"]) == {"#neutrinos", "#ia"}


def test_init_does_not_duplicate_the_highlights_link(feed_env):
    proj = feed_env["proj"]
    arxiv.run_init(proj.name)
    (proj / "notes" / arxiv.INBOX_FILENAME).unlink()
    arxiv.run_init(proj.name)
    hl = (proj / "highlights.md").read_text()
    assert hl.count(f"./notes/{arxiv.INBOX_FILENAME}") == 1


def test_checkbox_is_the_mark():
    items = arxiv.parse_inbox(_INBOX.splitlines())
    assert items[0].marked and not items[1].marked


def test_written_items_start_unchecked():
    cfg = arxiv.parse_topics(TOPICS)
    entry = _entry(title="neutrino oscillation")
    assert arxiv.item_header(entry, arxiv._score_entry(entry, cfg)).startswith("- [ ] 📎 ")


def test_handwritten_tag_still_marks():
    lines = ["- [ ] 📎 [T](https://arxiv.org/abs/9) #neutrinos #relevante"]
    item = arxiv.parse_inbox(lines)[0]
    assert item.marked
    assert item.tags == ["#neutrinos"]


def test_bare_line_without_checkbox_is_still_read():
    """Bandejas escritas antes de la casilla: la línea desnuda sigue valiendo."""
    lines = ["- 📎 [T](https://arxiv.org/abs/9) #neutrinos"]
    item = arxiv.parse_inbox(lines)[0]
    assert not item.marked and item.title == "T"


def test_obsidian_completion_date_does_not_break_the_item():
    """El plugin Tasks puede añadir `✅ fecha` al marcar: no debe estorbar."""
    lines = ["- [x] 📎 [T](https://arxiv.org/abs/9) #neutrinos ✅ 2026-09-11"]
    item = arxiv.parse_inbox(lines)[0]
    assert item.marked and item.tags == ["#neutrinos"]


# ── Límite de ritmo ──────────────────────────────────────────────────────────

def test_rate_limit_is_retried(monkeypatch):
    import urllib.error
    calls = []

    class _Resp:
        def read(self): return _ATOM_SAMPLE.encode()
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def _urlopen(req, timeout=None):
        calls.append(1)
        if len(calls) < 3:
            raise urllib.error.HTTPError(req.full_url, 429, "Rate exceeded", {}, None)
        return _Resp()

    monkeypatch.setattr(arxiv.urllib.request, "urlopen", _urlopen)
    monkeypatch.setattr(arxiv.time, "sleep", lambda *_: None)
    assert len(arxiv._read_url("https://x", 5)) > 0
    assert len(calls) == 3


def test_other_http_errors_are_not_retried(monkeypatch):
    import urllib.error
    calls = []

    def _urlopen(req, timeout=None):
        calls.append(1)
        raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, None)

    monkeypatch.setattr(arxiv.urllib.request, "urlopen", _urlopen)
    monkeypatch.setattr(arxiv.time, "sleep", lambda *_: None)
    with pytest.raises(urllib.error.HTTPError):
        arxiv._read_url("https://x", 5)
    assert len(calls) == 1


def test_rate_limit_message_is_explicit(feed_env, monkeypatch):
    import urllib.error

    def _boom(*a, **kw):
        raise urllib.error.HTTPError("https://x", 429, "Rate exceeded", {}, None)

    monkeypatch.setattr(arxiv, "fetch_entries", _boom)
    res = arxiv.fetch_for_project(feed_env["proj"], quiet=True)
    assert not res["ok"] and "429" in res["msg"]


def test_timeout_is_retried_too(monkeypatch):
    calls = []

    class _Resp:
        def read(self): return _ATOM_SAMPLE.encode()
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def _urlopen(req, timeout=None):
        calls.append(1)
        if len(calls) < 2:
            raise TimeoutError("timed out")
        return _Resp()

    monkeypatch.setattr(arxiv.urllib.request, "urlopen", _urlopen)
    monkeypatch.setattr(arxiv.time, "sleep", lambda *_: None)
    assert len(arxiv._read_url("https://x", 5)) > 0
    assert len(calls) == 2


# ── Enfriamiento tras un rechazo por ritmo ───────────────────────────────────

def _rate_limited(*a, **kw):
    import urllib.error
    raise urllib.error.HTTPError("https://x", 429, "Rate exceeded", {}, None)


def test_rate_limit_writes_a_cooldown(feed_env, monkeypatch):
    monkeypatch.setattr(arxiv, "fetch_entries", _rate_limited)
    res = arxiv.fetch_for_project(feed_env["proj"], quiet=True)
    assert res["cooldown"] is True
    state = json.loads((feed_env["tmp"] / ".arxiv-state.json").read_text())
    assert state["projects"]["📖phys"]["cooldown_until"]


def test_cooldown_blocks_the_next_attempt_without_asking_arxiv(feed_env, monkeypatch):
    monkeypatch.setattr(arxiv, "fetch_entries", _rate_limited)
    arxiv.fetch_for_project(feed_env["proj"], quiet=True)

    def _never(*a, **kw):
        raise AssertionError("no debería pedirle nada a arXiv estando en espera")

    monkeypatch.setattr(arxiv, "fetch_entries", _never)
    res = arxiv.fetch_for_project(feed_env["proj"], quiet=True)
    assert res["cooldown"] is True and "en espera" in res["msg"]


def test_force_ignores_the_cooldown(feed_env, monkeypatch):
    monkeypatch.setattr(arxiv, "fetch_entries", _rate_limited)
    arxiv.fetch_for_project(feed_env["proj"], quiet=True)

    asked = []
    monkeypatch.setattr(arxiv, "fetch_entries",
                        lambda *a, **kw: asked.append(1) or [])
    arxiv.fetch_for_project(feed_env["proj"], quiet=True, force=True)
    assert asked == [1]


def test_expired_cooldown_lets_the_sweep_through(feed_env, monkeypatch):
    from datetime import datetime, timedelta, timezone
    state = {"projects": {"📖phys": {
        "last_run": None, "watermark": None, "seen": [],
        "cooldown_until": (datetime.now(timezone.utc)
                           - timedelta(hours=1)).isoformat(timespec="minutes")}}}
    (feed_env["tmp"] / ".arxiv-state.json").write_text(json.dumps(state))

    asked = []
    monkeypatch.setattr(arxiv, "fetch_entries",
                        lambda *a, **kw: asked.append(1) or [])
    res = arxiv.fetch_for_project(feed_env["proj"], quiet=True)
    assert res["ok"] and asked == [1]


def test_startup_action_does_not_report_a_cooldown_as_failure(feed_env, monkeypatch):
    from datetime import date
    monkeypatch.setattr(arxiv, "fetch_entries", _rate_limited)
    if date.today().weekday() >= 5:
        pytest.skip("el barrido no corre en fin de semana")
    res = arxiv._action_arxiv_fetch(None)
    assert res["ok"] and res["msg"] == "0 nuevos"


# ── Ventanas viejas: --until y truncado ──────────────────────────────────────

def test_until_bounds_the_window(feed_env, monkeypatch):
    seen_range = {}

    def _capture(categories, since, until, **kw):
        seen_range["since"] = since.date().isoformat()
        seen_range["until"] = until.date().isoformat()
        return []

    monkeypatch.setattr(arxiv, "fetch_entries", _capture)
    arxiv.fetch_for_project(feed_env["proj"], since_arg="2026-08-01",
                            until_arg="2026-08-15", quiet=True)
    assert seen_range == {"since": "2026-08-01", "until": "2026-08-15"}


def test_an_old_slice_does_not_rewind_the_watermark(feed_env, monkeypatch):
    from datetime import date
    monkeypatch.setattr(arxiv, "fetch_entries", lambda *a, **kw: [])
    arxiv.fetch_for_project(feed_env["proj"], quiet=True)          # marca = hoy
    mark = json.loads((feed_env["tmp"] / ".arxiv-state.json").read_text()
                      )["projects"]["📖phys"]["watermark"]

    arxiv.fetch_for_project(feed_env["proj"], since_arg="2026-08-01",
                            until_arg="2026-08-15", quiet=True)
    after = json.loads((feed_env["tmp"] / ".arxiv-state.json").read_text()
                       )["projects"]["📖phys"]["watermark"]
    assert after == mark


def test_a_window_bigger_than_the_page_cap_says_so(feed_env, monkeypatch):
    today = date.today().isoformat()
    page = [_entry(id=str(i), title="neutrino oscillation", published=today,
                   abs=f"https://arxiv.org/abs/{i}") for i in range(arxiv.PAGE_SIZE)]

    def _full_pages(categories, since, until, truncated=None, **kw):
        if truncated is not None:
            truncated.append(True)
        return page

    monkeypatch.setattr(arxiv, "fetch_entries", _full_pages)
    res = arxiv.fetch_for_project(feed_env["proj"], quiet=True)
    assert res["truncated"] is True


def test_fetch_entries_flags_the_page_cap(monkeypatch):
    full = _ATOM_SAMPLE.replace("</feed>", "")
    entry = full[full.index("<entry>"):]
    many = "<?xml version='1.0'?><feed xmlns='http://www.w3.org/2005/Atom' " \
           "xmlns:arxiv='http://arxiv.org/schemas/atom'>" + entry * 3 + "</feed>"

    monkeypatch.setattr(arxiv, "PAGE_SIZE", 3)
    monkeypatch.setattr(arxiv, "_read_url", lambda *a, **kw: many)
    monkeypatch.setattr(arxiv.time, "sleep", lambda *_: None)

    flag: list = []
    from datetime import datetime, timezone
    out = arxiv.fetch_entries(["hep-ex"],
                              datetime(2026, 8, 1, tzinfo=timezone.utc),
                              datetime(2026, 9, 1, tzinfo=timezone.utc),
                              max_pages=2, truncated=flag)
    assert len(out) == 6 and flag == [True]


def test_block_header_names_the_window_it_covers(feed_env, monkeypatch):
    monkeypatch.setattr(arxiv, "fetch_entries", _fake_fetch([
        _entry(id="1", title="neutrino oscillation", published="2026-08-17",
               abs="https://arxiv.org/abs/1"),
    ]))
    arxiv.fetch_for_project(feed_env["proj"], since_arg="2026-08-15",
                            until_arg="2026-08-22", quiet=True)
    head = next(l for l in (feed_env["proj"] / "notes" / arxiv.INBOX_FILENAME
                            ).read_text().splitlines() if l.startswith("## "))
    assert "15-08 → 22-08" in head
