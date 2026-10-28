"""test_ledger_book.py — el libro de contabilidad propio (ADR-054).

Cubre:
  - init / is_book / read_movements (lee el libro)
  - add: numeración, rastro en el logbook, validaciones (tipo, categoría,
    validez, compromiso)
  - edit: nota automática, --force sobre confirmadas, --confirm/--unconfirm,
    rastro al cambiar el título
  - close / cancel
  - derivados: ledger-summary.md + ledger.json v2, ledger.md intacto
  - check: numeración, validez, categoría, rastro
  - CLI: ledger add/edit sin terminal; log --entry gasto rechazado; --mark
"""

import json
from datetime import date
from decimal import Decimal

import pytest

from core.ledger import read_movements
from core.ledger_book import (
    BookError, add_movement, cancel_movement, edit_movement,
    init_book, is_book, parse_book, read_book,
)

D = Decimal
T = date(2026, 10, 5)


@pytest.fixture
def proj(tmp_path, monkeypatch):
    type_dir = tmp_path / "⚙️gestion"
    type_dir.mkdir()
    p = type_dir / "⚙️testproj"
    p.mkdir()
    (p / "project.md").write_text("# ⚙️testproj\n")
    (p / "logbook.md").write_text("# Logbook — ⚙️testproj\n\n")
    cloud = tmp_path / "cloudroot"
    cloud.mkdir()
    (tmp_path / "orbit.json").write_text(json.dumps({"cloud_root": str(cloud)}))
    monkeypatch.setattr("core.config.ORBIT_HOME", tmp_path)
    monkeypatch.setattr("core.config._ORBIT_JSON", tmp_path / "orbit.json")
    monkeypatch.setattr("core.config.PROJECTS_DIR", tmp_path)
    monkeypatch.setattr("core.log.PROJECTS_DIR", tmp_path)
    monkeypatch.setattr("core.deliver.ORBIT_DIR", tmp_path)
    return p


@pytest.fixture
def book(proj):
    init_book(proj, "1234.AB12.64100", date(2026, 8, 6), date(2029, 8, 5))
    return proj


def _add(proj, **kw):
    base = dict(tag="gasto", title="Dietas", when=date(2026, 9, 1),
                payee="Ana", amount="100", category="viajes")
    base.update(kw)
    return add_movement(proj, **base)


# ── init y lectura ───────────────────────────────────────────────────────────

class TestInit:

    def test_cabecera(self, book):
        b = read_book(book)
        assert is_book(book)
        assert b.partida == "1234.AB12.64100"
        assert (b.valid_from, b.valid_to) == (date(2026, 8, 6), date(2029, 8, 5))
        assert b.entries == []

    def test_no_dos_veces(self, book):
        with pytest.raises(BookError, match="ya tiene libro"):
            init_book(book, "X", date(2026, 1, 1), date(2027, 1, 1))

    def test_derivado_viejo_no_es_libro(self, proj):
        (proj / "ledger.md").write_text("*🚀 creado por `ledger`*\n\n# 💶 Ledger\n\n"
                                        "| Resumen | € |\n|---|---:|\n")
        assert not is_book(proj)

    def test_tolera_emoji_sin_selector(self, tmp_path):
        text = ("- 🏷 Partida: X\n- 📆 Validez: 2026-01-01 → 2026-12-31\n\n"
                "- 💶 0001 Fra #gasto\n  📅 2026-02-01 · 🗂 viajes · 👤 Y · 💶 -5,00\n"
                "  ☑ 2026-03-01 · A1\n")
        b = parse_book(text, tmp_path / "ledger.md")
        e = b.entries[0]
        assert b.partida == "X" and e.category == "viajes" and e.confirmed == ("2026-03-01", "A1")
        assert b.problems == []


# ── add ──────────────────────────────────────────────────────────────────────

class TestAdd:

    def test_numera_y_deja_rastro(self, book):
        e1 = _add(book, tag="ingreso", title="Dotación", payee="Agencia",
                  amount="20.000,00", category=None)
        e2 = _add(book)
        assert (e1.num, e2.num) == ("0001", "0002")
        assert e1.amount == D("20000.00") and e2.amount == D("-100.00")
        text = (book / "ledger.md").read_text()
        assert "- 💶 0002 Dietas #gasto\n  📅 2026-09-01 · 🗂️ viajes · 👤 Ana · 💶 -100,00" in text
        log = (book / "logbook.md").read_text()
        assert "2026-09-01 💶 Dietas · ledger 0002 #gasto" in log
        assert "100" not in log                       # sin importe en el rastro

    def test_no_log(self, book):
        _add(book, trail=False)
        assert "ledger 0001" not in (book / "logbook.md").read_text()

    def test_read_movements_lee_el_libro(self, book):
        _add(book)
        movs, problems = read_movements(book)
        assert problems == []                         # el rastro no se lee como movimiento
        assert [(m.num, m.amount) for m in movs] == [("0001", D("-100.00"))]

    def test_categoria_obligatoria_y_cerrada(self, book):
        with pytest.raises(BookError, match="necesita categoría"):
            _add(book, category=None)
        with pytest.raises(BookError, match="desconocida"):
            _add(book, category="comida")

    def test_fuera_de_validez(self, book):
        with pytest.raises(BookError, match="fuera de la validez"):
            _add(book, when=date(2026, 8, 1))
        assert _add(book, when=date(2026, 8, 1), force=True).num == "0001"

    def test_signo_rechazado(self, book):
        with pytest.raises(BookError, match="sin signo"):
            _add(book, amount="-100")

    def test_compromiso_y_facturas(self, book):
        from core.ledger import summarize
        _add(book, tag="compromiso", title="Vuelo", amount="1000")
        edit_movement(book, "1", invoice=True, amount="400", today=T)
        edit_movement(book, "1", invoice=True, amount="100", today=T)
        s = summarize(read_movements(book)[0])
        assert s.committed == D("-500.00") and s.spent == D("-500.00")
        edit_movement(book, "1", status="cerrada", today=T)       # libera el resto
        s = summarize(read_movements(book)[0])
        assert s.committed == D("0.00") and s.spent == D("-500.00")

    def test_justificante_a_ledger_logs(self, book, tmp_path):
        pdf = tmp_path / "factura.pdf"
        pdf.write_bytes(b"%PDF")
        e = _add(book, doc=str(pdf))
        assert e.link.startswith("./cloud/ledger-logs/") and e.link.endswith("_factura.pdf")

    def test_referencia_repetida(self, book):
        _add(book, op_id="F-1")
        with pytest.raises(BookError, match="ya está en la entrada 0001"):
            _add(book, op_id="F-1")


# ── edit ─────────────────────────────────────────────────────────────────────

class TestEdit:

    def test_nota_automatica(self, book):
        _add(book)
        _, e, shown = edit_movement(book, "1", amount="90", payee="A. G.", today=T)
        assert e.amount == D("-90.00") and e.payee == "A. G."
        assert e.notes == ["2026-10-05 modificado: 👤 Ana → A. G. · 💶 -100,00 → -90,00"]
        assert read_book(book).get("1").notes == e.notes

    def test_confirmar_sin_cambios_no_deja_nota(self, book):
        _add(book)
        _, e, _ = edit_movement(book, "1", confirm="2026/000123", today=T)
        assert e.confirmed == ("2026-10-05", "2026/000123") and e.notes == []
        assert "  ☑️ 2026-10-05 · 2026/000123" in (book / "ledger.md").read_text()

    def test_confirmar_con_cambio(self, book):
        _add(book)
        _, e, _ = edit_movement(book, "1", confirm="A1", amount="95", today=T)
        assert e.confirmed == ("2026-10-05", "A1")
        assert e.notes == ["2026-10-05 modificado al confirmar: 💶 -100,00 → -95,00"]

    def test_confirmada_exige_force_y_pierde_el_check(self, book):
        _add(book)
        edit_movement(book, "1", confirm="A1", today=T)
        with pytest.raises(BookError, match="--force"):
            edit_movement(book, "1", amount="80", today=T)
        _, e, _ = edit_movement(book, "1", amount="80", force=True, today=T)
        assert e.confirmed is None
        assert e.notes[-1].endswith("sin ☑️ (era A1)")

    def test_nota_libre_en_confirmada_sin_force(self, book):
        _add(book)
        edit_movement(book, "1", confirm="A1", today=T)
        _, e, _ = edit_movement(book, "1", note="pagado en CHF", today=T)
        assert e.confirmed and e.notes == ["pagado en CHF"]

    def test_unconfirm(self, book):
        _add(book)
        edit_movement(book, "1", confirm="A1", today=T)
        _, e, _ = edit_movement(book, "1", unconfirm=True, today=T)
        assert e.confirmed is None and "retirada (era A1)" in e.notes[-1]

    def test_otro_id_exige_force(self, book):
        _add(book)
        edit_movement(book, "1", confirm="A1", today=T)
        with pytest.raises(BookError, match="ya está confirmada con A1"):
            edit_movement(book, "1", confirm="B2", today=T)

    def test_titulo_actualiza_el_rastro(self, book):
        _add(book)
        edit_movement(book, "1", title="Dietas CONF", today=T)
        log = (book / "logbook.md").read_text()
        assert "Dietas CONF · ledger 0001 #gasto" in log
        assert "Dietas · ledger 0001" not in log

    def test_nada_que_cambiar(self, book):
        _add(book)
        with pytest.raises(BookError, match="nada que cambiar"):
            edit_movement(book, "1", amount="100")

    def test_no_toca_otras_entradas(self, book):
        _add(book)
        _add(book, title="Otra")
        edit_movement(book, "1", amount="1", today=T)
        assert read_book(book).get("2").amount == D("-100.00")


# ── close / cancel ───────────────────────────────────────────────────────────

class TestCloseCancel:

    def test_cerrar(self, book):
        _add(book, tag="compromiso", title="Vuelo", amount="1000")
        _b, e, _s = edit_movement(book, "1", status="cerrada", today=T)
        assert e.closes and e.docs[-1].step == "cerrada"
        with pytest.raises(BookError, match="ya está cerrado"):
            edit_movement(book, "1", status="cerrada")

    def test_cancel_deja_de_contar(self, book):
        _add(book)
        _add(book, title="Error")
        cancel_movement(book, "2", today=T)
        b = read_book(book)
        assert [e.num for e in b.entries] == ["0001", "0002"]
        assert [m.num for m in read_movements(book)[0]] == ["0001"]
        assert b.next_num() == "0003"

    def test_cancel_confirmada(self, book):
        _add(book)
        edit_movement(book, "1", confirm="A1")
        with pytest.raises(BookError, match="--force"):
            cancel_movement(book, "1")


# ── derivados ────────────────────────────────────────────────────────────────

class TestViews:

    def test_resumen_y_json(self, book):
        from views.ledger import write_ledger
        _add(book, tag="ingreso", title="Dotación", payee="Agencia", amount="1000",
             category=None)
        _add(book, tag="compromiso", title="Vuelo", amount="300")
        _add(book, title="Dietas", amount="100", category="viajes")
        edit_movement(book, "3", confirm="A1")
        truth = (book / "ledger.md").read_text()
        write_ledger(book, force=True)
        assert (book / "ledger.md").read_text() == truth          # la verdad no se toca
        summary = (book / "ledger-summary.md").read_text()
        assert "| Dotación | 0,00 | 1.000,00 |" in summary
        assert "| Gastado | -100,00 | -100,00 |" in summary
        assert "| **Disponible** | -100,00 | **600,00** |" in summary
        assert "| viajes | -100,00 | -300,00 | -400,00 |" in summary
        assert "| 0002 | Vuelo |" in summary
        data = json.loads((book / "ledger.json").read_text())
        assert data["version"] == 3 and data["valid_to"] == "2029-08-05"
        row = data["movements"][2]
        assert row["key"] == "0003" and row["validated"]["id"] == "A1"
        assert data["summary"]["available"] == "600.00"


# ── check ────────────────────────────────────────────────────────────────────

class TestCheck:

    def _msgs(self, proj):
        from views.ledger_check import check_ledger
        return [(f.level, f.msg) for f in check_ledger(proj, today=T)]

    def test_limpio(self, book):
        _add(book)
        assert self._msgs(book) == []

    def test_errores(self, book):
        _add(book)
        text = (book / "ledger.md").read_text()
        text += ("\n- 💶 0003 Hueco #gasto\n"
                 "  📅 2025-01-01 · 🗂️ comida · 👤 X · 💶 -1,00\n")
        (book / "ledger.md").write_text(text)
        msgs = " | ".join(m for _, m in self._msgs(book))
        assert "no correlativa" in msgs
        assert "fuera de la validez" in msgs
        assert "comida" in msgs
        assert "sin rastro en el logbook: 0003" in msgs

    def test_doctor_ve_los_errores(self, book):
        from views.ledger_check import ledger_errors
        (book / "ledger.md").write_text((book / "ledger.md").read_text()
                                        + "\n- 💶 0001 Sin importe #gasto\n  📅 2026-09-01\n")
        assert any("sin importe" in f.msg for f in ledger_errors(book))


# ── archive ──────────────────────────────────────────────────────────────────

def test_archive_no_se_lleva_el_rastro(book):
    from core.archive import _clean_logbook
    _add(book)
    log = book / "logbook.md"
    log.write_text(log.read_text() + "2026-09-02 📝 Nota vieja #apunte\n")
    assert _clean_logbook(book, date(2027, 1, 1)) == 1
    text = log.read_text()
    assert "Nota vieja" not in text and "· ledger 0001 #gasto" in text


# ── CLI ──────────────────────────────────────────────────────────────────────

class TestCLI:

    def _run(self, *argv):
        import orbit
        args = orbit._build_parser().parse_args(list(argv))
        return orbit.cmd_ledger(args) if argv[0] == "ledger" else orbit.cmd_log(args)

    def test_init_add_edit(self, proj, capsys):
        assert self._run("ledger", "testproj", "init", "--partida", "P1",
                         "--from", "2026-01-01", "--to", "2026-12-31") == 0
        assert self._run("ledger", "testproj", "add", "--type", "gasto",
                         "--title", "Fra", "--payee", "Y", "--amount", "10",
                         "--cat", "fungible", "--date", "2026-03-01") == 0
        out = capsys.readouterr().out
        assert "ledger 0001 · gasto -10,00" in out and "disponible -10,00" in out
        assert self._run("ledger", "testproj", "edit", "1", "--confirm", "U-1") == 0
        assert read_book(proj).get("1").confirmed[1] == "U-1"
        assert (proj / "ledger-summary.md").exists()

    def test_mark_se_traduce(self, book):
        _add(book)
        assert self._run("ledger", "testproj", "--mark", "0001", "U-9") == 0
        assert read_book(book).get("1").confirmed[1] == "U-9"

    def test_log_entry_rechazado(self, book, capsys):
        assert self._run("log", "testproj", "Fra", "--entry", "gasto") == 1
        assert "ledger testproj add" in capsys.readouterr().out

    def test_add_sin_libro(self, proj, capsys):
        assert self._run("ledger", "testproj", "add", "--type", "gasto",
                         "--title", "Fra", "--payee", "Y", "--amount", "10",
                         "--cat", "fungible") == 1
        assert "init" in capsys.readouterr().out


def test_interrogador_pregunta_lo_que_falta(book, monkeypatch):
    import builtins
    import orbit
    from views.ledger_book import interrogate_add
    answers = iter(["3", "", "2026-09-10", "Dietas Madrid", "Ana", "90",
                    "1", "F-7", ""])
    monkeypatch.setattr(builtins, "input", lambda _p="": next(answers))
    args = orbit._build_parser().parse_args(["ledger", "testproj", "add"])
    interrogate_add(book, args)
    assert (args.mov_type, args.title, args.payee, args.amount, args.cat,
            args.op_id) == ("gasto", "Dietas Madrid", "Ana", "90", "viajes", "F-7")


# ── project.md y ls ledger ───────────────────────────────────────────────────

class TestProjectLinkAndLs:

    FOOTER = ("# ⚙️testproj\n\n---\n[logbook](./logbook.md) · [highlights](./highlights.md)"
              " · [agenda](./agenda.md) · [notes](./notes/) · [cloud](/x)\n")

    def test_init_enlaza_en_el_pie(self, proj):
        (proj / "project.md").write_text(self.FOOTER)
        init_book(proj, "P", date(2026, 1, 1), date(2026, 12, 31))
        text = (proj / "project.md").read_text()
        assert ("[agenda](./agenda.md) · [ledger](./ledger.md) "
                "([resumen](./ledger-summary.md)) · [notes]") in text
        from core.ledger_book import link_in_project_md
        assert link_in_project_md(proj) is False               # idempotente

    def test_sin_pie_lo_anade_al_final(self, book):
        assert "(./ledger.md)" in (book / "project.md").read_text()

    def test_ls_ledger_lista_el_libro(self, book, capsys):
        from views.ledger import run_ls_ledger
        _add(book, tag="ingreso", title="Dotación", payee="Agencia", amount="1000",
             category=None)
        _add(book)
        edit_movement(book, "2", confirm="A1")
        _add(book, title="Error")
        cancel_movement(book, "3")
        run_ls_ledger("testproj", long=True)
        out = capsys.readouterr().out
        assert "0002  2026-09-01  gasto       viajes" in out
        assert "☑️ A1" in out and "🚫 anulada" in out
        assert "Validado ☑️" in out and "Por categoría: viajes -100,00" in out


    def test_ls_ledger_por_defecto_una_linea_por_entrada(self, book, capsys):
        from views.ledger import run_ls_ledger
        _add(book, tag="ingreso", title="Dotación", payee="Agencia", amount="1000",
             category=None)
        _add(book)
        edit_movement(book, "2", confirm="A1")
        _add(book, title="Error")
        cancel_movement(book, "3")
        run_ls_ledger("testproj")
        out = capsys.readouterr().out
        lines = [l for l in out.splitlines() if l.startswith("  000")]
        assert len(lines) == 3
        assert lines[0].endswith("  0001  2026-09-01  💰         +1.000,00   Dotación")  # sin 👤
        # el estado va tras el icono de tipo, no al final
        assert "  💸 ☑️ " in lines[1] and "  💸 🚫 " in lines[2]
        assert "▶️ solicitada" in out and "☑️ verificada" in out    # leyenda
        assert "Categoría" not in out and "Disponible:" in out    # sin tabla, con resumen

    def test_ls_ledger_enlaza_el_justificante(self, book, capsys):
        from views.ledger_book import entry_line
        from core.ledger_book import read_book
        _add(book)
        e = read_book(book).entries[0]
        e.link = "./cloud/ledger-logs/x.pdf"
        assert entry_line(e, link=True).endswith("[" + e.title + "](./cloud/ledger-logs/x.pdf)")
        assert "](" not in entry_line(e)


# ── elegir la entrada sin saber el nº ────────────────────────────────────────

class TestPick:

    def _run(self, *argv):
        import orbit
        return orbit.cmd_ledger(orbit._build_parser().parse_args(["ledger", "testproj", *argv]))

    def test_por_texto(self, book):
        _add(book, title="Vuelo Ginebra", payee="VIAJES EJEMPLO")
        _add(book, title="Dietas Madrid", payee="Laura Gómez")
        assert self._run("edit", "madrid", "--amount", "50") == 0
        assert read_book(book).get("2").amount == D("-50.00")
        assert self._run("edit", "laura", "--nota", "x") == 0      # sin tildes
        assert read_book(book).get("2").notes[-1] == "x"

    def test_por_numero_sin_ceros(self, book):
        _add(book)
        assert self._run("edit", "1", "--cat", "fungible") == 0

    def test_ambiguo_sin_terminal(self, book, capsys):
        _add(book, title="Dietas Madrid")
        _add(book, title="Dietas Lisboa")
        assert self._run("edit", "dietas", "--amount", "1") == 1
        out = capsys.readouterr().out
        assert "¿cuál?" in out and "0001" in out and "0002" in out

    def test_ambiguo_en_terminal(self, book, monkeypatch):
        import builtins, sys
        _add(book, title="Dietas Madrid")
        _add(book, title="Dietas Lisboa")
        monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
        monkeypatch.setattr(builtins, "input", lambda _p="": "lisboa")
        assert self._run("edit", "dietas", "--amount", "1") == 0
        assert read_book(book).get("2").amount == D("-1.00")

    def test_doc(self, book, tmp_path):
        _add(book, title="Factura vuelo")
        pdf = tmp_path / "definitiva.pdf"
        pdf.write_bytes(b"%PDF")
        assert self._run("edit", "factura", "--doc", str(pdf)) == 0
        e = read_book(book).get("1")
        assert e.link.endswith("_definitiva.pdf") and not e.notes
        assert e.docs[-1].link == e.link                        # historia 📎

    def test_doc_posicional(self, book, tmp_path):
        _add(book, title="Factura vuelo")
        pdf = tmp_path / "otra.pdf"
        pdf.write_bytes(b"%PDF")
        assert self._run("edit", "vuelo", str(pdf)) == 0
        assert read_book(book).get("1").link.endswith("_otra.pdf")


class TestAddPositionals:

    def _run(self, *argv):
        import orbit
        return orbit.cmd_ledger(orbit._build_parser().parse_args(["ledger", "testproj", *argv]))

    FLAGS = ("--type", "gasto", "--payee", "Ana", "--amount", "10", "--cat", "viajes",
             "--date", "2026-09-21")

    def test_titulo_y_fichero(self, book, tmp_path):
        pdf = tmp_path / "CL0000_Dietas_fdo.pdf"
        pdf.write_bytes(b"%PDF")
        assert self._run("add", "Dietas Ana Escuela", str(pdf), *self.FLAGS) == 0
        e = read_book(book).get("1")
        assert e.title == "Dietas Ana Escuela" and e.link.endswith("_CL0000_Dietas_fdo.pdf")

    def test_fichero_y_titulo_al_reves(self, book, tmp_path):
        pdf = tmp_path / "f.pdf"
        pdf.write_bytes(b"%PDF")
        assert self._run("add", str(pdf), "Dietas", *self.FLAGS) == 0
        assert read_book(book).get("1").title == "Dietas"

    def test_ruta_que_no_existe(self, book, capsys):
        assert self._run("add", "Dietas", "/no/existe.pdf", *self.FLAGS) == 1
        assert "no encuentro el fichero /no/existe.pdf" in capsys.readouterr().out


# ── Línea compacta con 🔗/🔒, edit --dry-run y justificante repetido ─────────

class TestLineMarks:

    def test_commit_link_and_closed_marks(self, book, capsys):
        from views.ledger import run_ls_ledger
        _add(book, tag="ingreso", title="Dotación", payee="Agencia",
             amount="1000", category=None)
        _add(book, tag="compromiso", title="Folla DI2026", amount="219.23",
             category="congresos", payee="Pablo")
        edit_movement(book, "2", invoice=True, today=T)
        edit_movement(book, "2", status="cerrada", today=T)
        _add(book, tag="compromiso", title="Abierto", amount="50",
             category="viajes")
        run_ls_ledger("testproj")
        rows = [l for l in capsys.readouterr().out.splitlines()
                if l.startswith("  000") or l.startswith("     └")]
        # La factura no sale: su efecto es el 🔒; el compromiso, entre
        # paréntesis; el abierto dice lo pendiente.
        assert len(rows) == 3
        assert rows[1] == "  0002  2026-09-01  📄 🔒       (-219,23)  Folla DI2026"
        assert rows[2].startswith("  0003  2026-09-01  📄 ▶️")
        assert rows[2].endswith("Abierto  ⏳ pendiente 50,00")
        assert rows[0].endswith("Dotación")

    def test_picker_groups_too(self, book):
        from core.ledger_book import read_book
        from views.ledger_book import grouped_lines
        _add(book, tag="compromiso", title="Pedido", amount="100",
             category="viajes")
        _add(book, title="Suelto")
        edit_movement(book, "1", invoice=True, amount="60", today=T)
        lines = grouped_lines(read_book(book))
        assert [l.split()[0] for l in lines] == ["0001", "0002"]
        assert "⏳ pendiente 40,00" in lines[0]


class TestEditDryRun:

    def _run(self, *argv):
        import orbit
        return orbit.cmd_ledger(orbit._build_parser().parse_args(["ledger", "testproj", *argv]))

    def test_dry_run_changes_nothing(self, book, tmp_path, capsys):
        _add(book)
        before = (book / "ledger.md").read_text()
        pdf = tmp_path / "nueva.pdf"
        pdf.write_bytes(b"%PDF-nueva")
        assert self._run("edit", "1", str(pdf), "--title", "Otra", "--dry-run") == 0
        out = capsys.readouterr().out
        assert "simulación" in out and "Otra" in out and "nueva.pdf" in out
        assert (book / "ledger.md").read_text() == before
        logs = tmp_path / "cloudroot"
        assert not list(logs.rglob("*nueva.pdf"))                 # no se copia

    def test_dry_run_core(self, book):
        _add(book)
        _b, e, shown = edit_movement(book, "1", amount="150", dry_run=True)
        assert shown and read_book(book).get("1").amount == D("-100.00")


class TestDocAlreadyImported:

    def _logs(self, tmp_path):
        return [p for p in (tmp_path / "cloudroot").rglob("*") if p.is_file()
                and "ledger-logs" in str(p)]

    def test_identical_file_is_reused(self, book, tmp_path):
        pdf = tmp_path / "factura.pdf"
        pdf.write_bytes(b"%PDF-1")
        e1 = _add(book, doc=str(pdf))
        _add(book, title="Otra")
        _b, e2, _s = edit_movement(book, "2", doc=str(pdf))
        assert e2.link == e1.link and len(self._logs(tmp_path)) == 1

    def test_different_file_gets_suffix(self, book, tmp_path):
        pdf = tmp_path / "factura.pdf"
        pdf.write_bytes(b"%PDF-1")
        e1 = _add(book, doc=str(pdf))
        pdf.write_bytes(b"%PDF-2 distinto")
        _add(book, title="Otra")
        _b, e2, _s = edit_movement(book, "2", doc=str(pdf))
        assert e2.link != e1.link and e2.link.endswith("_factura_2.pdf")
        assert len(self._logs(tmp_path)) == 2

    def test_failed_doc_does_not_abort_other_fields(self, book):
        _add(book)
        _b, e, shown = edit_movement(book, "1", title="Nuevo",
                                     doc="/no/existe.pdf")
        assert read_book(book).get("1").title == "Nuevo"
        assert any("justificante sin cambiar" in s for s in shown)

    def test_failed_doc_alone_still_errors(self, book):
        _add(book)
        with pytest.raises(BookError, match="no encuentro el justificante"):
            edit_movement(book, "1", doc="/no/existe.pdf")


# ── Folla con historia y facturas dentro (ADR-062) ───────────────────────────

def _pdf(tmp_path, name):
    f = tmp_path / name
    f.write_bytes(b"%PDF " + name.encode())
    return str(f)


class TestFollaCycle:

    def _folla(self, book, tmp_path, **kw):
        base = dict(tag="compromiso", title="Folla vuelo", amount="300",
                    doc=_pdf(tmp_path, "folla.pdf"))
        base.update(kw)
        return _add(book, **base)

    def test_aceptada_pasa_al_titulo_y_guarda_la_anterior(self, book, tmp_path):
        e0 = self._folla(book, tmp_path)
        assert e0.status == "solicitada"
        _b, e, _s = edit_movement(book, "1", doc=_pdf(tmp_path, "folla-ok.pdf"),
                                  status="aceptada", op_id="CM26AB120001")
        e = read_book(book).get("1")
        assert e.link.endswith("_folla-ok.pdf") and e.op_id == "CM26AB120001"
        assert e.status == "aceptada"
        assert [d.link for d in e.docs] == [e0.link, e.link]
        assert e.docs[0].step is None and e.docs[1].step == "aceptada"
        assert "justificante" not in " ".join(e.notes)
        assert f"📎 {date.today()} aceptada [" in (book / "ledger.md").read_text()

    def test_aceptada_sin_id(self, book, tmp_path):
        self._folla(book, tmp_path)
        with pytest.raises(BookError, match="--id"):
            edit_movement(book, "1", status="aceptada")

    def test_status_solo_en_compromiso(self, book):
        _add(book)
        with pytest.raises(BookError, match="compromiso"):
            edit_movement(book, "1", status="aceptada", op_id="X1")
        with pytest.raises(BookError, match="compromiso"):
            edit_movement(book, "1", invoice=True, doc=None)

    def test_factura_no_cierra_y_cerrar_a_mano(self, book, tmp_path):
        from views.ledger import write_ledger
        _add(book, tag="ingreso", title="Dotación", payee="Agencia", amount="1000",
             category=None)
        self._folla(book, tmp_path, op_id="CM26AB120001")
        title_link = read_book(book).get("2").link
        with pytest.raises(BookError, match="--factura"):
            edit_movement(book, "2", doc=_pdf(tmp_path, "factura.pdf"), status="cerrada")
        _b, e, shown = edit_movement(book, "2", doc=_pdf(tmp_path, "factura.pdf"),
                                     invoice=True, amount="280", op_id="F-77",
                                     payee="Agencia de viajes", today=T)
        e = read_book(book).get("2")
        assert e.link == title_link                       # la factura no va al título
        assert not e.closes and e.status == "aceptada"    # 280 de 300: aún no facturada
        write_ledger(book, force=True)
        assert "| **Disponible** | 0,00 | **700,00** |" in (
            book / "ledger-summary.md").read_text()      # los 20 siguen comprometidos
        edit_movement(book, "2", status="cerrada", today=T)   # lo hace usc-ledger
        e = read_book(book).get("2")
        assert e.closes and e.status == "cerrada"
        inv = e.invoices[0]
        assert inv.amount == D("-280") and inv.op_id == "F-77"
        assert inv.payee == "Agencia de viajes" and inv.link.endswith("_factura.pdf")
        assert e.op_id == "CM26AB120001" and e.amount == D("-300")
        write_ledger(book, force=True)
        summary = (book / "ledger-summary.md").read_text()
        assert "| Gastado | 0,00 | -280,00 |" in summary
        assert "| **Disponible** | 0,00 | **720,00** |" in summary   # sobrante liberado
        data = json.loads((book / "ledger.json").read_text())
        row = data["movements"][1]
        assert row["status"] == "cerrada" and row["invoices"][0]["id"] == "F-77"

    def test_factura_sin_importe_toma_lo_pendiente(self, book, tmp_path):
        self._folla(book, tmp_path)
        edit_movement(book, "1", doc=_pdf(tmp_path, "f.pdf"), invoice=True, today=T)
        e = read_book(book).get("1")
        assert e.invoices[0].amount == D("-300")
        assert e.status == "facturada" and not e.closes   # facturada ≠ cerrada

    def test_un_paso_anterior_reabre(self, book, tmp_path):
        self._folla(book, tmp_path, op_id="CM26AB120001")
        edit_movement(book, "1", status="cerrada", today=T)
        _b, e, shown = edit_movement(book, "1", status="aceptada", today=T)
        assert not read_book(book).get("1").closes
        assert any("reabierta" in x for x in shown)

    def test_varias_facturas_y_cierre_a_mano(self, book, tmp_path):
        from core.ledger_book import open_commitments
        self._folla(book, tmp_path)
        edit_movement(book, "1", doc=_pdf(tmp_path, "f1.pdf"), invoice=True,
                      amount="100", op_id="F1", today=T)
        b = read_book(book)
        assert b.get("1").status == "solicitada" and not b.get("1").closes
        [op] = open_commitments(b)
        assert op.pending == D("200")
        edit_movement(book, "1", doc=_pdf(tmp_path, "f2.pdf"), invoice=True,
                      amount="150", op_id="F2", today=T)
        edit_movement(book, "1", status="cerrada", today=T)
        e = read_book(book).get("1")
        assert e.closes and [i.op_id for i in e.invoices] == ["F1", "F2"]
        assert e.docs[-1].step == "cerrada" and e.docs[-1].link is None
        assert open_commitments(read_book(book)) == []
        with pytest.raises(BookError, match="ya está cerrado"):
            edit_movement(book, "1", status="cerrada")

    def test_confirmada_no_pierde_el_check(self, book, tmp_path):
        self._folla(book, tmp_path)
        edit_movement(book, "1", confirm="1413061", today=T)
        edit_movement(book, "1", doc=_pdf(tmp_path, "v2.pdf"), status="aceptada",
                      op_id="CM26AB120002", today=T)
        edit_movement(book, "1", doc=_pdf(tmp_path, "fac.pdf"), invoice=True, today=T)
        edit_movement(book, "1", status="cerrada", today=T)
        e = read_book(book).get("1")
        assert e.confirmed == ("2026-10-05", "1413061")
        with pytest.raises(BookError, match="--force"):
            edit_movement(book, "1", amount="10")

    def test_ida_y_vuelta(self, book, tmp_path):
        self._folla(book, tmp_path)
        edit_movement(book, "1", doc=_pdf(tmp_path, "fa.pdf"), invoice=True,
                      amount="1234.5", op_id="F/9", payee="Prov S.L.", today=T)
        text = (book / "ledger.md").read_text()
        assert "🧾 2026-10-05 [factura](" in text
        assert "· 👤 Prov S.L. · 💶 -1.234,50 · 🆔 F/9" in text
        b = read_book(book)
        assert not b.problems
        from core.ledger_book import render_entry
        e = b.get("1")
        assert render_entry(e) == b.lines[e.start:e.end]

    def test_cancel_con_facturas(self, book, tmp_path):
        from core.ledger_book import cancel_movement
        self._folla(book, tmp_path)
        edit_movement(book, "1", doc=_pdf(tmp_path, "fa.pdf"), invoice=True,
                      amount="10", today=T)
        with pytest.raises(BookError, match="facturas"):
            cancel_movement(book, "1")


class TestFold:

    def _legacy(self, book):
        """Libro viejo: folla + factura 🔗 (con el nº de la folla), una
        anulada, y una nota de cambio de justificante."""
        (book / "logbook.md").write_text(
            "# Logbook\n\n"
            "2026-09-01 💶 Folla · ledger 0001 #compromiso\n"
            "2026-09-02 💶 Error · ledger 0002 #ingreso\n"
            "2026-09-03 💶 Factura · ledger 0003 #gasto\n"
            "2026-09-04 💶 Dietas · ledger 0004 #gasto\n")
        text = (book / "ledger.md").read_text() + """
- 💶 0001 [Folla](./cloud/ledger-logs/2026-09-05_folla2.pdf) #compromiso
  📅 2026-09-01 · 🗂️ viajes · 👤 Ana · 💶 -300,00 · 🆔 CM26AB120001
  📝 2026-09-05 modificado: 🆔 — → CM26AB120001 · justificante 2026-09-01_folla.pdf → 2026-09-05_folla2.pdf

- 💶 0002 Error #ingreso
  📅 2026-09-02 · 👤 X · 💶 10,00
  🚫 2026-09-02

- 💶 0003 [Factura](./cloud/ledger-logs/2026-09-03_fac.pdf) #gasto
  📅 2026-09-03 · 🗂️ viajes · 👤 Proveedor · 💶 -300,00 · 🆔 26AB120009 · 🔗 0001
  📝 pagada

- 💶 0004 Dietas #gasto
  📅 2026-09-04 · 🗂️ viajes · 👤 Ana · 💶 -50,00
  📝 ver 0003
"""
        (book / "ledger.md").write_text(text)

    def test_plan_y_aplicar(self, book):
        from core.ledger_book import apply_fold, plan_fold
        self._legacy(book)
        plan = plan_fold(book, today=T)
        assert plan.dropped == ["0002"] and plan.folded == {"0003": "0001"}
        assert plan.renum == {"0001": "0001", "0004": "0002"}
        assert any("0003" in w for w in plan.warnings)            # nota «ver 0003»
        assert (book / "ledger.md").read_text().count("💶 0003") == 1   # no escribe
        apply_fold(plan)
        b = read_book(book)
        assert not b.problems and [e.num for e in b.entries] == ["0001", "0002"]
        f = b.get("1")
        assert f.op_id == "26AB120009"                 # manda el de la factura
        assert not f.closes and f.status == "facturada"   # cerrar es de usc-ledger
        [inv] = f.invoices
        assert inv.text == "Factura" and inv.payee == "Proveedor" and inv.op_id is None
        assert inv.amount == D("-300")
        assert [d.link.rsplit("/", 1)[1] for d in f.docs] == [
            "2026-09-01_folla.pdf", "2026-09-05_folla2.pdf"]
        assert f.docs[1].step == "aceptada"
        assert "🧾 pagada" in f.notes and not any("justificante" in n for n in f.notes)
        assert any("CM26AB120001 → 26AB120009" in n for n in f.notes)
        log = (book / "logbook.md").read_text()
        assert "ledger 0003" not in log and "Error" not in log
        assert "Dietas · ledger 0002 #gasto" in log
        assert plan_fold(book, today=T).empty                      # idempotente


class TestStatusIcon:

    def _icon(self, book, num="1"):
        from core.ledger_book import read_book
        from views.ledger_book import closed_commitments, status_icon
        b = read_book(book)
        return status_icon(b.get(num), closed_commitments(b))

    def test_pasos_de_la_folla(self, book):
        from core.ledger_book import read_book
        from views.ledger_book import entry_line
        _add(book, tag="compromiso", title="Folla", amount="100",
             category="viajes")
        _add(book, title="Gasto suelto")
        assert self._icon(book) == "▶️"
        assert self._icon(book, "2") == "  "                # gasto sin estado
        edit_movement(book, "1", status="aceptada", op_id="CM1", today=T)
        assert self._icon(book) == "🆔"
        assert entry_line(read_book(book).get("1")).endswith("Folla  🆔 CM1")
        edit_movement(book, "1", invoice=True, amount="60", today=T)
        assert self._icon(book) == "🆔"                     # facturada a medias
        edit_movement(book, "1", invoice=True, amount="40", today=T)
        assert self._icon(book) == "🔒"                     # la factura cubre la folla
        edit_movement(book, "1", confirm="A1")
        assert self._icon(book) == "☑️"                     # contrastada con la USC
        cancel_movement(book, "1", force=True)
        assert self._icon(book) == "🚫"
