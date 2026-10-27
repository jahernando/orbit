"""ledger.py — vocabulario y cálculo del ledger (capa de datos).

La verdad es el libro de cada proyecto (`ledger.md`, ADR-054/062), que lee
:mod:`core.ledger_book`. Aquí queda lo que no depende de dónde viva:

- vocabulario: tipos (`#ingreso`, `#compromiso`, `#gasto`), emojis, moneda;
- importes: `parse_amount` / `format_amount` (Decimal, nunca float) y el
  signo, que lo pone el tipo (`signed_amount`);
- `Movement`, la forma normalizada de un movimiento, y el cálculo:
  `build_operations` (compromisos con lo gastado contra ellos) y `summarize`
  (dotación · gastado · comprometido · disponible);
- las preguntas en terminal (`_ask_line`, `_ask_required`, `Cancelled`).

El ledger en el logbook (ADR-048/053) se retiró el 2026-10-27 (DORMANT.md).
"""

import json
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import List, Optional, Tuple

# ── Vocabulario ──────────────────────────────────────────────────────────────

EXPENSE_TAG = "gasto"
INCOME_TAG  = "ingreso"
CARRY_TAG   = "arrastre"
ORDER_TAG   = "compromiso"

#: Tags que mueven caja: el saldo es la suma de sus importes.
CASH_TAGS = (EXPENSE_TAG, INCOME_TAG, CARRY_TAG)

#: tag escrita en el logbook → tipo.
LABEL_KIND = {ORDER_TAG: ORDER_TAG, EXPENSE_TAG: EXPENSE_TAG,
              INCOME_TAG: INCOME_TAG, CARRY_TAG: CARRY_TAG}

#: Tags que convierten una entrada de logbook en un movimiento del ledger.
LEDGER_TAGS = tuple(LABEL_KIND)

#: Lo que se ofrece al usuario al anotar (`#arrastre` la escribe `archive`).
USER_LABELS = (INCOME_TAG, ORDER_TAG, EXPENSE_TAG)

#: Emoji único para las tres direcciones: la línea del diario queda neutra y la
#: dirección la llevan la tag y el signo, nunca el color ni la forma.
LEDGER_EMOJI = "💶"

PARTIDA_EMOJI = "🏷️"
PAYEE_EMOJI   = "👤"
AMOUNT_EMOJI  = "💶"
ID_EMOJI      = "🆔"      # referencia del movimiento (autorización, factura…)
REF_EMOJI     = "🔗"      # el compromiso que consume un gasto
CLOSE_EMOJI   = "🔒"      # cierra el compromiso (en su último gasto o en él)
NOTE_EMOJI    = "📝"      # nota libre (línea propia)
CONC_EMOJI    = "☑️"      # conciliado con una fuente externa: su referencia

#: Orden canónico del cuerpo: partida · beneficiario · importe.

DEFAULT_CURRENCY = "EUR"
_CURRENCY_SYMBOL = {"EUR": "€", "USD": "$", "GBP": "£", "CHF": "CHF"}

_CENTS = Decimal("0.01")


def sign_for(tag: str) -> int:
    """Multiplicador de signo de una tag de dirección.

    `#arrastre` devuelve 0 = signo libre (lo fija el neto que consolida).
    """
    return {EXPENSE_TAG: -1, INCOME_TAG: 1, ORDER_TAG: -1}.get(
        LABEL_KIND.get(tag, tag), 0)


def currency_symbol(workspace_root: Optional[Path] = None) -> str:
    """Símbolo de la moneda del workspace (`orbit.json` → `ledger.currency`).

    Moneda única por workspace: sin multi-moneda. Config ilegible o moneda
    desconocida → se cae a EUR en silencio, como el resto de secciones.
    """
    if workspace_root is None:
        from core.config import ORBIT_HOME
        workspace_root = ORBIT_HOME
    code = DEFAULT_CURRENCY
    path = workspace_root / "orbit.json"
    if path.exists():
        try:
            section = json.loads(path.read_text()).get("ledger")
            if isinstance(section, dict):
                code = str(section.get("currency", DEFAULT_CURRENCY))
        except (json.JSONDecodeError, OSError):
            pass
    return _CURRENCY_SYMBOL.get(code.upper(), code)


# ── Importes ─────────────────────────────────────────────────────────────────
#
# Todo en Decimal, nunca float: 0.1 + 0.2 != 0.3 y un saldo no admite eso.

_MINUS_CHARS = "-−‒–"   # ASCII, minus matemático, guiones
#: Solo se limpia en los extremos: un simbolo en medio ("12EUR34") es un
#: error de tecleo, y tragarselo como 1234 desviaria el importe 100x.
_CURRENCY_CHARS = " \t\xa0€$£"


def parse_amount(raw: str, allow_sign: bool = False) -> Decimal:
    """Parsea un importe escrito por una persona. Devuelve `Decimal` con 2 decimales.

    Acepta convención española y anglosajona sin ambigüedad:

    - `218,40` → 218.40      (coma decimal)
    - `4.000,00` → 4000.00   (punto de millares + coma decimal)
    - `218.40` → 218.40      (punto decimal: 1-2 dígitos detrás, un solo punto)
    - `4.000` → 4000.00      (punto de millares: 3 dígitos detrás)
    - `1.234.567` → 1234567.00

    Lanza `ValueError` con mensaje para el usuario si no cuadra. Es estricto a
    propósito: más de 2 decimales se rechaza en vez de redondear en silencio, y
    el signo se rechaza salvo `allow_sign` porque lo pone la tag.
    """
    text = (raw or "").strip(_CURRENCY_CHARS)
    if not text:
        raise ValueError("el importe está vacío")

    negative = False
    if text[0] in _MINUS_CHARS or text[0] == "+":
        if not allow_sign:
            raise ValueError(
                "el importe va sin signo: lo pone la tag "
                f"(#{EXPENSE_TAG} resta, #{INCOME_TAG} suma)"
            )
        negative = text[0] in _MINUS_CHARS
        text = text[1:]

    if not text or not re.fullmatch(r"[\d.,]+", text):
        raise ValueError(f"'{raw.strip()}' no es un importe válido")

    if "," in text:
        if text.count(",") > 1:
            raise ValueError(f"'{raw.strip()}' tiene más de una coma decimal")
        text = text.replace(".", "").replace(",", ".")
    elif "." in text:
        head, _, tail = text.rpartition(".")
        # Un solo punto con 1-2 dígitos detrás = decimal; si no, millares.
        if head.count(".") == 0 and 1 <= len(tail) <= 2:
            text = f"{head}.{tail}"
        else:
            text = text.replace(".", "")

    if "." in text and len(text.split(".")[1]) > 2:
        raise ValueError(
            f"'{raw.strip()}' tiene más de 2 decimales (no redondeo por ti)"
        )

    try:
        value = Decimal(text).quantize(_CENTS)
    except (InvalidOperation, ArithmeticError):
        raise ValueError(f"'{raw.strip()}' no es un importe válido")

    return -value if negative else value


def format_amount(value: Decimal, plus: bool = False) -> str:
    """Serializa un importe en convención española: `-1.234,56` / `+4.000,00`.

    `plus` fuerza el `+` explícito (útil en la tabla derivada, donde la columna
    de importe debe distinguir dirección sin depender del color).
    """
    value = Decimal(value).quantize(_CENTS)
    sign = "-" if value < 0 else ("+" if plus and value > 0 else "")
    entera, _, dec = abs(value).__format__("f").partition(".")
    dec = (dec + "00")[:2]
    grupos = []
    while len(entera) > 3:
        grupos.insert(0, entera[-3:])
        entera = entera[:-3]
    grupos.insert(0, entera)
    return f"{sign}{'.'.join(grupos)},{dec}"


def signed_amount(tag: str, magnitude: Decimal) -> Decimal:
    """Aplica el signo de la tag a un importe sin signo tecleado por el usuario.

    `#arrastre` no pasa por aquí: su signo es el del neto que consolida.
    """
    factor = sign_for(tag)
    if factor == 0:
        raise ValueError(f"#{tag} no deriva signo de la tag")
    return (abs(Decimal(magnitude)) * factor).quantize(_CENTS)


# ── Cuerpo del movimiento ────────────────────────────────────────────────────

# ── Lectura de la verdad ─────────────────────────────────────────────────────



@dataclass(frozen=True)
class Movement:
    """Un movimiento del libro de caja, ya normalizado.

    `amount` viene **con signo aplicado**; `partida` es la primera tag que no
    sea de dirección (puede faltar en entradas escritas a mano).

    `raw` es la línea de cabecera tal cual (`fecha resto`): la usa `archive`
    para reconocer las entradas que no puede borrar.
    """
    date:    date
    tag:     str                    # ver LEDGER_TAGS
    concept: str
    amount:  Decimal
    partida: Optional[str] = None
    payee:   Optional[str] = None
    link:    Optional[str] = None
    op_id:   Optional[str] = None   # 🆔: referencia (autorización, factura…)
    ref:     Optional[str] = None   # 🔗 (gasto): el compromiso que consume
    label:   str = ""               # la tag tal cual
    usc:     Optional[str] = None   # ☑️: conciliado, con esta referencia externa
    closes:  bool = False           # 🔒: cierra el compromiso
    note:    Optional[str] = None   # 📝
    raw:     str = ""
    # Solo en el libro propio (ADR-054, core/ledger_book.py):
    num:          Optional[str] = None   # nº de entrada
    category:     Optional[str] = None   # 🗂️
    confirmed_on: Optional[str] = None   # fecha del ☑️

    @property
    def order_key(self) -> Optional[str]:
        """Con qué se enlaza un compromiso: su nº en el libro; su 🆔 en el logbook."""
        return self.num or self.op_id

    @property
    def key(self) -> str:
        """Clave con la que una herramienta de fuera (la conciliación) señala
        esta entrada: en el libro, su nº; en el logbook, `fecha:etiqueta:nº`
        o, sin nº, un hash del concepto."""
        if self.num:
            return self.num
        import hashlib
        tail = self.op_id or hashlib.sha1(self.concept.encode()).hexdigest()[:8]
        return f"{self.date.isoformat()}:{self.label or self.tag}:{tail}"

    @property
    def is_cash(self) -> bool:
        return self.tag in CASH_TAGS

    @property
    def is_cut(self) -> bool:
        """Marca de corte de `archive` sin arrastre (importe 0)."""
        return self.tag == CARRY_TAG and self.amount == 0


def read_movements(project_dir: Path) -> Tuple[List[Movement], List[str]]:
    """Movimientos del proyecto, ordenados para el saldo corrido.

    Salen del libro (`ledger.md`, ADR-054): solo los vivos, sin anulados.
    Sin libro, ninguno.
    """
    from core.ledger_book import read_book

    book = read_book(project_dir)
    if book is None:
        return [], []
    return book.movements(), list(book.problems)


def balance(movements: List[Movement]) -> Decimal:
    """Saldo de caja = suma de los importes con signo de lo que mueve caja.

    Los compromisos no cuentan: comprometer no es gastar.
    """
    return sum((m.amount for m in movements if m.is_cash),
               Decimal("0")).quantize(_CENTS)


# ── Operaciones: compromiso → gasto(s) ────────────────────────────────────────

OPEN, CLOSED, DIRECT = "abierto", "cerrado", "directo"


@dataclass
class Operation:
    """Un compromiso con sus gastos, o un gasto directo.

    `committed` y `spent` son magnitudes (≥ 0), no importes con signo.
    """
    date:      date
    concept:   str
    state:     str                          # abierto | cerrado | directo
    op_id:     Optional[str] = None
    payee:     Optional[str] = None
    link:      Optional[str] = None
    committed: Decimal = Decimal("0.00")
    spent:     Decimal = Decimal("0.00")
    entries:   List[Movement] = field(default_factory=list)

    @property
    def invoice_ids(self) -> List[str]:
        """Referencias (🆔) de los gastos de la operación."""
        return [m.op_id for m in self.entries
                if m.tag == EXPENSE_TAG and m.op_id]

    @property
    def pending(self) -> Decimal:
        """Lo que sigue comprometido: lo no gastado mientras está abierto."""
        if self.state != OPEN:
            return Decimal("0.00")
        return max(self.committed - self.spent, Decimal("0.00"))


def build_operations(movements: List[Movement]
                     ) -> Tuple[List[Operation], List[str]]:
    """Reconstruye las operaciones leyendo la cadena de entradas.

    Devuelve `(operaciones, problemas)`, ordenadas por fecha. Un `#gasto` con
    `🔗` a un compromiso que no existe se lista como gasto directo **y** se canta:
    el dinero salió, así que el saldo tiene que contarlo igualmente.
    """
    ops: List[Operation] = []
    orders = {}
    problems: List[str] = []

    for m in movements:
        if m.tag != ORDER_TAG:
            continue
        key = m.order_key
        op = Operation(date=m.date, concept=m.concept,
                       state=CLOSED if m.closes else OPEN,
                       op_id=key, payee=m.payee, link=m.link,
                       committed=abs(m.amount), entries=[m])
        ops.append(op)
        if not key:
            continue
        if key in orders:
            problems.append(f"{m.date.isoformat()} {m.concept}: id {key} "
                            f"repetido (ya lo usa «{orders[key].concept}»)")
            continue
        orders[key] = op

    for m in movements:
        if m.tag == EXPENSE_TAG:
            op = orders.get(m.ref) if m.ref else None
            if m.ref and op is None:
                problems.append(f"{m.date.isoformat()} {m.concept}: "
                                f"{REF_EMOJI} {m.ref} no es ningún compromiso")
            if op is None:
                ops.append(Operation(date=m.date, concept=m.concept,
                                     state=DIRECT, payee=m.payee, link=m.link,
                                     spent=abs(m.amount), entries=[m]))
                continue
            if op.state != OPEN:
                problems.append(f"{m.date.isoformat()} {m.concept}: el compromiso "
                                f"{op.op_id} ya estaba {op.state}")
            op.spent += abs(m.amount)
            op.entries.append(m)
            if m.closes or op.spent >= op.committed:
                op.state = CLOSED

    ops.sort(key=lambda o: o.date)
    return ops, problems


@dataclass(frozen=True)
class Summary:
    """Cabecera de `ledger.md`. Importes con signo (gastado y comprometido < 0).

    `available` = arrastre + dotación + gastado + comprometido, es decir
    dotación − gastado − comprometido cuando se leen como magnitudes.
    """
    carried:   Decimal
    income:    Decimal
    spent:     Decimal
    committed: Decimal

    @property
    def cash(self) -> Decimal:
        return self.carried + self.income + self.spent

    @property
    def available(self) -> Decimal:
        return self.cash + self.committed


def summarize(movements: List[Movement],
              operations: Optional[List[Operation]] = None) -> Summary:
    if operations is None:
        operations, _ = build_operations(movements)

    def total(tag):
        return sum((m.amount for m in movements if m.tag == tag),
                   Decimal("0")).quantize(_CENTS)

    return Summary(
        carried=total(CARRY_TAG), income=total(INCOME_TAG),
        spent=total(EXPENSE_TAG),
        committed=-sum((o.pending for o in operations), Decimal("0")).quantize(_CENTS),
    )




class Cancelled(Exception):
    """El usuario abortó el interrogador (Ctrl-C / EOF)."""


def _ask_line(prompt: str, default: Optional[str] = None) -> Optional[str]:
    """Pregunta mostrando el default; Enter lo acepta. EOF/Ctrl-C → `Cancelled`."""
    suffix = f" [{default}]" if default else ""
    try:
        raw = input(f"  {prompt}{suffix}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise Cancelled
    return raw or default


def _ask_required(prompt: str, validate=None, tries: int = 3) -> str:
    """Como `_ask_line` pero el campo no puede quedar vacío.

    Una respuesta inválida se vuelve a pedir mostrando el porqué, en vez de
    asumir un valor: en un movimiento de dinero adivinar sale caro.
    """
    for _ in range(tries):
        raw = _ask_line(prompt)
        if not raw:
            print("     (obligatorio)")
            continue
        if validate is None:
            return raw
        try:
            validate(raw)
            return raw
        except ValueError as exc:
            print(f"     ⚠️  {exc}")
    raise Cancelled


