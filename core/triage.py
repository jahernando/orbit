"""triage — motor común de `day` y `organize <proyecto>`.

Dos comandos, un motor (ADR-051):

* ``day [proyecto]`` — lo de **hoy**: primero el focus del día (las tareas
  de ``## Días`` de la hoja semanal, como la sección 🎯 del secretario),
  luego citas que ocurren hoy, tareas/hitos vencidos y citas con un
  followup ``⏩ <= hoy``. Sin recordatorios.
* ``organize <proyecto>`` — **todo** lo pendiente de un proyecto: además de
  lo anterior, las próximas citas (recordatorios incluidos) y las tareas e
  hitos sin fecha.

Ambos listan las citas numeradas por bloques y abren el mismo menú de
acciones sobre la elegida: hora, fecha, followup, limpiar followup, done,
drop. Los cronogramas se listan debajo **en solo lectura** (sin número):
en ``day`` solo los pasos activos hoy o vencidos; en ``organize`` además la
barra de progreso de cada cronograma abierto.

Cada cita aparece una sola vez, en el primer bloque que le toca por este
orden: Focus > Hoy > Vencidas > Decidir ⏩ > Próximas > Sin fecha. Sus followups se
muestran como marca en la fila.

Las mutaciones delegan en los runners (``run_task_edit`` …), así que el
echo del item, el undo y los hooks son los de siempre. Solo los followups
se editan directamente sobre el cuerpo del item (no tienen efectos
laterales, ADR-043).
"""

from __future__ import annotations

import io
import re
import sys
from contextlib import redirect_stdout
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Callable, Optional

from core.agenda_cmds import _read_agenda, _write_agenda, _valid_time
from core.agenda.display import (item_followups, add_followup, event_email_urls,
                                 drop_followup, drop_followup_at,
                                 format_item_block)
from core.config import iter_project_dirs
from core.cronograma import item_steps, step_label
from core.dateparse import parse_date as _parse_date
from core.log import resolve_file
from core.project import _is_new_project, _find_new_project


# ── Helpers de acción (venían del `organize` antiguo, retirado en ADR-060) ─

def _prompt(prompt_str: str, default: str = "") -> str:
    try:
        v = input(prompt_str).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return ""
    return v or default


def _looks_iso(s: str) -> bool:
    """¿*s* es una fecha ``YYYY-MM-DD``?"""
    return bool(re.match(r"^\d{4}-\d{2}-\d{2}$", s or ""))


def _edit_kind_date(kind: str, proj: str, desc: str,
                    new_date: Optional[str], new_time: Optional[str]) -> None:
    """Fecha (y hora opcional) de una cita de cualquier tipo. force=True."""
    from core.agenda_cmds import (run_ev_edit, run_ms_edit,
                                  run_reminder_edit, run_task_edit)
    edit = {"task": run_task_edit, "ms": run_ms_edit, "ev": run_ev_edit,
            "reminder": run_reminder_edit}[kind]
    edit(proj, desc, new_date=new_date, new_time=new_time, force=True)


def _drop_kind(kind: str, proj: str, desc: str) -> None:
    from core.agenda_cmds import (run_ev_drop, run_ms_drop,
                                  run_reminder_drop, run_task_drop)
    drop = {"task": run_task_drop, "ms": run_ms_drop, "ev": run_ev_drop,
            "reminder": run_reminder_drop}[kind]
    drop(proj, desc, force=True)


def _locate_in_data(data: dict, item: dict) -> Optional[dict]:
    """La cita *item* en una agenda recién leída: por orbit_id, si no por título."""
    oid, desc = item.get("orbit_id"), item.get("desc")
    for key in ("tasks", "milestones", "events", "reminders"):
        for it in data.get(key) or []:
            if oid and it.get("orbit_id") == oid:
                return it
            if not oid and it.get("desc") == desc:
                return it
    return None


KIND_EMOJI = {"task": "✏️", "ms": "🏁", "ev": "📅", "reminder": "💬"}
KIND_LABEL = {"task": "tarea", "ms": "hito", "ev": "evento",
              "reminder": "recordatorio"}
_KIND_ENDING = {"task": "a", "ms": "o", "ev": "o", "reminder": "o"}   # cancelad-a/o
_SECTION_OF = {"task": "tasks", "ms": "milestones", "ev": "events",
               "reminder": "reminders"}

# Orden de bloques (y de prioridad al asignar cada cita a uno).
FOCUS, HOY, VENCIDAS, DECIDIR, PROXIMAS, SIN_FECHA = (
    "focus", "hoy", "vencidas", "decidir", "proximas", "sin_fecha")
SECTION_ORDER = (FOCUS, HOY, VENCIDAS, DECIDIR, PROXIMAS, SIN_FECHA)
# Tareas del focus ya cerradas: se enseñan (progreso del día) sin número.
FOCUS_CLOSED = "focus_cerradas"
SECTION_TITLE = {
    FOCUS: "🎯 Focus",
    HOY: "Hoy", VENCIDAS: "⚠️ Vencidas", DECIDIR: "⏩ Decidir",
    PROXIMAS: "Próximas", SIN_FECHA: "Sin fecha",
}

_DAY_NAMES = ["lunes", "martes", "miércoles", "jueves", "viernes",
              "sábado", "domingo"]


@dataclass
class Row:
    kind: str                 # task | ms | ev | reminder
    project_dir: Path
    item: dict
    section: str
    steps: list = field(default_factory=list)   # pasos del crono (ADR-055)
    group: Optional[str] = None   # familia en ⏩ Decidir (ADR-059)


@dataclass
class CronoStep:
    index: str
    title: str
    start: Optional[date]
    end: Optional[date]       # deadline efectivo del paso


@dataclass
class CronoView:
    project_dir: Path
    name: str
    done: int
    total: int
    deadline: Optional[date]
    steps: list = field(default_factory=list)   # activos hoy o vencidos


# ── Fechas ────────────────────────────────────────────────────────────────

def _to_date(raw) -> Optional[date]:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except (TypeError, ValueError):
        return None


def occurs_on(item: dict, kind: str, day: date) -> bool:
    """¿La cita cae en *day*? Cubre eventos de varios días y recurrencias."""
    start = _to_date(item.get("date"))
    if start is None:
        return False
    end = _to_date(item.get("end")) if kind == "ev" else None
    if start <= day <= (end or start):
        return True
    if item.get("recur") and start < day:
        # Una ocurrencia que empiece hasta `duración` días antes aún cubre hoy.
        from core.agenda_view import _expand_recurrences
        span = (end - start) if end else timedelta(0)
        for occ in _expand_recurrences(item, day - span, day):
            o_start = _to_date(occ["date"])
            o_end = _to_date(occ.get("end")) or o_start
            if o_start <= day <= o_end:
                return True
    return False


def is_overdue(item: dict, kind: str, today: date) -> bool:
    """Tarea/hito pendiente con fecha pasada. Las recurrentes no vencen."""
    if kind not in ("task", "ms") or item.get("recur"):
        return False
    d = _to_date(item.get("date"))
    return d is not None and d < today


def due_followups(item: dict, today: date) -> list:
    iso = today.isoformat()
    return [f for f in item_followups(item) if f["date"] and f["date"] <= iso]


def is_upcoming(item: dict, kind: str, today: date) -> bool:
    """Cita con fecha que aún no ha pasado (o serie recurrente viva)."""
    d = _to_date(item.get("date"))
    if d is None:
        return False
    if item.get("recur"):
        until = _to_date(item.get("until"))
        return until is None or until >= today
    last = _to_date(item.get("end")) if kind == "ev" else None
    return (last or d) >= today


def _is_open(item: dict, kind: str) -> bool:
    if item.get("cancelled"):
        return False
    if kind in ("task", "ms") and item.get("status") in ("done", "cancelled"):
        return False
    return True


# ── Recogida ──────────────────────────────────────────────────────────────

def resolve_dirs(project: Optional[str]) -> Optional[list]:
    """Proyectos propios a recorrer. None si *project* no existe."""
    if project:
        d = _find_new_project(project)
        if not d:
            print(f"⚠️  Proyecto no encontrado: {project!r}")
            return None
        return [d]
    return [d for d in iter_project_dirs() if _is_new_project(d)]


def classify(item: dict, kind: str, today: date, full: bool) -> Optional[str]:
    """Bloque de una cita, o None si no se lista.

    *full* = modo proyecto (`organize`): añade Próximas y Sin fecha, y
    admite recordatorios. En modo día los recordatorios nunca salen.
    """
    if not _is_open(item, kind):
        return None
    if kind == "reminder" and not full:
        return None
    if occurs_on(item, kind, today):
        return HOY
    if is_overdue(item, kind, today):
        return VENCIDAS
    if due_followups(item, today):
        return DECIDIR
    if not full:
        return None
    if is_upcoming(item, kind, today):
        return PROXIMAS
    if not item.get("date") and kind in ("task", "ms"):
        return SIN_FECHA
    return None


def _time_start(item: dict) -> str:
    return (item.get("time") or "").split("-")[0]


def _sort_key(row: Row, today: date):
    it = row.item
    if row.section == HOY:
        # Como la tabla del secretario: por hora, y lo sin hora debajo.
        return (0 if it.get("time") else 1, _time_start(it), it.get("desc", ""))
    if row.section in (VENCIDAS, PROXIMAS):
        return (it.get("date") or "", _time_start(it), it.get("desc", ""))
    if row.section == DECIDIR:
        fups = due_followups(it, today)
        return (min(f["date"] for f in fups), it.get("desc", ""))
    # SIN_FECHA: hitos antes que tareas, orden del fichero.
    return (0 if row.kind == "ms" else 1,)


def collect(dirs: list, today: date, full: bool,
            focus: tuple = ()) -> dict:
    """``{bloque: [Row]}`` con los bloques en orden y filas ordenadas.

    *focus*: ``[(dir de proyecto, orbit_id)]`` del focus de hoy, en el orden
    de la hoja. Esas citas suben al bloque Focus aunque no tocaran hoy; las
    ya cerradas van a ``FOCUS_CLOSED`` (se ven, no se numeran).
    """
    out = {s: [] for s in SECTION_ORDER}
    by_id: dict = {}            # (dir, orbit_id) → (kind, project_dir, item)
    for project_dir in dirs:
        agenda = resolve_file(project_dir, "agenda")
        if not agenda.exists():
            continue
        data = _read_agenda(agenda)
        for kind, key in _SECTION_OF.items():
            for item in data.get(key) or []:
                if item.get("orbit_id"):
                    by_id[(project_dir.name, item["orbit_id"])] = (
                        kind, project_dir, item)
                section = classify(item, kind, today, full)
                steps = []
                if item.get("crono") and _is_open(item, kind):
                    steps = item_steps(project_dir, item, today)
                    # Un paso activo o vencido hace aflorar su item.
                    if steps and section is None:
                        overdue = any(st["end"] < today for st in steps)
                        section = VENCIDAS if overdue else HOY
                if section:
                    out[section].append(Row(kind, project_dir, item, section,
                                            steps))
    for section, rows in out.items():
        rows.sort(key=lambda r: _sort_key(r, today))
    if focus:
        _lift_focus(out, by_id, focus, today)
    _group_by_family(out[DECIDIR], today)
    return out


def _group_by_family(rows: list, today: date) -> None:
    """Ordena ⏩ Decidir por familia (ADR-059): las de hoy primero, luego el
    resto en el orden de ``orbit.json`` y al final «sin familia». Dentro de
    cada grupo se conserva el orden. Sin familias, no toca nada."""
    from core.families import family_of, group_order, load_families
    fams = load_families()
    if not fams or not rows:
        return
    order = group_order(today, fams)
    rank = {(f.name if f else None): i for i, f in enumerate(order)}
    ranks = {}
    for r in rows:
        f = family_of(r.project_dir, fams)
        r.group = (f"{f.label}{' · hoy' if f.is_day(today) else ''}"
                   if f else "sin familia")
        ranks[id(r)] = rank[f.name if f else None]
    rows.sort(key=lambda r: ranks[id(r)])


def _lift_focus(out: dict, by_id: dict, focus: tuple, today: date) -> None:
    """Mueve al bloque Focus las citas del focus de hoy (orden de la hoja)."""
    listed = {(r.project_dir.name, r.item.get("orbit_id")): r
              for s in SECTION_ORDER for r in out[s]}
    out[FOCUS_CLOSED] = []
    for ref in focus:
        if ref not in by_id:
            continue                # ❔ ya no existe: lo avisa el secretario
        row = listed.get(ref)
        if row is not None:
            out[row.section].remove(row)
            row.section = FOCUS
            out[FOCUS].append(row)
            continue
        kind, project_dir, item = by_id[ref]
        if not _is_open(item, kind):
            out[FOCUS_CLOSED].append(Row(kind, project_dir, item, FOCUS))
            continue
        steps = item_steps(project_dir, item, today) if item.get("crono") else []
        out[FOCUS].append(Row(kind, project_dir, item, FOCUS, steps))


def number_rows(sections: dict) -> list:
    """Filas en el orden en que se numeran (1..N)."""
    return [r for s in SECTION_ORDER for r in sections.get(s, [])]


def collect_cronos(dirs: list, today: date, full: bool) -> list:
    """Cronogramas abiertos **sin item** con sus pasos activos hoy o vencidos.

    Los cronos enlazados por una tarea / hito abierto (ADR-055) no salen
    aquí: sus pasos van sangrados bajo su item. En modo día solo entran los
    que tienen algún paso así; en modo proyecto, todos los abiertos.
    """
    from core.cronograma import (_parse_crono_file, _resolve_deadline,
                                 active_steps, linked_cronos)
    out = []
    for project_dir in dirs:
        cronos_dir = project_dir / "cronos"
        if not cronos_dir.exists():
            continue
        agenda = resolve_file(project_dir, "agenda")
        linked = linked_cronos(_read_agenda(agenda)) if agenda.exists() else set()
        for f in sorted(cronos_dir.glob("crono-*.md")):
            if f"cronos/{f.name}" in linked:
                continue
            data = _parse_crono_file(f)
            if not data["tasks"]:
                continue
            done, total, raw = active_steps(data, today)
            if done == total:
                continue
            steps = [CronoStep(s["index"], s["title"], s["start"], s["end"])
                     for s in raw]
            if not steps and not full:
                continue
            out.append(CronoView(
                project_dir, data["name"], done, total,
                _resolve_deadline(data["metadata"], project_dir, today),
                steps))
    return out


# ── Presentación ──────────────────────────────────────────────────────────

def _short(d: Optional[date], today: date) -> str:
    if d is None:
        return ""
    return d.strftime("%m-%d") if d.year == today.year else d.isoformat()


def _when(row: Row, today: date) -> str:
    """Columna de fecha/hora: solo ASCII, para que alinee."""
    it = row.item
    time = it.get("time") or ""
    if row.section == HOY or (row.section == FOCUS
                              and occurs_on(it, row.kind, today)):
        return time
    d = _short(_to_date(it.get("date")), today)
    return f"{d} {time}".strip()


def _marks(row: Row, today: date) -> str:
    it = row.item
    parts = []
    if row.kind == "ev" and it.get("end"):
        parts.append(f"→{_short(_to_date(it['end']), today)}")
    if it.get("recur"):
        parts.append("🔄")
    if is_overdue(it, row.kind, today):
        parts.append("⚠️")
    fups = sorted(item_followups(it), key=lambda f: f["date"] or "")
    if fups:
        f = fups[0]
        due = f["date"] and f["date"] <= today.isoformat()
        mark = ("❗" if f["date"] < today.isoformat() else "") if due else ""
        extra = f"(+{len(fups) - 1})" if len(fups) > 1 else ""
        parts.append(f"{mark}⏩{_short(_to_date(f['date']), today)}{extra}")
    return ("  " + " ".join(parts)) if parts else ""


def format_row(n: int, row: Row, today: date, show_project: bool,
               focus: frozenset = frozenset()) -> str:
    """*focus*: ``orbit_id`` en focus hoy → 🎯 delante del título."""
    from core.cronograma import crono_mark
    proj = f"  [{row.project_dir.name}]" if show_project else ""
    crono = crono_mark(row.project_dir, row.item)
    crono = f"  {crono}" if crono else ""
    # El correo de origen (`email --task/--ms/--ev`), clicable en terminal.
    mails = event_email_urls(row.item)
    crono += f"  [✉️]({mails[0]})" if mails else ""
    # En el bloque Focus el 🎯 sobra: ya lo dice el bloque.
    target = ("🎯 " if row.section != FOCUS
              and row.item.get("orbit_id") in focus else "")
    return (f"  {n:>3}. {KIND_EMOJI[row.kind]} {_when(row, today):<11}  "
            f"{target}{row.item.get('desc', '')}{crono}"
            f"{_marks(row, today)}{proj}")


def _closed_row(row: Row, show_project: bool) -> str:
    sym = "✅" if row.item.get("status") == "done" else "❌"
    proj = f"  [{row.project_dir.name}]" if show_project else ""
    return (f"       {sym} {KIND_EMOJI[row.kind]} "
            f"{row.item.get('desc', '')}{proj}")


def format_listing(title: str, sections: dict, today: date,
                   show_project: bool, focus: frozenset = frozenset(),
                   focus_head: str = "") -> list:
    """*focus_head*: línea de la semana bajo la cabecera del bloque Focus."""
    lines = [title, "─" * 70]
    n = 0
    closed = sections.get(FOCUS_CLOSED) or []
    for s in SECTION_ORDER:
        rows = sections.get(s) or []
        if not rows and not (s == FOCUS and closed):
            continue
        if s == FOCUS:
            done = sum(1 for r in closed if r.item.get("status") == "done")
            lines.append(f"── {SECTION_TITLE[s]} (✅ {done}/"
                         f"{len(rows) + len(closed)})")
            if focus_head:
                lines.append(f"       {focus_head}")
        else:
            lines.append(f"── {SECTION_TITLE[s]} ({len(rows)})")
        group = None
        for row in rows:
            if row.group and row.group != group:
                group = row.group
                n_group = sum(1 for r in rows if r.group == group)
                lines.append(f"     · {group} ({n_group})")
            n += 1
            lines.append(format_row(n, row, today, show_project, focus))
            for st in row.steps:
                lines.append(f"          ↳ {step_label(st, today)}")
        if s == FOCUS:
            lines.extend(_closed_row(r, show_project) for r in closed)
    if n == 0:
        lines.append("  (nada que triar)")
    return lines


def format_cronos(cronos: list, today: date, show_project: bool,
                  show_progress: bool) -> list:
    if not cronos:
        return []
    from core.cronograma import _deadline_short_str
    lines = ["── 📊 Cronogramas (solo lectura)"]
    for c in cronos:
        proj = f"  [{c.project_dir.name}]" if show_project else ""
        head = f"     📊 {c.name}  {c.done}/{c.total}"
        if show_progress:
            filled = round(c.done / c.total * 10) if c.total else 0
            head = f"     📊 {c.name}  {'█' * filled}{'░' * (10 - filled)} {c.done}/{c.total}"
        dl = _deadline_short_str(c.done, c.total, c.deadline, today)
        lines.append(head + (f" · {dl}" if dl else "") + proj)
        for st in c.steps:
            if st.end < today:
                when = f"⚠️ vencido {_short(st.end, today)}"
            else:
                when = f"hasta {_short(st.end, today)}"
            lines.append(f"          {st.index} {st.title}  ({when})")
    return lines


# ── Acciones ──────────────────────────────────────────────────────────────

def menu_for(row: Row) -> str:
    opts = ["⏰ [h]ora", "🗓️ [f]echa", "⏩ [u]fup"]
    if item_followups(row.item):
        opts.append("🧹 [c]lear-⏩")
    opts.append("🏷️ [t]ítulo")
    if row.kind in ("task", "ms"):
        opts.append("✅ do[n]e")
    opts += ["❌ [d]rop", "⏭️ [s]kip"]
    return "  " + "  ".join(opts)


def _ask_date(prompt: str, default: Optional[str] = None) -> Optional[str]:
    """Pide una fecha en lenguaje natural; devuelve ISO o None."""
    raw = _prompt(prompt)
    if not raw:
        return default
    iso = _parse_date(raw)
    if not _looks_iso(iso):
        print(f"  ⚠️  Fecha no reconocida: {raw!r}.")
        return None
    return iso


def _clear_due_followups(row: Row, today: date) -> list:
    """Al dar fecha u hora, los ⏩ vencidos quedan resueltos: se borran."""
    due = due_followups(row.item, today)
    if not due:
        return []
    agenda = resolve_file(row.project_dir, "agenda")
    data = _read_agenda(agenda)
    target = _locate_in_data(data, row.item)
    if target is None:
        return []
    removed = []
    for f in due:
        removed += drop_followup(target, f["date"])
    _write_agenda(agenda, data)
    return removed


def _report_cleared(removed: list) -> None:
    if removed:
        print(f"  ⏩ resuelto{'s' if len(removed) > 1 else ''}: "
              + ", ".join(r.split(None, 2)[1] for r in removed))


def _act_time(row: Row, today: date) -> bool:
    new_time = _prompt("    hora (HH:MM o HH:MM-HH:MM): ")
    if not new_time:
        return False
    if not _valid_time(new_time):
        print(f"  ⚠️  Hora no válida: {new_time!r}.")
        return False
    new_date = None
    if row.item.get("date") != today.isoformat():
        new_date = _ask_date("    fecha (enter = hoy): ", today.isoformat())
        if new_date is None:
            return False
    _edit_kind_date(row.kind, row.project_dir.name, row.item["desc"],
                    new_date, new_time)
    _report_cleared(_clear_due_followups(row, today))
    return True


def _act_date(row: Row, today: date) -> bool:
    new_date = _ask_date("    nueva fecha (hoy/mañana/viernes/+N/YYYY-MM-DD): ")
    if new_date is None:
        return False
    _edit_kind_date(row.kind, row.project_dir.name, row.item["desc"],
                    new_date, None)
    _report_cleared(_clear_due_followups(row, today))
    return True


def parse_fup_input(raw: str, today: date) -> Optional[tuple]:
    """``"fecha [desc]"`` → ``(iso, desc)``. Vacío = mañana. None si no vale.

    Se intenta la cadena entera como fecha (``next monday``) y, si no, el
    primer token como fecha y el resto como descripción. ``none`` →
    ``("none", None)``: la cita queda sin fecha.
    """
    if not raw:
        return (today + timedelta(days=1)).isoformat(), None
    if raw.strip().lower() == "none":
        return "none", None
    whole = _parse_date(raw)
    if _looks_iso(whole):
        return whole, None
    head, _, rest = raw.partition(" ")
    first = _parse_date(head)
    if _looks_iso(first):
        return first, (rest.strip() or None)
    return None


def _undatable(row: Row) -> bool:
    """Tareas e hitos no recurrentes: pueden quedarse sin fecha.

    Excepción (ADR-055): un item con crono conserva su fecha — es el plazo
    del cronograma; su ⏩ se añade sin tocarla.
    """
    return (row.kind in ("task", "ms") and not row.item.get("recur")
            and not row.item.get("crono"))


def _edit_kind_undate(row: Row) -> None:
    """``none``: deja la tarea / hito sin fecha, hora, ring ni ⏩ (vía runner)."""
    from core.agenda_cmds import run_task_edit, run_ms_edit
    edit = run_task_edit if row.kind == "task" else run_ms_edit
    edit(row.project_dir.name, row.item["desc"], fup="none", force=True)


def _act_fup(row: Row, today: date, raw: Optional[str] = None) -> bool:
    """⏩ sobre la cita. **No toca su fecha** (ADR-058): si la cita tiene
    día, el ⏩ se añade y la cita sigue en su día (para moverla, [f]echa).
    Si la cita salía por un ⏩ vencido, ese ⏩ se *mueve* a la nueva fecha.
    Solo ``none`` deja una tarea / hito sin fecha (y sin ⏩).

    *raw* (``day fup`` por lotes): la respuesta ya dada; si es None, se pide.
    """
    if raw is None:
        raw = _prompt("    ⏩ fecha [descripción] (enter = mañana, none = sin fecha): ")
    parsed = parse_fup_input(raw, today)
    if parsed is None:
        print(f"  ⚠️  Fecha no reconocida: {raw!r}. Usa YYYY-MM-DD, mañana, +N, none…")
        return False
    new_date, desc = parsed
    if new_date == "none":
        if not _undatable(row):
            why = ("es recurrente" if row.item.get("recur")
                   else "su fecha es el plazo de su crono" if row.item.get("crono")
                   else f"un {KIND_LABEL[row.kind]} necesita fecha")
            print(f"  ⚠️  No se puede dejar sin fecha: {why}. Usa [d]rop o [c]lear-⏩.")
            return False
        _edit_kind_undate(row)
        return True
    if new_date < today.isoformat():
        print(f"  ⚠️  {new_date} ya ha pasado; un ⏩ mira hacia delante.")
        return False
    agenda = resolve_file(row.project_dir, "agenda")
    data = _read_agenda(agenda)
    target = _locate_in_data(data, row.item)
    if target is None:
        print("  ⚠️  No encuentro la cita (¿cambió el fichero?).")
        return False
    # Los ⏩ vencidos se *mueven* (snooze); si no hay, se añade uno nuevo.
    moved = []
    for f in due_followups(target, today):
        moved += drop_followup(target, f["date"])
        desc = desc or f.get("desc")
    add_followup(target, new_date, desc)
    _write_agenda(agenda, data)
    if moved:
        olds = ", ".join(m.split(None, 2)[1] for m in moved)
        banner = f"⏩ movido {olds} → {new_date}"
    else:
        banner = f"⏩ añadido {new_date}"
    print(format_item_block(_SECTION_OF[row.kind], target,
                            banner=f"{banner} · {row.project_dir.name}"))
    return True


def _act_clear(row: Row, today: date) -> bool:
    fups = item_followups(row.item)
    if not fups:
        print("  (esta cita no tiene ⏩)")
        return False
    idx = 0
    if len(fups) > 1:
        for i, f in enumerate(fups, 1):
            extra = f" {f['desc']}" if f.get("desc") else ""
            print(f"      {i}. ⏩ {f['date']}{extra}")
        raw = _prompt("    ¿cuál borrar? (número, enter = ninguno): ")
        if not raw:
            return False
        try:
            idx = int(raw) - 1
        except ValueError:
            idx = -1
        if not 0 <= idx < len(fups):
            print(f"  ⚠️  No reconozco {raw!r}.")
            return False
    agenda = resolve_file(row.project_dir, "agenda")
    data = _read_agenda(agenda)
    target = _locate_in_data(data, row.item)
    if target is None or drop_followup_at(target, idx) is None:
        print("  ⚠️  No encuentro ese ⏩ (¿cambió el fichero?).")
        return False
    _write_agenda(agenda, data)
    print(format_item_block(_SECTION_OF[row.kind], target,
                            banner=f"⏩ borrado {fups[idx]['date']} · "
                                   f"{row.project_dir.name}"))
    return True


def _act_done(row: Row, today: date) -> bool:
    from core.agenda_cmds import run_task_done, run_ms_done
    if row.kind == "task":
        run_task_done(row.project_dir.name, row.item["desc"])
    elif row.kind == "ms":
        run_ms_done(row.project_dir.name, row.item["desc"])
    else:
        print(f"  (un {KIND_LABEL[row.kind]} no se completa; usa [d]rop.)")
        return False
    return True


def _act_drop(row: Row, today: date) -> bool:
    ans = _prompt(f"    ¿borrar {KIND_LABEL[row.kind]} "
                  f"«{row.item['desc']}»? [s/N]: ").lower()
    if ans not in ("s", "si", "sí", "y", "yes"):
        print("  (no se borra)")
        return False
    _drop_kind(row.kind, row.project_dir.name, row.item["desc"])
    return True


def _act_title(row: Row, today: date) -> bool:
    """Cambia el título (vía ``<kind> edit --text``: comprueba que no choque
    con otra cita abierta del mismo tipo). El crono enlazado se conserva."""
    from core.agenda_cmds import (run_ev_edit, run_ms_edit, run_reminder_edit,
                                  run_task_edit)
    old = row.item["desc"]
    new = _prompt(f"    nuevo título (enter = dejar «{old}»): ").strip()
    if not new or new == old:
        return False
    edit = {"task": run_task_edit, "ms": run_ms_edit, "ev": run_ev_edit,
            "reminder": run_reminder_edit}[row.kind]
    if edit(row.project_dir.name, old, new_text=new, force=True) != 0:
        return False
    row.item["desc"] = new          # la verificación busca ya el título nuevo
    return True


ACTIONS: dict = {
    "h": _act_time, "f": _act_date, "u": _act_fup, "c": _act_clear,
    "t": _act_title, "n": _act_done, "d": _act_drop,
}


# ── Verificación ──────────────────────────────────────────────────────────
#
# Tras cada acción se relee la agenda y se dice en qué estado quedó la cita,
# justo encima del prompt (el echo del runner queda arriba, tapado por la
# lista). Localiza por posición en su sección, tomada antes de actuar.

def _section_items(row: Row) -> list:
    data = _read_agenda(resolve_file(row.project_dir, "agenda"))
    return data.get(_SECTION_OF[row.kind]) or []


def _same(a: dict, b: dict) -> bool:
    oid = b.get("orbit_id")
    return a.get("orbit_id") == oid if oid else a.get("desc") == b.get("desc")


def locate_index(row: Row) -> Optional[int]:
    items = _section_items(row)
    for i, it in enumerate(items):
        if it == row.item:
            return i
    for i, it in enumerate(items):
        if _same(it, row.item):
            return i
    return None


def describe_after(row: Row, idx: Optional[int], action: str) -> str:
    """Una línea con el estado real de la cita tras *action*."""
    e = _KIND_ENDING[row.kind]
    head = (f"{KIND_EMOJI[row.kind]} «{row.item.get('desc', '')}» "
            f"· {row.project_dir.name}")
    items = _section_items(row)
    it = items[idx] if idx is not None and idx < len(items) else None
    if it is None or not _same(it, row.item):
        return f"✓ {head} → eliminad{e} de la agenda"
    if it.get("status") == "cancelled" or it.get("cancelled"):
        return f"✓ {head} → cancelad{e}"
    if it.get("status") == "done":
        return f"✓ {head} → completad{e}"
    when = " ".join(x for x in (it.get("date"), it.get("time")) if x)
    state = when or "sin fecha"
    fups = ", ".join(f["date"] for f in item_followups(it) if f["date"])
    if fups:
        state += f" · ⏩ {fups}"
    if action in ("d", "n") and it.get("date") == row.item.get("date"):
        verb = "cancelad" if action == "d" else "completad"
        return f"⚠️  {head} NO se ha {verb}o: sigue abiert{e} ({state})"
    return f"✓ {head} → {state}"


# ── day fup por lotes ─────────────────────────────────────────────────────
#
# Gramática (ADR-056, ampliada en ADR-060): un entero solo es SIEMPRE un
# índice; ``1-5`` es un rango (orbit no acepta ``MM-DD`` como fecha, así que
# no choca); lo demás, la respuesta.
#   3 5 7 viernes [desc]   → la misma fecha a varios
#   1-5 fam                → el próximo día de la familia de cada cita
#   3:viernes 5:+7         → parejas (respuesta de una palabra)
#   3   /   3 5            → pide la respuesta (una para todos)
#   3 5 none · 3 clean     → sin fecha · quitar los ⏩ vencidos
#   3 plan [fecha]         → planificar: la tarea / hito recibe esa fecha
#                            (sin fecha = hoy) y sus ⏩ vencidos se borran
#
# La fecha mueve **lo que hace aflorar la cita** (ADR-060): una cita con
# fecha vencida (⚠️) cambia de fecha (y sus ⏩ vencidos se borran); el resto
# recibe el ⏩ (la cita conserva su día, ADR-058). ``plan`` fuerza la fecha
# aunque la cita aflore por un ⏩: «lo hago hoy / mañana».

_INDEX = re.compile(r"^\d+$")
_RANGE = re.compile(r"^(\d+)-(\d+)$")
_PAIR = re.compile(r"^(\d+):(\S+)$")
_KEYWORDS = ("fam", "clean", "none", "plan")


def parse_fup_batch(raw: str, n_rows: int, today: date):
    """``[(índices, respuesta | None)]`` o un ``str`` con el error.

    *respuesta* es lo que se pasará a ``_plan``; None = hay que pedirla.
    """
    groups, pending, rest = [], [], []
    for tok in raw.split():
        if rest and pending and _is_index_token(tok) and _answer_complete(rest, today):
            # «1-3 fam 5 clean»: el número cierra la respuesta ya completa
            # y abre un grupo nuevo (antes se colaba como descripción).
            groups.append((pending, " ".join(rest)))
            pending, rest = [], []
        if rest:
            rest.append(tok)
        elif _INDEX.match(tok):
            pending.append(int(tok))
        elif _RANGE.match(tok):
            a, b = map(int, _RANGE.match(tok).groups())
            if a > b:
                return f"rango al revés: {tok}"
            pending.extend(range(a, b + 1))
        elif _PAIR.match(tok):
            m = _PAIR.match(tok)
            groups.append(([int(m.group(1))], m.group(2)))
        else:
            rest.append(tok)
    if pending:
        groups.append((pending, " ".join(rest) or None))
    elif rest:
        return f"falta el número de la cita antes de {' '.join(rest)!r}"
    if not groups:
        return "nada que hacer"
    seen = set()
    for idxs, answer in groups:
        for i in idxs:
            if not 1 <= i <= n_rows:
                return f"no hay cita {i}"
            if i in seen:
                return f"la cita {i} sale dos veces"
            seen.add(i)
        if answer is not None:
            err = _check_fup_answer(answer, today)
            if err:
                return err
    return groups


def _is_index_token(tok: str) -> bool:
    return bool(_INDEX.match(tok) or _RANGE.match(tok) or _PAIR.match(tok))


def _answer_complete(words: list, today: date) -> bool:
    """¿*words* ya es una respuesta válida por sí sola? (``fam``, ``clean``,
    ``plan [fecha]``, ``viernes``…). Así ``en 3 días`` no se corta en el 3."""
    head, rest = words[0].lower(), " ".join(words[1:])
    if head in ("fam", "clean", "none"):
        return True
    if head == "plan":
        return not rest or _looks_iso(_parse_date(rest))
    return parse_fup_input(" ".join(words), today) is not None


def _check_fup_answer(answer: str, today: date) -> Optional[str]:
    word, _, rest = answer.strip().partition(" ")
    if word.lower() in ("clean", "none") and rest.strip():
        return f"«{word}» no lleva nada detrás: sobra {rest.strip()!r}"
    if word.lower() in _KEYWORDS:
        return None
    parsed = parse_fup_input(answer, today)
    if parsed is None:
        return f"fecha no reconocida: {answer!r}"
    if parsed[0] != "none" and parsed[0] < today.isoformat():
        return f"{parsed[0]} ya ha pasado; un ⏩ mira hacia delante"
    return None


def _fam_iso(row: Row, today: date) -> str:
    from core.families import fam_date
    return fam_date(row.project_dir, today).isoformat()


def _plan(row: Row, answer: str, today: date):
    """``(op, iso, desc)`` para *row* — op: fup · date · none · clean — o un
    ``str`` con el motivo por el que no vale."""
    word, _, rest = answer.strip().partition(" ")
    w = word.lower()
    if w == "clean":
        if not due_followups(row.item, today):
            return "no tiene ⏩ vencidos que quitar"
        return ("clean", None, None)
    if w == "none":
        if not _undatable(row):
            why = ("es recurrente" if row.item.get("recur")
                   else "su fecha es el plazo de su crono" if row.item.get("crono")
                   else f"un {KIND_LABEL[row.kind]} necesita fecha")
            return f"no se puede dejar sin fecha: {why}"
        return ("none", None, None)
    if w == "plan":
        if row.kind not in ("task", "ms"):
            return (f"un {KIND_LABEL[row.kind]} no se planifica "
                    "(es la fecha de la cita); usa una fecha para el ⏩")
        if row.item.get("recur"):
            return "es recurrente"
        if row.item.get("crono"):
            return "su fecha es el plazo de su crono"
        iso = today.isoformat()
        if rest.strip():
            iso = _parse_date(rest.strip())
            if not _looks_iso(iso):
                return f"fecha no reconocida: {rest.strip()!r}"
        if iso < today.isoformat():
            return f"{iso} ya ha pasado"
        return ("date", iso, None)
    if w == "fam":
        iso, desc = _fam_iso(row, today), (rest.strip() or None)
    else:
        parsed = parse_fup_input(answer, today)
        if parsed is None:
            return f"fecha no reconocida: {answer!r}"
        iso, desc = parsed
    if iso < today.isoformat():
        return f"{iso} ya ha pasado"
    if is_overdue(row.item, row.kind, today):
        return ("date", iso, None)
    return ("fup", iso, desc)


def _op_label(op: str, iso: Optional[str], desc: Optional[str] = None) -> str:
    if op == "none":
        return "🗂️ sin fecha"
    if op == "clean":
        return "🧹 quitar ⏩"
    if op == "hand":
        return "✋ a mano"
    d = date.fromisoformat(iso)
    when = f"{_DAY_NAMES[d.weekday()][:3]} {iso}"
    out = f"📅 fecha {when}" if op == "date" else f"⏩ {when}"
    return out + (f" «{desc}»" if desc else "")


def _apply_op(row: Row, op: str, iso: Optional[str], desc: Optional[str],
              today: date) -> bool:
    if op == "fup":
        return _act_fup(row, today, f"{iso} {desc}" if desc else iso)
    if op == "none":
        return _act_fup(row, today, "none")
    if op == "date":
        _edit_kind_date(row.kind, row.project_dir.name, row.item["desc"],
                        iso, None)
        _clear_due_followups(row, today)
        return True
    if op == "clean":
        return bool(_clear_due_followups(row, today))
    return False


def _apply_plan(plan: list, today: date) -> list:
    """Aplica ``[(i, row, op, iso, desc)]``; devuelve las líneas de verificación."""
    out = []
    for i, row, op, iso, desc in plan:
        pos = locate_index(row)
        buf = io.StringIO()
        try:
            with redirect_stdout(buf):
                done = _apply_op(row, op, iso, desc, today)
        except Exception as exc:
            done = False
            buf.write(f"  ⚠️  Error: {exc}\n")
        if done:
            out.append(describe_after(row, pos, "u"))
        else:
            # El runner explica por qué no; solo se enseña si falla.
            out.append(f"⚠️  {i}. «{row.item.get('desc', '')}»: "
                       + (buf.getvalue().strip().splitlines() or ["sin cambios"])[-1].strip())
    return out


def _run_fup_batch(sel: str, rows: list, today: date,
                   show_project: bool = False) -> list:
    """Aplica un lote; devuelve las líneas de verificación."""
    groups = parse_fup_batch(sel, len(rows), today)
    if isinstance(groups, str):
        print(f"  ⚠️  {groups}.")
        return []
    single = len(groups) == 1 and len(groups[0][0]) == 1
    if single:
        print()
        print(format_row(groups[0][0][0], rows[groups[0][0][0] - 1], today,
                         show_project).strip())
    resolved = []
    for idxs, answer in groups:
        if answer is None:
            answer = _prompt(f"    para {' '.join(map(str, idxs))} — fecha "
                             "[descripción] · plan [fecha] · fam · none · clean (enter = mañana): ")
            err = _check_fup_answer(answer, today) if answer else None
            if err:
                print(f"  ⚠️  {err}.")
                return []
        resolved += [(i, answer) for i in idxs]
    plan, errors = [], []
    for i, answer in resolved:
        row = rows[i - 1]
        got = _plan(row, answer, today)
        if isinstance(got, str):
            errors.append(f"  ⚠️  {i}. «{row.item.get('desc', '')}»: {got}.")
        else:
            plan.append((i, row) + got)
    if errors:
        print("\n".join(errors))
        print("  (no se aplica nada)")
        return []
    if not single:
        print()
        for i, row, op, iso, desc in plan:
            print(f"  {i:>3}. {KIND_EMOJI[row.kind]} «{row.item.get('desc', '')}»"
                  f" → {_op_label(op, iso, desc)}")
        ok = _prompt(f"  ¿aplicar {len(plan)}? [S/n]: ").lower()
        if ok not in ("", "s", "si", "sí", "y", "yes"):
            print("  (no se aplica nada)")
            return []
    return _apply_plan(plan, today)


# ── Propuesta por familia (ADR-060) ────────────────────────────────────────

def _age(iso: str, today: date) -> int:
    return (today - date.fromisoformat(iso)).days


def propose(rows: list, today: date, stale: Optional[int] = None) -> list:
    """``[(i, row, op, iso, None)]`` para las filas ⚠️ y ⏩ de *rows*.

    - ⏩ vencido < *stale* días → ⏩ al próximo día de la familia; ≥ *stale*:
      tarea / hito → none, evento / recordatorio / recurrente → quitar ⏩,
      con crono → a mano.
    - Fecha vencida: tarea < *stale* → se mueve la fecha al día de la
      familia; ≥ *stale* → none; hitos y citas con crono → a mano.
    """
    from core.families import stale_days
    stale = stale_days() if stale is None else stale
    out = []
    for i, row in enumerate(rows, 1):
        if row.section not in (VENCIDAS, DECIDIR):
            continue
        it = row.item
        if is_overdue(it, row.kind, today):
            if row.kind == "ms" or it.get("crono"):
                out.append((i, row, "hand", None, None))
            elif _age(it["date"], today) < stale:
                out.append((i, row, "date", _fam_iso(row, today), None))
            else:
                out.append((i, row, "none", None, None))
            continue
        due = due_followups(it, today)
        if not due:                   # aflora por un paso de crono vencido
            out.append((i, row, "hand", None, None))
            continue
        if _age(min(f["date"] for f in due), today) < stale:
            out.append((i, row, "fup", _fam_iso(row, today), None))
        elif it.get("crono"):
            out.append((i, row, "hand", None, None))
        elif row.kind in ("ev", "reminder") or it.get("recur"):
            out.append((i, row, "clean", None, None))
        else:
            out.append((i, row, "none", None, None))
    return out


def format_proposal(plan: list, stale: int) -> list:
    """Líneas de la propuesta, agrupadas por acción y destino."""
    groups: dict = {}
    for i, _row, op, iso, _desc in plan:
        groups.setdefault((op, iso), []).append(i)
    order = {"fup": 0, "date": 1, "none": 2, "clean": 3, "hand": 4}
    lines = [f"Propuesta ({stale} días o más → sin fecha · quitar ⏩ · a mano):"]
    for (op, iso), idxs in sorted(groups.items(),
                                  key=lambda kv: (order[kv[0][0]], kv[0][1] or "")):
        lines.append(f"  → {_op_label(op, iso):<26} {' '.join(map(str, idxs))}")
    return lines


def _run_proposal(rows: list, today: date) -> Optional[list]:
    """Enseña la propuesta y la aplica si se acepta. None = no había nada que
    proponer o se rechazó; si no, las líneas de verificación."""
    from core.families import stale_days
    stale = stale_days()
    plan = propose(rows, today, stale)
    if not plan:
        return None
    for line in format_proposal(plan, stale):
        print(line)
    todo = [p for p in plan if p[2] != "hand"]
    if not todo:
        print("  (nada que aplicar: lo que queda es a mano)")
        return None
    ok = _prompt(f"¿Aceptar ({len(todo)})? [S/n]: ").lower()
    if ok not in ("", "s", "si", "sí", "y", "yes"):
        print("  (no se aplica nada; elige por lotes: 1-5 fam · 3 5 none · 7 clean)")
        return None
    return _apply_plan(todo, today)


def _load_calendar(dirs: list, today: date, n_today: int) -> list:
    from core import loadcal
    weeks = loadcal.weeks_from(today)
    loads = loadcal.day_loads(dirs, today, [d for w in weeks for d in w],
                              today_count=n_today)
    return loadcal.render(loads, today, weeks, counts=loadcal.show_counts(),
                          ansi=sys.stdout.isatty())


# ── Bucle ─────────────────────────────────────────────────────────────────

def _refresh(applied: int) -> None:
    if not applied:
        return
    plural = "s" if applied != 1 else ""
    print(f"✓ {applied} cambio{plural} aplicado{plural}.")
    try:
        import threading
        from orbit import _run_full_refresh_coalesced
        threading.Thread(target=_run_full_refresh_coalesced,
                         daemon=True).start()
    except Exception:
        pass    # refrescar derivados es best-effort


def _focus_ids(today: date) -> frozenset:
    """Ids en focus hoy (🎯); best-effort: un fallo no rompe el triaje."""
    try:
        from core.focus.show import focus_ids_today
        return focus_ids_today(today)
    except Exception:
        return frozenset()


def _focus_day(today: date) -> tuple:
    """``(línea de la semana, [(proyecto, orbit_id)])`` del focus de hoy;
    best-effort como :func:`_focus_ids`."""
    try:
        from core.focus.show import focus_day_refs
        return focus_day_refs(today)
    except Exception:
        return "", []


def run_loop(title: str, dirs: list, full: bool, show_project: bool,
             today_fn: Callable[[], date] = date.today,
             fup_only: bool = False, propose_first: bool = False) -> int:
    """*fup_only* (``day fup``): sin menú; calendario de carga y ⏩ por
    lotes (``3 5 viernes``, ``1-5 fam``…). En modo día (no *full*) el focus
    de hoy va arriba y se numera primero. *propose_first* (``day @hk``):
    antes del primer prompt, la propuesta por familia (ADR-060)."""
    applied = 0
    last = None             # verificación de la última acción
    while True:
        today = today_fn()
        focus_head, refs = ("", []) if full else _focus_day(today)
        sections = collect(dirs, today, full, focus=tuple(refs))
        rows = number_rows(sections)
        focus = _focus_ids(today)
        print()
        for line in format_listing(title, sections, today, show_project,
                                   focus, focus_head):
            print(line)
        for line in format_cronos(collect_cronos(dirs, today, full), today,
                                  show_project, show_progress=full):
            print(line)
        if fup_only and rows:
            for line in _load_calendar(dirs, today, len(rows)):
                print(line)
        print("─" * 70)
        if last:
            print(last)
            last = None
        if not rows:
            _refresh(applied)
            return 0
        if propose_first:
            propose_first = False
            done = _run_proposal(rows, today)
            if done is not None:
                applied += sum(1 for d in done if d.startswith("✓"))
                last = "\n".join(done) or None
                continue

        hint = ("#? (3 5 viernes · 3 plan [mañana] · 1-5 fam · 3 none · 3 clean · q=salir) > " if fup_only
                else "#? (número, q=salir) > ")
        sel = _prompt(hint)
        if not sel or sel.lower() in ("q", "quit", "exit"):
            _refresh(applied)
            return 0
        if fup_only:
            done = _run_fup_batch(sel, rows, today, show_project)
            applied += sum(1 for d in done if d.startswith("✓"))
            last = "\n".join(done) or None
            continue
        try:
            idx = int(sel)
        except ValueError:
            print(f"  ⚠️  No reconozco {sel!r}.")
            continue
        if not 1 <= idx <= len(rows):
            print(f"  ⚠️  No hay cita {idx}.")
            continue

        row = rows[idx - 1]
        print()
        print(format_row(idx, row, today, show_project, focus).strip())
        print(menu_for(row))
        action = _prompt("  ?> ").lower()
        if action == "q":
            _refresh(applied)
            return 0
        fn = ACTIONS.get(action)
        if fn is None:
            continue            # s / enter / desconocida → vuelve a la lista
        pos = locate_index(row)
        try:
            if fn(row, today):
                applied += 1
                last = describe_after(row, pos, action)
        except Exception as exc:
            print(f"  ⚠️  Error: {exc}")


# ── Entradas ──────────────────────────────────────────────────────────────

def _day_label(today: date) -> str:
    return f"{today.isoformat()} ({_DAY_NAMES[today.weekday()]})"


def run_day(project: Optional[str] = None, fup_only: bool = False) -> int:
    """`day [fup] [proyecto]` — triaje de lo de hoy.

    Con *fup_only* la lista es la misma, pero elegir un número pide
    directamente la fecha del ⏩ (sin menú).
    """
    dirs = resolve_dirs(project)
    if dirs is None:
        return 1
    today = date.today()
    scope = dirs[0].name if project else "workspace"
    head = "Día · ⏩ fup" if fup_only else "Día"
    title = f"{head} — {_day_label(today)} · {scope}"
    if not project:
        from core.families import families_on
        fams = families_on(today)
        if fams:
            title += ("\n💡 Hoy es día de " + " · ".join(f.label for f in fams)
                      + " → day " + " ".join("@" + f.name for f in fams))
    return run_loop(title, dirs, full=False, show_project=not project,
                    fup_only=fup_only)


def _family_scope(tokens: list):
    """``(dirs, etiqueta)`` o None (con el error impreso)."""
    from core.families import scope_dirs
    try:
        return scope_dirs(tokens, resolve_dirs(None))
    except ValueError as exc:
        print(f"⚠️  {exc}")
        return None


def run_day_families(tokens: list, fup_only: bool = False) -> int:
    """`day @hk [@next…]` / `day @all` — propuesta por familia y, después,
    lotes (ADR-060). `day fup @hk`: los lotes, sin propuesta."""
    scope = _family_scope(tokens)
    if scope is None:
        return 1
    dirs, label = scope
    today = date.today()
    head = "Día · ⏩ fup" if fup_only else "Triaje"
    return run_loop(f"{head} — {label} · {_day_label(today)}", dirs,
                    full=False, show_project=True, fup_only=True,
                    propose_first=not fup_only)


def run_organize_families(tokens: list) -> int:
    """`organize @hk [@next…]` — todo lo pendiente de la familia, incluido
    lo sin fecha (la revisión semanal, ADR-060)."""
    scope = _family_scope(tokens)
    if scope is None:
        return 1
    dirs, label = scope
    today = date.today()
    return run_loop(f"Organizar — {label} · {_day_label(today)}", dirs,
                    full=True, show_project=True)


def run_organize_project(project: str) -> int:
    """`organize <proyecto>` — triaje de todo lo pendiente del proyecto."""
    dirs = resolve_dirs(project)
    if dirs is None:
        return 1
    today = date.today()
    return run_loop(f"Organizar — {dirs[0].name} · {_day_label(today)}",
                    dirs, full=True, show_project=False)
