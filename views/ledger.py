"""views/ledger.py — entrada común a las vistas del ledger.

La verdad es el libro de cada proyecto (`ledger.md`, ADR-054/062,
:mod:`core.ledger_book`); sus derivados (`ledger-summary.md`, `ledger.json`)
los emite :mod:`views.ledger_book`. Aquí quedan lo que comparten los
comandos (`ledger <p>`, `ls ledger`, el hook del save) y el saldo corrido.

El ledger en el logbook (ADR-048/053) se retiró el 2026-10-27: ver DORMANT.md.
"""

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import List, Optional

from core.ledger import Movement

LEDGER_FILE = "ledger.md"
LEDGER_JSON = "ledger.json"


@dataclass
class Row:
    """Una fila de la tabla de movimientos, con los acumulados a esa fecha."""
    mov:       Movement
    spent:     Decimal            # gastado acumulado (magnitud)
    available: Decimal            # disponible a esa fecha
    state:     str = ""           # compromiso: abierto / cerrado


def running_rows(movements: List[Movement], operations) -> List[Row]:
    """Recorre los movimientos en orden y lleva Gastado y Disponible.

    Disponible = ingresos − gastado − comprometido pendiente, donde lo
    pendiente de un compromiso es lo aún no gastado contra él mientras siga
    abierto (se cierra al cubrirlo o con `🔒`).
    """
    from core.ledger import ORDER_TAG, EXPENSE_TAG
    state_of = {op.op_id: op.state for op in operations
                if op.op_id and op.entries[0].tag == ORDER_TAG}
    income = spent = Decimal("0.00")
    committed, used, closed = {}, {}, set()
    rows = []
    for m in movements:
        key = m.order_key
        if m.tag == ORDER_TAG:
            committed[key] = abs(m.amount)
            used.setdefault(key, Decimal("0.00"))
            if m.closes:
                closed.add(key)
        elif m.tag == EXPENSE_TAG:
            spent += abs(m.amount)
            if m.ref in committed:
                used[m.ref] += abs(m.amount)
                if m.closes or used[m.ref] >= committed[m.ref]:
                    closed.add(m.ref)
        else:                                   # ingreso / arrastre
            income += m.amount
        pending = sum((max(committed[k] - used[k], Decimal("0.00"))
                       for k in committed if k not in closed), Decimal("0.00"))
        rows.append(Row(m, spent, income - spent - pending,
                        state_of.get(key, "") if m.tag == ORDER_TAG else ""))
    return rows


def _unchanged(path: Path, body: str) -> bool:
    """¿El contenido es el mismo salvo el banner (que lleva timestamp)?

    Sin esta comprobación, cada `save` reescribiría el fichero solo por la
    hora y ensuciaría el historial de git con diffs vacíos.
    """
    if not path.exists():
        return False
    previous = path.read_text()
    marker = body.split("\n", 1)[0]        # el H1, primera línea del cuerpo
    return marker in previous and previous.endswith(body)


def write_ledger(project_dir: Path, force: bool = False) -> Optional[Path]:
    """Regenera los derivados del libro (`ledger-summary.md`, `ledger.json`).
    **Nunca toca `ledger.md`**, que es la verdad. Sin libro, no hace nada."""
    from core.ledger_book import read_book

    book = read_book(project_dir)
    if book is None:
        return None
    from views.ledger_book import write_book_views
    return write_book_views(project_dir, book, force=force)


def refresh_all() -> int:
    """Regenera el ledger de todos los proyectos que lo tengan. Devuelve cuántos."""
    from core.config import iter_project_dirs

    return sum(1 for d in iter_project_dirs() if write_ledger(d))


def _action_ledger_refresh(ctx):
    """Hook `commit_post`: regenera los ledgers antes de publicar.

    Cierra el hueco de la edición externa: un movimiento tecleado a mano en
    Obsidian no pasa por la CLI, así que sin esto `ledger.md` se quedaría
    atrás hasta el siguiente `orbit ledger`.
    """
    try:
        n = refresh_all()
    except Exception as e:                     # un derivado nunca tumba el save
        return {"ok": False, "msg": f"{type(e).__name__}: {e}"}
    return {"ok": True, "msg": f"{n} ledger{'s' if n != 1 else ''}"}


def print_ledger(project_dir: Path, label: Optional[str] = None,
                 long: bool = False) -> int:
    """Imprime el libro en terminal. No toca el disco (lo usa `ls ledger`)."""
    from core.ledger_book import read_book

    book = read_book(project_dir)
    if book is None:
        name = label or project_dir.name
        print(f"[{project_dir.name}] sin libro de contabilidad. Créalo con: "
              f"orbit ledger {name} init --partida X --from D --to D")
        return 0
    from views.ledger_book import print_book
    return print_book(project_dir, book, label=label, long=long)


def run_ledger(project: str, long: bool = False) -> int:
    """`orbit ledger <proyecto>` — regenera los derivados e imprime el libro."""
    from core.ledger_book import is_book, link_in_project_md
    from core.log import find_project

    project_dir = find_project(project)
    if not project_dir:
        return 1
    if is_book(project_dir):
        if link_in_project_md(project_dir):
            print("  🔗 project.md enlaza ahora el ledger")
        write_ledger(project_dir, force=True)
    return print_ledger(project_dir, label=project, long=long)


def run_ls_ledger(project: Optional[str] = None, long: bool = False) -> int:
    """`orbit ls ledger [P]` — lectura pura del libro. Sin proyecto, recorre
    los que tienen libro."""
    from core.ledger_book import is_book
    from core.ls import collect_project_dirs

    if project:
        dirs = collect_project_dirs(project)
        if not dirs:
            return 1
        return print_ledger(dirs[0], label=project, long=long)

    shown = 0
    for project_dir in collect_project_dirs():
        if not is_book(project_dir):
            continue
        if shown:
            print()
        print_ledger(project_dir, long=long)
        shown += 1
    if not shown:
        print("Ningún proyecto tiene libro de contabilidad.")
    return 0
