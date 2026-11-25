"""views/secretary/agenda.py — agenda diaria + próxima como hot único.

Hot del workspace: el viewer que se regenera tras cualquier mutación de cita
(via `_run_full_refresh_coalesced` en F2). Absorbe lo que antes vivía en
panel.md / today.md / agenda-today.md / agenda-next.md / decisions-next.md.

Layout:

    # 🚀 Agenda — <space>               ← icono y nombre del workspace

    > 🗓 Hoy: 📅N eventos · ✅N tareas · ⚠️N vencidas · ⏩N por triar
    > 🏁 Próximos 30 días: N hitos   ← solo si N>0

    ## 🎯 Focus                       ← solo si hay hoja focus esta semana
    (views/secretary/focus.py)

    ## 📅 Hoy — martes 19/05
    | tabla mezclando citas + vencidas (⚠️) + por-triar (⏩) |

    ## 📅 Próximos días
    ### 2026-05-20 · miércoles
    | tabla con citas + ⏩ followups de ese día |
    ...

Reglas (decisiones en [[project-orbit-dashboard-refactor]]):

- Counter telegráfico **adaptativo**: cada categoría aparece sólo si N>0.
  Línea de hitos desaparece entera si N=0.
- Reminders **excluidos del counter** (ambient).
- Hitos cuenta ventana 30 días; Próximos días = 7 días fijos.
- Vencidas (tasks planned con date<today no done, no recurrentes) se
  arrastran a la tabla de Hoy con marker ⚠️, cap 10 → fila resumen.
- Por triar = citas con followup `⏩` (F5 retiró el eje `ff`):
  - ⏩ <= today → fila ⏩ en tabla de Hoy.
  - today < ⏩ <= today+7 → fila ⏩ inline en tabla del día.
- Link al proyecto: `<project>-agenda.md` (cambia a `<project>.md` en F4).
"""

from datetime import date as _date, timedelta
from pathlib import Path

from views import autogen_banner
from views.secretary._agenda_table import (
    DEFAULT_MIN, KIND_EMOJI, TABLE_HEADER,
    _desc_with_event_indicators, bell_cell, collect_items_by_day, crono_link_md,
    detect_overlaps, overlap_char, proj_link_md, start_min, time_pair,
)


_WEEKDAYS_ES = ["lunes", "martes", "miércoles", "jueves", "viernes",
                "sábado", "domingo"]

NEXT_DAYS_WINDOW = 7
MILESTONES_WINDOW = 30
OVERDUE_CAP = 10


def _short_date_es(d) -> str:
    return f"{_WEEKDAYS_ES[d.weekday()]} {d.day:02d}/{d.month:02d}"


def _iter_local_projects():
    """Yield local project dirs (sin federados) que sean nuevos."""
    from core.config import iter_federated_project_dirs
    from core.project import _is_new_project
    for p in iter_federated_project_dirs(include_federated=False):
        if _is_new_project(p):
            yield p


def _read_agenda_safe(project_dir):
    """Read agenda.md or return None if missing."""
    from core.agenda.io import _read_agenda
    from core.log import resolve_file
    agenda_path = resolve_file(project_dir, "agenda")
    if not agenda_path or not agenda_path.exists():
        return None
    return _read_agenda(agenda_path)


def _collect_overdue(today):
    """Returns [(project_dir, task)] de pending tasks con date<today, no recurrentes.

    Locales sólo (las federadas son read-only, no actuables desde aquí).
    Ordenadas por fecha asc (más antiguas primero → más urgentes).
    """
    today_iso = today.isoformat()
    out = []
    for project_dir in _iter_local_projects():
        data = _read_agenda_safe(project_dir)
        if data is None:
            continue
        for t in data.get("tasks", []):
            if t.get("status") != "pending":
                continue
            if t.get("recur"):
                continue
            d = t.get("date")
            if not d or d >= today_iso:
                continue
            out.append((project_dir, t))
    out.sort(key=lambda r: r[1]["date"])
    return out


def _collect_followups_in_range(start_iso, end_iso):
    """Returns [(project_dir, kind, item, fup)] for ⏩ followups whose date
    falls in [start_iso, end_iso], across all four appointment types.

    Followups are the body-line analogue of ``ff`` (design §2): the "Decidir
    hoy" surface is the union of pending-``ff`` tasks and citas carrying a
    followup ≤ today — same mechanism, two sources during coexistence (§6).
    Skips done/cancelled and ``someday``. Locals only.
    """
    from core.agenda.display import item_followups
    out = []
    for project_dir in _iter_local_projects():
        data = _read_agenda_safe(project_dir)
        if data is None:
            continue
        for kind in ("tasks", "milestones", "events", "reminders"):
            for item in data.get(kind, []):
                if item.get("status") in ("done", "cancelled") or item.get("cancelled"):
                    continue
                for fup in item_followups(item):
                    d = fup.get("date") or ""
                    if d == "someday":
                        continue
                    if start_iso <= d <= end_iso:
                        out.append((project_dir, kind, item, fup))
    out.sort(key=lambda r: r[3]["date"])
    return out


def _collect_milestones(lo_iso, hi_iso) -> list:
    """[(project_dir, milestone)] pending con lo_iso<=date<=hi_iso (str ISO).

    Incluye federados. Ordenado por fecha asc. Fuente única del contador de
    hitos del header (ventana próxima) y del viewer cold `hitos.md`
    (vencidos + próximos).
    """
    from core.config import iter_federated_project_dirs
    from core.project import _is_new_project
    out = []
    for p in iter_federated_project_dirs(include_federated=True):
        if not _is_new_project(p):
            continue
        data = _read_agenda_safe(p)
        if data is None:
            continue
        for m in data.get("milestones", []):
            if m.get("status") != "pending":
                continue
            d = m.get("date")
            if d and lo_iso <= d <= hi_iso:
                out.append((p, m))
    out.sort(key=lambda r: r[1]["date"])
    return out


def _collect_milestones_window(today, days=MILESTONES_WINDOW) -> list:
    """[(project_dir, milestone)] pending en [today, today+days]. Incluye federados."""
    return _collect_milestones(today.isoformat(),
                               (today + timedelta(days=days)).isoformat())


def _collect_overdue_milestones(today) -> list:
    """[(project_dir, milestone)] pending con date<today. Incluye federados."""
    return _collect_milestones(_date.min.isoformat(),
                               (today - timedelta(days=1)).isoformat())


def _count_milestones_window(today, days=MILESTONES_WINDOW) -> int:
    """Count pending milestones con today<=date<=today+days. Incluye federados."""
    return len(_collect_milestones_window(today, days))


CRONOS_URGENT_DAYS = 7


def _count_cronos(today) -> tuple:
    """Count open cronogramas + urgentes (deadline vencido o ≤ CRONOS_URGENT_DAYS).

    Returns (n_active, n_urgent). Reutiliza el collector compartido con
    `secretary.cronos` (single source of truth).
    """
    from core.panel import _collect_cronogramas
    cronogramas = _collect_cronogramas()
    n_active = len(cronogramas)
    urgent_cutoff = today + timedelta(days=CRONOS_URGENT_DAYS)
    n_urgent = sum(
        1 for *_, deadline, _f in cronogramas
        if deadline is not None and deadline <= urgent_cutoff
    )
    return n_active, n_urgent


def _count_log_entries_today(today) -> int:
    """Count logbook entries with date==today across all projects (own+federated)."""
    from core.config import iter_federated_project_dirs
    from core.log import find_logbook_file
    from core.project import _is_new_project
    from core.stats import _scan_logbook
    n = 0
    for p in iter_federated_project_dirs(include_federated=True):
        if not _is_new_project(p):
            continue
        logbook_path = find_logbook_file(p)
        if not logbook_path or not logbook_path.exists():
            continue
        _, entries, _, _ = _scan_logbook(logbook_path, today, today)
        n += len(entries)
    return n


def _count_rings(today_items, by_day, today, end) -> tuple:
    """(n_hoy, n_próximos) de citas que dispararán alarma, según la verdad.

    Usa la misma heurística que la columna 🔔 de la tabla (`bell_cell`):
    reminders siempre, task/ms/evento si llevan hora. NO lee `ring.json` —
    `agenda.md` es viewer puro de la verdad; el contraste con lo que el
    daemon tiene realmente programado vive en `rings.md`.
    """
    def _count(items):
        return sum(1 for (kind, item, _, _) in items if bell_cell(kind, item))

    n_today = _count(today_items)
    n_next = 0
    for offset in range(1, (end - today).days + 1):
        day_str = (today + timedelta(days=offset)).isoformat()
        n_next += _count(by_day.get(day_str, []))
    return n_today, n_next


def _counter_lines(today_items, overdue, n_milestones,
                   cronos_counts=(0, 0), n_log_today=0,
                   followups_today=(), n_overdue_ms=0,
                   ring_counts=(0, 0)) -> list:
    """Build adaptive counter blockquote (1-4 líneas).

    Categorías con N=0 se omiten. Si todas vacías, "sin compromisos".
    Línea de hitos / cronogramas / logbook desaparece si N=0.

    La línea de hitos combina vencidos (⚠️) + próximos en la ventana; cada
    sub-parte aparece sólo si su N>0 (la línea entera desaparece si ambos 0).
    """
    # Hoy: 4 categorías (📅 ✅ ⚠️ ⏩). Milestones de hoy aparecen en la
    # tabla con 🏁 pero NO en el counter; los hitos viven en la línea
    # "🏁 Hitos" (vencidos + próximos) para evitar la duplicidad.
    # Reminders excluidos (ambient).
    n_events = sum(1 for it in today_items if it[0] == "events")
    n_tasks  = sum(1 for it in today_items if it[0] == "tasks")
    n_overdue = len(overdue)
    # "Por triar" = citas con followup ⏩ ≤ hoy (fuente única tras F5).
    n_ff      = len(followups_today)

    parts = []
    if n_events:
        parts.append(f"📅{n_events} eventos")
    if n_tasks:
        parts.append(f"✅{n_tasks} tareas")
    if n_overdue:
        parts.append(f"⚠️{n_overdue} vencidas")
    if n_ff:
        parts.append(f"⏩{n_ff} por triar")

    lines = []
    if parts:
        lines.append("> 🗓 Hoy: " + " · ".join(parts))
    else:
        lines.append("> 🗓 Hoy: sin compromisos")
    n_ring_today, n_ring_next = ring_counts
    if n_ring_today or n_ring_next:
        rparts = []
        if n_ring_today:
            rparts.append(f"{n_ring_today} hoy")
        if n_ring_next:
            rparts.append(f"{n_ring_next} próximos {NEXT_DAYS_WINDOW} días")
        lines.append("> 🔔 Alarmas: " + " · ".join(rparts)
                     + " · [detalle](../ring/rings.md)")
    ms_parts = []
    if n_overdue_ms:
        ms_parts.append(f"⚠️{n_overdue_ms} vencidos")
    if n_milestones:
        ms_parts.append(f"{n_milestones} próximos {MILESTONES_WINDOW} días")
    if ms_parts:
        lines.append("> 🏁 Hitos: " + " · ".join(ms_parts) + " · [detalle](hitos.md)")
    n_cronos, n_urgent_cronos = cronos_counts
    if n_cronos:
        urgent_tag = f" (⚠️ {n_urgent_cronos} urgente{'s' if n_urgent_cronos != 1 else ''})" if n_urgent_cronos else ""
        lines.append(f"> 📊 Cronogramas activos: {n_cronos}{urgent_tag} · [detalle](cronos.md)")
    if n_log_today:
        lines.append(f"> 📓 Logbook hoy: {n_log_today} entrada{'s' if n_log_today != 1 else ''} · [detalle](logbook.md)")
    return lines


def _crono_key(project_dir, kind, item) -> tuple:
    """Clave de un item entre colectores (cada uno relee la agenda): los
    títulos de tareas / hitos abiertos son únicos por agenda (ADR-052)."""
    return (str(project_dir), kind, item.get("desc") or "")


def _collect_crono_steps(today) -> dict:
    """{clave: (project_dir, kind, item, pasos)} de tareas / hitos abiertos
    cuyo crono tiene pasos activos hoy o vencidos (ADR-055). Locales."""
    from core.cronograma import item_steps
    out = {}
    for project_dir in _iter_local_projects():
        data = _read_agenda_safe(project_dir)
        if data is None:
            continue
        for kind in ("tasks", "milestones"):
            for item in data.get(kind, []):
                if not item.get("crono") or item.get("status") in ("done", "cancelled"):
                    continue
                steps = item_steps(project_dir, item, today)
                if steps:
                    out[_crono_key(project_dir, kind, item)] = (
                        project_dir, kind, item, steps)
    return out


def _steps_br(steps, today) -> str:
    """Pasos del crono en la misma celda, uno por línea (``<br>↳ …``)."""
    from core.cronograma import step_label
    return "".join(f"<br>↳ {step_label(st, today)}".replace("|", "\\|")
                   for st in steps)


def _add_steps(desc, project_dir, kind, item, crono, shown, today) -> str:
    """Cuelga los pasos del crono de la celda (una vez por item).

    Pasos activos o vencidos si los hay; si no, el siguiente paso sin hacer
    (por fecha, o el primero del fichero), para que el item nunca salga
    sin decir por dónde va su crono.
    """
    if (not item.get("crono") or today is None
            or item.get("status") in ("done", "cancelled")):
        return desc
    key = _crono_key(project_dir, kind, item)
    if shown is not None:
        if key in shown:
            return desc
        shown.add(key)
    if crono and key in crono:
        return desc + _steps_br(crono[key][3], today)
    from core.cronograma import next_step, next_step_label
    step = next_step(project_dir, item, today)
    if step is None:
        return desc
    return desc + f"<br>↳ {next_step_label(step, today)}".replace("|", "\\|")


def _render_crono_row(project_dir, kind, item, steps, today) -> str:
    """Item que aflora solo por su crono: col2 ⚠️ si algún paso venció."""
    desc = (item.get("desc") or "").replace("|", "\\|")
    link = crono_link_md(project_dir, item)
    if link:
        desc = f"{desc} {link}"
    desc += _steps_br(steps, today)
    alert = "⚠️" if any(st["end"] < today for st in steps) else ""
    return (f"| {KIND_EMOJI[kind]} | {alert} |  |  |  | {desc} | "
            f"{proj_link_md(project_dir)} |")


def _render_followup_row(project_dir, kind, item, fup,
                         crono=None, shown=None, today=None) -> str:
    """Fila followup de cualquier cita. col1=tipo, col2=⏩.

    El emoji de tipo va en col1 (no en la descripción): la columna estado
    porta ⏩ uniformemente con vencidas (⚠️) y campana (🔔).
    """
    emoji    = KIND_EMOJI.get(kind, "")
    desc_raw = item.get("desc", "") or ""
    label    = desc_raw
    note     = fup.get("desc")
    if note:
        label += f" — {note}"
    desc = label.replace("|", "\\|")
    link = crono_link_md(project_dir, item)
    if link:
        desc = f"{desc} {link}"
    desc = _add_steps(desc, project_dir, kind, item, crono, shown, today)
    return f"| {emoji} | ⏩ |  |  |  | {desc} | {proj_link_md(project_dir)} |"


def _render_overdue_row(project_dir, t, crono=None, shown=None, today=None) -> str:
    """Fila vencida (task planned arrastrada a hoy). col1=tipo (☐), col2=⚠️."""
    desc_raw = t.get("desc", "") or ""
    d = t.get("date", "")
    desc = f"{desc_raw} (📅{d})".replace("|", "\\|")
    link = crono_link_md(project_dir, t)
    if link:
        desc = f"{desc} {link}"
    desc = _add_steps(desc, project_dir, "tasks", t, crono, shown, today)
    return f"| {KIND_EMOJI['tasks']} | ⚠️ |  |  |  | {desc} | {proj_link_md(project_dir)} |"


def _render_items_table(items, crono=None, shown=None, today=None) -> list:
    """Render filas de un día (events/tasks/milestones/reminders).

    Variante de `_agenda_table.render_day_rows` que NO emite el header;
    devuelve sólo las filas. Permite componer una tabla mixta (citas +
    vencidas/⏩) bajo un único header. Layout 7-col: kind | 🔔 | overlap
    | Inicio | Fin | Desc | Proyecto.
    """
    if not items:
        return []
    from views.secretary._agenda_table import bell_cell
    timed = [it for it in items if it[1].get("time")]
    untimed = [it for it in items if not it[1].get("time")]
    timed.sort(key=lambda x: start_min(x[1]))
    overlaps = detect_overlaps(timed)
    rows = []
    for idx, (kind, item, _pdir, proj_md) in enumerate(timed):
        emoji = KIND_EMOJI[kind]
        bell = bell_cell(kind, item)
        st, en = time_pair(item, DEFAULT_MIN.get(kind))
        ov = "" if kind == "reminders" else overlap_char(overlaps.get(idx, 0))
        desc = _desc_with_event_indicators(kind, item, _pdir)
        desc = _add_steps(desc, _pdir, kind, item, crono, shown, today)
        rows.append(f"| {emoji} | {bell} | {ov} | {st} | {en} | {desc} | {proj_md} |")
    for kind, item, _pdir, proj_md in untimed:
        emoji = KIND_EMOJI[kind]
        bell = bell_cell(kind, item)
        desc = _desc_with_event_indicators(kind, item, _pdir)
        desc = _add_steps(desc, _pdir, kind, item, crono, shown, today)
        rows.append(f"| {emoji} | {bell} |  |  |  | {desc} | {proj_md} |")
    return rows


def _today_block(today_items, overdue, followups_today=(), crono=None,
                 today=None, fup_groups=None) -> list:
    """Tabla única de Hoy: citas + ⚠️ vencidas (cap) + ⏩ por triar + items
    que afloran por su crono.

    *crono* (``_collect_crono_steps``): los pasos activos o vencidos se
    cuelgan en la celda de su item (``<br>↳``), una sola vez; los items que
    no salían por otra vía se añaden al final. Si todo está vacío, devuelve
    un texto placeholder.

    *fup_groups* (``_fup_groups``, con familias en ``orbit.json``): las ⚠️
    vencidas y los ⏩ salen de la tabla y van debajo, en un callout por
    familia (ADR-059); las vencidas primero, sin tope.
    """
    crono = crono or {}
    if not today_items and not overdue and not followups_today and not crono:
        return ["*Sin citas para hoy.*"]

    shown: set = set()
    rows = [TABLE_HEADER]
    rows.extend(_render_items_table(today_items, crono, shown, today))

    grouped = []
    if fup_groups is None:
        overflow = max(len(overdue) - OVERDUE_CAP, 0)
        for project_dir, t in overdue[:OVERDUE_CAP]:
            rows.append(_render_overdue_row(project_dir, t, crono, shown, today))
        if overflow:
            rows.append(f"|  | ⚠️ |  |  |  | *…y {overflow} más vencidas* |  |")
        for project_dir, kind, item, fup in followups_today:
            rows.append(_render_followup_row(project_dir, kind, item, fup,
                                             crono, shown, today))
    else:
        from views.secretary.families import callout
        for title, open_, ovs, fups in fup_groups:
            body = [TABLE_HEADER]
            body += [_render_overdue_row(project_dir, t, crono, shown, today)
                     for project_dir, t in ovs]
            body += [_render_followup_row(project_dir, kind, item, fup,
                                          crono, shown, today)
                     for project_dir, kind, item, fup in fups]
            grouped.extend(callout(title, body, open_))
            grouped.append("")

    for key, (project_dir, kind, item, steps) in crono.items():
        if key not in shown:
            rows.append(_render_crono_row(project_dir, kind, item, steps, today))

    if len(rows) == 1:
        rows = []
    if grouped:
        if rows:
            rows.append("")
        counts = [f"⚠️{len(overdue)} vencidas" if overdue else "",
                  f"⏩{len(followups_today)}" if followups_today else ""]
        rows.append("### ⏩ Por triar · " + " · ".join(c for c in counts if c))
        rows.append("")
        rows.extend(grouped[:-1])
    return rows or ["*Sin citas para hoy.*"]


def _fup_groups(followups_today, allf, today, overdue=()) -> list:
    """``[(título, abierto, vencidas, fups)]``: las ⚠️ vencidas y los ⏩ de
    hoy por familia; primero las familias de hoy (abiertas), luego las demás
    y «sin familia» (plegadas). Título: ``💧 [hk](…) · ⚠️1 ⏩2``."""
    from core.families import group_order
    from views.secretary.families import family_link
    member = {str(p): f.name for f, dirs, _ in allf for p in dirs}
    groups = []
    for fam in group_order(today, [f for f, _, _ in allf]):
        name = fam.name if fam else None
        ovs = [r for r in overdue if member.get(str(r[0])) == name]
        fups = [r for r in followups_today if member.get(str(r[0])) == name]
        if not ovs and not fups:
            continue
        marks = " ".join(m for m in (f"⚠️{len(ovs)}" if ovs else "",
                                     f"⏩{len(fups)}" if fups else "") if m)
        head = family_link(fam) if fam else "Sin familia"
        groups.append((f"{head} · {marks}", bool(fam and fam.is_day(today)),
                       ovs, fups))
    return groups


def _family_counter_line(allf, today) -> list:
    """``> 👥 Familias: 🔵 [next](families/next.md) ⏩5 (23 d) ⚠️1 · …``"""
    from views.secretary.families import (counts, family_link, fups_mark,
                                          oldest_fup_days)
    parts = []
    for fam, _dirs, data in allf:
        c = counts(data)
        marks = [m for m in (fups_mark(c["fups"], oldest_fup_days(data, today))
                             if c["fups"] else "",
                             f"⚠️{c['overdue']}" if c["overdue"] else "") if m]
        parts.append(family_link(fam) + ("".join(f" {m}" for m in marks)))
    return ["> 👥 Familias: " + " · ".join(parts)] if parts else []


def _family_today_lines(allf, today) -> list:
    """Encima de la tabla de Hoy: de qué familia es el día y qué tiene."""
    from views.secretary.families import (counts, family_link,
                                          oldest_fup_days, summary_parts)
    todays = [(f, d) for f, _, d in allf if f.is_day(today)]
    if not todays:
        return ["> Hoy no es día de ninguna familia", ""]
    out = []
    for fam, data in todays:
        parts = summary_parts(counts(data), oldest_fup_days(data, today))
        out.append(f"> Hoy es día de {family_link(fam)}: "
                   + (" · ".join(parts) if parts else "nada pendiente"))
    return out + [""]


def _day_block(d, items, followups, today) -> list:
    """``### fecha · día`` + tabla de citas y ⏩ de ese día."""
    lines = [f"### {d.isoformat()} · {_WEEKDAYS_ES[d.weekday()]}", "",
             TABLE_HEADER]
    lines.extend(_render_items_table(items, today=today))
    for project_dir, kind, item, fup in followups:
        lines.append(_render_followup_row(project_dir, kind, item, fup,
                                          today=today))
    lines.append("")
    return lines


def _next_days_block(today, items_by_day, followups_by_day=None) -> list:
    """Una tabla por día en [today+1, today+7]. Días vacíos se omiten.

    Devuelve sólo los bloques per-día (sin el H2 "Próximos días"); el
    caller decide si emite el H2 según haya o no contenido.
    """
    followups_by_day = followups_by_day or {}
    blocks = []
    for offset in range(1, NEXT_DAYS_WINDOW + 1):
        d = today + timedelta(days=offset)
        items = items_by_day.get(d.isoformat(), [])
        followups = followups_by_day.get(d.isoformat(), [])
        if items or followups:
            blocks.extend(_day_block(d, items, followups, today))
    return blocks


def _mini_calendar(today, end, start=None) -> list:
    """Mini-calendario de *start* (hoy por defecto) a *end* con la carga de
    cada día (ADR-056).

    Cuenta como ``day fup``: proyectos propios, sin recordatorios. Las
    citas federadas salen en las tablas pero no suman carga. Los días
    pasados salen tenues, sin carga.
    """
    from core import loadcal
    from core.triage import resolve_dirs
    start = start or today
    dirs = resolve_dirs(None)
    monday = start - timedelta(days=start.weekday())
    weeks = []
    while monday <= end:
        weeks.append([monday + timedelta(days=i) for i in range(7)])
        monday += timedelta(days=7)
    days = [d for w in weeks for d in w if start <= d <= end]
    loads = loadcal.day_loads(dirs, today, days)
    ms_days = loadcal.milestone_days(dirs, today, days)
    first = start if start > today else None
    return (loadcal.render_md(loads, today, weeks, ms_days,
                              week_numbers=False, first=first, last=end)
            + ["", loadcal.md_legend(), ""])


RANGE_MAX_DAYS = 62


def range_lines(start, end, today=None) -> list:
    """Agenda en formato secretario para [start, end] (``agenda --sec``).

    Una tabla por día con citas; hoy, si cae dentro, como en ``agenda.md``
    (vencidas, ⏩ por triar, pasos de crono). Los días pasados solo
    muestran lo que sigue abierto (lo hecho no está en la agenda).
    """
    from core import config
    today = today or _date.today()
    by_day = collect_items_by_day(start, end, include_federated=True)
    followups_by_day: dict = {}
    for proj_dir, kind, item, fup in _collect_followups_in_range(
            start.isoformat(), end.isoformat()):
        followups_by_day.setdefault(fup["date"], []).append(
            (proj_dir, kind, item, fup))

    span = (start.isoformat() if start == end
            else f"{start.isoformat()} → {end.isoformat()}")
    lines = [f"# {config.ORBIT_EMOJI} Agenda — {config.ORBIT_SPACE} · {span}", ""]
    lines.extend(_mini_calendar(today, end, start=start))

    n = 0
    d = start
    while d <= end:
        iso = d.isoformat()
        items = by_day.get(iso, [])
        if d == today:
            n += 1
            lines.append(f"## 📅 Hoy — {_short_date_es(today)}")
            lines.append("")
            lines.extend(_today_block(
                items, _collect_overdue(today),
                _collect_followups_in_range(_date.min.isoformat(), iso),
                crono=_collect_crono_steps(today), today=today))
            lines.append("")
        else:
            fups = followups_by_day.get(iso, [])
            if items or fups:
                n += 1
                lines.extend(_day_block(d, items, fups, today))
        d += timedelta(days=1)
    if n == 0:
        lines.append("*Sin citas en este periodo.*")
    return lines


def generate_range(out_path: Path, start, end) -> None:
    """Escribe la agenda de [start, end] en formato secretario en out_path."""
    out_path.write_text(autogen_banner("secretary.agenda --sec")
                        + "\n".join(range_lines(start, end)) + "\n")


WATERMARK_CSSCLASS = "orbit-secretary"


def generate(out_path: Path, allf=None) -> None:
    """Escribe `agenda.md` (hot único del workspace) en out_path.

    *allf*: ``families.collect_all`` ya hecho (vacío sin familias)."""
    today = _date.today()
    if allf is None:
        from views.secretary.families import collect_all
        allf = collect_all(today)
    end = today + timedelta(days=NEXT_DAYS_WINDOW)

    by_day = collect_items_by_day(today, end, include_federated=True)
    today_items = by_day.get(today.isoformat(), [])

    overdue = _collect_overdue(today)

    followups_today = _collect_followups_in_range(
        _date.min.isoformat(), today.isoformat(),
    )
    followups_next = _collect_followups_in_range(
        (today + timedelta(days=1)).isoformat(), end.isoformat(),
    )
    followups_by_day: dict = {}
    for proj_dir, kind, item, fup in followups_next:
        followups_by_day.setdefault(fup["date"], []).append(
            (proj_dir, kind, item, fup))

    n_milestones = _count_milestones_window(today)
    n_overdue_ms = len(_collect_overdue_milestones(today))
    cronos_counts = _count_cronos(today)
    n_log_today = _count_log_entries_today(today)
    ring_counts = _count_rings(today_items, by_day, today, end)

    # Sin H1: en Obsidian el icono del workspace va de marca de agua
    # (cssclass ``orbit-secretary`` → snippet orbit.css del vault); es lo
    # que distingue dos workspaces abiertos a la vez.
    lines = ["---", f"cssclasses: [{WATERMARK_CSSCLASS}]", "---",
             autogen_banner("secretary.agenda").rstrip(), ""]
    lines.extend(_counter_lines(today_items, overdue,
                                n_milestones,
                                cronos_counts=cronos_counts,
                                n_log_today=n_log_today,
                                followups_today=followups_today,
                                n_overdue_ms=n_overdue_ms,
                                ring_counts=ring_counts))
    lines.extend(_family_counter_line(allf, today))
    lines.append("")
    lines.extend(_mini_calendar(today, end))
    from views.secretary.focus import focus_lines
    lines.extend(focus_lines(today))          # [] si focus está apagado
    lines.append(f"## 📅 Hoy — {_short_date_es(today)}")
    lines.append("")
    if allf:
        lines.extend(_family_today_lines(allf, today))
    lines.extend(_today_block(
        today_items, overdue, followups_today,
        crono=_collect_crono_steps(today), today=today,
        fup_groups=(_fup_groups(followups_today, allf, today, overdue)
                    if allf else None)))
    lines.append("")

    next_blocks = _next_days_block(today, by_day, followups_by_day)
    if next_blocks:
        lines.append("## 📅 Próximos días")
        lines.append("")
        lines.extend(next_blocks)

    out_path.write_text("\n".join(lines) + "\n")
