# CLAUDE.md — Contexto para Claude Code

## Visión del proyecto

Orbit es un sistema personal de gestión de proyectos científicos en markdown plano. Está diseñado para un investigador/profesor que necesita coordinar múltiples proyectos (investigación, docencia, gestión, software) con un flujo de trabajo basado en ficheros locales, git y sincronización con Google Calendar/Tasks y una nube (OneDrive).

Principios de diseño:
- **Markdown plano** — todo son ficheros `.md` editables con cualquier editor
- **CLI interactiva** — shell propio (`orbit`) con comandos cortos
- **Git como backbone** — versionado, historial, recuperación
- **Separación código/datos** — `~/orbit` (público) + workspaces privados (`~/🚀orbit-ws`, `~/🌿orbit-ps`)
- **Sincronización bidireccional** — Google Calendar/Tasks, Reminders.app de macOS, nube

## Arquitectura

```
~/orbit/                  ← este repo (código público)
  orbit.py                ← CLI principal y dispatchers
  core/                   ← writers de la verdad + infra
    agenda_cmds.py        ← CRUD de las 4 citas (task, ms, ev, reminder)
    cartero_invoke.py     ← subprocess shim al satélite cartero (sin imports cruzados)
    shell.py              ← shell interactivo (general o fijado a un proyecto)
    context.py            ← proyecto fijado: panel de proyecto de `wks` (ADR-049)
    startup.py            ← prompts de arranque (untracked, commit, code update)
    config.py             ← ORBIT_HOME, ORBIT_PROMPT, orbit.json
    log.py                ← logbook entries
    highlights.py         ← highlights CRUD
    project.py            ← gestión de proyectos
    arxiv.py              ← feed diario de arXiv por proyecto (bandeja en notes/ → highlights)
    families.py           ← familias de proyectos (orbit.json): miembros y días (ADR-059)
    focus/                ← focus por carriles (anchor/push/joy) en mission: common → template, prompts → weekfile → days → hook, show, year → balance → modes → week, day, summary
    manual.py             ← índice de comandos + páginas de manual, derivados de CHULETA.md
    types.py              ← dataclasses compartidas entre core/ y views/ (Issue, …)
  views/                  ← readers de la verdad → artefactos derivados (regla en RULES.md)
    render/render.py      ← MD → HTML en cloud_root (+ orbit.css)
    doctor/doctor.py      ← validación de sintaxis / refs / entorno
    cal/ics.py + share.py ← emisión de buckets .ics que Calendar.app subscribe
    ring/export.py        ← ring.json + invoke daemon (modelo declarativo v0.37)
    ring/parse.py         ← parsing y helpers AppleScript-direct (legacy, gateado)
  satellites/             ← daemons externos, invocados por subprocess; cero imports de core/
    ring-daemon/daemon.py ← EventKit upsert idempotente en Reminders.app
    cartero/daemon.py     ← notificador de mail/Slack (poll + globito macOS)
    cartero/google_oauth.py ← OAuth helpers (Gmail), solo usados por cartero
  tests/                  ← pytest, ~1541 tests

~/🚀orbit-ws/             ← workspace de trabajo (privado)
~/🌿orbit-ps/             ← workspace personal (privado)
```

Reglas e invariantes del sistema en [RULES.md](RULES.md); decisiones arquitectónicas con su razonamiento en [DECISIONS.md](DECISIONS.md).

## Las 4 citas (appointments)

El sistema de citas es uniforme. Las cuatro comparten la misma interfaz:

Desde v0.41 `agenda.md` es un **formato de item unificado** (header + cuerpo indentado, sin secciones — [ADR-045](DECISIONS.md#adr-045--formato-de-item-unificado-como-verdad--retirada-del-eje-ff)). El header de cada tipo:

| Tipo | Emoji-tipo | Header en agenda.md | Tiene status | Tiene done |
|------|-------|-------------------|-------------|------------|
| task | ✏️ | `- [ ] ✏️ título #tarea` | sí (pending/done/cancelled) | sí |
| ms (milestone) | 🏁 | `- [ ] 🏁 título #hitos` | sí | sí |
| ev (event) | 📅 | `- 📅 título #evento` | no | no |
| reminder | 💬 | `- 💬 título #recordatorio` | no (cancelled) | no |

(La fecha/hora/recur/ring y los followups `⏩` van en el **cuerpo** indentado, no en el header.)

Comandos uniformes: `add`, `drop`, `edit`, `list`, `log` (crear entrada de logbook desde cita).
Además: task/ms tienen `done`. Alias: `rem` = `reminder`.

**Followups (`⏩`) — verbos tipados** (v0.42): `<tipo> fup <project> "<text>" <DATE|clean> [--desc]` añade/borra **followups** (`⏩ FECHA [desc]` en línea de cuerpo: empujón blando que aflora la cita ≤ su fecha, sin estado; es el único eje de triaje desde que v0.41 retiró el `ff` de cabecera), acotado al tipo; `clean` = borrador numerado. `--fup DATE` en `add`/`edit` cuelga un `⏩` inline. El paraguas `cita` (v0.40, ADR-043) se **retiró en v0.42**: `fup`/`done`/`drop` → verbos tipados (`task fup`, `task done`, `ev drop`, …); sobrevive **`clog`** (logbook de la cita activa ahora). `add … -i` = interrogador guiado. Verbos que mutan imprimen el orbit-item desde el serializador de la verdad ([ADR-044](DECISIONS.md#adr-044--echo-del-orbit-item-desde-el-serializador-único-de-la-verdad)).

### Recurrencia
- Todos soportan `--recur` y `--until`
- `drop` en recurrentes: `-o` (avanza ocurrencia), `-s` (elimina serie), interactivo sin flags
- `--force` en recurrentes = opción segura (avanza)

### Ring (notificaciones Mac)
- `--ring` programa notificaciones en Reminders.app de macOS
- Al crear cita con `--time` sin `--ring`, se pregunta interactivamente (defecto 5m)
- Al editar: si cambia título/hora/ring y suena hoy → borra viejo + programa nuevo
- Al borrar: si sonaba hoy → borra del Mac
- Startup programa las 4 citas del día (tasks, ms, ev, reminders)
- Formato: `🚀[☀️mission] ✅ título` (workspace emoji + tipo proyecto + emoji cita + título)

### Salida de citas (v0.38: gsync borrado)

Una sola dirección: orbit es source-of-truth, los backends consumen.

- **Calendar.app** (eventos / tasks-as-0min-events / reminders-as-0min-events): se suscribe a buckets `.ics` emitidos a `cloud_root/<workspace>/calendar/` por `ics.py` + `ics_share.py`. Read-only por construcción → no hay drift posible.
- **Reminders.app** (alarmas con ring): `ring_export` proyecta agenda.md → `<workspace>/.reminders/ring.json`. El daemon `satellites/ring-daemon/daemon.py` (EventKit) hace upsert idempotente. Una lista Reminders.app por workspace (default = nombre del directorio).
- Anteriormente había un push AppleScript-direct vía `gsync.py` + `calsync.py` (3673 ℓ); borrado en v0.38 tras 2 semanas de validación del modelo `.ics`. Ver DORMANT.md.

## Convenciones de código

- Python 3.9+ (anaconda del usuario)
- Tests con pytest, ~989 tests (2 fallan por dependencia de fecha, preexistentes)
- Ignorar `tests/test_notes_commit.py` y `tests/test_undo.py` si fallan por fecha
- Funciones públicas: `run_*` (dispatchers en orbit.py las llaman)
- Funciones internas: `_*` (prefijo underscore)
- Selección interactiva: `_select_from_list` (genérica), wrappers `_select_item`, `_select_event`, `_select_item_reminder`
- Validación de params: `_validate_add_params()`, `_prompt_and_validate_ring()`
- Dispatchers: helpers `_ga()`, `_add_args()`, `_drop_args()`, `_edit_args()`
- Al añadir features: actualizar CHULETA.md, TUTORIAL.md, README.md

## Documentación

- `CHULETA.md` — referencia completa de comandos (la usa `orbit help` y `orbit claude`)
- `TUTORIAL.md` — tutorial para nuevos usuarios
- `README.md` — visión general y referencia rápida
- `SETUP.md` — instrucciones de instalación

## Estado actual (v0.45.0, 2026-10-04)

**Focus week + focus day** (v0.45.0, [ADR-057](DECISIONS.md#adr-057--focus-week--focus-day-hoja-semanal-como-registro-balance-en-el-save)): `orbit focus {week,day,summary,year}`. Hoja `mission/notes/YYYY-WNN-focus.md` lunes–domingo con bloques (focus week) y `## Días` (≤5 tareas reales por día); símbolos ⬜✅❌❔ escritos por orbit; hook en done/drop; balance perezoso en `commit_pre` (día: congela; semana: drop de bloques abiertos); la hoja balanceada es la verdad histórica. Sección `🎯 Focus` en la agenda del secretario (`views/secretary/focus.py`).

**Feed de arXiv** ([ADR-050](DECISIONS.md#adr-050--feed-de-arxiv-bandeja-en-notes-config-aparte-triaje-a-highlights) + [ADR-063](DECISIONS.md#adr-063--arxiv-triaje-por-días-curados-aparte-y-disparo-a-las-0900)): `orbit arxiv {init,fetch,triage,daily,install,uninstall}`. Barrido a las 09:00 de lunes a viernes (launchd, `arxiv install`) y en la cadena `shell_start` como respaldo (marca de agua en `<workspace>/.arxiv-state.json`) sobre todo proyecto con `notes/arxiv-temas.md`. Los artículos caen en `notes/arxiv.md`, un bloque por día con casilla `🗂️ día triado`; al procesar un día triado lo marcado va a `notes/arxiv-curated.md` y el resto a `notes/arxiv-descartados.md`. Aviso desde 100 sin triar. Filtro determinista: categorías + términos (título ×2, acrónimo estricto entre comillas, temas `+acompaña`) + autores vigilados + exclusiones.

**Panel de proyecto** ([ADR-049](DECISIONS.md#adr-049--panel-de-proyecto-shell-fijado-a-un-proyecto-inmutable-y-en-modo-ligero)): `orbit shell --project X` (o `ORBIT_PROJECT`) fija el shell a un proyecto — es lo que abre `wks` en su segunda ventana. El posicional `project` desaparece de la gramática, nombrar otro proyecto es error, los comandos transversales se bloquean y el arranque es ligero (el panel general es el dueño del workspace). Invariantes en [RULES.md](RULES.md#shell).

**CLI-citas** ([ADR-043](DECISIONS.md#adr-043--followups--body-como-capa-semántica-sobre-notes--paraguas-cita-tipadogenérico) + [ADR-044](DECISIONS.md#adr-044--echo-del-orbit-item-desde-el-serializador-único-de-la-verdad)): followups (`⏩` en cuerpo) como capa sobre `notes`; echo del orbit-item desde el serializador único; interrogador `-i` en `add`. El paraguas `cita` (fup/done/drop) se movió a **verbos tipados** en v0.42 (ver CHANGELOG); queda `clog`.

**Formato unificado + retirada de `ff`** (v0.41, [ADR-045](DECISIONS.md#adr-045--formato-de-item-unificado-como-verdad--retirada-del-eje-ff)): `agenda.md` es ahora el **formato de item unificado** (header `- [estado] <emoji> título #tag` + cuerpo indentado, sin secciones); lector tolerante + migración perezosa. **F5 hecha**: retirados el campo `ff`, los verbos `plan`/`pending`, los contadores snooze/failed y el flag `--ff`/`--pending`; el triaje es ahora exclusivamente el followup `⏩`. `task_state` = planned/someday/done/dropped. "Decidir hoy" (secretario/panel/`organize --triage`) sobre followups ≤ today. Detalle en [CHANGELOG.md](CHANGELOG.md) (v0.41).

Versiones intermedias (detalle en [CHANGELOG.md](CHANGELOG.md)): **v0.39** ring fix (orbit_id backfill, columna 🔔, rings.md unificado).

### Base arquitectónica (v0.38) — tres ejes principales

**1. Separación `core/` vs `views/`** ([ADR-033](DECISIONS.md#adr-033--separación-core-writers-vs-views-readers))
`render`, `doctor`, `ics`, `ring` salen de `core/` a `views/{render,doctor,cal,ring}/`. Writers (core) escriben la verdad; viewers (views) leen y proyectan derivados. Regla: core no importa views salvo lazy. Más [ADR-034](DECISIONS.md#adr-034--save-como-verbo-de-cierre--chain-commit_post-unificado): `save` como verbo primario (alias legacy `commit`); chains `commit_pre`/`commit_post` con todas las acciones declarativas.

**2. Secretary + dashboard cloud unificado** ([ADR-035](DECISIONS.md#adr-035--viewssecretary-como-viewers-del-workspace--dashboard-cloud-unificado), evolucionado por el dashboard refactor 2026-05-19)
`views/secretary/` con viewers puros del workspace. Tras F1–F5 (2026-05-19), el dashboard hot único es `agenda.md` (counter + Hoy + Próximos 7 días); regenerado tras cada mutación (carril hot). Carril cold se reparte por backend: `📊panel/secretary/{projects,calendar,cronos,hitos,logbook,report-summary}.md` (lee verdad de proyectos) + `📊panel/ring/rings.md` (lee `ring.json`). Se refresca sólo en `commit_post` / `day_open` / `orbit dash`. El contador `🏁 Hitos: ⚠️N vencidos · N próximos 30 días` del header de `agenda.md` enlaza `hitos.md` (tabla de hitos vencidos + próximos 30d: 🏁 · fecha (⚠️ si vencido) · proyecto · hito · barra del cronograma cuyo `deadline:` nombra el hito). Convención de columnas en las tablas de citas: col1 = tipo (📅/☐/🏁/💬), col2 = estado/alerta (🔔 alarma · ⏩ por-triar · ⚠️ vencida). Front-page del workspace: `workspace.md` estático (bootstrappeado por `orbit setup`). En cloud: `workspace.md → workspace.html` + `index.html` stub redirect (auto-open del browser preservado).

Config en `<workspace>/orbit.json`:
```json
"secretary": { "report_days": 14 }
```

**3. Wrap CLI + watchdog + pretty hooks** ([ADR-036](DECISIONS.md#adr-036--wrap-de-refresh-tras-mutación-cli-matriz-por-comando-sin-render) + [ADR-037](DECISIONS.md#adr-037--watchdog-doctor--full-refresh-periódico-tras-edición-externa))

Matriz tras mutación CLI:
- Citas (task/ms/ev/rem/crono/ics-import/email) → dash (coalescido 10s) + ring + ics(project_filter)
- log/hl/project → solo dash
- Render reservado para `save` (commit_post)

Watchdog daemon: cada tick (defecto 60min, configurable) → doctor primero; si issues → `.doctor-pending` + congelar derivados; si limpio → `_run_full_refresh_coalesced`. REPL surface el aviso al siguiente input. Config:
```json
"watchdog": { "enabled": true, "interval_minutes": 60 }
```

Modo pretty para chains: banner + tick + emoji + label + msg uniforme. Ejemplo:
```
━━━ Save · publicar ━━━
  ✓ 📋 Secretary       5 viewers
  ✓ 🔔 Ring            12 items
  ✓ 📅 Calendar (.ics) 8 buckets · 23 .ics
  ✓ ☁️ Render          29 .md → .html
```

### Otros cambios en v0.38

- **gsync borrado**: `gsync.py` + `calsync.py` (3673 ℓ AppleScript-write) eliminados tras 2 semanas de validación del modelo .ics. Cierra [ADR-018](DECISIONS.md#adr-018--sincronización-con-calendarapp-vía-ics-no-applescript-write).
- **Phase 3 + 4 del plan de simplificación**: `icalendar` lib (ADR-029), `python-dateutil` (ADR-030), `core/agenda/` subpaquete (ADR-031), seam `core/api.py` con funciones puras (ADR-032), noun-verb convention.
- **Satellites**: `ring-daemon` y `cartero` movidos a `orbit/satellites/`, uno por workspace.
- **link/import** como verbos primarios (alias de track/deliver).
- **Doctor 3-way model**: sintaxis + refs + entorno.

Para detalle de cada commit ver [CHANGELOG.md](CHANGELOG.md).


## CI (2026-05-14)

GitHub Actions workflow en `.github/workflows/tests.yml`. Ejecuta `pytest -q` en cada push a `main` y en cada PR a `main`. Runner: `ubuntu-latest`, Python 3.11, deps mínimas (`pytest`, `markdown`). El daemon EventKit y los tests `uses_osa` corren sin tocar AppleScript real gracias a los stubs del autouse fixture en `tests/conftest.py`, así que la suite es 100% pasable en Linux.


## Historial anterior

Resumen muy breve de las últimas versiones; detalle completo en [CHANGELOG.md](CHANGELOG.md).

- **v0.37.0** (2026-05-14) — Ring desacoplado: `ring.json` (gitignored, ventana rolling 7d) + daemon EventKit/PyObjC en `satellites/ring-daemon/` + launchd. Una lista Reminders.app por workspace; identidad por ocurrencia recurrente `<base_id>-<YYYY-MM-DD>`. ADR-027.
- **v0.36.0** (2026-05-14) — Notes propia/externa con symlinks relativos. Reemplaza el modelo tracked v0.34 (ADR-026 deroga ADR-024). `core/tracked.py` reescrito (~80 LOC), nuevo `note --from <path>`.
- **v0.35** (2026-05-14, sin tag) — Hook system shipped. F1-F7 migration: 17 acciones declarativas en `core/hooks_catalog.json`, modelo trigger → chain → [pre, core, post]. Doc en [HOOKSYSTEM.md](docs/HOOKSYSTEM.md).
- **v0.34.0** (2026-05-13) — Tracked external files (predecesor de v0.36, derogado) + mirror local de `.ics` con `orbit ics --diff` (ADR-025).
- **v0.33.0** (2026-05-12) — AppleScript-write a Calendar dormante; `.ics`-only ya validado.
- **v0.32.0** (2026-05-12) — Export iCalendar y subscripciones Calendar.app.
- Versiones anteriores (v0.19 → v0.31) — ver [CHANGELOG.md](CHANGELOG.md).
