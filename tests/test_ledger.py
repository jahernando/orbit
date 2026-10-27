"""test_ledger.py — vocabulario e importes del ledger (core/ledger.py).

Cubre:
  - parse_amount:      convención ES y anglosajona, rechazo de signo y de basura
  - format_amount:     millares, 2 decimales, signo explícito opcional
  - signed_amount:     el signo lo deriva la tag, nunca el usuario
  - balance:           suma con signo
  - vocabulario:       las tags del ledger son tipos de logbook (el rastro)

El libro (ledger.md) y sus vistas: tests/test_ledger_book.py.
"""

import pytest
from datetime import date
from decimal import Decimal

from core.ledger import (
    CARRY_TAG, EXPENSE_TAG, INCOME_TAG, LEDGER_TAGS, Movement, balance, format_amount,
    parse_amount, signed_amount,
)
from core.log import TAG_EMOJI, VALID_TYPES


class TestParseAmount:

    @pytest.mark.parametrize("raw,expected", [
        ("218,40",      "218.40"),    # coma decimal (ES)
        ("4.000,00",    "4000.00"),   # millares + coma decimal (ES)
        ("218.40",      "218.40"),    # punto decimal (US)
        ("4.000",       "4000.00"),   # 3 dígitos detrás → millares
        ("1.234.567",   "1234567.00"),
        ("1,5",         "1.50"),
        ("0",           "0.00"),
        (" 218,40 € ",  "218.40"),    # símbolo y espacios se limpian
    ])
    def test_formatos_aceptados(self, raw, expected):
        assert parse_amount(raw) == Decimal(expected)

    def test_devuelve_decimal_no_float(self):
        assert isinstance(parse_amount("0,1"), Decimal)
        # La suma que un float estropearía
        total = parse_amount("0,1") + parse_amount("0,2")
        assert total == Decimal("0.30")

    def test_signo_rechazado_por_defecto(self):
        # El signo lo pone la tag: aceptarlo aquí permitiría un ingreso negativo.
        with pytest.raises(ValueError, match="sin signo"):
            parse_amount("-218,40")

    def test_signo_permitido_al_releer_la_verdad(self):
        assert parse_amount("-218,40", allow_sign=True) == Decimal("-218.40")
        assert parse_amount("−218,40", allow_sign=True) == Decimal("-218.40")

    def test_mas_de_dos_decimales_se_rechaza(self):
        # Redondear en silencio falsearía el saldo.
        with pytest.raises(ValueError, match="decimales"):
            parse_amount("218,405")

    @pytest.mark.parametrize("raw", ["", "   ", "abc", "12,34,56", "12€34"])
    def test_basura_rechazada(self, raw):
        with pytest.raises(ValueError):
            parse_amount(raw)


class TestFormatAmount:

    @pytest.mark.parametrize("value,expected", [
        ("218.40",      "218,40"),
        ("-218.40",     "-218,40"),
        ("4000",        "4.000,00"),
        ("1234567.5",   "1.234.567,50"),
        ("0",           "0,00"),
    ])
    def test_convencion_espanola(self, value, expected):
        assert format_amount(Decimal(value)) == expected

    def test_signo_explicito(self):
        assert format_amount(Decimal("4000"), plus=True) == "+4.000,00"
        assert format_amount(Decimal("-218.40"), plus=True) == "-218,40"

    def test_roundtrip(self):
        for raw in ("218,40", "4.000,00", "1.234.567,89"):
            assert format_amount(parse_amount(raw)) == raw


class TestSignedAmount:

    def test_gasto_resta_ingreso_suma(self):
        assert signed_amount(EXPENSE_TAG, Decimal("218.40")) == Decimal("-218.40")
        assert signed_amount(INCOME_TAG,  Decimal("218.40")) == Decimal("218.40")

    def test_magnitud_con_signo_no_invierte_la_direccion(self):
        # Aunque llegue negativo, un ingreso suma: manda la tag.
        assert signed_amount(INCOME_TAG, Decimal("-50")) == Decimal("50.00")

    def test_arrastre_no_deriva_signo(self):
        with pytest.raises(ValueError):
            signed_amount(CARRY_TAG, Decimal("10"))


class TestBalance:

    def test_suma_con_signo(self):
        movs = [
            Movement(date(2026, 7, 1), INCOME_TAG, "Anticipo", Decimal("4000.00")),
            Movement(date(2026, 7, 14), EXPENSE_TAG, "Vuelo", Decimal("-218.40")),
        ]
        assert balance(movs) == Decimal("3781.60")

    def test_sin_movimientos(self):
        assert balance([]) == Decimal("0.00")


class TestVocabulario:

    def test_tags_del_ledger_son_tipos_validos(self):
        for tag in LEDGER_TAGS:
            assert tag in VALID_TYPES

    def test_emoji_unico_para_las_tres_direcciones(self):
        # La dirección la llevan la tag y el signo, no el emoji ni el color.
        assert {TAG_EMOJI[t] for t in LEDGER_TAGS} == {"💶"}
