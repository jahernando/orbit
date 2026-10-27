"""test_ledger_check.py — `ledger <p> check` sobre el libro (ADR-053/054).

Errores (justificante inexistente, categoría, numeración), los avisos
(compromiso abierto, documento económico sin entrada) y la integración:
`orbit doctor` solo ve los errores, el código de salida y `.ledger-ignore`.
"""

from datetime import date

import pytest

from core.ledger_book import init_book
from views.ledger_check import (
    ERROR, WARNING, IGNORE_FILE, check_ledger, run_ledger_check,
)

TODAY = date(2026, 9, 29)

HEAD = """# 💶 Ledger — ⚙️proyx

- 🏷️ Partida: 1234.AB12.64100
- 📆 Validez: 2026-01-01 → 2028-12-31

## Movimientos
"""


@pytest.fixture
def proj(tmp_path, monkeypatch):
    type_dir = tmp_path / "⚙️gestion"
    type_dir.mkdir()
    p = type_dir / "⚙️proyx"
    p.mkdir()
    (p / "project.md").write_text("# ⚙️proyx\n")
    (p / "logbook.md").write_text("# Logbook\n\n")
    (p / "cloud" / "logs").mkdir(parents=True)
    monkeypatch.setattr("core.config.ORBIT_HOME", tmp_path)
    monkeypatch.setattr("core.config._ORBIT_JSON", tmp_path / "orbit.json")
    monkeypatch.setattr("core.log.PROJECTS_DIR", tmp_path)
    init_book(p, "1234.AB12.64100", date(2026, 1, 1), date(2028, 12, 31))
    return p


def _pdf(proj, name):
    (proj / "cloud" / "logs" / name).write_text("%PDF")
    return f"./cloud/logs/{name}"


def _book(proj, *entries):
    """Escribe el libro a mano, con su rastro en el logbook (sin avisos de rastro)."""
    (proj / "ledger.md").write_text(HEAD + "".join(f"\n{e}\n" for e in entries))
    nums = [e.split()[2] for e in entries]
    (proj / "logbook.md").write_text("# Logbook\n\n" + "".join(
        f"2026-06-01 💶 x · ledger {n} #gasto\n" for n in nums))


def _find(proj, level=None, text=""):
    return [f for f in check_ledger(proj, today=TODAY)
            if (level is None or f.level == level) and text in f.msg]


INGRESO = "- 💶 0001 Dotación #ingreso\n  📅 2026-06-01 · 👤 Agencia · 💶 20.000,00"


def _folla(num="0002", when="2026-06-01", link=None):
    title = f"[Folla]({link})" if link else "Folla"
    return (f"- 💶 {num} {title} #compromiso\n"
            f"  📅 {when} · 🗂️ viajes · 👤 Prov · 💶 -100,00")


class TestErrors:

    def test_justificante_inexistente(self, proj):
        _book(proj, INGRESO, _folla(link="./cloud/logs/no.pdf"))
        assert _find(proj, ERROR, "no existe")

    def test_sin_categoria(self, proj):
        _book(proj, INGRESO, "- 💶 0002 Dietas #gasto\n  📅 2026-06-01 · 👤 A · 💶 -10,00")
        assert _find(proj, ERROR, "sin categoría")

    def test_numeracion(self, proj):
        _book(proj, INGRESO, _folla(num="0003"))
        assert _find(proj, ERROR, "no correlativa")

    def test_libro_limpio(self, proj):
        _book(proj, INGRESO)
        assert check_ledger(proj, today=TODAY) == []

    def test_sin_libro_no_hay_nada(self, proj):
        (proj / "ledger.md").unlink()
        assert check_ledger(proj, today=TODAY) == []


class TestWarnings:

    def test_compromiso_abierto_mucho_tiempo(self, proj):
        _book(proj, INGRESO, _folla(when="2026-06-01"))
        assert _find(proj, WARNING, "abierto hace 120 días")

    def test_umbral_configurable(self, proj, tmp_path):
        (tmp_path / "orbit.json").write_text('{"ledger": {"open_days": 200}}')
        _book(proj, INGRESO, _folla(when="2026-06-01"))
        assert not _find(proj, text="abierto hace")

    def test_documento_sin_movimiento_e_ignorados(self, proj):
        _pdf(proj, "2026-09-02_FollaPedimento_Tasa_Congreso_fdo.pdf")
        _pdf(proj, "2026-09-28_Invoice_escuela.pdf")
        _pdf(proj, "2026-09-01_INSTITUTO_cost_report.pdf")      # no económico
        _book(proj, INGRESO)
        assert len(_find(proj, WARNING, "documento económico sin movimiento")) == 2
        assert not _find(proj, text="INSTITUTO")
        (proj / IGNORE_FILE).write_text("# legítimos\n*Congreso*\n*Invoice*\n")
        assert not _find(proj, text="sin movimiento")


class TestIntegracion:

    def test_codigo_de_salida(self, proj, capsys):
        _pdf(proj, "2026-09-02_folla_suelta.pdf")
        _book(proj, INGRESO)
        assert run_ledger_check("proyx") == 0                # solo un aviso
        assert run_ledger_check("proyx", strict=True) == 1
        _book(proj, INGRESO, _folla(num="0003"))
        assert run_ledger_check("proyx") == 1
        assert "1 error" in capsys.readouterr().out

    def test_doctor_solo_ve_errores(self, proj):
        from views.doctor.doctor import check_project
        _pdf(proj, "2026-09-02_folla_suelta.pdf")
        _book(proj, INGRESO, _folla(num="0003"))
        msgs = [i.msg for i in check_project(proj)]
        ledger = [m for m in msgs if m.startswith("Ledger:")]
        assert len(ledger) == 1 and "no correlativa" in ledger[0]

    def test_cli(self, proj, capsys):
        import orbit
        _book(proj, INGRESO)
        args = orbit._build_parser().parse_args(["ledger", "proyx", "check"])
        assert orbit.cmd_ledger(args) == 0
        assert "Comprobación del ledger" in capsys.readouterr().out
