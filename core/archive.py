"""archive.py — archive old logbook entries, done tasks/milestones, past events, stale notes.

  orbit archive [<project>] [--months N] [--dry-run] [--force]
  orbit archive [<project>] --agenda     # only done tasks/milestones + past events
  orbit archive [<project>] --logbook    # only old logbook entries
  orbit archive [<project>] --notes      # only stale notes

Without flags: archives all categories, asking confirmation for each.
With --force: skips all confirmations.

Data is always recoverable via git log / tag del día.
"""

import re
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

from core.project import _find_new_project, _is_new_project
from core.config import iter_project_dirs
from core.log import find_logbook_file, resolve_file


_DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\s")


# ── Confirmation helper ─────────────────────────────────────────────────────

def _confirm(prompt: str, force: bool, default: bool = True) -> bool:
    """Ask user for confirmation. Returns True if accepted.

    *default* is what Enter means ([S/n] vs [s/N]).
    """
    if force:
        return True
    if not sys.stdin.isatty():
        return False
    try:
        ans = input(prompt).strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    if not ans:
        return default
    return ans in ("s", "si", "sí", "y", "yes")


# ── Ledger: el rastro de los movimientos no se archiva ──────────────────────

def _is_ledger_trail(line: str) -> bool:
    """`fecha 💶 título · ledger N #tipo`: el rastro de un movimiento del libro
    (ADR-054). El corte no se lo lleva: `ledger check` lo echaría en falta."""
    from core.ledger_book import _TRAIL_RE
    return bool(_TRAIL_RE.search(line))


# ── Counting helpers (dry-run / preview) ─────────────────────────────────────

def _count_old_logbook(project_dir: Path, cutoff: date) -> int:
    """Count logbook entries older than cutoff."""
    logbook = find_logbook_file(project_dir)
    if not logbook or not logbook.exists():
        return 0
    count = 0
    for line in logbook.read_text().splitlines():
        if line.startswith("  "):
            continue
        m = _DATE_RE.match(line.strip())
        if m and not _is_ledger_trail(line):
            try:
                if date.fromisoformat(m.group(1)) < cutoff:
                    count += 1
            except ValueError:
                pass
    return count


def _agenda_candidates(project_dir: Path, cutoff: date) -> tuple:
    """Lo que el archivado borraría de la agenda: ``(done_items, events)``.

    ``done_items`` son pares ``(emoji, item)`` de tareas e hitos cerrados.
    """
    from core.agenda_cmds import _read_agenda
    agenda_path = resolve_file(project_dir, "agenda")
    if not agenda_path.exists():
        return [], []

    data = _read_agenda(agenda_path)
    done = [(emoji, item)
            for emoji, key in (("✏️", "tasks"), ("🏁", "milestones"))
            for item in data[key]
            if item["status"] in ("done", "cancelled")
            and _item_before(item, cutoff)]
    events = [ev for ev in data["events"] if _event_last_day(ev) < cutoff]
    return done, events


def _count_done_agenda(project_dir: Path, cutoff: date) -> tuple:
    """Count done/cancelled tasks+milestones and past events. Returns (n_done, n_events)."""
    done, events = _agenda_candidates(project_dir, cutoff)
    return len(done), len(events)


def _format_candidates(done: list, events: list) -> list:
    """Una línea por cita que se borraría, para verla antes de confirmar."""
    lines = []
    for emoji, it in done:
        mark = "[x]" if it["status"] == "done" else "[-]"
        when = it.get("date") or "sin fecha"
        lines.append(f"        {emoji} {mark} {when:<10}  {it.get('desc', '')}")
    for ev in events:
        when = ev.get("date") or "?"
        extra = ""
        if ev.get("recur"):
            extra = f"  (🔄 {ev['recur']} hasta {ev.get('until')})"
        elif ev.get("end"):
            extra = f"  (→ {ev['end']})"
        lines.append(f"        📅     {when:<10}  {ev.get('desc', '')}{extra}")
    return lines


def _item_before(item: dict, cutoff: date) -> bool:
    """Check if a task/milestone date is before cutoff."""
    d = item.get("date")
    if not d:
        return True  # no date = old enough
    try:
        return date.fromisoformat(d) < cutoff
    except ValueError:
        return False


# ── Cleaning functions ───────────────────────────────────────────────────────

def _clean_logbook(project_dir: Path, cutoff: date) -> int:
    """Remove logbook entries older than cutoff. Returns count removed."""
    logbook = find_logbook_file(project_dir)
    if not logbook or not logbook.exists():
        return 0

    lines = logbook.read_text().splitlines()
    keep = []
    removed = 0
    removing = False

    for line in lines:
        if line.startswith("  ") and line.strip():
            if removing:
                continue
            keep.append(line)
            continue

        removing = False
        m = _DATE_RE.match(line.strip())
        if m and not _is_ledger_trail(line):
            try:
                d = date.fromisoformat(m.group(1))
                if d < cutoff:
                    removed += 1
                    removing = True
                    continue
            except ValueError:
                pass
        keep.append(line)

    if removed:
        from core.undo import save_snapshot
        save_snapshot(logbook)
        logbook.write_text("\n".join(keep) + "\n")

    return removed


def _clean_done_items(project_dir: Path, cutoff: date) -> int:
    """Remove done/cancelled tasks and milestones older than cutoff. Returns count."""
    from core.agenda_cmds import _read_agenda, _write_agenda

    agenda_path = resolve_file(project_dir, "agenda")
    if not agenda_path.exists():
        return 0

    data = _read_agenda(agenda_path)
    removed = 0

    for section in ("tasks", "milestones"):
        original = len(data[section])
        data[section] = [
            item for item in data[section]
            if not (item["status"] in ("done", "cancelled") and _item_before(item, cutoff))
        ]
        removed += original - len(data[section])

    if removed:
        _write_agenda(agenda_path, data)

    return removed


def _clean_events(project_dir: Path, cutoff: date) -> int:
    """Remove events older than cutoff from agenda.md. Returns count removed."""
    from core.agenda_cmds import _read_agenda, _write_agenda

    agenda_path = resolve_file(project_dir, "agenda")
    if not agenda_path.exists():
        return 0

    data = _read_agenda(agenda_path)
    original = len(data["events"])
    data["events"] = [
        ev for ev in data["events"]
        if _event_last_day(ev) >= cutoff
    ]
    removed = original - len(data["events"])

    if removed:
        _write_agenda(agenda_path, data)

    return removed


def _event_date(ev: dict) -> date:
    """Extract the event date, returning date.min on parse failure."""
    try:
        return date.fromisoformat(ev.get("date", ""))
    except ValueError:
        return date.min


def _event_last_day(ev: dict) -> date:
    """Último día en que el evento existe; se archiva si cae antes del corte.

    * Serie recurrente: su ``until``. Sin ``until`` la serie no acaba nunca
      (``date.max``): se archiva la serie terminada, jamás una viva.
    * Evento de varios días: su ``end`` (no el inicio).
    * Evento simple: su fecha.

    Las ocurrencias pasadas de una serie no están escritas (se calculan);
    las que sí lo están son ocurrencias editadas, eventos simples.
    """
    if ev.get("recur"):
        try:
            return date.fromisoformat(ev.get("until") or "")
        except ValueError:
            return date.max
    try:
        return date.fromisoformat(ev.get("end") or "")
    except ValueError:
        return _event_date(ev)


# ── Stale notes ──────────────────────────────────────────────────────────────

def _find_stale_notes(project_dir: Path, cutoff: date) -> list:
    """Return list of note paths in notes/ not modified since cutoff."""
    notes_dir = project_dir / "notes"
    if not notes_dir.exists():
        return []

    stale = []
    cutoff_ts = cutoff.toordinal()
    for f in sorted(notes_dir.iterdir()):
        if not f.is_file() or not f.suffix == ".md":
            continue
        mtime = date.fromtimestamp(f.stat().st_mtime)
        if mtime.toordinal() < cutoff_ts:
            stale.append(f)
    return stale


def _delete_notes(stale: list) -> int:
    """Delete stale notes. Returns count deleted."""
    from core.undo import save_snapshot
    for f in stale:
        save_snapshot(f)
        f.unlink()
    return len(stale)


# ── Main command ─────────────────────────────────────────────────────────────

def run_archive(project: Optional[str] = None, months: int = 6,
              dry_run: bool = False, force: bool = False,
              do_agenda: bool = False, do_logbook: bool = False,
              do_notes: bool = False) -> int:
    """Archive old entries from a project (or all projects).

    Without flags: archives all, asking for each category.
    With --agenda/--logbook/--notes: only those categories.
    With --force: no confirmations.
    """
    # No flags → all
    do_all = not (do_agenda or do_logbook or do_notes)

    cutoff = date.today() - timedelta(days=months * 30)
    label = f"{months} meses" if months else "hasta hoy"

    if project:
        project_dir = _find_new_project(project)
        if project_dir is None:
            return 1
        dirs = [project_dir]
    else:
        dirs = [d for d in iter_project_dirs() if _is_new_project(d)]
        if not dirs:
            print("No hay proyectos.")
            return 0

    prefix = "(dry-run) " if dry_run else ""
    print(f"\n  {prefix}Archivado anterior a {cutoff.isoformat()} ({label}):\n")

    total_agenda = total_logbook = total_notes = 0

    for d in dirs:
        # Count what's available
        n_done, n_ev = (0, 0)
        n_log = 0
        stale = []

        done_items, past_events = [], []
        if do_all or do_agenda:
            done_items, past_events = _agenda_candidates(d, cutoff)
            n_done, n_ev = len(done_items), len(past_events)
        if do_all or do_logbook:
            n_log = _count_old_logbook(d, cutoff)
        if do_all or do_notes:
            stale = _find_stale_notes(d, cutoff)

        n_agenda = n_done + n_ev
        if not (n_agenda or n_log or stale):
            continue

        print(f"  [{d.name}]")

        # Agenda (done tasks/milestones + past events)
        if n_agenda and (do_all or do_agenda):
            parts = []
            if n_done:
                parts.append(f"{n_done} tarea{'s' if n_done != 1 else ''}/hito{'s' if n_done != 1 else ''} completado{'s' if n_done != 1 else ''}")
            if n_ev:
                parts.append(f"{n_ev} evento{'s' if n_ev != 1 else ''} pasado{'s' if n_ev != 1 else ''}")
            detail = " + ".join(parts)

            print(f"    📋 {detail}:")
            for line in _format_candidates(done_items, past_events):
                print(line)
            if dry_run:
                pass
            elif _confirm("    ¿Eliminar estas citas? [s/N]: ", force,
                          default=False):
                if n_done:
                    total_agenda += _clean_done_items(d, cutoff)
                if n_ev:
                    total_agenda += _clean_events(d, cutoff)
            else:
                print(f"    📋 omitido")

        # Logbook
        if n_log and (do_all or do_logbook):
            label_log = f"{n_log} entrada{'s' if n_log != 1 else ''} de logbook"
            if dry_run:
                print(f"    🗒️  {label_log}")
            elif _confirm(f"    🗒️  {label_log} — ¿Eliminar? [S/n]: ", force):
                total_logbook += _clean_logbook(d, cutoff)
            else:
                print(f"    🗒️  omitido")

        # Notes
        if stale and (do_all or do_notes):
            n = len(stale)
            label_notes = f"{n} nota{'s' if n != 1 else ''} obsoleta{'s' if n != 1 else ''}"
            if dry_run:
                print(f"    📝 {label_notes}")
                for f in stale:
                    mtime = date.fromtimestamp(f.stat().st_mtime)
                    print(f"        {f.name}  ({mtime.isoformat()})")
            elif _confirm(f"    📝 {label_notes} — ¿Eliminar? [S/n]: ", force):
                total_notes += _delete_notes(stale)
            else:
                print(f"    📝 omitido")

        print()

    total = total_agenda + total_logbook + total_notes
    if total == 0 and not dry_run:
        print("  ✓ Nada que archivar.")
    elif total and not dry_run:
        parts = []
        if total_agenda:
            parts.append(f"{total_agenda} de agenda")
        if total_logbook:
            parts.append(f"{total_logbook} de logbook")
        if total_notes:
            parts.append(f"{total_notes} notas")
        print(f"  ✓ Archivados: {', '.join(parts)}")
        print(f"  (recuperable con: git log -p -- <fichero>)")

    return 0
