# DECISIONS.md

Registro vivo de las decisiones arquitectónicas de orbit, en formato ADR ligero (una página por decisión, con contexto + decisión + consecuencias + estado).

Las decisiones están ordenadas por orden de adopción, no por importancia. Las marcadas como **DEROGADA** se reemplazaron por una decisión posterior; quedan aquí porque el código todavía las refleja parcialmente o porque su lección es útil. Las marcadas como **VIGENTE** son el estado actual.

---

## Mapa mental del sistema

Orbit tiene **dos subsistemas relacionados** pero conceptualmente independientes:

1. **Sistema de log curado** — el seguimiento de actividad por proyecto. Vive en `logbook.md` (append-only) + `project.md` (metadata) por proyecto. El usuario añade entradas con `note`, `hl`, `log`, `email`, y al hacer `commit` el render produce HTML para revisar en el móvil.

2. **Sistema de agenda** — tareas (task), hitos (ms), eventos (ev), recordatorios (rem) y cronogramas. Vive en `agenda.md` por proyecto + `cronos/crono-*.md`. La verdad es el markdown; orbit emite `.ics` para que clientes de calendario (Calendar.app, Google Calendar, etc.) se suscriban.

Ambos subsistemas se cruzan en **`logbook.md`**: cualquier cita puede generar una entrada de logbook (`task log`, `ev log`), y cualquier email capturado deja una entrada en logbook + opcionalmente una cita en agenda.

La **fuente de verdad** es el markdown del repo (versionado con git). El cloud es **réplica read-only** (HTML + ficheros pesados); los calendarios suscritos son **réplica read-only** (`.ics`).

------

---

## ADR-001 — Markdown plano como modelo de datos
**Estado**: VIGENTE
**Contexto**: alternativa habitual sería SQLite o JSON estructurado.
**Decisión**: todo el estado del usuario (proyectos, agendas, logs, notas) vive en ficheros `.md`/`.json` planos editables con cualquier editor.
**Consecuencias positivas**: editabilidad sin orbit, diffs git legibles, recuperación trivial, herramientas terceras (grep, ripgrep, etc.) funcionan tal cual, futuro-proof.
**Consecuencias negativas**: validación más cara (parsers tolerantes, doctor que repare); operaciones de bulk (ej. mover tareas entre proyectos) son edición de texto.
**Cuando se revisaría**: nunca probablemente. Es el principio fundacional.

---

## ADR-002 — Git como backbone
**Estado**: VIGENTE
**Decisión**: cada workspace es un repositorio git. Cada `orbit commit` ejecuta un git commit + push.
**Consecuencias**: versionado automático, recuperación de cualquier estado, sincronización entre máquinas vía remote, history del proyecto sin tooling adicional.

---

## ADR-003 — Single-user, no multi-tenant
**Estado**: VIGENTE
**Decisión**: orbit es para una persona. No permisos, no resolución de conflictos colaborativos, no identidad de usuario.
**Consecuencias**: el código es pragmático y libre de abstracciones genéricas. Si dos personas quisieran colaborar, harían fork + merge manual.

---

## ADR-004 — CLI interactiva como UI primaria
**Estado**: VIGENTE
**Decisión**: shell propio (`orbit`) con dispatcher central + comandos cortos. No hay UI web ni desktop app.
**Consecuencias**: barrera de entrada alta (terminal); zero overhead; integración natural con scripting y editor.

---

## ADR-005 — Separación código / datos en dos directorios
**Estado**: VIGENTE
**Decisión**: `~/orbit/` es el código (público en GitHub); `~/🚀orbit-ws/` y `~/🌿orbit-ps/` son los workspaces (privados).
**Consecuencias**: el código se puede compartir; los datos quedan locales. `ORBIT_HOME` env var selecciona workspace.

---

## ADR-006 — Federation read-only entre workspaces
**Estado**: VIGENTE
**Decisión**: un workspace puede leer del otro (panel, agenda, search, ls) sin poder escribir.
**Consecuencias**: vista unificada de la semana cruzando profesional y personal; la escritura permanece local al workspace para evitar acoplamiento.

---

## ADR-007 — Cinco tipos de cita con CRUD uniforme
**Estado**: VIGENTE
**Decisión**: `task`, `ms` (milestone), `ev` (event), `reminder` (rem), `cronograma`. Comparten `add/drop/edit/list/log`. Cada uno tiene su sección en `agenda.md`.
**Consecuencias**: curva de aprendizaje mínima una vez sabes uno. Algún código duplicado entre formatters/parsers (deuda manejable).
**Tradeoff considerado**: unificar en un solo tipo con flag. Descartado por ahora — los emojis y secciones separadas facilitan la lectura del markdown a mano.

---

## ADR-008 — orbit-id (8-hex) como identidad estable
**Estado**: VIGENTE (desde v0.28)
**Decisión**: cada cita lleva un tag `[orbit:xxxxxxxx]` en `agenda.md`. Los IDs son **locales al workspace** (no globales).
**Consecuencias**: renames, cambios de fecha, recurrencia y timeouts no rompen la identidad. Cualquier export (.ics) lleva el id en SUMMARY/DESCRIPTION/X-ORBIT-ID para referencia desde clientes externos.

---

## ADR-009 — Recurrencia expandida localmente, no RRULE en `.ics`
**Estado**: VIGENTE (desde v0.32)
**Decisión**: orbit avanza ocurrencias localmente al hacer `task done`/`drop`. En `.ics` se emite un VEVENT por ocurrencia dentro de una ventana ±180 días (no RRULE).
**Consecuencias**: cada ocurrencia es un VEVENT independiente → overrides de una sola ocurrencia (mover una clase a otra hora) son triviales. Coste: más bytes en el `.ics` (~700KB peor caso por serie diaria-año, asumible).
**Tradeoff**: RRULE sería más compacto pero rompería el modelo "avanza ocurrencia al hacer done".

---

## ADR-010 — agenda.md es la verdad, `.ics` es transporte
**Estado**: VIGENTE (desde v0.32)
**Decisión**: la dirección de la verdad va de `agenda.md` hacia `.ics`, nunca al revés. No hay reverse sync (Calendar.app → orbit).
**Contexto**: la inversión ("`.ics` como verdad para poder editar en Calendar.app") se consideró y se descartó: rompe editabilidad markdown, diffs git legibles, workflow móvil vía inbox.md.
**Consecuencias**: reorganizar requiere `orbit organize` o `task edit`/`ev edit`; no se puede tocar Calendar.app esperando que llegue a orbit.

---

## ADR-011 — `.ics` floating local time (sin TZID)
**Estado**: VIGENTE
**Decisión**: los DTSTART/DTEND del `.ics` no llevan `TZID=` ni el sufijo `Z`. El cliente los interpreta en su zona horaria local.
**Consecuencias**: simple, encaja con el modelo (orbit no maneja zonas horarias). Cuando viajes con orbit (Madrid → otro huso), las citas se desplazarán visualmente — entonces toca añadir `TZID=Europe/Madrid`.

---

## ADR-012 — Tres buckets de `.ics` por workspace
**Estado**: VIGENTE (configurable en `calendar-sync.json:ics_buckets`)
**Decisión**: `events.ics` (event), `ms.ics` (milestone), `agenda.ics` (task + reminder + cronograma). Permite asignar colores distintos en el cliente de calendar.
**Tradeoff considerado**: dos buckets (events+ms juntos). Descartado porque los milestones merecen destacar visualmente como deadlines.
**Tradeoff considerado**: un bucket por kind (5 calendarios). Descartado por gestión de muchos calendarios suscritos.

---

## ADR-013 — Duraciones sintéticas en `.ics` (presentación, no datos)
**Estado**: VIGENTE (desde v0.33)
**Decisión**: las citas sin duración explícita reciben una duración default en `.ics` para que sean visibles en clientes:
- event/milestone/task/cronograma: 60 min
- reminder: 5 min
Solo en `.ics`. `agenda.md` no contiene este dato.
**Consecuencias**: si un usuario añade un evento "rápido" sin `--end-time`, lo verá como bloque de 1h en Calendar.app aunque no haya bloqueado realmente 1h. Es una decisión de **presentación**, no de planificación.

---

## ADR-014 — Cloud como réplica HTML read-only
**Estado**: VIGENTE
**Decisión**: tras cada `commit`, los `.md` se renderizan a `.html` y se copian al `cloud_root` (OneDrive/Google Drive). Ficheros pesados (pdf/imagen/etc.) se **copian** al cloud para ser referenciables desde el HTML; el original sigue donde el usuario lo tenía en el workspace local (no se mueve, se duplica).
**Razón**: visores móviles (Drive/OneDrive Android) no permiten editar markdown, pero sí navegar HTML siguiendo URLs.
**Comando**: `orbit deliver <proyecto> <fichero>` hace la copia explícita; el render automático tras commit también copia los pesados de los proyectos modificados.
**Limitación conocida**: la navegación entre HTMLs en Drive/OneDrive móvil solo funciona desde el visor web (no desde la app nativa). El usuario navega por URL pública.

---

## ADR-015 — `inbox.txt` deprecado
**Estado**: VIGENTE
**Contexto**: previa intención de tener un `inbox.md` editable desde móvil que orbit recogiera al arrancar.
**Decisión**: deprecado en v0.26. Los visores de Drive/OneDrive Android no permiten editar texto cómodamente.
**Vía actual**: para captura móvil → email a uno mismo + `orbit email <proj>` al volver al Mac.

---

## ADR-016 — Email captura activa
**Estado**: VIGENTE
**Decisión**: `orbit email <proj>` captura el email seleccionado en Apple Mail (o Outlook) y lo guarda como nota + opcional cita.
**Backends**: AppleScript a Mail.app, AppleScript a Outlook (parcialmente roto en Outlook 16.108), `.eml` directo desde fichero.
**Date extraction** (v0.33): primero `.ics` adjunto, luego heurística sobre el cuerpo (ISO, DD/MM/YYYY, "22 de mayo [de 2030]", "May 22[, 2030]"), por último el send-date del email.

---

## ADR-017 — Auto-magia tras mutaciones CLI
**Estado**: VIGENTE — refinado por [ADR-036](#adr-036--wrap-de-refresh-tras-mutación-cli-matriz-por-comando-sin-render).
**Decisión**: tras cualquier `task add`, `ev edit`, `ms done`, `email <proj>`, `ics-import`, etc., orbit dispara en background un wrap que regenera secretary + ring + ics (con filtro por proyecto cuando aplica). Render a HTML se reserva para `save` (commit_post). Detalle de la matriz por comando y diseño del wrap en ADR-036.

**Trigger central**: `orbit.py:_DASH_TRIGGERS` + `_CITA_TRIGGERS`.
**Consecuencias**: experiencia "todo se actualiza solo"; debugging más opaco si algo falla (mitigado parcialmente con doctor + ics --validate).

---

## ADR-018 — Sincronización con Calendar.app vía `.ics` (no AppleScript-write)
**Estado**: VIGENTE (desde v0.33). Reemplaza el camino AppleScript-write.
**Contexto**: pre-v0.33, orbit empujaba a Calendar.app vía AppleScript. Padecía drift, errores -10025, sync silencioso, race conditions.
**Decisión**: emitir `.ics` al cloud público (OneDrive USC / Google Drive personal) y suscribirlo desde Calendar.app. Read-only por construcción → no hay drift posible.
**Consecuencias positivas**: cero AppleScript activo (excepto el `reload calendars` read-only); arquitectura limpia; cualquier cliente RFC 5545 funciona (Calendar.app, Google Calendar web, Outlook, Thunderbird).
**Consecuencias negativas**: latencia ~5 min en lugar de ~2 s; URL pública implica exposición (mitigable rotando el share link).
**Propagación a iPhone/iPad**: la suscripción registrada en macOS Calendar.app con "Ubicación: En mi Mac" solo aparece localmente. Para que aparezca también en iPhone/iPad, hay que añadirla a iCloud Calendar (vía `icloud.com/calendar` web). iCloud distribuye la suscripción entera (eventos + sus `VALARM` blocks) a todos los Apple devices del usuario.
**Limitación conocida**: las alarmas en calendarios suscritos en iOS son **menos fiables** que las de eventos nativos (iCloud Calendar / Exchange) — gotcha histórico de Apple. Aceptable para uso general; no fiar las citas críticas a esta cadena.
**Convivencia**: el camino AppleScript-write queda dormante detrás de flag `applescript_writes:false`. Ver `DORMANT.md`.

---

## ADR-019 — `logbook.md` append-only por proyecto
**Estado**: VIGENTE
**Decisión**: cada proyecto tiene un `logbook.md` que orbit trata como append-only. `log`, `note`, `hl add`, `task log`, `ev log`, `email <proj>` añaden líneas al final (con fecha y emoji de tipo); orbit nunca reescribe líneas existentes del logbook salvo a través de `orbit undo` (revertir la última entrada).
**Razón**: historial inmutable evita la trampa de "limpiar el log" y borrar accidentalmente contexto valioso. El logbook es la base del `orbit report`.
**Consecuencias**: el `logbook.md` crece monótonamente; si quieres "limpiar", lo haces archivando (`orbit archive`) o moviéndolo manualmente — no editando entradas. Las entradas multilínea usan indentación (2+ espacios) para continuaciones.
**Cruza con agenda**: cualquier cita puede generar entrada de logbook (`task log`, `ev log`). Es el puente entre los dos subsistemas (agenda + log).

---

## ADR-020 — Cronograma como fichero propio, no sección de `agenda.md`
**Estado**: VIGENTE (desde v0.26)
**Contexto**: la alternativa habría sido una sección `## 📊 Cronogramas` en `agenda.md` con sintaxis indentada.
**Decisión**: cada cronograma vive en `cronos/crono-<nombre>.md` dentro del proyecto. `agenda.md` solo lo lista bajo `## 📊 Cronogramas` con un link al fichero.
**Razón**: un cronograma tiene jerarquía (tareas-padre con hijos), dependencias (`after:`), fechas + duraciones por hoja, y un Gantt. Meter eso en `agenda.md` haría el parser de citas mucho más complejo. Separarlo permite que el parser de cronos sea independiente.
**Consecuencias**: hay un quinto tipo de "cita" (cronograma) que aparece en `.ics` (próxima hoja con deadline) pero su edición es vía `crono <subcomando>` o tocando `cronos/crono-*.md`, no en `agenda.md`.

---

## ADR-021 — `orbit doctor` como gate pre-commit
**Estado**: VIGENTE (desde v0.23)
**Decisión**: antes de cada `orbit commit`, doctor ejecuta una validación (sintaxis de agendas/logbooks, ics_buckets, frescura de .ics, citas con orbit-id huérfanos, etc.). Si hay errores, muestra la línea problemática y pregunta `[s/N]` antes de continuar.
**Razón**: capturar errores de edición manual (alguien tocando `agenda.md` con un editor genérico) antes de que se commiten y propaguen a HTML/.ics.
**Consecuencias**: `doctor` es el único validador "oficial" — si un check pasa doctor, el resto del sistema lo acepta. Añadir un check nuevo es añadirlo a `core/doctor.py` y queda automáticamente en el pre-commit gate.
**Override**: cuando el usuario sabe que un warning es benigno, responde `[s]` y el commit procede.

---

## ADR-022 — Mensajes y prompts en español
**Estado**: VIGENTE
**Decisión**: toda la UI (prompts, errores, output de comandos, help text, CHULETA.md, TUTORIAL.md) está en español.
**Razón**: orbit es para un usuario (hispanohablante). Optimización pragmática.
**Consecuencia**: barrera de entrada alta para no-hispanohablantes. Internacionalización (`core/i18n.py` con dict por locale) es **pendiente identificado** si el usuario eventualmente quiere compartir orbit con un colega anglo. Lista de tareas de generalización en CLAUDE.md.

---

## ADR-023 — Share/import de citas puntuales vía `.ics`
**Estado**: VIGENTE (desde v0.33)
**Decisión**: `orbit ics-share` exporta un VEVENT para attach a email; `orbit ics-import` lee un `.ics` (fichero o portapapeles) y crea una cita.
**Scope explícito**: solo citas puntuales, no series recurrentes. RRULE de entrada se ignora; recurrentes de salida exportan solo la próxima ocurrencia.

---

## ADR-024 — Ficheros tracked: copia versionada en orbit-ws con refresh automático
**Estado**: DEROGADA por **ADR-026** (v0.36, 2026-05-14). Mantenida aquí como histórico de razonamiento.
**Contexto**: hay ficheros markdown que evolucionan y viven *fuera* del workspace de orbit (DECISIONS.md en el repo del código, drafts compartidos con colaboradores, planes vivos). Querías versionarlos en orbit-ws y tener el cloud actualizado sin re-importación manual tras cada edición.
**Decisión (v0.34)**: dos modos de importación distintos para notes y highlights:

- **Static** (`--file`): copia única, fechada en el filename, congelada.
- **Dynamic / tracked** (`--track`): mirror sin fecha en `notes/<slug>.md`, registrado en `.orbit-tracked.json` por proyecto. El pre-commit hook re-importa el fichero si el origen cambió. Sólo `.md`. Frontmatter `orbit_tracked_from: <path>` como pista humana.

**Detección de conflictos** (cuatro escenarios): clean / refresh / dest_tampered / conflict; los dos últimos abortaban el commit.

**Por qué se derogó**: dos puntos de fricción reales durante el primer mes de uso:
1. Cross-links rotos — DECISIONS.md → RING.md no resolvía si RING.md no estaba también tracked.
2. Edición desde Obsidian sobre el mirror → abort en commit. Correcto pero friccional.
La copia versionada en git de orbit-ws sí era valor (historia local), pero el precio (4-scenario + abort + frontmatter + sólo-md-only) era alto para una característica usada con 3-4 ficheros típicamente. ADR-026 mantiene el espíritu (verdad fuera + ventana dentro + render al cloud) pero baja el coste a un symlink relativo.

**Tradeoff considerado en v0.34** (revisado en v0.36): symlinks rechazados entonces por (cross-volume / clone público / OneDrive sync). En v0.36 se reabrieron tras confirmar que el workspace es local-only (sin cloud sync), los clones son raros y bajo control del usuario, y el repo público es `~/orbit/` (público) — `~/🚀orbit-ws/` (privado, sin terceros que lo clonen).

---

## ADR-026 — Notes: modelo propia/externa con symlinks
**Estado**: VIGENTE (desde v0.36, 2026-05-14). Reemplaza ADR-024.
**Contexto**: tras un mes con el sistema de tracked-con-copia de v0.34, dos puntos de fricción concretos (ver ADR-024): cross-links rotos a no-tracked y abort-on-commit cuando editas el mirror sin querer desde Obsidian. La copia versionada en orbit-ws era valor menor (el repo fuente ya tiene su propia historia git en la mayoría de casos reales).
**Decisión**: simplificar a un único eje **propia / externa** basado en *dónde vive la verdad del fichero*:

- **Propia** — vive entera en el workspace, en `notes/<name>.md`. El usuario la crea, la edita, la versiona. Sin registry.
- **Externa** — vive fuera; orbit guarda un **symlink relativo** en `notes/<basename>` apuntando al fuente. El registry `.orbit-tracked.json` (esquema `{"files": {<name>: <source_path>}}`) lista qué externas hay para que render sepa cuáles publicar al cloud.

Editar la externa desde Obsidian escribe en el fuente directamente. No hay refresh, no hay 4-scenario, no hay abort. Render lee el fuente al momento; un mirror gitignored en `.cache/notes/<proj>/` actúa de fallback si el fuente no es accesible (mismo patrón que `.cache/ics/` de ADR-025).

**Comando**: `orbit track <proj> <fullpath>` (alias `note <proj> <title> --track --file <path>`). Eco de confirmación `local? <dir>` + `note? <basename>`. `untrack` borra el symlink, deja el fuente intacto.

Además, `note --from <path>` para el caso "cópiame el contenido de un fichero externo como punto de partida, pero la nota es **mía** desde el primer momento" (Drive USC compartido, email, draft de un colega que vas a hacer tuyo). Es el reemplazo del modo "static snapshot" sin reintroducirlo como modo separado.

**Migración v0.34 → v0.36** (`orbit tracked migrate`): para cada entry v0.34 con copia idéntica al fuente, borra la copia y crea symlink. Si la copia diverge, aborta para resolución manual. Idempotente.

**Consecuencias positivas**:
- Una sola verdad (el fuente externo), sin duplicación que pueda divergir.
- Edits en Obsidian fluyen al fuente, sin fricción.
- Render más simple, doctor más simple, sin pre-commit refresh hook.
- Cross-links entre externas funcionan automáticamente (siblings en `notes/` a través del symlink).
- ~200 LOC menos en `core/tracked.py` + tests.

**Consecuencias negativas**:
- Pierdes la "historia git en orbit-ws" del contenido tracked. Mitigación: el repo fuente ya la tiene en la mayoría de casos (`~/orbit` es git, repos colaborativos son git).
- En migración a otro Mac, hay una ventana entre clonar `~/orbit` y `~/🚀orbit-ws` donde los symlinks están rotos. Doctor lo flagea.
- Cross-links a ficheros NO trackeados se rompen silenciosamente en cloud HTML. Mitigación: render emite warning con la lista.
- Si el fuente desaparece y el cache local no existe, render salta esa nota con warning.

**Tradeoff considerado**:
- Mantener v0.34 (rechazado — la fricción supera el valor de la copia versionada).
- Symlink de directorio único `notes/orbit-src/` → `~/orbit/` (rechazado — expone todo el repo fuente al vault, no solo lo trackeable; mezcla visible y publishable).
- Stub files con metadata + sin copia + manifest (rechazado — Obsidian no abre el fuente, hay que navegar fuera del vault).
- Lazy refresh en render manteniendo la copia (rechazado — sigue siendo dos artefactos a sincronizar).

**Where lives**: `core/tracked.py` (~80 líneas, reescrito), `core/tracked_migrate.py` (one-shot), tests en `tests/test_tracked.py`, doctor check en `core/doctor.py`, render integration en `core/render.py::_resolve_external` + `.cache/notes/<proj>/`.

---

## ADR-025 — Copia local gitignored de `.ics` por workspace
**Estado**: VIGENTE (desde v0.34)
**Contexto**: el `.ics` es **artefacto derivado** de `agenda.md` (la verdad). Tener historia git del calendario sería útil ("¿qué cambió ayer?"), pero versionarlo contamina el repo: doblas el diff por cada edit lógico (agenda + 1-3 buckets + per-project), y abres la puerta a que `.ics` y `agenda.md` queden desfasados dentro de un commit.
**Decisión**: `core/ics.py::write_workspace` escribe a **dos sitios**:

- `<workspace>/.cache/ics/` — copia canónica local, **gitignored**. Tiene `.ics` + `.ics.snapshot` (trail para diff). Vive bajo `.cache/` (genérico, ya en `.gitignore`).
- `cloud_root/calendar/` — copia publicada para Calendar.app. Solo `.ics`, sin snapshots (no aportan valor a subscribers y ensucian sync OneDrive).

Las snapshots viven **solo en local** — son artefacto interno del diff, irrelevantes para la suscripción.

El comando **`orbit ics --diff`** renderiza in-memory y compara contra el mirror local. Muestra added/removed/changed por UID con SUMMARY humano, deduplicado entre buckets y per-project. Es el sustituto declarativo de lo que sería `git diff` sobre un `.ics` versionado.

**Consecuencias positivas**: historia "qué cambiará en el próximo render" disponible sin contaminar git; offline-friendly (el mirror sobrevive caídas de cloud sync); inspección con herramientas estándar (`cat`, `diff`).
**Consecuencias negativas**: doble escritura por render (~50 ms extra, despreciable); un directorio nuevo en cada workspace.
**Tradeoff considerado**: versionar `.ics` en git (descartado — doble diff, drift posible); snapshot solo en cloud (descartado — pierdes diff offline).

**Where lives**: `core/ics.py::_local_mirror_dir`, `core/ics.py::diff_workspace`, `orbit.py::cmd_ics` (rama `--diff`).

---

## ADR-028 — Cronograma como task-compuesta (extensión del sistema task)
**Estado**: VIGENTE (decisión 2026-05-15, Fase 2 del plan en `MODULES.md §5`). Complementa (no deroga) [ADR-020](#adr-020--cronograma-como-fichero-propio-no-secci%C3%B3n-de-agendamd).

**Contexto**: ADR-020 estableció que cada cronograma vive en su propio fichero `cronos/crono-<nombre>.md` y no se inline-a en `agenda.md`. Esa decisión es **física** (dónde viven los datos) y sigue vigente. Lo que faltaba era una decisión **conceptual** sobre qué ES un cronograma en el modelo de citas: en la documentación anterior aparecía como "quinto tipo" paralelo a task/ms/ev/reminder (CLAUDE.md lo llama así), pero su CRUD no comparte interfaz con los otros 4 — no tiene `add/drop/edit/list/log/done` uniformes, sino su propio set de 9 verbos (`add/show/edit/check/list/done/reindex/gantt/mermaid`).

**Decisión**: cronograma se modela como **task-compuesta** — una extensión del sistema `task`, no un tipo paralelo. CLI canónico: `orbit task crono <sub>`. `orbit crono <sub>` se mantiene como atajo top-level por uso diario (mismo patrón que `orbit deliver` ↔ `orbit cloud deliver`).

**Razón**: una task hoy puede tener título, fecha, status (pending/done/cancelled), recurrencia y ring. Una task-compuesta añade subtareas con índices jerárquicos, dependencias `after:`, duración por hoja, fechas calculadas (no inputadas) y visualizaciones. Es estrictamente más, no algo paralelo. La fusión conceptual con `task` ordena el modelo mental (cinco citas → cuatro tipos + composite); la separación física (ADR-020) sigue justificándose por la complejidad propia del fichero `cronos/`.

**Consecuencias**:
- Inmediatas (Fase 2 sub-paso 3.1, commit `5828196`): el CLI ya expone ambas formas. Internals de `core/cronograma.py` intactos.
- Pendientes (sub-paso 3.2): diseñar el vínculo modelo entre la task-padre en `agenda.md` y `cronos/<name>.md`. Decisiones abiertas: ¿atributo `composite: <name>` en la línea de task?, ¿done-cascading?, ¿`task crono add` crea ambos artefactos?, ¿`task crono drop` los borra a la vez? Salida natural: un futuro ADR cuando esto se decida.
- Pendientes (sub-paso 3.3): ejecución del 3.2 + script one-shot de migración para crear la task-padre faltante en los cronogramas existentes de cada workspace.
- Las menciones a "quinto tipo de cita" en CLAUDE.md y CHULETA.md deben repasarse cuando 3.2 cierre — ahora siguen ahí porque describen el comportamiento actual (cronograma sigue apareciendo en `.ics` con su propio bucket).

**Tradeoff considerado**: embed total en `agenda.md` (cronos indentado en `## ✅ Tareas` con metadata inline). Descartado: rompe `agenda_cmds.py`, exige migración de datos en ambos workspaces y elimina la separación que ADR-020 justifica.

**Where lives**: `core/cronograma.py` (motor), `orbit.py::_add_crono_subparsers` (helper CLI reusable), `orbit.py::cmd_crono` (dispatcher polimórfico que lee `action` o `crono_action`).

---

## ADR-027 — Ring desacoplado: ring.json + daemon EventKit + launchd
**Estado**: VIGENTE (desde v0.35)
**Contexto**: las alarmas de calendarios suscritos (`.ics` con `VALARM`) no son fiables — macOS muestra alarmas como banner sin sonido en suscripciones; iOS las ignora a veces; el refresh es ≥5 min. Reminders.app sí tiene notificaciones system-level fiables + iCloud sync gratis a iPhone/iPad. El path antiguo (`reminders_backend: "reminders"` en v0.29) acoplaba `sync_item` → AppleScript directamente, con todos los problemas crónicos de `osascript` (timeouts, error -10025, escape de strings, app abierta requerida).

**Decisión**: arquitectura **declarativa + daemon**.

1. **`agenda.md` sigue siendo la verdad**.
2. Orbit escribe un **`ring.json`** por workspace en `<workspace>/.reminders/ring.json` (gitignored) — proyección de la ventana rolling de items con `--ring` y hora.
3. Un **daemon standalone `orbit_ring_daemon.py`** consume uno o más `ring.json` y reconcilia idempotentemente las listas de Reminders.app vía **EventKit/PyObjC** (no AppleScript). El match se hace por `[orbit:<id>]` embebido en el body del reminder; items sin orbit-tag nunca se tocan (preserva manuales del usuario).
4. **Launchd plist** (`~/Library/LaunchAgents/com.orbit.ring-daemon.plist`) con `WatchPaths` sobre cada `ring.json` + `StartCalendarInterval` 00:05 dispara el daemon automáticamente sin proceso persistente.
5. **Triggers desde orbit**: `shell_start` y `commit_post` regeneran `ring.json` (vía acción `ring_refresh` del catálogo de hooks) y lanzan el daemon en background. Cubre el caso "edito agenda sin tocar ring.json directamente".

Config en `<workspace>/orbit.json`:
```json
"ring": { "enabled": true, "days": 7, "list": "🚀orbit-ws" }
```
Default `list` = nombre del workspace (`workspace_root.name`), de forma que cada workspace tiene su propia lista en Reminders.app (alineado con el modelo "una vida = una lista" preexistente). `enabled: false` vacía la lista sin tocar otras. `days` clamped a [1, 30].

EventKit elegido frente a AppleScript: misma fiabilidad de notificaciones (Reminders.app usa EventKit internamente), sin osascript timeouts, app abierta no requerida, API estructurada testeable.

**Consecuencias positivas**: alarmas fiables en Mac e iPhone (vía iCloud sync); decoupling total orbit ↔ Reminders.app; daemon idempotente — dispararlo 10 veces o 1 vez = mismo resultado; cualquier edit de `ring.json` (launchd, hook, manual) dispara el sweep.
**Consecuencias negativas**: dependencia nueva `pyobjc-framework-EventKit`; primera vez requiere autorizar TCC el binario de Python para Reminders (`System Settings → Privacy → Reminders`); doctor incluye un check que avisa cuando hay drift.

**Tradeoff considerado**: una lista única `Orbit Ring` para todos los workspaces (RING.md original, descartado en sesión 2026-05-14 a favor de una lista por workspace — coherente con el patrón existente y permite silenciar contextos completos en horarios específicos). AppleScript-write directo (rechazado — el camino dormante v0.29 ya falló por acoplamiento + osascript fragility).

**Where lives**: `core/ring_export.py` (build + write + CLI), `orbit_ring_daemon.py` (standalone EventKit), `core/hooks_catalog.json` (acción `ring_refresh`), `core/doctor.py::_check_ring_health`, tests en `tests/test_ring_export.py`.

---

## ADR-029 — Migración a `icalendar` (PyPI) para mecánica RFC 5545
**Estado**: VIGENTE (decisión 2026-05-15, Fase 3 sub-paso A del plan en `MODULES.md §5` / `ROADMAP.md §3`).

**Contexto**: tres ficheros (`core/ics.py`, `core/ics_share.py`, `core/email.py`) implementaban su propia mecánica RFC 5545: escape de TEXT, line folding a 75 octetos UTF-8 conscientes, parser DTSTART/DTEND, VALARM TRIGGER decoding, RRULE handling, unfolding de continuation lines. ~280 ℓ de helpers de bajo nivel (`_escape`, `_fold`, `_fmt_dt_local`, `_fmt_date`, `_now_stamp`, `_alarm_block`, `_unfold`, `_unescape`, `_split_prop_line`, `_parse_dt`, `_parse_ics_dt`). El bulk del código no era acreción — era mecánica reinventada que cualquier librería madura cubre con más correctitud (TZID handling, parámetros raros, edge cases de escape en parámetros).

**Decisión**: adoptar [`icalendar`](https://pypi.org/project/icalendar/) (PyPI, 7.x) como dependencia. Borrar los helpers RFC y delegar:
- *Render*: `Event()` + `Alarm()` + `Calendar()` + `to_ical()` reemplazan `render_vevent` + `_calendar_wrapper` + helpers de format.
- *Parse*: `Calendar.from_ical().walk("VEVENT")` reemplaza los parsers ad-hoc en los 3 ficheros.

Las funciones públicas (`render_vevent`, `_calendar_wrapper`, `_parse_vevents`, `parse_first_vevent`, `_parse_ics`) **mantienen su firma externa** para no propagar el cambio fuera del paquete. Los consumers en `orbit.py`, `core/render.py`, `core/doctor.py` no se enteran.

**Razón**:
- *Correctitud*: edge cases RFC 5545 (TZID, escape de TEXT en parámetros, line folding multibyte, RRULE serialization) cubiertos por una librería testada por terceros.
- *Mantenimiento*: ~280 ℓ menos de mecánica propia; cualquier bug futuro en parsing de invitaciones reales recae en upstream.
- *Recalibración honesta de ahorro*: estimación inicial en `ROADMAP.md` (500-800 ℓ) era optimista — los ficheros tienen mucha lógica orbit (buckets, snapshots, conflict resolution, kind detection) que NO migra. Ahorro real medido: **~110 ℓ netas** en core + ~50 ℓ de tests de implementación borrados. Vale la pena igualmente por la correctitud, no por la cifra.

**Lo que NO migra** (decisión deliberada):
- Expansión per-ocurrencia en lugar de emitir RRULE en los `.ics` que orbit publica — ver [ADR-009](#adr-009--recurrencia-expandida-localmente-no-rrule-en-ics).
- `_alarm_minutes` y `_item_uid` siguen siendo orbit-side: la mecánica de "ring → minutos" y la estabilidad de UIDs son contratos orbit, no RFC.
- Floating-local time en DTSTART (sin TZID, sin Z) — ver [ADR-011](#adr-011--ics-floating-local-time-sin-tzid). `icalendar` respeta `datetime` naive.

**Consecuencias**:
- Dependencia nueva: `icalendar` añadida a `DEPENDENCIES.md §3` (sube de 2 a 3 deps externas en core). `icalendar` tiene a su vez `python-dateutil` y `tzdata` como dependencias transitivas; con eso queda preparado el terreno para Fase 3.B (sustituir hand-rolled recurrence con `python-dateutil.rrule`).
- 1 byte-diff cosmético en el output: `VALARM TRIGGER` para 0-min alarmas emite `P0D` en lugar de `-PT0M` (RFC-equivalentes; Calendar.app / iOS Reminders los aceptan ambos por igual).
- Tests de implementación borrados (no comportamiento): 9 en `test_ics.py` + 4 en `test_ics_share.py` + 4 en `test_email.py` = 17 tests del helper RFC. Suite 1553 → 1536 sin regresiones de comportamiento.

**Tradeoff considerado**: mantener el código hand-rolled. Descartado: tres parsers RFC independientes en tres ficheros, cada uno con su propia idea de unfolding/escaping, era exactamente el tipo de deuda que el plan de simplificación busca acometer.

**Where lives**: cambios en commits `f63f7ac` (`core/ics.py`), `5223dbd` (`core/ics_share.py`), `40d4a93` (`core/email.py`).

---

## ADR-030 — Migración a `python-dateutil` para la mecánica de recurrencia
**Estado**: VIGENTE (decisión 2026-05-15, Fase 3 sub-paso B del plan en `MODULES.md §5` / `ROADMAP.md §3`).

**Contexto**: `core/agenda_cmds._next_occurrence` (58 ℓ) calculaba "siguiente ocurrencia" para 8 patrones de recurrencia (`daily`, `weekly`, `monthly`, `weekdays`, `every-N-{days,weeks,months}`, `first-X`, `last-X`) usando aritmética manual con `datetime.timedelta` + `calendar.monthrange`. El path delicado era `monthly` con clamp del 31 al último día del mes corto (31-Jan + 1 mes → 28-Feb), implementado a base de `min(base.day, monthrange(...)[1])`. Los `first-X` / `last-X` exigían un while-loop sobre los días del mes destino.

**Decisión**: adoptar [`python-dateutil`](https://pypi.org/project/python-dateutil/) como dependencia directa y reescribir `_next_occurrence`:
- `monthly` / `every-N-months` → `relativedelta(months=N)` (clamp natural automático).
- `weekdays` → `rrule(DAILY, byweekday=(MO,TU,WE,TH,FR))`.
- `first-X` / `last-X` → `rrule(MONTHLY, byweekday=X, bysetpos=±1)`.
- `daily` / `weekly` / `every-N-{days,weeks}` siguen con `timedelta` (ya eran one-liners).

La firma `_next_occurrence(due, recur, done_date) → str` se mantiene; los 6 callers externos (`ring.py`, `ring_export.py`, `agenda_view.py`, `ics_share.py`, `ics.py`) no se enteran.

**Razón**:
- *Correctitud*: el clamp de `monthly` y el manejo de `first-X`/`last-X` son lógica delicada que `relativedelta` y `rrule` cubren con semántica testada por una librería madura. La aritmética manual con `monthrange` funcionaba pero era frágil — cualquier edit accidental podía romper el clamp.
- *Coste cero de dependencia*: `python-dateutil` ya estaba en el árbol como transitiva obligatoria de `icalendar` (ADR-029). Promoverla a directa solo añade un `import` explícito en `DEPENDENCIES.md §3`; no aparece ningún paquete nuevo en `pip list`.
- *Coherencia con la dirección del plan*: 3.A ya delegó la mecánica RFC 5545 a una lib; 3.B delega la mecánica de recurrencia. Ambos pasos siguen el mismo principio.

**Lo que NO migra** (decisión deliberada):
- Constantes y gramática: `VALID_RECUR`, `_EVERY_RE`, `_POS_RE`, `_normalize_recur`, `is_valid_recur` — esa es **gramática orbit** (cómo el user escribe `🔄every-2-weeks` en `agenda.md`), no semántica calendar; queda donde está.
- Expansión en `core/ics.py::_expand_dates` — sigue usando `_next_occurrence` en un loop. Por [ADR-009](#adr-009--recurrencia-expandida-localmente-no-rrule-en-ics) orbit emite VEVENTs por-ocurrencia en lugar de RRULE en los `.ics`; ese contrato no cambia.

**Consecuencias**:
- Dependencia `python-dateutil` registrada como directa en `DEPENDENCIES.md §3` (3 deps externas en core: `markdown`, `pyobjc-framework-EventKit`, `icalendar`, `python-dateutil` — bueno, técnicamente 4, pero las 2 últimas comparten árbol de transitivas).
- Net: −13 ℓ en `core/agenda_cmds.py` (lejos de las 200-400 ℓ estimadas en el ROADMAP). El ROADMAP era optimista porque la mecánica de recurrencia estaba concentrada en una sola función pequeña; el resto del fichero es lógica orbit que no migra. Igual que en 3.A, la ganancia real es **correctitud y claridad**, no LOC.
- Tests sin cambios — los 12 casos de `TestNextOccurrence` (incluyendo el clamp 31-Jan → 28-Feb) pasan byte-idénticos. No fue necesario añadir ni borrar ningún test.

**Tradeoff considerado**: dejar la aritmética manual. Descartado: 58 ℓ de while-loops y `monthrange` para algo que la lib cubre con 3 ó 4 expresiones declarativas, y con coste real de dependencia = 0 (ya estaba transitivamente).

**Where lives**: refactor en commit `e130c38` (`core/agenda_cmds._next_occurrence`, `_WEEKDAY_NAMES` → `_WEEKDAY_RRULE`).

---

## ADR-031 — Partir `core/agenda_cmds.py` en subpaquete `core/agenda/`
**Estado**: VIGENTE (decisión 2026-05-15, Fase 3 sub-paso C del plan en `MODULES.md §5` / `ROADMAP.md §3`).

**Contexto**: `core/agenda_cmds.py` acumuló **2202 ℓ y 89 funciones top-level** mezclando gramática de recurrencia, line parsers/formatters, IO de `agenda.md`, helpers de selección interactiva, lifecycle CRUD (validate / ask / advance / ring hooks), 22 entry points públicos `run_*`, y el hook de startup. Era el fichero más grande del repo después de `orbit.py`, y la sección "Lifecycle helpers" (~620 ℓ) en particular era difícil de localizar sin abrir el fichero entero. **21 ficheros externos importan de él** (orbit.py, ring.py, ring_export.py, ics.py, ics_share.py, agenda_view.py, panel.py, doctor.py, email.py, archive.py, stats.py, inbox.py, reorganize.py, cronograma.py, project_view.py, shell.py + tests + scripts), así que la partición tiene que cuidar la compatibilidad de imports.

**Decisión**: partir en **6 módulos** bajo el subpaquete `core/agenda/`, agrupados por responsabilidad:

| Módulo | LOC | Contenido |
|---|---:|---|
| `recurrence.py` | 140 | Gramática + `_next_occurrence` + `_advance_to_today_or_future` |
| `io.py` | 405 | `_read_agenda`/`_write_agenda` + line parsers/formatters + validators |
| `display.py` | 212 | `_display_*` + `_select_*` + `event_*_urls` + `event_indicators` |
| `lifecycle.py` | 844 | `_TYPE_CONFIG` + generic CRUD + ring hooks + validate + ask helpers |
| `runners.py` | 567 | `run_task_*` (6) + `run_ms_*` (6) + `run_ev_*` (5) + `run_reminder_*` (5) |
| `startup.py` | 118 | `startup_advance_past_recurring` |

`core/agenda_cmds.py` queda como **shim de 28 ℓ** que inyecta cada símbolo del paquete (incluyendo `_underscore` privates) en su namespace vía `setattr(self, name, getattr(core.agenda, name))`. Esto preserva `from core.agenda_cmds import _read_agenda, _next_occurrence, ...` para los ~20 callers existentes sin pedirles que migren todavía.

**Razón**:
- *Localización*: cada bloque conceptual tiene un home; la gramática de recurrencia ya no vive entreverada con `_TYPE_CONFIG` ni con `_display_event`. Buscar dónde ajustar el VALARM ring → mira `lifecycle.py`, no escanea 2200 ℓ.
- *Sin riesgo de breakage*: el shim mantiene compat 100%. Las 21 importaciones externas siguen funcionando. La suite (1536 tests) pasa sin tocar ningún test.
- *Preparación para 4.B*: el seam `orbit/api.py` previsto en Fase 4.B se construirá sobre los runners. Tenerlos en su propio módulo (`runners.py`, 567 ℓ) hace ese paso directo.

**Lo que NO se hizo** (deliberado):
- *Migrar los 21 callers* para que importen de `core.agenda.<submódulo>` directamente. Sería un commit grande tocando muchos ficheros sin valor inmediato — el shim cubre el caso sin tocarlos. Migración incremental queda para cuando 4.B reescriba consumers.
- *Partir aún más fino* (un módulo por kind: `task.py`, `ms.py`, `ev.py`, `reminder.py`). Considerado y descartado por el usuario el 2026-05-15: 11 módulos pequeños con mucho cross-import era peor ratio coste/beneficio que 6 módulos con responsabilidad clara.
- *Borrar funciones intactas*: ninguna función desaparece. Esto es **reorganización**, no consolidación. El número absoluto de líneas sube ~170 ℓ por los docstrings de cada nuevo módulo y los imports por-fichero; eso es coste explícito asumido.

**Consecuencias**:
- Una pequeña limpieza colateral: `core/email.py` importaba `resolve_file` de `core.agenda_cmds` (re-export accidental de `core.log` que sobrevivía solo porque `agenda_cmds.py` tenía `from core.log import ... resolve_file` en sus imports). Corregido al import directo en `email.py`.
- Net del fichero shim: 2202 → 28 ℓ (−2174). El subpaquete suma 2378 ℓ. **Total +176 ℓ** — pero el problema que 3.C resolvía no era LOC, era el monolito.
- Suite sin cambios (1536 → 1536, sin regresiones).

**Tradeoff considerado**: dejar el monolito + añadir comentarios de sección. Descartado: los comentarios no resuelven el problema de localización ni preparan el seam para Fase 4.B.

**Where lives**: refactor en commit `1db9fba`. Subpaquete en `core/agenda/{recurrence,io,display,lifecycle,runners,startup}.py` + `__init__.py`. Shim en `core/agenda_cmds.py`.

---

## ADR-032 — Seam `core.api` + split parcial de `_build_parser`
**Estado**: VIGENTE (decisión 2026-05-15, Fase 4 sub-paso B del plan en `MODULES.md §5` / `ROADMAP.md §4`).

**Contexto**: el ROADMAP §4.B prometía dos cosas en un sub-paso: (a) un seam estable `orbit/api.py` con funciones puras consumibles por hooks/scripts externos, y (b) reducir `orbit.py` de 2200 a ~800 ℓ partiendo `_build_parser`. Tras 3.C los runners de `core.agenda` ya cumplían un rol de seam parcial, así que la decisión de qué shape darle al API y cuánto del CLI dispatcher tocar era abierta. La estimación 2200→800 era además optimista (lección registrada en `feedback_orbit_refactor_lessons` tras Fase 3).

**Decisión**: tres elementos concretos:

1. **`core/api.py` con shape pura, no fachada de nombres** (4 add + 2 complete + 4 drop). Cada función:
   * Valida sus argumentos. Errores → `raise ValueError` (no exit codes).
   * Ejecuta la lógica de datos (read agenda → mutar → write agenda).
   * Devuelve el item dict (o tupla `(item, next_or_None)` para complete/drop con recurrencia).
   * **No imprime, no agenda ring scheduling, no toca Google sync**. Esos son CLI concerns que viven en los wrappers de `core.agenda.lifecycle` y `core.agenda.runners`.

2. **Path = `core/api.py`, no `orbit/api.py`** como sugería el ROADMAP. `orbit.py` es un script, no un paquete; todo lo importable en el repo vive bajo `core/`. Mantener convención.

3. **Split parcial de `_build_parser`** en `core/parsers/` con tres ficheros: `_helpers.py` (la clase `_OrbitParser` + 8 `_add_*_args`), `agenda.py` (los 4 verbos task/ms/ev/reminder), y el resto en `__init__.py`/orbit.py. orbit.py baja 2303 → 2072 ℓ.

**Razón**:
- *Pure shape over fachada*: el usuario explícitamente eligió "API verdaderamente pura" sobre la opción más conservadora (aliasing de runners). La motivación: scripts externos pueden invocar `core.api.add_task("proj", "do X")` sin captar prints ni mockear stdout.
- *Errores como excepciones*: las funciones puras son testables sin parsear stdout. El runner CLI las captura con `try/except` y traduce a wording legacy vía `_translate_api_error`.
- *Scope incompleto deliberado*: `edit_*` y `log_*` quedan fuera del API. El primero arrastra la maquinaria de occurrence-vs-series con preservación de structured notes (📋 / 🚪); el segundo es trivial (`core.log.add_entry`). Ninguno entra en el 80/20 de "qué pide un script externo".
- *Split parcial sobre split total*: extraer solo el bloque agenda + helpers da el grueso del valor de reorganización. Cada uno de los ~30 bloques restantes en `_build_parser` añade ~10 ℓ de boilerplate al subpaquete por cada ~15 ℓ que saca de orbit.py — ratio decreciente. La estimación 2200→800 era optimista.

**Lo que NO se hizo** (deuda explícita):
- `core.api.edit_*` / `core.api.log_*`. Si emerge un consumer externo claro, se añaden en C2-bis.
- Refactor de `_generic_drop` para usar `core.api.drop_*`. La lógica CLI (interactive confirmation, advance-in-place de reminder, ring cleanup, logbook entry) está demasiado entrelazada para separar sin triplicar el diff. La API existe y funciona; el flow CLI sigue usando el código legacy.
- Resto del split de `_build_parser` (~30 subparsers / ~470 ℓ). Futuro C4-bis.

**Consecuencias**:
- 5 commits en Fase 4.B: `6e3b464` (api.add_*), `2ad4c73` (api.complete_*/drop_*), `3ccf3e8` (ics share/import via argv rewrite — cierra deuda 4.A), `af7397f` (split parcial de `_build_parser`), `<este>` (docs).
- Net del repo: `core/api.py` +405 ℓ + `core/parsers/` +300 ℓ + orbit.py −231 ℓ + lifecycle/runners deltas. **~+500 ℓ totales** sobre el repo. La ganancia real es **API contractual estable** + **localización del argparse**, no reducción de LOC.
- Suite sin cambios (1536 → 1536, ninguna regresión).
- Deuda 4.A resuelta: `orbit ics share` / `orbit ics import` aceptados vía argv rewrite en `_fix_argv` (no via argparse subparsers — argparse no combina positional + flags + add_subparsers; el rewrite es coherente con el patrón `add task → task add` ya existente).

**Tradeoff considerado**: opción A (fachada de nombres) habría sido coste mínimo pero entregaría una "API" que es solo `add_task = run_task_add`. El user eligió shape diferente — más trabajo, más valor real para scripts externos.

**Where lives**: `core/api.py`, `core/parsers/{_helpers,agenda}.py`, `orbit.py::_fix_argv` (argv rewrite), `core/agenda/lifecycle.py::_generic_add` (CLI wrapper sobre el API).

---

## ADR-033 — Separación `core/` (writers) vs `views/` (readers)
**Estado**: VIGENTE (decisión 2026-05-16, refactor en 4 commits independientes).

**Contexto**: tras los refactors previos (satellites/, link/import, doctor 3-way) `core/` acumulaba 42 módulos mezclando dos roles muy distintos: los **writers de la verdad** (mutan `agenda.md`, `*-project.md`, `log`, `notes`, `inbox`, `registry`, `orbit.json`) y los **readers que producen artefactos derivados** (consumen la verdad y emiten HTML, `.ics`, `ring.json`, reports de doctor). El usuario lo expresó como dificultad para "seguir la lógica de inferencia": al abrir `core/` no era posible distinguir de un vistazo qué módulos pueden mutar el estado y cuáles sólo lo leen.

La alternativa considerada — mantener todo en `core/` y documentar el rol en MODULES.md — se descartó porque la documentación deriva del árbol, no al revés: si la estructura lo hace explícito, no hace falta acordarse de leer una tabla.

**Decisión**: extraer cuatro readers a un paquete hermano `views/`, con un subpaquete por extensión:

```
views/
  render/render.py + orbit.css   (era core/render.py)
  doctor/doctor.py               (era core/doctor.py)
  cal/ics.py + cal/share.py      (era core/{ics,ics_share}.py)
  ring/export.py + ring/parse.py (era core/{ring_export,ring}.py)
```

Regla unidireccional: **`core/` no importa de `views/` en top-level**. Los imports lazy (dentro de cuerpos de función) son aceptables para hook actions, wrappers cloud, checks pre-commit, scheduling legacy y el seam API. La regla queda escrita en [RULES.md](RULES.md).

Los **tipos compartidos** entre los dos lados (e.g. la dataclass `Issue` usada por `views.doctor` y `core.cronograma`) viven en `core/types.py`, no en `views/`, para evitar aristas conceptuales.

**Razón**:
- *Esquema mental*: al abrir el repo, `core/` es ahora "writers + infra" y `views/` es "readers que proyectan a artefacto". El árbol responde a la pregunta de un vistazo.
- *Paralelismo con satellites/*: mismo patrón estructural (subpaquete por unidad funcional). El proyecto ya tiene dos hermanos a `core/` (`satellites/` desde 2026-05-15, `views/` desde 2026-05-16) con reglas de acoplamiento explícitas.
- *Lazy aceptable*: la prohibición pura "core no importa views jamás" obligaría a hookificar los pocos sites legítimos sin valor real. Aceptar el lazy es pragmático y suficiente para que el árbol cuente la historia.

**Lo que NO se hizo** (deuda explícita):
- *Mover viewers de shell* (`panel`, `agenda_view`, `project_view`, `stats`, `search`, `list_entries`, `ls`) a `views/`. Producen salida al shell, no artefacto en cloud; quedan en `core/`.
- *Hookificar los 8-10 sites lazy `core → views`*. Cada uno tiene una razón legítima (orquestación, no eventos asíncronos). La regla acepta el lazy.
- *Colapsar `views/render/render.py` y `views/doctor/doctor.py` a planos `views/render.py` y `views/doctor.py`*. Hoy el subpaquete es innecesario (1 .py dentro); el plan es que `doctor` se parta en sub-doctores (log/agenda/ficheros/sistema) y entonces el subpaquete se justifica.
- *Satélite del render*. Considerado y descartado en la auditoría: render lee mucha estructura del workspace y no es un daemon — encaja como reader, no como satélite.

**Consecuencias**:
- 4 commits atómicos: `ec6a624` (render F1), `ce48e72` (doctor F2 + Issue → core/types.py), `55c5ec2` (cal F3), `e81b103` (ring F4).
- Suite invariante: 1541 passed, 1 skipped en cada fase.
- Net del repo: 0 líneas borradas o añadidas (sólo `git mv` + renombre de imports). La ganancia es de claridad, no de capacidad.
- Hook catalog: 2 acciones renombran su `"module"`: `ics_emit_workspace` (a `views.render.render`) y `ring_refresh` (a `views.ring.export`).

**Tradeoff considerado**: la división writers/readers no es única — también cabría "puro vs side-effect", o "interno vs API". Se eligió writers/readers porque captura la intuición del usuario ("la verdad" vs "lo que se deriva de ella") y se mapea a un test sencillo: ¿este módulo cambia `.md`/`.json` del workspace? Si sí → core. Si no, y sólo emite → views.

**Where lives**: `views/{render,doctor,cal,ring}/`, `core/types.py`, [RULES.md](RULES.md), `core/hooks_catalog.json`. Memoria viva en `project_orbit_views` (snapshot 2026-05-16).

---

## ADR-034 — `save` como verbo de cierre + chain commit_post unificado
**Estado**: VIGENTE (decisión 2026-05-16, 4 commits: `e162257`, `7f49ef2`, `01b09a6`, `f0c6af8`).

**Contexto**: el comando `orbit commit` arrastraba significado git ("git commit con extras") que ya no capturaba lo que la operación hace: validar (doctor) + versionar (git commit) + proyectar (cloud HTML + .ics + Reminders.app). El nombre engañaba y, a la vez, el flujo interno escondía la mitad de las cosas: doctor estaba inline en `run_commit`, render era side-effect de `cloudsync_push_background`, ICS estaba tres niveles bajo el commit_post chain (vía `after_render`). El chain visible en `hooks_catalog.json` no contaba la historia real de lo que pasa al cerrar el trabajo.

**Decisión**: dos cosas combinadas.

1. **Rename público a `save`**:
   - `orbit save` es el verbo canónico; `orbit commit` queda como alias legacy (patrón ya usado en `link/track`, `import/deliver`).
   - Strings UI ("Mensaje del save", "Confirmar save?", "Save realizado", "sin save"), shell COMMANDS, docs (CHULETA/TUTORIAL/README/HOOKSYSTEM) actualizados.
   - **Internos intactos**: `run_commit`, `cmd_commit`, hook chains `commit_pre/post/offer`, `_git_commit()` se mantienen — el blame/log de git histórico habla de "commit", y el git real sigue siendo git commit.

2. **Limpieza del chain en 3 sub-fases (A, B, C)**:
   - **A** — Doctor declarativo: `_action_doctor_check_save` en `views/doctor/doctor.py`, crítica en `commit_pre.pre`. El usuario rechaza interactivamente → action devuelve `ok=False` + critical=True → `_chain_aborted` aborta el save. En no-tty: warning + continúa. Borrado del bloque inline en `run_commit` (~25 ℓ).
   - **B** — Render como post-action propia: `cloudsync_push_background` → `render_changed_background` (módulo `views.render.render`). Las funciones `sync_to_*` salen de `core/cloudsync.py` y pasan a `views/render/render.py` con nombre claro (`render_changed_to_cloud*`, `render_all_to_cloud`). `cloudsync.py` queda con sólo los status helpers (`_write/_read_sync_status`, `startup_cloud_check`, `check_cloud_sync`).
   - **C** — ICS a `commit_post` directo: `ics_emit_workspace` sube de `after_render` (chain eliminado) a `commit_post.post`. `render_changed`/`render_all` ya no disparan ningún chain. `_action_ics_emit_workspace` resuelve `cloud_root` por sí mismo si no viene en ctx. **Cambio observable**: `orbit render` manual ya no regenera los `.ics`; usar `orbit ics --workspace` aparte.

Estado final del chain:
```
fire("commit_pre"):  cloud_imgs_process · cronograma_log_completed · doctor_check_save (CRITICAL)
[git commit]
fire("commit_post"): render_changed_background · ics_emit_workspace · ring_refresh
```

**Razón**:
- *Save captura mejor "guardar el estado"*. La metáfora editorial (Ctrl+S) es universal; "commit" arrastra jerga git que no captura el workflow.
- *Cada acción visible y skippeable*. `orbit save --help` expone `--no-doctor-check-save`, `--no-render-changed-background`, etc. — gratis vía `add_chain_flags`. Antes, las acciones sepultadas no se podían saltar.
- *El catálogo cuenta la historia*. Quien lee `hooks_catalog.json` ve las 3 pre + 3 post sin tener que escarbar en `run_commit` ni en `cloudsync.py` para descubrir qué pasa de verdad.
- *Internos vs UX separados*. Renombrar sólo la cara visible (fase F1 público) deja el `git log/blame` legible — los commits históricos hablan de "commit" porque hablaban de git commit; la fase F2 (rename interno) queda opcional para más adelante.

**Lo que NO se hizo** (deuda explícita):
- F2 interno: `run_commit→run_save`, `cmd_commit→cmd_save`, chains `commit_pre/post/offer→save_pre/post/offer`. Coste alto (bindings legacy en hooks_catalog para no romper `orbit.json` del usuario), valor bajo (sólo cosmético en código). Aplazado sin compromiso.
- Mover `cloudsync.py` entero a `views/render/`: el módulo se quedó con utilidades de status + check. Aceptable.

**Consecuencias**:
- Cambio menor de exit code: cancelar save por rechazo del doctor devolvía exit 0 (no-error); ahora exit 1 (chain abortado). Coherente con "el usuario abortó a propósito".
- Mensaje cambia: `Sincronización al cloud en background` → `Render al cloud en background`.
- `orbit render` manual emite un mensaje informativo ("`.ics` no regenerados — `orbit ics --workspace` si los necesitas").

**Tradeoff considerado**: la opción C ("dejar `after_render` chain con ICS, sólo añadir a commit_post") fue descartada por **doble ejecución** — la action correría dos veces tras un save (una desde el subprocess de render, otra desde el shell principal). Eliminar `after_render` es lo correcto.

**Where lives**: `core/hooks_catalog.json` (`commit_pre.pre` + `commit_post.post`), `core/commit.py::run_commit`, `views/doctor/doctor.py::_action_doctor_check_save`, `views/render/render.py::{render_changed_to_cloud*, _action_render_changed_background, _action_ics_emit_workspace}`, `orbit.py::cmd_commit` (alias `save`/`commit`). Memoria viva en `project_orbit_save` (si se crea) y notas en `project_orbit_next_session`.

---

## ADR-035 — `views/secretary/` como viewers del workspace + dashboard cloud unificado
**Estado**: VIGENTE (decisión 2026-05-16, 7 commits: `ad2e30f`, `5e79069`, `c7400e2`, `7a21dde`, `a826313`, `44b60e3`, `9e63d8d`).

> **Evolución 2026-05-19** (dashboard refactor F1–F5): `agenda-next.md`, `panel.md`, `today.md`, `agenda-today.md` y `decisions-next.md` se fusionan/borran. El dashboard hot único pasa a ser `agenda.md` (counter + Hoy + Próximos 7 días) regenerado tras cada mutación; los viewers cold se reparten por backend — `📊panel/secretary/{projects,calendar,report-summary}.md` (lee verdad) + `📊panel/ring/{ring-today,ring-next}.md` (lee `ring.json`) — y sólo se refrescan en `commit_post` / `day_open` / `orbit dash`. Ring viewers + `_ring_table` migran de `views/secretary/` a `views/ring/`. Link de proyecto en tablas → `<project>.md` (index), no `-agenda.md`. La regla "una sola fuente de verdad-derivada" se mantiene; lo que cambia es la granularidad y el agrupamiento por backend.

**Contexto**: tras introducir [ADR-033](#adr-033--separación-core-writers-vs-views-readers), `views/` ya tenía render, doctor, cal y ring. Faltaba un sitio coherente para los viewers que regeneran el dashboard del workspace (panel del día, agenda próxima, calendar, lista de proyectos): vivían inline en `orbit.py::run_dash`, mezclados con la orquestación, y emitían sus `.md` a la raíz del workspace con el nombre `agenda.md` — chocando con `{proj}-agenda.md` (la verdad escrita por el usuario en Obsidian). Y a la vez, `render.py` generaba en cloud **otro** dashboard ad-hoc (`index.html`, `proyectos.html`, `agenda.html`) con lógica paralela al que vivía localmente.

**Decisión**: introducir el concepto **secretary** como tercera familia (junto a `cartero` y `ring-daemon`), con dos cosas combinadas.

1. **`views/secretary/` con viewers puros** (regla "secretary = viewer puro"; sin orquestación, sin daemons, sin side-effects fuera del path de salida):
   - `panel.py`, `agenda_next.py`, `calendar.py`, `projects.py`, cada uno con `generate(out_path)`.
   - Outputs en `📋secretary/{panel,agenda-next,calendar,projects}.md` dentro del workspace. Rename `agenda.md → agenda-next.md` para resolver la colisión nominal con `{proj}-agenda.md`.
   - `projects.py` (nuevo): tabla markdown por tipo con Proyecto · Prio · Estado · Descripción (extraída de `## Estado actual` del project.md) · Secciones.
   - `run_dash` re-cableado: orquesta los 4 viewers, sin lógica inline.

2. **Front-page del workspace**: `workspace.md` estático en la raíz del workspace, escrito por el usuario (descripción libre) con links al dashboard. Análogo a `{proj}-project.md` por proyecto. Lo bootstrappea `bootstrap_workspace_md()` desde `orbit setup` con un template básico; no sobreescribe si ya existe.

3. **Dashboard cloud unificado (fase E2)**: render lee de secretary como fuente única.
   - `workspace.md` → `cloud_root/workspace.html` (front-page real del cloud).
   - `cloud_root/index.html` (escrito automáticamente): stub con `<meta http-equiv="refresh">` apuntando a `workspace.html` — los navegadores abren `index.html` por convención al entrar a un folder; el redirect lleva al contenido real. Permite que el nombre del fichero refleje su semántica (`workspace.md` ↔ `workspace.html`) sin perder el auto-open del browser.
   - `📋secretary/*.md` → `cloud_root/📋secretary/*.html`.
   - **Eliminadas** `render_index`, `render_proyectos`, `render_agenda` y `_render_dashboard` (~230 ℓ borradas) — su lógica vivía duplicada en secretary; cloud y local comparten ahora la misma fuente, sólo cambia el formato.

**Razón**:
- *Una sola fuente de verdad-derivada*. Antes la lista de proyectos vivía dos veces (`render_proyectos` para cloud y `secretary/projects` para local) con lógica paralela. Tras E2, vive una vez en `secretary/projects.py`; el cloud sólo proyecta a HTML.
- *Resolución de la colisión `agenda.md`*. El derivado del workspace y la verdad de proyecto compartían nombre — fuente real de confusión. `agenda-next.md` (en `📋secretary/`) las distingue.
- *workspace.md como front-page de autor*. Análogo al `{proj}-project.md`: descripción + links. Editable por el usuario, no sobrescrito por bootstrap; render lo proyecta a `workspace.html` del cloud (con `index.html` como stub redirect para que el browser auto-abra).
- *Coherencia con la metáfora oficinista*. cartero + ring-daemon + secretary cubren los tres roles auxiliares (mensajería + alarmas + dashboard).

**Lo que NO se hizo** (deuda o decisiones aplazadas):
- *Daemon background que regenere secretary periódicamente*. Hoy `dash_background_loop_start` está vivo pero sin actualizar al nuevo modelo — decisión pendiente (incondicional cada hora vs sólo si hay cambios; ver próxima sesión).
- *Más viewers en secretary* (agenda-today, today-log, start-projects, log-summary). El usuario los esbozó como dirección futura; por ahora `panel.md` consolida los tres primeros. Dividir cuando el uso lo pida.
- *Secretary no orquesta ni lanza otros satélites*. Regla acordada; aplazada la discusión sobre si secretary "lanza" cartero/ring (probablemente no — rompería el concepto de viewer puro).
- *Borrado de `panel.md`/`agenda.md`/`calendar.md` legacy en raíz*: se hizo manualmente tras E2 (no automático en código). Coherente con "no migración automática del histórico".

**Consecuencias**:
- Cambio observable: `orbit render` manual ya no regenera `.ics`; el dashboard del cloud ahora vive en `📋secretary/*.html` con `workspace.html` viniendo de `workspace.md` (+ `index.html` como stub redirect, 2026-05-16 PM).
- Acción manual ejecutada al cierre: `bootstrap_workspace_md()` invocado one-shot en orbit-ws y orbit-ps; `git rm` de los .md viejos en orbit-ws (staged para el próximo save).
- −197 ℓ netas en `render.py` por la unificación E2.

**Tradeoff considerado**:
- *E1 (mantener ambos paralelos)*: cloud generaría `index.html`/`proyectos.html`/`agenda.html` ad-hoc + también `📋secretary/*.html`. Duplicación sin valor. Rechazado.
- *E3 (no llevar secretary a cloud)*: workspace.md y secretary/*.md sólo en local. Rompe la metáfora del front-page (`workspace.md` invisible para el móvil). Rechazado.

**Where lives**: `views/secretary/{panel,agenda_next,calendar,projects}.py`, `core/setup.py::bootstrap_workspace_md`, `views/render/render.py::render_workspace_dashboard`, `orbit.py::run_dash` (orquestador), `orbit.py::SECRETARY_DIR` (constante). Memoria viva en `project_orbit_secretary` (snapshot 2026-05-16).

---

## ADR-036 — Wrap de refresh tras mutación CLI: matriz por comando, sin render
**Estado**: VIGENTE (decisión 2026-05-16, refina [ADR-017](#adr-017--auto-magia-tras-mutaciones-cli)).

**Contexto**: tras [ADR-035](#adr-035--viewssecretary-como-viewers-del-workspace--dashboard-cloud-unificado), `run_dash` quedó atómico (5 viewers, sin .ics ni render dentro). El wrap que disparaba `run_dash` en bg tras mutaciones CLI (`_DASH_TRIGGERS` en `orbit.py`) tenía dos problemas:
1. **Bug latente**: pasaba `args=(True, hint)` a `run_dash(silent)` → TypeError silencioso en el thread daemon. El refresh post-mutación llevaba meses sin funcionar; pasaba desapercibido porque el chain `commit_post` (save) hacía el trabajo completo.
2. **Cobertura incompleta**: aunque funcionara, solo refrescaba dash. Tras `task add` con `--time --ring`, Calendar.app y Reminders.app quedaban stale hasta el siguiente save.

Además, tras añadir el viewer `report_summary` (que lee logbook + highlights), `log` y `hl` necesitaban disparar refresh — antes no estaban en `_DASH_TRIGGERS`.

**Decisión**: el wrap post-mutación se estructura en una matriz por tipo de comando, sin render. Render es caro (HTML + KaTeX + Mermaid para todos los .md tocados) y solo se justifica en el momento de cierre (`save`).

| Trigger | Mutaciones | Acciones en bg |
|---|---|---|
| `_CITA_TRIGGERS` | `task`, `ms`, `ev`, `reminder`/`rem`, `crono`, `ics-import`, `email` | dash (coalescido) + `ring.refresh_all()` + `ics.write_workspace(project_filter=<proj>)` |
| `_DASH_TRIGGERS \ _CITA_TRIGGERS` | `log`, `hl`, `project` | dash (coalescido) |

**Por qué `project_filter` solo en ics**:
- `ics.write_workspace` genera **un .ics por proyecto** además de los buckets workspace-level. Con filtro, evita reescribir N-1 .ics inalterados. Ahorro real de escritura.
- `secretary` y `ring` producen artefactos workspace-agregados (1 fichero por viewer / 1 `ring.json`). El filtro no ahorraría nada: hay que reescanear todos los proyectos para reconstruir el agregado. Caché de `project_data` entre runs se aplazó como deuda — añadirlo cuando el coste duela en uso real, no preventivamente.

**Coalescencia**:
- `dash` coalesce por `.dash-stamp` con ventana `_DASH_COALESCE_SECONDS = 10`. Bursts (p.ej. varios `log` seguidos) colapsan en un refresh.
- `ics` y `ring` corren cada vez (más baratos individualmente, idempotentes en sus consumidores: bucket .ics se reescribe igual, daemon EventKit upsertea idempotente). Si aparece thrash observable, evaluar payload-diff en `ring.refresh` para no tocar mtime → no spawnea daemon (opción B discutida); no implementado hoy.

**Fail-isolation**: cada paso del wrap (`_run_full_refresh_coalesced`) try/except independiente. Un fallo en dash no impide ring; un fallo en ring no impide ics. Excepciones absorbidas silenciosamente — el thread es daemon y un print interferiría con la prompt del usuario. Estrategia futura si los fallos silenciosos molestan: notification queue + flush al siguiente prompt.

**Por qué render queda fuera del wrap**:
- Coste: render escribe HTML por cada .md del workspace (~docenas o más). KaTeX + Mermaid amplifican.
- Valor marginal del cloud mid-session: el HTML en cloud sirve para consulta móvil — no necesita refresh instantáneo tras cada `task add` local.
- Acoplamiento con commit: render lógicamente cierra la cadena "guardar trabajo + publicar"; es coherente que viva en `commit_post`.
- Aceptable si más adelante se quiere "publish on demand" → `orbit render` manual ya existe.

**Trade-offs considerados**:
- *Render también en wrap*: rechazado por coste/valor (justificado arriba).
- *Caché de `project_data` para optimizar secretary con filtro*: rechazado por complejidad (cache invalidation) sin evidencia de coste. Reabrir si los logbooks crecen.
- *Generar un `report-summary-<proj>.md` por proyecto*: rechazado — añade ficheros sin caso de uso claro hoy.
- *Stamps separados ics-stamp / ring-stamp*: rechazado — sin evidencia de thrash; añadir si aparece.
- *Doctor en el wrap (cita / log / hl / project)*: rechazado. El caso de "fichero externo missing" ya lo captura el writer (`core/tracked.py::track` lanza `FileNotFoundError`; `hl add --track` y `note --from/--track` lo gestionan con `print + return 1`). El caso de "drift posterior" (target movido/borrado fuera de orbit) no es una mutación CLI → el wrap no se dispararía aunque corriera doctor; está cubierto por `commit_pre` (bloquea `save`) y `shell_start` (prompt interactivo). Además doctor escanea todos los proyectos (caro) y prints async desde un daemon thread interferirían con la prompt. Reabrir si aparece un caso real no cubierto por las dos redes existentes.

**Where lives**: `orbit.py::_run_full_refresh_coalesced`, `orbit.py::_run_dash_coalesced`, `orbit.py::_CITA_TRIGGERS` ⊂ `_DASH_TRIGGERS`, dispatch en `run_command`. Tests en `tests/test_dash_coalesce.py`. Commits relevantes: `397fe1a` (fix + dash debounce + log/hl/project), el commit que añade el full-refresh wrap.

---

## ADR-037 — Watchdog: doctor + full-refresh periódico tras edición externa
**Estado**: VIGENTE (decisión 2026-05-16 PM, extiende [ADR-036](#adr-036--wrap-de-refresh-tras-mutación-cli-matriz-por-comando-sin-render)).

**Contexto**: el wrap de [ADR-036](#adr-036--wrap-de-refresh-tras-mutación-cli-matriz-por-comando-sin-render) solo se dispara tras mutaciones CLI. Pero el usuario edita habitualmente `agenda.md`, `logbook.md` y `highlights.md` directamente en Obsidian o un editor externo. Esos cambios no pasan por ningún comando orbit → ningún derivado se entera (dash, ics, ring quedan stale hasta el siguiente save o shell start). El hourly background loop preexistente (`_dash_background_loop`) sólo regeneraba dash; era además vulnerable a propagar drift (si la edición externa rompía la sintaxis, panel/agenda-next/ics emitían basura silenciosa).

**Decisión**: rebautizar el daemon background como **watchdog** y darle dos responsabilidades nuevas:

1. **Doctor pre-check**. Cada tick empieza por `check_all_projects()`. Si hay issues, **no regenera derivados** (los derivados se congelan en su última versión limpia) y escribe un marker `.doctor-pending` (timestamp + count). El REPL prompt lo surface al siguiente input — una sola vez por sesión — con un aviso de una línea: `🏥 Doctor (HH:MM): N problemas detectados — ejecuta doctor`.

2. **Full refresh**, no sólo dash. Cuando el tick corre limpio, llama a `orbit._run_full_refresh_coalesced()` (mismo helper que [ADR-036](#adr-036--wrap-de-refresh-tras-mutación-cli-matriz-por-comando-sin-render): dash + ring + ics). Render sigue reservado para `save`.

3. **Configurable**. `<workspace>/orbit.json → "watchdog": {"enabled": true, "interval_minutes": 60}` (clamp `[5, 1440]`). `enabled=false` → el thread retorna inmediatamente.

**Ciclo de vida del `.doctor-pending`**:
- Escrito por watchdog tick cuando detecta issues.
- Surface en el REPL: una vez por sesión (flag en memoria), no borra el fichero.
- Borrado por watchdog tick cuando corre limpio (auto-clear cuando el usuario arregla y el siguiente tick lo confirma).

**Razón**:
- *Catch-early*. La edición externa es justo el punto donde más probable es introducir drift sintáctico; ahí tiene más valor un check.
- *No propagar basura*. Si `agenda.md` tiene una línea rota, panel/ics/ring quedan en su versión limpia anterior — mejor que reflejar el error en los derivados sin avisar.
- *UX limpia*. Daemon thread no imprime a stdout (intercala con prompt); en su lugar deja un marker y el REPL lo surface al input — sin interrumpir typing.
- *Surfacing una vez por sesión*. Evita spam si el usuario tarda en arreglar; el siguiente shell start vuelve a verlo (el `_action_doctor_startup` síncrono ya lo cubre).
- *Configurable*. Permite desactivar (sesiones largas sin edición externa) o ajustar el periodo (5 min para flujos intensivos, 1440 para "una vez al día").

**Coherencia con [ADR-036](#adr-036--wrap-de-refresh-tras-mutación-cli-matriz-por-comando-sin-render)**:
- Wrap CLI y watchdog comparten el mismo helper `_run_full_refresh_coalesced` → un solo punto de mantenimiento del orden dash → ring → ics.
- Ambos respetan la regla "render solo en save".
- El stamp `.dash-stamp` coalesce los dos caminos: si el wrap CLI acaba de correr, el watchdog skipea (vía coalescencia interna de `_run_dash_coalesced`).

**Trade-offs considerados**:
- *Print directo a stderr desde el daemon*: rechazado por UX (intercala con prompt).
- *Notificación macOS (osascript)*: rechazado por dependencia de OS-specific tooling y porque el aviso pre-prompt cubre el caso bien.
- *Eliminar el watchdog* (la nota previa en memoria lo cuestionaba): rechazado tras este upgrade — ahora cubre un caso real (edición externa) que ni shell_start ni day_open ni save cubren entre eventos.

**Where lives**: `core/shell.py::_load_watchdog_config`, `_watchdog_tick`, `_watchdog_loop`, `_maybe_show_doctor_pending`, `_DOCTOR_PENDING`. Spawn desde `_action_daemons_startup` (chain `shell_start`). Tests en `tests/test_watchdog.py` (18 tests).

---

## ADR-038 — `focus` en `core/focus.py`: bloques como tasks en mission con id propio
**Estado**: VIGENTE (decisión 2026-05-17, implementación 2026-05-18, memoria `project-orbit-focus`).

**Contexto**: tras meses de validación manual del usuario, se diseña un módulo de planificación semanal por carriles (anchor / push / joy) con principio rector "media semana libre" (max 5 bloques, mañanas preferidas). Cinco preguntas estructurales abiertas: (1) dónde vive el módulo (¿`core/`, `views/`, `satellites/`, top-layer nuevo?); (2) cómo se representa un bloque (¿tipo nuevo de cita? ¿atributo de task?); (3) cómo se identifica el carril (¿campo en la cita? ¿derivado de un fichero externo?); (4) cómo se cuenta lo completado (¿wikilink? ¿id?); (5) cómo se configura el shape (¿hardcoded? ¿per-workspace?).

**Decisión**: cinco respuestas, todas minimalistas:

1. **`core/focus.py` mono-fichero**. Es writer (muta `mission/agenda.md` + escribe nota semanal), no view. No es daemon, no necesita top-layer nuevo. Partir el fichero cuando duela, no antes.

2. **Bloque = task normal de mission con `time HH:MM-HH:MM`**. Reusa `core.api.add_task` (extendido con `orbit_id` opcional). No se introducen tipos. Calendar.app, ring scheduling y .ics export funcionan gratis. El título lleva wikilink decorativo al proyecto-carril (`⚓ [[paper-neutrinos]] · focus 2026-W21`); el wikilink no es canónico (ver punto 4).

3. **Carril identificado por la sección donde vive el id en el fichero semanal**, no por un campo nuevo en la task ni por parsing del título. `### ⚓ paper-neutrinos` agrupa ids bajo el carril anchor. Esto fija el carril al crearse el bloque (no se "redescubre" en cada lookup) y permite que el mismo proyecto sea anchor en W20 y push en W22 sin esquema nuevo.

4. **Contador por orbit-id, no por wikilink**. `_regenerate_counter` lee los ids del fichero semanal y hace lookup en `mission/agenda.md` por `orbit_id`. Si el usuario edita el título de la task (drop wikilink, rename), el contador sigue funcionando. El id se genera en `core/focus.py:_create_block` con `secrets.token_hex(4)` (mismo formato que `views/cal/share.py:_new_orbit_id`).

5. **Plantilla per-workspace** en `mission/notes/focus-template.md`, bullet-format (no YAML — coherente con `project.md`). Bootstrap desde `📐templates/focus-template.md` la primera vez que se ejecuta focus en el workspace; usuario edita después a mano. Cada workspace (personal, trabajo) tiene su shape independiente.

**Tres modos de planificación**:
- **Repetir** (default si existe W-1): clona la semana anterior con date+7. Confirma [Y/n].
- **Plantilla**: usa template para cantidades + W-1 como default de proyectos.
- **Libre**: prompt proyecto a proyecto.

**Razón**:
- *Reuse vs novedad*: `task` con `time HH:MM-HH:MM` ya funciona desde el modelo de taxonomía (ADR no asignado, F0 de focus verificó round-trip). Ring/ics/Calendar ya splittean rangos. Inventar un tipo nuevo era esfuerzo sin beneficio.
- *Carril sin campo nuevo*: la opción alternativa ("campo `rail` en la task") cargaba el modelo con un atributo que sólo focus usa. La sección del fichero semanal hace exactamente el mismo trabajo con cero schema nuevo.
- *Id como handle estable*: el wikilink en el título es UX (lectura humana, render); el id es API (tracking, idempotencia). Separarlos hace el contador robusto a cualquier edición del usuario.
- *Plantilla per-workspace*: las necesidades del workspace personal (joy más amplio, anchor más ligero) ≠ las del trabajo (anchor pesado, push grande, joy 0). Hard-coded para v1 (decisión inicial en memoria) se revisó cuando el usuario apuntó que distintos espacios tienen distintos perfiles. Bullet-format evita la dep YAML y hace el fichero legible y editable.

**Implementación (commits)**:
- `e866a3d` F0-F2: esqueleto + dispatcher + bootstrap del template.
- `6eb8f68` F3: modo libre end-to-end.
- `c75e8f3` F4: contador por id + regeneración idempotente.
- `086b465` F5: modo plantilla + selector de modo.
- `a23e8b3` F6: modo repetir.
- `f32f5e5` F7: menú regenerar/abrir/añadir/abortar sobre semana existente.
- `597f51a` F8: 19 tests en `tests/test_focus.py`.

**Cambio aditivo en `core/api.py`**: `add_task` (y `_build_item`) acepta `orbit_id: Optional[str] = None`. El flujo CLI sigue sin asignar id (compat); focus pasa el suyo. No rompe nada, no auto-genera donde no se pidió.

**Aparcado a v2** (memoria `project-orbit-focus`): cognitive label deep/shallow, email windows como bloques, tracking longitudinal, surface del contador en panel del secretary, `orbit focus day` / `orbit focus review` separados, generalización a otros proyectos-meta.

**Where lives**: `core/focus.py` (~700 ℓ), dispatcher en `orbit.py:cmd_focus` + subparser, `📐templates/focus-template.md` (factory), `core/api.py` (extensión de `add_task`), tests en `tests/test_focus.py`. Documentación en `CHULETA.md` § focus.

---

## ADR-039 — `📊panel/` como view-layer dir: separación física truth vs view en el workspace
**Estado**: VIGENTE (decisión 2026-05-19, implementación 2026-05-19, memorias `project-orbit-panel-dir-principle` + `project-orbit-panel-refactor-session-2026-05-19`).

**Contexto**: [ADR-035](#adr-035--viewssecretary-como-viewers-del-workspace--dashboard-cloud-unificado) introdujo `views/secretary/` con outputs en `📋secretary/` en la raíz del workspace. El nombre del dir reflejaba el rol del subsystem ("secretary"). Con el ecosistema de viewers anticipado para v0.39+ (focus, calendar alt-views, doctor reports), aparecía la pregunta de layout: ¿cada subsystem en su propio dir top-level (`🎯focus/`, `🔍doctor/`...) o todos bajo un dir común? Y a nivel conceptual, el workspace mezclaba al top-level la verdad escrita por el usuario (proyectos `🤗familia/`, `☀️mision/`, etc.) con los outputs auto-generados (`📋secretary/`). El vault de proyectos en Obsidian se contaminaba con ficheros derivados que el usuario no debe editar.

**Decisión**: introducir **`📊panel/`** como dir único top-level para el **view-layer** (outputs derivados, transversales, auto-generados), separado físicamente del **truth-layer** (proyectos, donde vive lo escrito por el usuario).

1. **Layout final**: `📊panel/<subsistema>/*.md`. Secretary migra a `📊panel/secretary/`. Viewers futuros (focus, calendar, doctor) seguirán el mismo patrón.

2. **Banner auto-generated visible** en cada `.md` derivado emitido a `📊panel/`. Función `autogen_banner(module)` en `views/__init__.py` (compartida entre todos los viewer-subsystems, no sólo secretary); lleva el emoji del workspace (de `ORBIT_EMOJI` en `core/config.py`), el nombre del módulo generador y el timestamp `YYYY-MM-DD HH:MM`:
   ```markdown
   *🌿 creado por `secretary.today` · 2026-05-19 12:31*
   ```
   Markdown italic visible (no HTML comment): el usuario sabe inmediatamente al abrir el fichero cuándo se generó y por qué módulo. La regla aplica a todos los viewers presentes y futuros (secretary, focus, calendar, doctor); el emoji dinámico hace que el banner "se sienta del workspace" (🚀 en orbit-ws, 🌿 en orbit-ps).

3. **Constantes únicas en `core/config.py`**: `PANEL_DIRNAME`, `SECRETARY_SUBDIR`, `SECRETARY_RELPATH`, `PANEL_DIR`, `SECRETARY_DIR`. Reemplazan el duplicado que tenía `views/render/render.py` (`_SECRETARY_DIRNAME`).

4. **Fix bug latente** en `views/secretary/projects.py::generate`: el cálculo de `prefix` para los links relativos asumía profundidad-1 (`Path("..") / out_dir.relative_to(ORBIT_HOME).parent`). Generalizado a `Path(*[".."] * len(rel_parts))` — funciona a cualquier profundidad. Aplicado igualmente al nav HTML + `css_rel` de `render_workspace_dashboard` (depth-2 ahora).

**Razón**:
- *Separación truth/view a nivel de filesystem*. md-true ([ADR-001](#adr-001--markdown-plano-como-modelo-de-datos)) + views como readers ([ADR-033](#adr-033--separación-core-writers-vs-views-readers)) era convención del código; ahora también lo es del workspace. El vault de proyectos en Obsidian queda "limpio": el usuario navega proyectos sin ver ficheros que no debe editar.
- *Extensibilidad*. Añadir `focus`, `calendar`, `doctor` etc. como nuevos viewers no añade clutter al top-level: cada uno cuelga de `📊panel/<subsistema>/`. Un único dir reservado para outputs.
- *Coherencia código ↔ workspace*. `orbit/views/<subsistema>/` (código) ↔ `📊panel/<subsistema>/` (output) — paralelismo directo, fácil de razonar.

**Lo que NO se hizo** (deuda o decisiones aplazadas):
- *Hub `secretary.md` dentro de `📊panel/secretary/`*. Discutido y descartado por premature abstraction: 5 spokes son enumerables desde `workspace.md` sin nivel de indirección. Si un viewer futuro pasa de ~5 sub-views (e.g., doctor con muchos reports), ahí sí su propio hub.
- *Md con HTML inline rico (estilo Google-Calendar-day-view)*. Discutido como dirección futura: viewers como `📊panel/calendar/today.md` con `<style>` + tablas verticales con barras de colores por workspace. Defiero a una segunda fase — la migración de paths no requiere tocar el formato del contenido.
- *Dual-write transitorio*. Se consideró escribir simultáneamente a `📋secretary/` y `📊panel/secretary/` para verificar el nuevo esquema sin riesgo. Descartado: migración directa más simple, rollback es 5 min editando `workspace.md`.

**Consecuencias**:
- Cambio observable: `📋secretary/` desaparece del workspace; los 5 viewers viven en `📊panel/secretary/`. `workspace.md` actualiza sus 5 links (en bootstrap automático; en workspaces existentes se actualiza manualmente one-shot). En cloud: `cloud_root/📊panel/secretary/*.html`.
- Acción manual ejecutada en `🌿orbit-ps`: `mv 📋secretary/ 📊panel/secretary/` + edit `workspace.md`. Reproducible para otros workspaces.
- 18 ficheros tocados en el repo (~91 insertions / 69 deletions). Tests intactos: 1712 passed, 1 skipped.
- `.gitignore` cambia `📋secretary/` → `📊panel/` (cubre todos los viewers presentes y futuros).
- **ADR-035 sigue vigente**: la decisión de secretary como subsystem viewer-puro no cambia. Sólo el path de sus outputs y los renames asociados.

**Tradeoff considerado**:
- *Dir por subsistema al top-level* (`🎯focus/`, `📋secretary/`, ...): rechazado por clutter cuando hay 4-5+ viewers. El emoji-prefix por subsystem daba pista visual pero la profundidad extra (`📊panel/X/`) es ~0 fricción si las notas se pinean en Obsidian.
- *Mantener `📋secretary/` y aceptar la mezcla truth/view al top-level*: rechazado por el principio truth/view que sí es load-bearing si se anticipan más viewers.
- *Hub `secretary.md` por subsistema desde día 1*: rechazado por premature abstraction (ver "Lo que NO se hizo").
- *`📊panel/secretary.md` con subdir spokes al lado*: rechazado por menos cohesión que tener todo dentro del subdir (`mv` mueve todo, paralelo a `orbit/views/secretary/` en el código).
- *Producir `.html` puro en lugar de `.md` con HTML inline*: descartado porque Obsidian es el navegador principal del usuario y no renderiza `.html` nativamente. Se conserva `.md` (Obsidian-friendly) con HTML inline opcional para estética.

**Where lives**: `core/config.py` (constantes), `orbit.py::run_dash` + `views/render/render.py::render_workspace_dashboard` (consumidores), `views/secretary/__init__.py::AUTOGEN_BANNER` (banner D2 + import desde los 5 viewers), `core/setup.py::_WORKSPACE_MD_TEMPLATE` (bootstrap), `.gitignore` (`📊panel/`). Memoria viva en `project-orbit-panel-dir-principle` (el principio) + `project-orbit-panel-refactor-session-2026-05-19` (la implementación).

---

## ADR-040 — `link`/`import` unificados + routing por extensión (md→notes, otro→cloud)
**Estado**: VIGENTE (2026-05-20).

**Contexto**: pre-v0.39 había tres modelos paralelos para adjuntar un fichero local a una entrada del logbook / highlights / nota:

- `log <p> <msg> <file>`: prompt I/L. Import copia a `cloud/logs/` con prefijo de fecha; link almacena la **ruta absoluta** en el markdown (sin tocar el fichero).
- `hl add <p> <txt> <file>`: prompt I/L. Import a `cloud/hls/`; link igual al de log (ruta absoluta).
- `hl add --track <md>` y `note --link <md>`: symlink relativo en `notes/<name>` + registro en `.orbit-tracked.json` (modelo *externa* de [ADR-026](#adr-026--noteexterna-como-relative-symlink-en-notes--registry-minimal-deroga-adr-024)).

Tres fricciones reales:
1. **Bug latente**: el flag `--link` en `log` no funcionaba — la variable local `link = None` sombreaba el parámetro `link: bool` en `core/log.py::add_entry_with_ref`. Detectado al revisar el output 2026-05-20.
2. **Asimetría conceptual**: "link" significaba dos cosas distintas según el subsistema — *abs-path-en-md* (log/hl) vs *symlink+registry* (hl --track, note --link). Confuso al pasar entre comandos.
3. **`.md` para Obsidian**: importar un `.md` a `cloud/logs/` lo escondía del vault de Obsidian; lo natural es que viva en `notes/`.

**Decisión**: unificar el modelo bajo dos flags + routing por extensión, compartido por `log`, `hl add` y `note`.

1. **Dos flags ortogonales**: `--link` (symlink) y `--import` (copia). Sin flag → prompt estricto `[I]mportar / [L]ink`. Mutex (validado).
2. **Routing por extensión**:
   - `.md` → `project_dir/notes/<name>` (Obsidian-visible). En modo link, registro en `.orbit-tracked.json` (sigue ADR-026).
   - resto → `project_dir/cloud/<subdir>/<name>` (cloud-synced). `<subdir>` por comando: `logs` para log, `hls` para hl.
3. **Date prefix sólo para no-md import** (colisión real al importar el mismo PDF varias veces). El `.md` preserva el nombre fuente — el usuario los nombra con intención.
4. **NFD stripping en nombres `.md`** ([project_orbit_obsidian_nfd_filenames]): los acentos descompuestos rompen wiki-links en Obsidian/macOS; al importar/linkar un .md el destino lleva el nombre normalizado (NFKD + filter combining marks).
5. **Defaults**: prompt interactivo Enter→import; non-tty→link (conservador: scripts no deben mover ficheros silenciosamente).
6. **Aliases legacy**: `--track` (→ `--link`) y `--deliver` (→ `--import`) se mantuvieron transitoriamente con warning a stderr; **retirados 2026-05-20** tras la "vive un día" de validación (forma única `--import`/`--link` en `log`, `hl add`, `nt create`, `nt import`, `note`).

**Where lives**: `core/link_import.py` (nuevo: `ask_mode`, `apply_mode`, `resolve_mode`, `echo_mode`). Lo consumen `core/log.py::add_entry_with_ref` y `core/highlights.py::run_hl_add`. `core/notes.py::run_note_create/import` ya hacía symlink en notes/ (modelo externa de [ADR-026](#adr-026--noteexterna-como-relative-symlink-en-notes--registry-minimal-deroga-adr-024)) — sólo se renombra el param `track` → `as_link`. Warning de deprecación en `orbit.py::_warn_deprecated_flags`.

**Consecuencias**:
- **Behavior change**: `log <p> <m> <pdf>` (sin flag, no-tty) antes guardaba abs-path; ahora crea symlink en `cloud/logs/<name>`. Para scripts que dependían del path absoluto, pasar `--import` explícito.
- **Behavior change**: `log/hl <p> <m> <md.md> --import` antes iba a `cloud/{logs,hls}/`; ahora va a `notes/`. Más natural para Obsidian, pero un workspace existente puede tener entries antiguas apuntando a la ubicación cloud.
- `--link` en `log` ahora funciona (era bug); `log --track` (alias) también.
- Aliases legacy emiten warning a stderr.
- Tests: +25 en `test_link_import.py`, +5 en `test_deliver.py` para integración.

**Tradeoff considerado**:
- *Symlink en `cloud/<subdir>/` para no-md link*: los cloud-sync (OneDrive) no siguen symlinks por construcción, así que el destino aparece roto en web/móvil. Aceptado: el caso "link a un PDF" es local-only en práctica; el usuario abre el PDF desde el Mac, no desde la web.
- *No-tty default = link*: rompe scripts que asumían "no-tty → import". Compromiso elegido: minimizar sorpresa al usuario interactivo (Enter→import) y al script (no movimiento sin consentimiento).
- *Modelo unificado vs flags por comando*: rechazado tener `--cloud` en algunos y `--import` en otros — el prompt I/L (`I`mportar / `L`ink) marca el vocabulario.

---

## ADR-041 — Excepción a "views no escriben verdad": backfill de `orbit_id` en ring export

**Estado**: aceptada (2026-05-21).

**Contexto**: `views/ring/export.py` proyecta `agenda.md` → `ring.json`. Para que el daemon EventKit haga upsert idempotente en Reminders.app necesita un `orbit_id` estable por cita. Items sin `[orbit:XXXX]` (típicamente eventos pegados a mano o copiados desde correo, no creados por `ev add`) eran descartados silenciosamente — el usuario tenía `🔔` en el .md y no sonaba nada.

**Decisión**: cuando `build_payload` encuentra un item con `ring` + `date` + `time` pero sin `orbit_id`, mintea un id (`secrets.token_hex(4)`) y reescribe la línea en `<project>-agenda.md` antes de continuar la proyección. Es una **excepción documentada** a la regla "views no escriben verdad" (ADR-033) — el view escribe la verdad porque la verdad estaba incompleta para cumplir la intención que ya estaba expresada (el `🔔`).

**Consecuencias**:
- Pros: las alarmas pedidas por el usuario suenan, sin requerir intervención manual.
- Contras: el view introduce una escritura en `agenda.md` (visible en git diff si la agenda está trackeada). Mitigación: el cambio es localizado (sólo añade `[orbit:XXXX]`), idempotente (id ya existente nunca se sobrescribe), y los nuevos items posteriores que se creen por `ev add` ya traen el id.

**Tradeoff considerado**:
- *Doctor lo flaggea y el usuario lo arregla*: respeta la regla pero deja la alarma sin sonar entre que se introduce el item y el siguiente `orbit doctor --fix`. Inaceptable para el caso de uso "no me quiero perder el meeting".
- *Export grita pero no arregla*: máxima visibilidad pero cero acción — el usuario tiene que volver a tocar la cita. Para un sistema personal con 30+ items/semana es fricción que se acumula.
- *Generar id en memoria sin persistir*: el id sería distinto en cada refresh ⇒ el daemon crearía un reminder nuevo cada vez en vez de actualizar el existente ⇒ duplicados. Inaceptable.

---

## ADR-042 — Vista anual `mission/notes/YYYY-focus.md` como agregación de los semanales

**Estado**: aceptada (2026-05-22).

**Contexto**: tras un mes de uso de `orbit focus week` (ADR-038), el usuario pide tracking longitudinal — el "Tracking longitudinal `reviews/tracking.md`" que estaba en el parking lot v2 del diseño original ([[project-orbit-focus]]). Los contadores semanales (`done/total` por carril) responden a "cómo va esta semana" pero no a "cómo se sostiene un anchor a lo largo del año" ni "qué % de bloques push se acaban haciendo".

**Decisión**: añadir `orbit focus year [--year YYYY]` que produce `mission/notes/YYYY-focus.md`: tabla con una fila por semana ISO (52 ó 53) y celdas con un emoji por bloque (🍅 hecho / ❌ no hecho) agrupados por proyecto dentro de cada carril. Status por semana: 🟢 normal / 🟡 especial / `—` sin fichero. Footer con totales por carril, excluyendo semanas `especial`. La función agregadora `_collect_year` y el renderer `_format_year_file` son puras y testeables sin I/O.

**Refresh**: la vista anual se regenera automáticamente al cerrar `orbit focus week` (best-effort, vía `_refresh_year_silent` que se traga las excepciones para no abortar el flujo semanal) y bajo demanda con `orbit focus year`. El fichero es **view** — `run_focus_year` sobrescribe sin preguntar.

**Consecuencias**:
- Pros: lectura única del año cabe en una pantalla; muestra patrones de sostén (qué anchor aguantó N semanas, qué joy se evaporó). Reusa `_parse_week_file` + `_parse_week_blocks_detailed` + `_build_id_status_index` ya existentes — cero parser nuevo. Daltónico-safe (memoria [[user-colorblind]]): 🟢/🟡 son los únicos colores y el usuario los distingue; 🍅 vs ❌ tienen forma propia.
- Contras: 52-53 filas por año caben en md pero la tabla es ancha; con multi-proyecto en push se usa `<br>` dentro de celda (renderiza bien en Obsidian y GitHub, no en todos los markdowns). Si crece, se puede partir por trimestre — no es urgente en MVP.

**Tradeoff considerado**:
- *Resumen por carril (`2/2`) en vez de emoji por bloque*: más compacto pero pierde la información de "hice 1 de 2 bloques" — peor para detectar patrones.
- *Auto-refresh en `commit_post`*: invasivo para algo que cambia sólo al cerrar semanas (~1/semana).
- *Una tabla por trimestre*: más navegable pero 4× la complejidad del renderer; aplazado a v3 si la única tabla duele al usar.
- *Incluir semanas `especial` en el agregado*: contradice la regla "targets aparcados en especial" del diseño original ([[project-orbit-focus]]).

---

## ADR-043 — Followups (`⏩` body) como capa semántica sobre `notes` + paraguas `cita` tipado/genérico

**Estado**: aceptada (2026-05-29). Implementada F0–F4; la retirada de `ff`/plan/pending (F5) es **planeada, gated**. Deroga parcialmente el modelo de [[project_orbit_items_taxonomy]] (campo `ff`, verbos plan/pending, contadores 💤/❌). Diseño en `claude/notes/2026-05-29_cli_citas.md`, impl en [[project_orbit_cli_citas_impl]].

**Contexto**: el campo `⏩` de cabecera (`ff`, fast-forward) existía solo para hacer aflorar una task sin compromiso firme en una fecha (ADR del taxonomy). Un **followup** escueto generaliza eso: hace lo mismo para *cualquiera* de las 4 citas y con *varias* fechas. Además la propuesta original (`app add … --type [task/ms/ev/rem]`, deprecar los 4 verbos) escondía la asimetría real de las citas y empujaba validación de argparse (estática) a runtime.

**Decisión**:
1. **Followup = `⏩ FECHA [desc]` en una línea de cuerpo indentada** de cualquier cita. Es un empujón blando: aflora en "Decidir hoy" del secretario cuando `fecha <= hoy`, **sin** marcar la cita vencida (❗) y **sin estado** (no acumula contadores). Se implementa como **capa semántica sobre el `notes` existente** (accessors `item_followups`/`add_followup`/`drop_followup`), no como campo nuevo del modelo → byte-fidelidad y escritura mínima gratis. El `⏩` de cuerpo es inequívocamente followup; el `⏩` de cabecera es `ff` — desambiguación **por posición** (el parser ya separa header de body).
2. **Corte CLI tipado vs genérico**: crear/editar son **por tipo** (`task/ms/ev/rem add|edit`) porque ahí vive la asimetría de flags; ciclo de vida y anotación son **genéricos** sobre el paraguas `cita` (`cita fup/done/drop/log`), que localiza cross-tipo con un único helper (`_cita_locate`). `cita done` solo aplica a task/ms; `cita drop` delega en el runner per-tipo. No se deprecan los verbos por tipo.
3. **Interrogador `-i`/`--ask` en `add`**: rellena huecos opcionales (ring/desc/room/date-time + followups en bucle), TTY-guard, inline-no-pregunta, defaults mostrados; required-by-type sigue en argparse. Knob `orbit.json "add_mode"`.
4. **F5 (gated)**: cuando el followup demuestre cubrir los casos de `ff` (tras 1–2 semanas de uso real, [[feedback_live_a_day_before_delete]]), retirar `ff` + verbos plan/pending + contadores 💤/❌; migrar pendings vivas `ff:DATE`→`⏩DATE` body, `someday`/sin-fecha→reposo. Entonces `⏩` queda inequívoco (fin de coexistencia).

**Consecuencias**:
- Pros: una sola superficie ("Decidir hoy" = citas con followup ≤ hoy) y un solo mecanismo para los 4 tipos; el emoji ⏩ deja de tener doble sentido tras F5; captura blanda sin date cae en reposo (cierra el cabo de [[project_orbit_task_strict]]).
- Contras: coexistencia transitoria de los dos sentidos de ⏩ hasta F5; se pierden `snooze_count`/`failed_count` (decisión del usuario: amortizados, nunca los usó).

**Tradeoff considerado**:
- *`app add --type`* (propuesta original): rechazado — esconde la asimetría, empuja validación a runtime, contradice "verbos CLI existentes se mantienen".
- *Followup como campo del modelo* (no sobre `notes`): rechazado — reestructurar el dict arriesga reordenar el body de items editados a mano; la capa sobre `notes` preserva byte-fidelidad.
- *Replicar fecha/desc/links de cabecera al body* ("preparar el futuro"): rechazado — doble verdad → desync + mete una *vista* en la verdad (choca con ADR-039). Solo links son body-nativos (ya existían como `📋/🚪/✉️`).

---

## ADR-044 — Echo del orbit-item desde el serializador único de la verdad

**Estado**: aceptada (2026-05-29). Parte de CLI-citas ([[project_orbit_cli_citas_impl]]).

**Contexto**: los verbos que mutan una cita confirmaban con prosa (`✓ [proj] Tarea pending: …`) construida por un **formateador paralelo** (`_format_add_attrs`) distinto del writer de la verdad. Eso puede desincronizarse del fichero y, sobre todo, **no muestra el cuerpo** (followups/links) — justo lo que el usuario querría verificar sin abrir Obsidian.

**Decisión**: todo verbo que muta (`add`, `edit`, `done`, `drop`, `plan`, `pending`, `cita fup`) confirma imprimiendo el orbit-item con `format_item_block`, que serializa la línea con el **mismo** `_format_*_line` que escribe `agenda.md` (fidelidad byte a byte, imposible desincronizar) + el cuerpo indentado. El `[orbit:id]` se oculta salvo `-v`/`--verbose` (fidelidad con la vista de Obsidian). El estado/acción deducido (planeada/completada/cancelada…) va al **banner**, preservando el contrato de [[feedback_cli_explicit_confirmations]].

**Política híbrida en recurrencia**: en caminos simples → item-block; el side-info de recurrencia (→ próxima: DATE, avance) va a una sub-línea `↻`; **serie-eliminada conserva su nota en prosa** (no queda un item único que mostrar). El **logbook mantiene su prosa** verbatim (superficie aparte del echo).

**Consecuencias**:
- Pros: un solo serializador → el echo enseña la sintaxis real (incl. body) y nunca miente; verificación + confirmación en uno.
- Contras: rompió 2 aserciones de tests (reformateadas); el matiz de recurrencia obligó a la política híbrida en vez de un echo uniforme puro.

**Tradeoff considerado**:
- *Mantener prosa y añadir el block*: redundante (el block ya dice lo que la prosa).
- *Folddar TODO (incl. serie/ocurrencia) al banner*: pierde matiz en serie-eliminada (no hay item) y más churn de tests.
- *`format_item_block` solo en caminos simples*: el echo no sería uniforme cuando hay recurrencia — la sub-línea `↻` lo resuelve sin aplastar información.

---

## ADR-045 — Formato de item unificado como verdad + retirada del eje `ff`

**Estado**: aceptada (2026-07-09). Implementa el diseño `claude/designs/items_unified.md` y cierra la F5 de [[project_orbit_cli_citas_impl]].

**Contexto**: `agenda.md` usaba una gramática por secciones (`## ✅ Tareas`, `## 📅 Eventos`, …) con los atributos en la propia línea, y las tasks llevaban un campo de cabecera `ff` (fast-forward) que sostenía los sub-estados `pending`/`due`/`someday`, los verbos `plan`/`pending` y los contadores `snooze_count`/`failed_count`. En paralelo se introdujeron los **followups** (`⏩ FECHA` en el cuerpo, ADR-043): un empujón blando, sin estado, aplicable a las 4 citas. `ff` y followup coexistían como dos fuentes de "por triar" — redundante.

**Decisión**:
1. **Writer flip**: `_write_agenda` emite el formato unificado (`core.agenda.newfmt`): cada item es `- [estado] <emoji-tipo> título #tag` + cuerpo indentado (`▶️` fecha · `⏰` hora · `🔄` recur · `🔔` ring; luego desc, `links:` y followups `⏩`). Sin cabeceras de sección. El **lector es tolerante** (lee viejo y nuevo); cada `agenda.md` **migra de forma perezosa** la primera vez que un comando lo reescribe. El `orbit_id` viaja como comentario HTML invisible `<!-- orbit:xxxx -->`.
2. **Retirada de `ff`** (F5): el eje de triaje pasa a ser **exclusivamente** el followup. Se retiran el campo `ff`, los verbos `plan`/`pending` (→ `edit --date` + `cita fup`), los contadores `snooze`/`failed`, el filtro `--pending` y el flag `--ff`. `task_state` colapsa a `planned`/`someday`/`done`/`dropped`. Captura cruda `task add` sin fecha = **someday/reposo** (se descarta el viejo auto-`⏩today`). La migración pliega cualquier `ff:DATE` vivo a un followup `⏩ DATE`; `ff:someday`/sin-fecha → reposo.
3. **"Decidir hoy"** (secretario, panel, `organize --triage`) se alimenta solo de followups `⏩ ≤ today` sobre las 4 citas. El triaje interactivo ofrece 5 acciones: `plan` (poner fecha + limpiar el ⏩), `snooze` (mover el ⏩), `clear` (borrar el ⏩ → reposo), `done`, `drop`.
4. **Cronogramas desacoplados de agenda** (F1.1): la tabla `## 📊 Cronogramas` incrustada era redundante (secretario/panel leen la verdad `cronos/crono-*.md`); se retira su maquinaria. El writer nuevo no la emite; migra sola al reescribir.

**Consecuencias**:
- Pros: una sola gramática para los 3 ficheros-verdad → parser/doctor unificables; una sola fuente de triaje (followup), sin el par redundante ff/followup; captura cruda coherente con "task = compromiso real" ([[project_orbit_task_strict]]). Migración sin pérdida, reversible por git, validada end-to-end.
- Contras: cambio amplio (writer + api + runners + organize + panel + secretario + parsers) y ~90 tests reescritos/retirados; el orden de items en el fichero ya no se re-ordena (design §14 — el writer respeta el orden de la verdad, los eventos dejan de emitirse ordenados por fecha).

**Coexistencia y retirada**: sigue [[feedback_live_a_day_before_delete]]. El **lector viejo NO se retira aquí**: vive hasta que el workspace esté 100% migrado (fase posterior, tras convivir una semana). El visor read-only `orbit agenda future` sigue disponible como contraste.

**Tradeoff considerado**:
- *Dos ficheros (`agenda.md` + `agenda_new.md`) en paralelo con doble escritura*: descartado 2026-07-09 — obliga a sincronizar los ~31 writers y convive con dos verdades divergentes; el lector tolerante + migración perezosa dan la misma red de seguridad sin ese coste.
- *Flipar el writer dejando `ff`/plan/pending degradados una semana*: descartado — el flip vuelve inconsistente `task_state` (todo lo sin-fecha colapsa a un estado), rompiendo `list`/`triage`/panel en uso real; se hizo F5 junto al flip para dejar un estado coherente.

---

## ADR-046 — `highlights.md` al formato de item unificado (retirada de las secciones por tipo)

**Estado**: aceptada (2026-07-23). Extiende [[ADR-045]] al segundo fichero-verdad.

**Contexto**: `highlights.md` organizaba los apuntes curados en **secciones por tipo** (`## 📎 Referencias`, `## 💡 Ideas`, …) con bullets planos `- [texto](link)` y sin etiquetas inline. Tras el flip de `agenda.md` a orbit-items (ADR-045), highlights quedaba como la excepción con su propia gramática. Además había una discrepancia larvada: los emojis de sección diferían entre el código (`SECTION_MAP`), la plantilla (`📚`/`🔬`/`🏛️`) y los ficheros reales, con una colisión (`📊` en Resultados y en Evaluaciones), y el parser sólo reconocía los del código.

**Decisión**:
1. **Lista plana de orbit-items**: `highlights.md` pasa a la misma gramática que `agenda.md` — un ítem por línea a columna 0: `- <emoji-tipo> <texto|[link](url)> #primaria [#libres…]`, con una nota opcional indentada dos espacios (que ahora **sí** sobrevive al round-trip; antes se perdía). Se **abandonan las secciones**; el tipo vive en el propio ítem.
2. **Emoji = discriminador, `#primaria` lo duplica**: como en agenda (`✏️`+`#tarea`), el emoji codifica el tipo y la etiqueta primaria lo replica — redundante hoy, pero es la costura para colgar `#etiquetas` libres detrás en el futuro. Por eso cada tipo tiene **emoji único**; se fija la tabla canónica: `refs`📎`#referencia` · `results`📊`#resultado` · `decisions`📌`#decisión` · `ideas`💡`#idea` · `evals`🔍`#evaluación` · `plans`🗓️`#plan` · `contacts`👥`#contacto`.
3. **Migración perezosa** (como ADR-045): lector tolerante que reconoce las secciones legacy **emparejando por la palabra** española del heading (no por el emoji, para absorber la discrepancia `📚/📎`, `🔬/📊`, `🏛️/📌`, `📊/🔍`); se reescribe plano en el primer `add/drop/edit`. Cabecera del fichero preservada verbatim.
4. **Consumidores adaptados**: el modelo pasa de `{header, sections:{k:[…]}}` a `{header, items:[…]}` (cada ítem con su `type`); adaptados `core/stats.py` (`_count_highlights`) y `views/doctor/doctor.py` (`_check_highlights` valida emoji-tipo reconocido + links balanceados). El auto-log con `#headline` en el logbook es ortogonal y se conserva.

**Consecuencias**:
- Pros: las tres verdades editables (agenda + highlights + logbook pendiente) convergen a una gramática; se cierra la discrepancia de emojis y la colisión `📊`; la nota de cuerpo deja de perderse. Migración sin pérdida, reversible por git, validada sobre el fichero real de `mission`.
- Contras: se pierde el agrupado visual por tipo dentro del fichero (aceptado explícitamente por el usuario — el tipo sigue legible por el emoji y filtrable por `#etiqueta`); `hl list` agrupa en la salida sólo como capa de presentación.

**Coexistencia**: el lector legacy se queda (es el motor de migración), no hay fase destructiva que retirar.

---

## ADR-063 — arXiv: triaje por días, curados aparte y disparo a las 09:00

**Estado**: aceptada (2026-12-16). Sustituye los puntos 1 y 3 de [ADR-050](#adr-050--feed-de-arxiv-bandeja-en-notes-config-aparte-triaje-a-highlights).

**Contexto**: tres meses después de ADR-050 la bandeja de `📖phys` tenía **281 artículos sin triar en 32 bloques y ninguno marcado**. Dos causas medidas, no supuestas: (a) marcar la casilla no hacía nada hasta lanzar `arxiv triage`, y el triaje por artículo obligaba a decidir de una vez sobre toda la bandeja (el "¿vaciar los N sin marcar?" era todo o nada); (b) el disparo sólo al abrir orbit dejó huecos — un barrido cubrió 23-11 → 09-12 de golpe, tocó el tope de 1000 artículos y dejó 46 fuera. Nadie avisaba del atasco.

**Decisión**:

1. **El día es la unidad de triaje.** Cada bloque lleva `- [ ] 🗂️ día triado` bajo su cabecera. Día marcado = mirado: lo marcado va a curados, lo no marcado a descartados, y el bloque sale de la bandeja. No hace falta una marca de "descartar" — en un día triado, no marcar *es* descartar. Un día sin su casilla no se toca, aunque tenga artículos marcados.
2. **Lo aceptado va a `notes/arxiv-curated.md`, no a `highlights.md`.** Lo pidió el usuario: los `📎` de arXiv inundaban la verdad curada a mano del proyecto. El fichero se agrupa por el día de la bandeja y se enlaza **una vez** desde `highlights.md` (`refs`), igual que la bandeja. Coste aceptado: las vistas de orbit que leen `highlights.md` no ven cada artículo curado.
3. **Lo descartado no se borra: `notes/arxiv-descartados.md`**, una línea por artículo. Marcar el día antes que los artículos tiraría el día entero; con el fichero es recuperable copiando la línea. Se puede vaciar a mano.
4. **Procesado sin comando**: el barrido de las 09:00, el arranque de orbit y `arxiv triage` procesan los días triados (también en fin de semana: es una decisión del usuario, no depende de arXiv). Orden de escritura curados → descartados → bandeja: un fallo a mitad duplica un día, nunca lo pierde.
5. **Disparo a las 09:00 de lunes a viernes vía launchd** (`arxiv install` → `com.orbit.arxiv.<workspace>`, ejecuta `orbit arxiv daily` con `ORBIT_HOME`). Revierte el punto 1 de ADR-050: los huecos reales pesan más que un plist que mantener. El arranque de orbit **se queda** como respaldo (Mac apagado a las 09:00); la marca de agua evita el doble barrido.
6. **Aviso** con `aviso: N` en `## Ajustes` (100 por defecto, `0` = nunca): al arrancar y en el globo de macOS del barrido de las 09:00, "N artículos sin triar en D días".
7. **Migración perezosa**: los bloques sin casilla la reciben al procesar la bandeja (idempotente); se sustituyen también las instrucciones viejas de la cabecera. `--purge` y la pregunta de vaciado desaparecen.

**Consecuencias**:
- Pros: triaje en piezas pequeñas (un día ≈ 5–15 artículos) que se cierran del todo; cero comandos para el caso normal; el atasco se ve.
- Contras: un proceso de launchd más por workspace; dos ficheros nuevos por proyecto; lo curado sale de `highlights.md`.

**Verificación**: `tests/test_arxiv.py` (bloques, triaje, migración, aviso, plist) + migración ensayada sobre una copia de la bandeja real (32 bloques, 281 artículos, ninguno perdido).

---

## ADR-062 — La folla lleva su historia y sus facturas dentro

**Estado**: aceptada (2026-10-27). Enmienda a ADR-054. Diseño: `claude/notes/2026-10-27_ledger-folla-ciclo.md` (workspace).

**Contexto**: una folla pasa por solicitada → aceptada (as. eco. reenvía un nº) → cerrada (contra la factura, que se firma); cada paso trae un PDF nuevo. Seguirlo por correo es un infierno, y en el libro cada factura era otra entrada `#gasto` con `🔗` al compromiso: dos entradas por operación, casi siempre 1:1 (en un libro real, 8 de 8).

**Decisión**:
1. **El título enlaza la última versión de la folla** (o de la hoja de dietas firmada), nunca la factura. Cada versión queda en la entrada como `📎 fecha [paso] [fichero](enlace)`. Cambiar el documento no es una corrección: no pide `--force` ni quita el ☑️.
2. **La factura vive dentro de la folla**: `🧾 fecha [texto](enlace) · 👤 quien factura · 💶 importe · 🆔 nº factura`, una o varias. Lo gastado es la suma de las `🧾`; desaparecen los `#gasto` con `🔗` (se siguen leyendo).
3. **El estado se deduce, no se guarda**: solicitada (sin 🆔) · aceptada (🆔) · facturada (las 🧾 cubren lo comprometido) · cerrada (🔒) · anulada (🚫). `edit --status aceptada` exige `--id`. **Facturada no es cerrada**: enviar la factura no garantiza que la USC cierre la entrada (casos reales de inscripciones atascadas). El **🔒 lo pone usc-ledger** (`edit --status cerrada`) cuando la USC la cierra, o tú a mano; un paso anterior (`--status aceptada`) lo quita. `--factura` añade facturas. Las dietas (`#gasto` directo) no tienen paso: su aceptación es el ☑️ de usc-ledger.
4. **`ledger fold`** pasa un libro al modelo: cada `#gasto 🔗` → `🧾` de su compromiso; las notas «justificante A → B» → historia `📎`; las anuladas se **eliminan** y se **renumera una vez** (excepción acordada a «el nº no se renumera»), con el rastro del logbook. 🆔 de la folla: si la factura lleva el nº de la folla, manda ese; si no, el de la entrada; después usc-ledger, que lee la verdad de la USC, propone las correcciones. `fold` **no cierra nada** (facturada ≠ cerrada).
5. **👤 de la folla = el proveedor** (a quien va el dinero); la persona del grupo va en el título. La `🧾` lleva 👤 solo si quien factura es otro.
6. **La historia es una pila por fecha**: `📎`, `🧾` y `✉️` (correos) en un solo bloque ordenado por fecha (lo de hoy va al final); `📝` detrás. `fold` reordena los libros ya convertidos.
7. **`email P --ledger [E]`** apila el correo (`✉️ fecha [asunto](message://…)` y `📦` si `--keep`) en la entrada E; sin E, lista y pregunta. El correo **también** se registra en el log (`#email`, índice de `ls email`) con `💶 [ledger N](./ledger.md)`: el log es el índice, el ledger la traza. Sacar el PDF del correo queda aparcado (Exchange y adjuntos sin probar).
8. **Listado en terminal**: el tipo es un icono de anchura fija (💰 ingreso · 📄 compromiso · 💸 gasto · 🧾 factura, con leyenda) e importes alineados por las cifras.
9. `ledger.json` → **v3**: por entrada, `status`, `docs`, `invoices` y `mails`.

**Consecuencias**:
- Pros: una entrada por operación, con su historia legible en Typora/Obsidian; el saldo no cambia (las 🧾 se convierten en gastos `🔗` al calcular, `build_operations` intacto); estado sin segunda verdad.
- Contras: `fold` renumera (usc-ledger y notas que citan nº a mano: avisa); la conciliación ☑️ sigue por entrada, no por factura (esperar caso real).

**Verificación**: `tests/test_ledger_book.py` (`TestFollaCycle`, `TestFold`), `tests/test_email.py` (`TestLedger`); `fold` en seco sobre copia de un libro real: 29 → 19 entradas, saldo idéntico.

---

## ADR-061 — Correos en los proyectos: el índice es orbit, la verdad sigue en el log

**Estado**: aceptada (2026-10-26). Diseño: `claude/notes/2026-10-26_email-diseno.md` (workspace).

**Contexto**: buscar un correo en Mail cuesta, y muchos pertenecen a uno o varios proyectos. Mail no tiene etiquetas (cuenta USC = Exchange: 7 banderas, una por correo; copiar a buzones duplica en el servidor). El enlace `message://<Message-ID>` funciona mientras Mail tenga el correo en este Mac; no en iPhone, Outlook o web, ni si se borra.

**Decisión**:
1. **El índice es orbit**: `ls email [proyecto|@familia] [texto]` lista los correos registrados (fecha, remitente, asunto → Mail, 📝, 📦). Solo lectura.
2. **La verdad sigue en el log** (`#email`), no en un fichero propio: a diferencia del ledger (ADR-054), un correo registrado no tiene estado, cálculo, numeración ni relaciones. Se sacaría a un listado propio solo si el volumen se dispara (un ayudante automático) o hay que editarlos a menudo. El estado («pendiente de responder») va en la agenda.
3. **Entrada con cuerpo**: título → correo en Mail; cuerpo `👤 remitente · 📅 fecha del correo`, `📝 nota`, `📦 original`, `🆔 message-id` (lo que sirve si el enlace falla).
4. **Tres niveles de seguridad**: enlace + datos en texto (siempre) · `--note` (texto en `notes/emails/`) · `--keep` (el `.eml` completo, con adjuntos, en `cloud/emails/`, ADR-040). Mismo nombre base `YYYY-MM-DD-<asunto sin Re:/Fw:>`.
5. **Un correo, una entrada por proyecto**: `--p` lo registra en varios (copia por proyecto); registrar de nuevo + `--note`/`--keep` completa la entrada existente — única edición de una entrada del log que hace `email`.
6. **Lo que el correo genera es una cita**: `--task` / `--ms` (`--date`, `--fup`) y `--ev`, en un solo proyecto (se pregunta con `--p`), con el correo como ref estructurada `✉️` (`links: [✉️](…)`) y 📝 / 📦 en el cuerpo. No hay `--fup` suelto: un ⏩ cuelga de una cita. `day` muestra `[✉️]` clicable.

**Consecuencias**:
- Pros: sin fichero de verdad nuevo; el correo queda en su contexto del log; las entradas antiguas se leen y se pueden completar; la tarea lleva al correo con un clic.
- Contras: la búsqueda es en orbit, no en Mail; `message://` solo abre en el Mac con Mail; `--keep` depende de que Mail tenga el correo descargado (Exchange) y no funciona con el backend de Outlook.

**Verificación**: `tests/test_email.py` (`TestLsEmail`, `TestKeep`, `TestMultiProject`, `TestCompleteEntry`, `TestTaskFromEmail`).

---

## ADR-060 — Triaje por familia: propuesta, lotes y «la fecha mueve lo que aflora»

**Estado**: aceptada (2026-10-23). Fase B de ADR-059. **Enmienda ADR-056 y ADR-058 en el modo por lotes**. Retira las formas antiguas de `organize` (ADR-051 las dejó «hasta que se retiren»).

**Contexto**: con las familias ya visibles (ADR-059), falta poder tratarlas. Los ⏩ y las tareas vencidas se acumulan cuando no se trían a diario; la mayoría solo necesita «al próximo día de su familia», y lo muy viejo suele no ser ya un compromiso real. Además, `day fup` sobre una tarea vencida añadía un ⏩ sin mover la fecha (ADR-058), así que la tarea seguía en ⚠️ Vencidas: el atasco no se resolvía.

**Decisión**:
1. **`day @hk [@next…]` / `day @all`**: la lista de la familia y, antes del primer prompt, una **propuesta** sobre lo ⚠️ y ⏩, con umbral `families_stale_days` (14):
   - ⏩ vencido < 14 días → ⏩ al próximo día de la familia; ≥ 14: tarea / hito → `none`; evento / recurrente → quitar el ⏩ (la cita **nunca** se borra ni se mueve); con crono → a mano (un ⏩ viejo en un crono es señal de replanificar).
   - Fecha vencida: tarea < 14 → **la fecha** al próximo día de la familia; ≥ 14 → `none`; hito o con crono → a mano (un hito suele ser un plazo externo).
   - `S` aplica y sigue por lotes; `n` no toca nada y pasa a lotes. `day fup @hk`: lotes sin propuesta. `day` normal solo recuerda `💡 Hoy es día de … → day @hk`: la propuesta se pide, no se impone.
2. **Próximo día de la familia** (`fam`): el siguiente **estrictamente posterior** a hoy; sin familia, `families_default` (`+7`).
3. **Lotes** (`day fup`, `day @…`): rangos `1-5` (no chocan: orbit no acepta `MM-DD` como fecha), `fam`, `clean` (quitar ⏩ vencidos) además de fecha y `none`. Se valida **el lote entero** antes de aplicar (un `none` sobre un evento aborta todo).
4. **La fecha mueve lo que hace aflorar la cita**: en lotes, una cita con **fecha vencida** cambia de fecha (y se borran sus ⏩ vencidos); cualquier otra recibe el ⏩ y conserva su día (ADR-058 sigue valiendo para el menú `u`/`f` de `day`). La confirmación dice qué cambia: `📅 fecha …` frente a `⏩ …`.
5. **`organize @hk`**: todo lo pendiente de la familia, sin fecha incluido — la revisión semanal que impide que `none` sea un cementerio. `organize` sin objetivo sigue siendo error (cientos de filas).
6. **`@familia` en `ls`** (solo lectura): `ls tasks/ms` lo expanden a sus proyectos; el resto lista proyecto a proyecto. En verbos de escritura hace falta un proyecto. En el panel fijado a un proyecto, `@familia` en `day`/`organize`/`ls` es error.
7. **Antigüedad visible**: el recuento de ⏩ lleva la del más viejo (`⏩4 (23 d)`) en la hoja de familia y en `agenda.md`, para que plegar no esconda la deuda.
8. **Se retiran** `organize --triage | -P | --undated | tasks|ms|ev|rem|all` y el alias `reorganize`. Sus helpers de acción se mudan a `core/triage.py`; `core/organize.py` queda sin uso.
9. **`plan [fecha]` en lotes** (2026-10-26): «lo hago hoy / mañana». La tarea o hito recibe esa fecha (sin fecha = hoy) aunque aflore por un ⏩, y sus ⏩ vencidos se borran: queda planificada, no aplazada. Rechazado en eventos y recordatorios (su fecha es la cita), recurrentes y con crono. Equivale a `f` del menú.

**Consecuencias**:
- Pros: tratar una familia es una tecla en el caso normal; lo viejo se decide en vez de arrastrarse; un solo triaje (`day`/`organize`) en lugar de dos motores.
- Contras: en lotes, la misma entrada (`viernes`) hace cosas distintas según la fila (fecha o ⏩); lo mitiga la confirmación explícita. `none` saca tareas de la vista diaria: depende de hacer `organize @hk`.

**Verificación**: `tests/test_families.py` (fase B), `tests/test_triage.py`, `tests/test_loadcal.py`.

---

## ADR-059 — Familias de proyectos: agrupar lo que se ve por días de la semana

**Estado**: aceptada (2026-10-23), fase A. Diseño en `claude/notes/2026-10-23_familias-diseno.md` del workspace de desarrollo.

**Contexto**: los ⏩ se acumulan (46 vencidos repartidos en 25 proyectos, 36 de más de una semana) y cada uno obliga a cambiar de contexto. El usuario ya reparte la semana por grupos de proyectos (lunes gestión, martes docencia, miércoles NEXT, jueves HK), pero orbit no lo sabía: el agrupado mental no tenía soporte. Se descartaron los subproyectos (concepto nuevo que toca casi todo) y la fusión de proyectos (migración cara, reduce poco).

**Decisión**:
1. **Familia = configuración** en `orbit.json` (`families: {nombre: {emoji, days, projects, types}}`). No toca ningún fichero-verdad; se quita borrando el bloque. Una familia por workspace; los federados no entran.
2. **Pertenencia única**: un proyecto va a una sola familia; nombrarlo en `projects` manda sobre `types`. Si dos familias lo nombran, gana la primera y `doctor` avisa. Se admiten proyectos sin familia, varias familias por día y varios días por familia.
3. **Solo lectura**: las familias agrupan lo que se ve; crear o editar citas sigue siendo de un proyecto.
4. **Hoja por familia** `📊panel/secretary/families/<familia>.md` (⏩ · ⚠️ · 📅 30 días · 🗂️ sin fecha · 📊 cronos) en **callouts de Obsidian**: el estado plegado va escrito en el md (`-`/`+`), así sobrevive a la regeneración (el plegado propio de Obsidian no). Carril **hot**, con `agenda.md`: es la vista desde la que se tría. Los datos se leen una vez para todas las familias y `agenda.md`.
5. **`agenda.md`**: línea `👥 Familias`, «Hoy es día de …» y los ⏩ de hoy fuera de la tabla, en un callout por familia (las del día abiertas). Sin familias, `agenda.md` no cambia.
6. **`day` / `day fup`**: ⏩ Decidir ordenado y con subcabecera por familia (las del día primero). Cambia el orden de la numeración, no la entrada.
7. **Render**: callout → `<details>` antes de python-markdown (marcador + sustitución tras convertir).

**Fase B (pendiente)**: triaje por familia — `@familia` y la fecha `fam` (próximo día de la familia) en `day fup`, propuesta de `none` para ⏩ que se saltan 2 días de su familia, bloques 🧊/🗂️ en `day` el día de la familia, `@familia` en `ls`/`organize`.

**Consecuencias**:
- Pros: el reparto semanal del usuario se ve en el secretario y en `day` sin mover ni un fichero; reversible.
- Contras: los ⏩ de hoy salen de la tabla de Hoy (con familias), así que la tabla y los ⏩ se leen en dos sitios; los callouts no pliegan en Typora (se ven abiertos).

**Verificación**: `tests/test_families.py`.

---

## ADR-058 — El `⏩` del triaje no mueve la cita

**Estado**: aceptada (2026-10-04). **Enmienda ADR-052 §1** (y la nota de ADR-056 §4 que lo repetía).

**Contexto**: ADR-052 hizo que `u` (⏩) en el triaje quitara la fecha y la hora a tareas e hitos no recurrentes, para que la tarea saliera del día. En uso, el usuario lo vive como pérdida: pone un ⏩ a una cita o un hito con día y el día desaparece. El ⏩ y la fecha son cosas distintas: el día es cuándo ocurre o vence; el ⏩, cuándo volver a mirarlo.

**Decisión**:
1. **`u` nunca toca la fecha ni la hora de la cita.** Si tiene día, se añade el ⏩ y la cita sigue en su día; para moverla está `f` (fecha).
2. **Si la cita salía por un ⏩ vencido**, ese ⏩ se mueve a la nueva fecha (como ya hacía): el ⏩ nuevo reemplaza al vencido.
3. **`none` sigue siendo "sin fecha"**: deja la tarea / hito sin fecha, hora, ring ni ⏩ (rechazado en eventos, recurrentes y con crono). Es la única vía del triaje que quita la fecha, y es explícita.
4. El menú lleva iconos delante de cada tecla: ⏰ [h]ora · 🗓️ [f]echa · ⏩ [u]fup · 🧹 [c]lear-⏩ · 🏷️ [t]ítulo · ✅ do[n]e · ❌ [d]rop · ⏭️ [s]kip.
5. **`t` cambia el título** desde el triaje, vía `<tipo> edit --text` (títulos únicos de ADR-052 §4; el crono se conserva, ADR-055).

**Consecuencias**:
- Pros: `u` hace lo que dice; la fecha de una cita solo cambia cuando se pide (`f`, `none`).
- Contras: vuelve el problema que motivó ADR-052: una tarea de hoy con ⏩ que no se hace mañana sale en ⚠️ Vencidas, y el ⏩ no la saca del día. El remedio es explícito: `f` para moverla o `none` para dejarla sin fecha.

**Verificación**: `tests/test_fup_none_dupes.py` (`TestTriageFup`), `tests/test_loadcal.py` (lote).

---

## ADR-057 — Focus week + focus day: hoja semanal como registro, balance en el save

**Estado**: aceptada (2026-10-04). Extiende ADR-038 (focus week) y ADR-042 (vista anual). Sustituye el pendiente "prioridad del día" (`day top`) de ADR-056.

**Contexto**: focus week creaba bloques (tasks en mission) y una hoja semanal con contador, pero nada cerraba la semana: los bloques no hechos quedaban abiertos en la agenda y el histórico dependía de que siguieran en `mission/agenda.md` (un `archive` lo borraba). Faltaba además el foco del día: el día se sobrecarga por arrastre (ADR-056) y no había forma de decir "hoy, estas cinco".

**Decisión**:

1. **Dos comandos, sin alias**: `orbit focus week` y `orbit focus day` (`day focus` / `week focus` no existen; `day top` no se implementa). Más `orbit focus summary`.
2. **Una hoja por semana ISO, lunes–domingo** (`mission/notes/YYYY-WNN-focus.md`). El focus del día vive **dentro** de ella (`## Días` → `### YYYY-MM-DD · día`), no en ficheros diarios: un fichero por semana, una sola fuente para el resumen. Si la semana no tiene focus week, `focus day` crea una hoja mínima (solo días); un `focus week` posterior la planifica conservando días y retrospectiva.
3. **Identidad = `(proyecto, orbit_id)`**; el título es copia legible. `focus day` asigna `orbit_id` a la task si no lo tiene (`api.ensure_orbit_id`): única escritura de focus fuera de mission, mismo precedente que ADR-041.
4. **Símbolos escritos por orbit, no casillas**: `⬜` abierto · `✅` hecho · `❌` no hecho / drop · `❔` no encontrado, con fecha `MM-DD` opcional. Una casilla clicable sería una segunda superficie de edición y abriría el conflicto "¿manda la hoja o la tarea?".
5. **Hook en done/drop** (`core/focus/hook.py`), llamado desde los tres sitios por los que se cierra una task/hito (`api._complete_kind`, `api._drop_kind`, `lifecycle._generic_drop`): marca `✅/❌ MM-DD` en la hoja de esta semana o de la anterior aún sin balancear. Best-effort, nunca aborta el done/drop. Lo cerrado a mano en Obsidian no pasa por aquí: lo recoge el balance, sin fecha.
6. **Balance perezoso en el primer save** (acción `focus_balance` en `commit_pre`):
   - *día*: el primer save de un día posterior congela sus símbolos (abierta → ❌, ausente → ❔) y añade `· balance n/m` a la cabecera. **Sin drop**: son tareas reales.
   - *semana*: el primer save tras el domingo hace **drop de los bloques abiertos** en mission, congela los símbolos y escribe `- Balance: hecho YYYY-MM-DD`. Idempotente. Hojas anteriores (sin línea `Balance`) se balancean una vez sin drop.
   - **Aproximado** (aceptado): las tasks no guardan fecha de cierre; lo cerrado entre el fin del periodo y el save cuenta como hecho. El hook reduce el margen a lo cerrado fuera de la CLI.
7. **La hoja balanceada es la verdad histórica**: contador, `focus year` y `focus summary` leen sus símbolos; sin balancear leen la agenda en vivo.
8. **Sin interruptor on/off**: focus está encendido ⇔ hay hoja para la semana actual. `- Status: off` en la hoja lo apaga a mitad de semana.
9. **Secretario**: sección `## 🎯 Focus` entre los contadores y `📅 Hoy` (`views/secretary/focus.py`), viewer puro con estado **en vivo** de la verdad. Solo aparece con focus encendido.
10. **`focus summary`**: fila por semana, siete celdas de día y la semana **aparte**; nivel 0–5 = `round(5 · hechas/total)` (proporción). Dígito + fondo gris (luminosidad, no tono).
11. **`core/focus/` pasa a paquete** (common → template, prompts → weekfile → days → hook, year → balance → modes → week, day, summary); `__init__` re-exporta la API histórica.
12. **Candidatas de `focus day`** (añadido 2026-10-05): además de lo de hoy y lo vencido, las tasks/hitos con un ⏩ ≤ hoy y todas las tasks abiertas de los proyectos del carril ⚓ de la hoja semanal, en grupos. Elegir no toca la verdad (ni fecha ni ⏩): el focus del día es una selección, no un triaje; el ⏩ sigue vivo para `day fup`. Los ⏩ de eventos y recordatorios no entran.

**Consecuencias**:
- Pros: la semana y el día se cierran solos; el histórico sobrevive a `archive`; el foco se ve en la agenda diaria; aditivo — sin hoja, nada cambia.
- Contras: el balance depende de que haya un save con cambios (un save vacío sale antes de `commit_pre`); balance aproximado para lo cerrado a mano; el primer save tras desplegar balancea de golpe todas las hojas antiguas (sin drop); `focus year` y `focus summary` se solapan en parte — decidir con el uso si `year` sobra.
- Pendiente: los días de bloque solo admiten `lun`–`vie`; periodos más largos (trimestre) sobre la misma idea de hoja + balance.

**Verificación**: `tests/test_focus.py` (F2–F6), `tests/test_commit_hooks.py`.

---

## ADR-056 — `day fup`: calendario de carga y ⏩ por lotes

**Estado**: aceptada (2026-10-03). Fase 1 (aplazar con vista de carga). Pendientes, en ADR aparte: la prioridad del día (→ resuelta por `focus day`, [ADR-057](#adr-057--focus-week--focus-day-hoja-semanal-como-registro-balance-en-el-save)) y la capacidad por día.

**Contexto**: el día se sobrecarga por arrastre. Lo que no cabe se aplaza a "mañana" (Enter por defecto) y al día siguiente vuelve, con lo nuevo encima: el 2026-10-03 `day` listaba 21 citas mientras las cuatro semanas siguientes tenían casi todos los días entre 1 y 4. Aplazar era de una en una y a ciegas, sin ver dónde había hueco.

**Decisión**:

1. **Calendario de carga en `day fup`**, encima del prompt: semana en curso + 4, de lunes a domingo, sin días pasados. Cinco niveles por número de citas: nula 0 · baja 1–4 · media 5–9 · alta 10–14 · muy alta ≥15. Se cuentan **citas**, no minutos: más fácil de leer y de explicar ("¿por qué este día sale oscuro?"); minutos queda como evolución si engaña.
2. **Qué cuenta**: hoy, lo que lista `day` (hoy + vencidas + ⏩ ≤ hoy), porque es donde se acumula; un día futuro, las citas que caen ese día más las que tienen un ⏩ en esa fecha. Sin recordatorios, como `day`. Mismo alcance que `day` (workspace o proyecto, sin federados).
3. **Intensidad = fondo gris** (ANSI-256, más oscuro = más carga; texto negro o blanco según el fondo). Elegido por el usuario frente a una tabla con bordes y glifos, tras verlo con datos reales. Es luminosidad, no tono: vale con daltonismo. Fuera de un terminal (tests, tubería) degrada a glifos `· ░ ▒ ▓ █`. El **número** de citas es opcional, entre paréntesis, apagado por defecto: `orbit.json` → `"load_calendar": {"counts": true}`.
4. **Lote**: un entero solo es **siempre** un índice; cualquier otra cosa es fecha (`+3`, `viernes`, `YYYY-MM-DD`, `none`). `3 5 7 viernes [desc]` (una fecha para varios), `3:viernes 5:+7` (parejas, fecha de una palabra), `3` o `3 5` (pide la fecha). Con más de una cita se **muestra lo entendido y se confirma** (`[S/n]`) antes de aplicar; un lote con un índice o una fecha inválidos no aplica nada. Cada ⏩ va por la misma acción del triaje (ADR-052: en tareas e hitos no recurrentes quita la fecha; **ya no**, ver ADR-058). Las salidas de los runners se silencian y se resume una línea de verificación por cita; si una falla, se dice cuál y por qué.
5. **Motor aparte** (`core/loadcal.py`), para reutilizarlo en el calendario del secretario y en `cal` sin pasar por el triaje.

**Consecuencias**:
- Pros: aplazar mirando dónde hay hueco; varias citas en una línea; el desbordamiento de hoy se ve como lo que es.
- Contras: hoy y los días futuros no se cuentan igual (hoy incluye el arrastre), así que no son del todo comparables; una cita con fecha y un ⏩ otro día cuenta dos veces; los grises dependen del tema del terminal.

**Verificación**: `tests/test_loadcal.py`.

---

## ADR-055 — El cronograma es un atributo de una tarea o un hito

**Estado**: aceptada (2026-09-30). F1, F2 y el triaje de F3 implementados; pendientes los verbos `task/ms crono …`, el doctor y F4. Diseño en `claude/notes/2026-09-30_crono_como_atributo.md` (workspace).

**Contexto**: el cronograma era una entidad aparte: `crono add`, un `deadline:` que nombraba un hito por subcadena del título (frágil: renombrar el hito lo rompía; `Entrega` casaba con varios), bloque propio en `day`/`organize` y visor `cronos.md`. La decisión de 2026-05 ("cronograma = tarea compuesta") nunca llegó a la agenda.

**Decisión**:

1. **El item enlaza su crono** al final de la cabecera: `- [ ] ✏️ título #tarea [📊](cronos/crono-x.md)`. Al final y no al principio: tras el checkbox va el emoji-tipo. Solo tareas e hitos, no recurrentes; un crono ↔ un item abierto.
2. **La fecha límite es la del item**; el `deadline:` del fichero se vuelve redundante.
3. **El porcentaje se calcula al mostrar**, nunca se escribe en `agenda.md` (cada paso hecho ensuciaría git).
4. **El cierre es del usuario**: al 100% la vista lo señala (`📊 ✓ 100%`), nada se cierra solo.
5. **Al calendario va solo el item**: los pasos de un crono enlazado no se exportan al `.ics` (por ahora).
6. Fases: F1 `--crono` + % en vistas (aditiva) · F2 pasos activos sangrados bajo su item en `day`/`organize` + verbos `task/ms crono …` por título · F3 el triaje no quita la fecha a un item con crono (excepción a ADR-052) + doctor · F4 retirar `crono add/list/done`, `deadline:`, bloque 📊 y `cronos.md` (destructiva, tras vivirlo).

**Consecuencias**:
- Pros: fecha en un solo sitio; enlace estable ante renombrados; el crono se ve donde se decide (la fila del item).
- Contras: durante F1–F3 conviven dos formas (enlace y `deadline:`); un crono enlazado y con `deadline:` propio puede discrepar hasta F4.

**Verificación**: `tests/test_crono_item.py`.

---

## ADR-054 — El ledger es un libro propio: `ledger.md` es la verdad, el logbook solo lleva el rastro

**Estado**: aceptada (2026-09-29), pendiente de implementar. **Sustituye a ADR-048** y enmienda ADR-053 (§4 la cadena se lee del libro; §6 `--mark` pasa a `edit --confirm`; §8 `archive` deja de tocar el ledger). Diseño completo en la nota de trabajo `claude/notes/2026-09-29_diseno-ledger-libro-propio.md` del workspace.

**Contexto**: ADR-048 hizo de cada movimiento una entrada del logbook, cuando un movimiento tenía tres campos. Desde entonces el movimiento tiene unos diez (tipo, fecha, categoría, beneficiario, importe, referencia, compromiso, cierre, validación, notas), una herramienta externa escribe en él (conciliación) y el usuario quiere entradas **numeradas** y un **periodo de validez** por partida. En el logbook el orden es por fecha, así que los números se rompen al anotar hacia atrás o al archivar; que un programa de fuera edite el diario es mala separación; y `archive`, al borrar entradas del logbook, obligó a inventar el `#arrastre`.

**Decisión**:
1. **`ledger.md` es la verdad**: cabecera (🏷️ partida, 📆 validez, obligatorias) + movimientos en gramática de items (ADR-046): `- 💶 NNNN título #tipo` y cuerpo `📅 · 🗂️ categoría · 👤 · 💶 · 🆔 · 🔗 N · 🔒`, `☑️ fecha · ID externo`, `🚫 fecha`, `📝 …`. Opcional por proyecto.
2. **Numeración por orden de anotación**, 4 dígitos, por proyecto. Un número nunca se reutiliza, renumera ni borra: lo equivocado se **anula** (🚫) y deja de contar. `🔗` apunta al nº del compromiso; desaparecen las referencias provisionales `P01`.
3. **Validez**: toda fecha debe caer en 📆; se rechaza al escribir (`--force`) y es error en `check`/`doctor`.
4. **Categoría (🗂️)**, lista cerrada en `orbit.json`, obligatoria en compromiso y gasto. 🏷️ queda solo para la partida, en la cabecera.
5. **El logbook recibe solo un rastro** (`💶 título · ledger N #tipo`), sin enlace ni importe: nada que pueda divergir. Lo escribe `ledger add` por defecto (`--no-log`).
6. **Escritura desacoplada de `log`**: `ledger P add` (pregunta lo que falte), `edit N`, `close N`, `cancel N`, `init`, `check`. `edit` deja **una** nota automática `📝 fecha modificado: campo a → b …`; no cambia el tipo; sobre una entrada validada exige `--force` y le quita el ☑️.
7. **Validar es cosa de fuera, vía CLI**: `ledger P edit N --confirm ID [--amount …]` pone `☑️ fecha · ID` (nota solo si cambia algo). Una entrada que solo existe en la fuente oficial: la herramienta imprime el `ledger P add …` relleno y no escribe.
8. **Justificantes en `cloud/ledger-logs/`**, separados de `cloud/logs/` (que tiene documentos sensibles).
9. **Derivados**: `ledger-summary.md` (resumen validado vs vivo, por categoría, compromisos abiertos, movimientos con acumulados) y `ledger.json` v2 (clave = nº). Verdad y resumen nunca en el mismo fichero.
10. **Auditoría = git**: las ediciones a mano del md las recoge `orbit save`; la nota automática es comodidad, no el registro.

**Descartado**: seguir en el logbook con más campos (gramática forzada, sin numeración estable); números por ejercicio (`2026-0012`; el ejercicio sale de la fecha); borrar entradas; que la herramienta externa edite el markdown o añada entradas sola; nota propia al confirmar (el ☑️ ya lleva fecha e ID); resumen dentro de `ledger.md`.

**Consecuencias**:
- Pros: entradas con la forma que necesitan; números estables y citables; la herramienta externa no toca el diario; `archive` se simplifica (fuera `#arrastre`); justificantes económicos aislados.
- Contras: cuarto fichero-verdad (opcional); reescritura de lectura/escritura del ledger, `archive`, `doctor` y `ls ledger`; migración de los proyectos existentes (mover PDFs y reescribir enlaces); `ledger.json` cambia de versión y la spec de `usc-ledger` se ajusta.

**Plan**: F1 libro nuevo en paralelo (si `ledger.md` tiene cabecera de libro, manda) → F2 `ledger migrate` (dry-run, PDFs, enlaces, rastro) → un día de uso → F3 retirada de lo viejo.

**Verificación**: pendiente (`tests/test_ledger_book*.py`).

---

## ADR-053 — El ledger es la cuenta del proyecto: ingresos, compromisos y gastos

**Estado**: aceptada (2026-09-29). Amplía ADR-048. **Enmendada por ADR-054** (la verdad pasa a `ledger.md`; el modelo de cuenta se mantiene).

**Contexto**: al preparar el ledger de un proyecto para compartirlo con la USC apareció que hojas de pedido y facturas estaban todas como `#gasto`: contar las dos es contar el dinero dos veces, y contar solo una esconde lo comprometido. En la misma sesión se probó a meter en orbit el vocabulario y la conciliación de la USC (folla, dietas, factura, autorización, lectura de sus ficheros); resultó demasiado complejo y demasiado específico. El usuario lo reformuló: el ledger de orbit tiene que ser una cuenta genérica, que sirva para la USC y para sus cuentas personales.

**Decisión**:
1. **Tres tipos**: `#ingreso`, `#compromiso` (reserva dinero, no mueve caja) y `#gasto`. Disponible = ingresos − gastado − comprometido pendiente.
2. **Un compromiso admite varios gastos** (`🔗 REF`) y sigue abierto —lo no gastado sigue comprometido— hasta que lo gastado lo cubre (se cierra solo) o se cierra a mano (`🔒`: en el último gasto, `log --cierra`, o en el propio compromiso, `ledger --close`, que sirve también para anularlo). Cerrar solo por suma no bastaba: la factura puede ser menor que lo comprometido.
3. **Obligatorio beneficiario e importe (€)**; el justificante, la referencia y las notas son opcionales. Un compromiso siempre tiene referencia (provisional `P01` si no se da) para poder asociarle gastos.
4. **Cadena de entradas**: el estado de cada compromiso se reconstruye leyendo el logbook. Estricto al escribir (referencia repetida, `🔗` a un compromiso inexistente o cerrado), tolerante al leer (se avisa y el dinero cuenta).
5. **`ledger.md`** lleva, por movimiento, **Gastado** y **Disponible** acumulados; **`ledger.json`** es el contrato versionado para herramientas de fuera, con una `key` por movimiento.
6. **Conciliar es cosa de fuera**: una herramienta externa (para la USC, `usc-ledger`) cruza `ledger.json` con la fuente oficial y marca lo conciliado **a través de la CLI de orbit** (`ledger --mark <clave> <ref externa>` → `☑️`), nunca editando el markdown. Conciliado = tiene la marca.
7. **`--check` mínimo**: errores que hacen el ledger no fiable (también en `orbit doctor`) y dos avisos, solo en `--check`, para no hacer preguntar al `save`.
8. **`archive` no parte un compromiso de sus gastos.**
9. Provisionales en orbit hasta que exista `usc-ledger`: `--check <ficheros USC>` (informe en terminal) y `--export`.

**Descartado en la misma sesión**: vocabulario de la USC en orbit (folla, dietas, factura, autorización; `🏛️`), `#anulacion` y `#conciliacion` como entradas, moneda original (`💱`), emparejado aproximado con reescritura de números, comprobaciones heurísticas y la columna USC derivada de sus ficheros. Varias anualidades: para después.

**Consecuencias**:
- Pros: una cuenta sencilla y genérica; lo específico de cada fuente vive fuera; next-pn24 (solo gastos e ingresos) no cambia.
- Contras: cambiar una referencia provisional por la oficial es a mano (o lo hace la conciliación al marcar).

**Verificación**: `tests/test_ledger*.py`.

---

## ADR-052 — El `⏩` de una tarea la deja sin fecha; títulos únicos por agenda

**Estado**: aceptada (2026-09-28). Enmienda el punto 3 de ADR-051. **§1 enmendado por ADR-058** (el ⏩ ya no quita la fecha).

**Contexto**: en `day`, poner un `⏩` a una tarea de hoy le dejaba la fecha. Mañana salía en ⚠️ Vencidas —que tiene prioridad sobre ⏩ Decidir— y el `⏩` no servía de nada: la tarea no se iba del día. El usuario quiere además un modo `day fup` para aplazar varias citas seguidas, y poder decir "no sé cuándo": dejar la tarea sin fecha. Por otro lado, todos los verbos (y el triaje, que delega en ellos) localizan la cita por su título; con dos abiertas iguales la acción puede caer sobre la que no es.

**Decisión**:

1. **En el triaje, `⏩` sobre una tarea o hito no recurrente quita la fecha y la hora.** El `⏩` pasa a ser *cuándo volver a decidir*, no una fecha más; la tarea sale del día y reaparece en ⏩ Decidir en su fecha. Eventos y recordatorios conservan la fecha (ocurren en ella); las recurrentes también (quitarla rompería la serie). Solo en el triaje: `task fup X DATE` y `--fup DATE` fuera de él siguen **añadiendo** un `⏩` sin tocar la fecha —ahí se usa para colgar un recordatorio a algo que sí tiene fecha—.
2. **`none` = sin fecha**, en el prompt del triaje, en `--fup` y en el verbo `fup`: sin fecha, hora, ring ni `⏩`. Es el *someday* que ya existía (`task_state`), ahora alcanzable en un paso. Rechazado donde no tiene sentido (evento, recordatorio, recurrente) en vez de degradarlo en silencio.
3. **Verificación releyendo la verdad.** El echo del runner ya existía, pero la lista redibujada lo tapaba. Tras cada acción se relee la agenda y se imprime una línea con el estado real justo encima del prompt; si el drop/done no surtió efecto, lo dice.
4. **Títulos únicos entre las citas abiertas de un mismo tipo y agenda**, comprobado en el CLI (`add`, `edit --text`), no en la API: `focus` crea varios bloques con el mismo título en la misma semana y los identifica por `orbit_id`. Las cerradas no cuentan.

**Consecuencias**:
- Pros: aplazar es una tecla y la tarea desaparece del día; "no sé cuándo" tiene nombre; ya no se puede crear la ambigüedad que hace que un verbo actúe sobre la cita equivocada.
- Contras: `u` hace más de lo que dice su nombre en tareas con fecha (queda documentado en el menú de CHULETA); las duplicadas que ya existan no se detectan (no hay chequeo en doctor, que haría preguntar al `save`).

**Verificación**: `tests/test_fup_none_dupes.py`.

---

## ADR-051 — `day` y `organize <proyecto>`: dos triajes, un motor

**Estado**: aceptada (2026-09-16).

**Contexto**: el usuario quiere, cada mañana, una lista numerada con los eventos, tareas y followups del día sobre la que actuar sin teclear comandos completos: poner un `⏩`, dar hora a una tarea, cerrarla. Y lo mismo dentro de un proyecto, pero con todo lo pendiente. Existían dos piezas separadas: `organize` (citas de hoy + vencidas; acciones drop/done/fecha/hora, sin followup) y `organize --triage` (solo followups ≤ hoy, otro menú). Además `organize` estaba bloqueado en el panel de proyecto (ADR-049 §4), justo donde tiene más sentido, y la lista tenía fallos: no ordenaba por hora, omitía los eventos de varios días empezados antes de hoy y mezclaba los recordatorios fijos de ☀️mission.

**Decisión**:

1. **Dos comandos, no uno con modos.** Un único `organize` que mostrara "lo de hoy" sin proyecto y "todo" con proyecto sería un modo oculto: `organize` y `organize next-kr` harían cosas distintas, y en el panel fijado `organize` a secas haría lo contrario que en el general. Son además dos tareas mentales distintas —qué hago hoy (lista corta, diaria) frente a revisar un proyecto entero—. `day [proyecto]` es la primera; `organize <proyecto>` la segunda. El nombre es `day` y no `today` porque `today` ya es palabra de periodo (`report today`, `agenda today`).

2. **Un motor** (`core/triage.py`): recogida por bloques, numeración, render, menú y acciones compartidos; cada comando solo fija qué entra. Bloques en orden de prioridad **Hoy > ⚠️ Vencidas > ⏩ Decidir > Próximas > Sin fecha**; cada cita sale una sola vez, en el primero que le toca, y sus `⏩` se ven como marca en la fila. `day` usa los tres primeros y oculta los recordatorios; `organize` usa los cinco y sí los muestra.

3. **Un menú para todo**: `[h]ora [f]echa [u] ⏩fup [c]lear-⏩ do[n]e [d]rop [s]kip`. `u` con `⏩` vencidos los **mueve** (snooze); sin ellos, añade. Dar fecha u hora **resuelve** los `⏩` vencidos (se borran), igual que el antiguo `plan`. `h` sobre una cita que no es de hoy pide fecha con Enter = hoy — es el caso "asignar esta tarea a una hora de hoy". `drop` pide confirmación (defecto No): en una lista numerada una tecla equivocada borra una cita. Las mutaciones van por los runners de siempre (echo del item, undo, pregunta ocurrencia/serie en recurrentes); solo los followups se editan en el cuerpo directamente (ADR-043).

4. **Cronogramas en solo lectura, sin número.** Un paso de crono no es una cita: no tiene hora ni followup y solo admite `crono done`. `day` lista los pasos activos hoy o vencidos; `organize`, todos los cronos abiertos con barra de progreso y sus pasos activos/vencidos. **Un paso sin fecha propia no cuenta como activo**: hereda `initial-time` (hoy por defecto) y "flotaría", saliendo activo todos los días. Se detecta recalculando las fechas con otro "hoy": si el deadline del paso cambia, flota.

5. **Ambos funcionan en el panel de proyecto** (se retira `organize` de `WORKSPACE_ONLY`). ADR-049 bloqueaba lo que actúa sobre el workspace entero; `day` y `organize` acotados a un proyecto no lo hacen. Los federados no se listan (se leen, no se escriben).

6. **Coexistencia**: `organize --triage`, `-P`, `--undated` y el filtro de tipo siguen llevando al flujo anterior (`core/organize.py`) con un aviso. Se retirarán en una fase destructiva aparte, tras usar `day` un tiempo. `organize` sin proyecto en el panel general remite a `day`.

**Consecuencias**:
- Pros: una sola superficie diaria (citas + vencidas + followups) con un menú; triaje dentro del panel de proyecto; la lista ordena por hora e incluye eventos de varios días; los cronos se ven donde se decide el día sin fingir que son citas.
- Contras: dos verbos más que recordar frente a uno; durante la coexistencia hay dos implementaciones de triaje (`core/organize.py` y `core/triage.py`, que importa helpers de la primera); `organize` a secas en el panel general cambia de significado (antes: triaje de hoy).

**Verificación**: `tests/test_triage.py`.

---

## ADR-050 — Feed de arXiv: bandeja en `notes/`, config aparte, triaje a highlights

**Estado**: aceptada (2026-09-11). Puntos 1 (disparo) y 3 (triaje a highlights) sustituidos por [ADR-063](#adr-063--arxiv-triaje-por-días-curados-aparte-y-disparo-a-las-0900) (2026-12-16).

**Contexto**: el usuario quiere que orbit le traiga cada mañana los artículos nuevos de arXiv que tocan sus temas (neutrinos, Higgs, materia oscura, detectores de xenón/argón/TPC, reconstrucción e identificación, estadística, redes neuronales en física de partículas y astropartículas), y poder marcar los que valen para conservarlos.

**Decisión**:

1. **Un solo disparo: la cadena `shell_start`, no un planificador del sistema.** "Cada día laborable a las 8:30" y "la primera vez que entro" son el mismo código en cuanto hay marca de agua: la fecha del último barrido decide, no el reloj. Un `launchd` a las 8:30 sólo añadiría valor con notificación de macOS —el resultado no se ve hasta abrir orbit— y a cambio mete un proceso más que mantener. Queda como ampliación, no como base.

2. **La config no vive en el fichero que el programa escribe.** La bandeja se reescribe cada mañana; poner ahí los temas metería la única copia de la config dentro de un fichero auto-editado, donde un fallo de formato o una migración futura se la lleva. `notes/arxiv-temas.md` es de lectura para orbit y de escritura sólo para el usuario. Frente a `orbit.json`: admite comentarios y estructura legible, se edita en Obsidian al lado de donde se leen los resultados, y es config **de proyecto**, no de workspace.

3. **La bandeja es bandeja, no archivo.** Los artículos entran arriba de `notes/arxiv.md` como items con casilla (`- [ ] 📎 …`); marcar la casilla y ejecutar `arxiv triage` los promociona a `highlights.md` como `📎 #referencia` y los saca de la bandeja. La marca es una casilla y no una etiqueta escrita a mano porque en Obsidian se resuelve con un clic, y porque es el mismo `- [ ]` que orbit ya usa para las tareas; `#relevante` en la línea sigue valiendo para marcar desde un editor plano o desde el móvil. Es el flujo de captura → triaje que orbit ya tiene, y deja lo curado donde ya está lo curado. Vaciar los no marcados se **pregunta** (defecto No): borrar en silencio lo que el usuario aún no ha mirado sería indistinguible de perder datos.

4. **Filtro determinista antes que LLM.** Categorías de arXiv, puntuación por términos con el detalle de qué acertó, autores vigilados y exclusiones. Tres afinamientos que salieron de mirar el ruido real sobre 321 artículos de tres días: un acierto en el **título** vale el doble que en el resumen; un término **entre comillas** es acrónimo estricto (`"TPC"` no dispara con *tpc* ni *TPCs*); y un tema puede declararse **acompañante** (`+acompaña`), de modo que sólo cuenta si además acierta un tema propio — sin eso, "deep learning" traía predicción de fulguraciones solares por delante de un artículo de doble beta. El enganche para una pasada de LLM está marcado en `_score_entry`; se decidirá con ruido medido, no supuesto.

5. **Deduplicación por identificador sin versión.** Un artículo aparece en varias categorías y reaparece al publicarse su `v2`. El estado (`<workspace>/.arxiv-state.json`) guarda los identificadores base ya vistos, y la marca de agua **sólo avanza si la descarga fue bien**: arXiv caído significa reintentar mañana, no perder un día.

6. **Genérico desde el primer día, aunque hoy sólo lo use un proyecto.** Participa todo proyecto que tenga fichero de temas. No hay lista de proyectos en ningún sitio: la presencia del fichero *es* la suscripción.

**Consecuencias**:
- Pros: ninguna pieza nueva de infraestructura —un módulo de `core/`, una acción en una cadena que ya existía y dos ficheros en `notes/`—; el barrido es idempotente y repetible; el ruido del filtro es auditable porque cada entrada lleva los términos que la hicieron entrar.
- Contras: hay una llamada de red en el arranque del shell (acotada por timeout y silenciosa al fallar); el panel de proyecto no barre, por herencia de [ADR-049](#adr-049--panel-de-proyecto-shell-fijado-a-un-proyecto-inmutable-y-en-modo-ligero); y la calidad del filtro depende de que el usuario mantenga su fichero de temas, que es justo donde se quiere que esté la decisión.

**Verificación**: `tests/test_arxiv.py` (33) + barrido real contra la API de arXiv.

---

## ADR-049 — Panel de proyecto: shell fijado a un proyecto, inmutable y en modo ligero

**Estado**: aceptada (2026-07-28).

**Contexto**: orbit se usa en dos formas. En el escritorio principal, un shell sobre todo el workspace. Y en la segunda ventana de la terna que abre `wks <proyecto>`, un shell del que sólo se espera que trabaje en *ese* proyecto — pero que obligaba a repetir el nombre del proyecto en cada comando (`log orbit "…"`). Nombrar el proyecto en cada línea es ruido puro cuando la ventana entera ya es de ese proyecto.

La forma obvia (un verbo `use <proyecto>` que cambia de contexto dentro del shell) se descartó: si el contexto es mutable hay que mostrarlo, recordarlo y desconfiar de él, y un `use` olvidado escribe en el proyecto equivocado. La ventana ya es el contexto.

**Decisión**:

1. **El fijado se hace al arrancar y es inmutable**: `orbit shell --project X` o la variable de entorno `ORBIT_PROJECT`. No hay verbo para cambiar de proyecto ni escotilla para tocar otro puntualmente. Si quieres otro proyecto, abres otra ventana — que es justo lo que hace `wks`. Un shell = como mucho un proyecto, para toda su vida.

2. **El posicional `project` desaparece de la gramática**, no se rellena a posteriori. `add_project_arg()` (usado por los ~40 sitios que lo declaraban) omite el argumento cuando hay proyecto fijado y lo inyecta como default. Rellenarlo después no serviría: argparse asigna de izquierda a derecha, así que `log "texto"` leería *"texto"* como nombre de proyecto antes de que nadie pudiera corregirlo. Las otras dos formas (`projects` con `nargs="*"` en agenda/report/ls, `--project` con `nargs="+"` en search) sí se rellenan tras parsear: en ellas vacío significaba "todos", y fijados significa "el mío".

3. **Nombrar otro proyecto es un error, no un cambio de destino**. Es la consecuencia peligrosa de (2): sin el posicional, un `log otro "texto"` tecleado por inercia escribiría *"otro"* como mensaje en el proyecto fijado — un fallo silencioso que corrompe la verdad. El guardia dispara sólo con **coincidencia exacta de un token suelto** con el nombre de otro proyecto, de modo que un mensaje entrecomillado (un único token, con espacios) nunca lo activa. Se prefiere un rechazo ocasional injusto —recuperable entrecomillando— a un apunte escrito donde no toca.

4. **Los comandos transversales se bloquean, por lista negra**. Se bloquea lo que *actúa* sobre el workspace o produce una vista transversal (`dash`, `panel`, `cal`, `organize` —desbloqueado por ADR-051—, `focus`, `ring`, `mail`, `setup`, `cloud sync|imgs`, `project create|drop|type`, `ls projects`). Las lecturas inocuas (`search`, `report`, `agenda`, `ls`, `history`) no se bloquean: se **acotan** al proyecto fijado. `save`/`commit` tampoco se bloquean — operan sobre el repositorio, no sobre un proyecto, y querer guardar sin cambiar de ventana es razonable. Lista negra y no blanca para que un comando nuevo no nazca bloqueado por un olvido.

5. **El panel de proyecto arranca en modo ligero: la cadena `shell_start` no corre ninguna acción.** Todas operan sobre el workspace entero, y con dos ventanas abiertas se duplicarían: dos watchdogs pasando el doctor sobre todo, la oferta de commit repetida, y el aviso `.doctor-pending` repartido entre las dos —lo vería sólo la que llegara primero, que es peor que no verlo—. Por lo mismo el panel de proyecto no dispara la cadena de medianoche ni consume ese aviso. **El panel general es el dueño del workspace**; el de proyecto es un invitado. Un action nuevo en la cadena hereda la regla sin tocar nada.

6. **Fallar al fijar aborta el arranque**. Degradar en silencio a panel general dejaría una ventana que *parece* de proyecto y escribe en cualquier sitio: exactamente el fallo que todo lo anterior evita.

7. **Historial de readline por panel** (`~/.orbit_history-<proyecto>`). `write_history_file` reemplaza en vez de anexar: con un fichero único, la última ventana en cerrarse pisaba el historial de las demás. Efecto secundario deseable: la flecha arriba de cada panel ofrece los comandos de *su* proyecto.

**Consecuencias**:
- Pros: el comando más frecuente pierde su argumento más repetido; la garantía "esta ventana no toca otro proyecto" es estructural, no disciplina del usuario; desaparece la duplicación de daemons y avisos entre ventanas, que ya existía antes de esta funcionalidad.
- Contras: no hay one-liners entre proyectos desde un panel fijado (es la decisión, no un efecto colateral); el guardia puede rechazar un texto sin comillas cuya primera palabra coincida exactamente con otro proyecto; `wks` exige que el nombre del workspace coincida con el del proyecto de orbit, y sólo resuelve contra el workspace `ws` que `worbit` tiene fijo.

**Verificación**: `tests/test_context.py` (30).

---

## ADR-048 — El libro de caja vive en el logbook; `ledger.md` es un derivado

**Estado**: **DEROGADA por ADR-054** (2026-09-29); aceptada el 2026-07-28. El código la sigue aplicando hasta la retirada (F3 de ADR-054).

**Contexto**: los proyectos de gestión necesitan llevar ingresos y gastos (con su justificante en PDF) y saber el saldo. La forma obvia era un quinto fichero-verdad por proyecto con una tabla markdown editable a mano. Pero orbit acababa de converger sus tres ficheros-verdad a una gramática única de items (ADR-045/046), y una tabla-como-verdad significaba un segundo parser, un segundo doctor, una segunda ruta de migración y edición in-place de tablas. Además obligaba a duplicar la huella del movimiento en el logbook, con el riesgo de desincronización entre ambas copias.

**Decisión**:
1. **Un movimiento de dinero ES una entrada de logbook** con tag `#gasto` / `#ingreso` (y `#arrastre`, que escribe solo `archive`). No hay fichero-verdad nuevo: el apunte del diario y el movimiento contable son el mismo objeto, así que no pueden desincronizarse. La cabecera lleva **una sola tag** (la dirección), como cualquier entrada de logbook; partida, beneficiario e importe van en **una línea de cuerpo** de tokens `emoji valor` unidos por `·`, la misma gramática que la línea temporal de las citas en `agenda.md` (`▶️ … · ⏰ … · 🔔 …`). El justificante viaja en el enlace de cabecera que `add_entry_with_ref` ya renderiza. El lector acepta también el primer formato (un token por línea, partida como segunda tag).
2. **`ledger.md` es 100 % derivado** (`views/ledger.py`): tabla con saldo corrido, regenerable en cualquier momento. Sin parser de escritura, sin migración: si el formato cambia, se regenera.
3. **Ningún verbo de escritura nuevo**: se reutiliza `log --entry gasto|ingreso`, que ya trae `--date`, el routing `--import`/`--link` del justificante y el vocabulario de tags. El precio es una rama condicional en un comando permisivo (importe y concepto pasan a obligatorios para esas dos tags); se acepta frente a duplicar verbos que serían sinónimos.
4. **El signo lo deriva la tag, nunca el usuario**: `--amount` se teclea sin signo y lo rechaza si lo lleva. Al releer, si el signo escrito a mano contradice la tag, manda la tag y se reporta. Aritmética en `Decimal`, nunca `float`.
5. **`ledger.md` se emite al directorio del proyecto**, no a `📊panel/`. Excepción consciente al principio truth-layer/view-layer (ADR-041 sentó el precedente): `📊panel/` es transversal y esto es por-proyecto; el usuario quiere su ledger junto a los otros cuatro ficheros. Es además el **primer fichero de proyecto opcional** (creación perezosa), así que nada puede exigir su presencia.
6. **Una partida por proyecto**: se declara en el primer movimiento y los demás la heredan. Se guarda denormalizada en cada movimiento a propósito, para que `ledger.md` siga derivándose solo del logbook y varias partidas no exijan migración.

7. **`archive` nunca deja un saldo falso**. `_clean_logbook` **borra** las entradas anteriores al corte, y un movimiento vive en el logbook: sin más, archivar dejaría un saldo *incorrecto*, no incompleto, y sin avisar. Así que archivar un proyecto con movimientos pregunta antes, y **ambas ramas dejan rastro en la verdad**: consolidar escribe una entrada `#arrastre` por partida con su neto (fechada el día del corte, y el lector la ordena primero en empate); declinar escribe una `#arrastre` de importe 0 que marca el corte, para que `ledger.md` —que es derivado y solo ve lo que existe— pueda encabezar con el aviso en vez de imprimir un saldo truncado con aplomo. Archivados sucesivos componen por construcción: el segundo barrido funde el arrastre del primero.

**Consecuencias**:
- Pros: cero doble verdad, cero parser de escritura, cero migración; la gramática del workspace no se fragmenta; el fichero derivado es desechable.
- Contras: corregir un movimiento antiguo obliga a reescribir una entrada de diario pasada (se acepta la edición in-place: usuario único, sin requisito de auditoría, git conserva la historia; no hay asientos de rectificación). Una edición externa en Obsidian no refresca `ledger.md` hasta el siguiente `save` o `orbit ledger`.


**Verificación**: `tests/test_ledger.py` (69) + `tests/test_ledger_view.py` (25) + `tests/test_ledger_archive.py` (12).

---

## ADR-047 — Nombres de fichero de proyecto genéricos (`agenda.md` en vez de `<proyecto>-agenda.md`)

**Estado**: aceptada (2026-07-23).

**Contexto**: cada proyecto vive en `espacio/tipo/<proyecto>/` y sus cuatro ficheros se llamaban `<proyecto>-project.md`, `<proyecto>-logbook.md`, `<proyecto>-highlights.md`, `<proyecto>-agenda.md`. El prefijo `<proyecto>-` es redundante (la carpeta ya nombra el proyecto) y, en Obsidian usado como bóveda del espacio, alarga las tabs, el quick-switcher y los títulos. El lector ya soportaba los nombres genéricos como fallback desde antaño (`find_*` en `core/log.py`).

**Decisión**:
1. **Canónico = genérico**: `project.md`, `logbook.md`, `highlights.md`, `agenda.md`. `project_file_path` (creación + path canónico) devuelve el genérico; las plantillas y el bootstrap crean genérico; el pie de enlaces del índice y el backlink de notas usan rutas relativas al genérico.
2. **Lectura tolerante + migración**: los `find_*` prueban primero el canónico y caen al `<base>-<kind>.md` legacy (helper `_legacy_path`), así que **los proyectos sin migrar siguen funcionando** con el código nuevo — no hay ventana rota. La migración renombra en disco con `git mv` (preserva historial) y reescribe los enlaces estáticos embebidos.
3. **Índice = `project.md`** (no `main.md`): ya estaba soportado como genérico y evita que el resolvedor lo confunda con sus hermanos genéricos (`agenda.md`/`logbook.md`/`highlights.md`); el glob-fallback de `find_proyecto_file` excluye explícitamente esos stems.
4. **Enlaces**: los auto-generados (secretario/panel/render) se regeneran vía `resolve_file` en cada `save`/`dash`. Los estáticos ya escritos (pie del índice, backlink de notas, cross-refs) se reescriben en la migración quitando el prefijo `<base>-` del **nombre de fichero**, conservando la ruta → los cross-project no se rompen. Orbit usa enlaces markdown relativos, no wikilinks, así que el grafo de Obsidian se mantiene.

**Consecuencias**:
- Pros: tabs/quick-switcher/títulos de Obsidian cortos; nombres coherentes con la carpeta; menos ruido. Sin ventana rota (fallback legacy).
- Contras: en Obsidian los basenames dejan de ser únicos en la bóveda → `[[wikilink]]` por nombre se vuelve ambiguo (se desambigua por carpeta). Aceptado: el usuario navega por carpetas/grafo, no por wikilinks-por-nombre. Cambio mecánico amplio (renombrado ~300 ficheros + reescritura de ~124 enlaces por workspace).

**Verificación**: `orbit doctor` (`_check_refs`) marca cualquier enlace colgante tras la migración; git como red de seguridad.

---

## Lo que se ha descartado explícitamente

Lista breve de propuestas consideradas y rechazadas, para que no vuelvan a discutirse sin contexto:

- **Multi-user / colaborativo** — cambia todo (permisos, identidad, conflict resolution). No es el valor.
- **UI web o desktop app** — el terminal + markdown ES el valor.
- **Base de datos (SQLite, etc.)** — agenda.md / logbook.md ES la database.
- **Plugin system** — prematuro. Cuando llegue un caso real, se rediseña.
- **`cloud_url` en descripción de eventos de Calendar.app** — descartado 2026-05-11 (memoria `project_cloud_url_in_calendar`).
- **Reverse sync Calendar.app → orbit (`gpull`)** — descartado v0.28; código dormante en `core/gimport.py` (borrado en v0.33).
- **`.ics` como verdad** — descartado v0.32; ver ADR-010.
- **Más backends de sync** (Office365 nativo, CalDAV) — `.ics` ya los cubre. Cada backend nuevo es deuda.

---

## Cómo añadir una decisión nueva

1. Asignar siguiente ADR-NNN.
2. Estructura: **Estado** + **Contexto** + **Decisión** + **Consecuencias** + (opcional) **Tradeoff considerado**.
3. Si reemplaza una decisión previa: marcar la anterior como **DEROGADA** y enlazar.
4. Mencionar el ADR cuando la decisión se invoca en código (`# see ADR-018`).
