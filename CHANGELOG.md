# CHANGELOG.md — Historial detallado de orbit

Detalle de cada versión publicada (v0.19 → v0.38). La versión **actual** se
describe en [CLAUDE.md](CLAUDE.md) bajo "Estado actual"; cuando deja de ser
actual, su entrada se mueve aquí.

Más reciente arriba. Para decisiones de arquitectura (no historial de cambios)
ver [DECISIONS.md](DECISIONS.md); para código retirado y pasos de revival ver
[DORMANT.md](DORMANT.md).

---

### Unreleased — save: sincronización con el remoto

- `save` con solo ficheros no trackeados ya no da "✗ Error al hacer el save"
  (`git commit` fallaba con "nothing to commit"): dice "Sin cambios".
- Arranque y `end`: nuevo `sync_remote()` tras el save, **haya o no cambios**.
  Antes el push solo ocurría si ese save tenía algo que guardar, así que los
  commits de `orbit save` se quedaban en local; y si el remoto había avanzado
  (otra máquina) el push fallaba con un "Error en push" sin motivo.
  Ahora: `fetch` → `pull --no-rebase` si vas por detrás → `push` si vas por
  delante. Pull con conflictos → `merge --abort` (workspace intacto) y se
  muestra el error de git; errores de fetch/push también se muestran.

### Unreleased — triaje: lotes con varios grupos + vencidas por familia

- `day fup` / `day @fam`: un lote admite varios grupos en una línea
  (`1-5 fam 7 clean 9 none`). Antes, todo lo que seguía a la primera
  respuesta se guardaba como descripción del ⏩ (`⏩ 2026-11-04 2 3 clean 8
  none 11 monday`). `clean` / `none` con texto detrás → error, no se aplica.
- Secretario `agenda.md` (con familias): las ⚠️ vencidas salen de la tabla
  de Hoy y van al callout de su familia junto a los ⏩ (vencidas primero, sin
  tope). Una familia con solo vencidas ya tiene callout. Títulos
  `💧 hk · ⚠️1 ⏩2`; sección `### ⏩ Por triar · ⚠️N vencidas · ⏩M`.

### Unreleased — `project rename`

- `orbit project rename <name> <nuevo> [--dry-run]`: mueve el directorio
  (`git mv`) y su carpeta en la nube; actualiza enlaces (también
  percent-encoded), `[[wikilinks]]` con y sin emoji, symlinks, cabecera de
  `project.md`, `families`, `.arxiv-state.json`, `.ics` y el historial del
  panel. Bloqueado en el panel de proyecto. No hace commit.

### Unreleased — ledger: retirada de lo provisional y del ledger en el logbook

- `ledger <p>` / `ls ledger`: **icono de estado tras el de tipo** (▶️ solicitada ·
  🆔 aceptada · 🔒 cerrada = facturada · ☑️ verificada con la USC · 🚫 anulada),
  con leyenda; al final `🆔 ID`, `🔗`, `⏳`. Línea compacta: sin beneficiario
  ni facturas `└ 🧾` (siguen en `--long` y `ledger.md`). `--long` usa la misma
  columna de estado.
- Fuera `ledger --check <ficheros USC>` y `ledger --export` (los hace
  usc-ledger) y el extra `ledger` (reportlab, openpyxl).
- Fuera el ledger en el logbook (ADR-048/053): `log --entry ledger|gasto…`
  se rechaza (→ `ledger add`), fuera `ledger --close`, la consolidación
  `#arrastre` de `archive` (que ahora conserva el rastro) y `ledger migrate`.
  `--mark/--unmark` siguen como alias de `edit --confirm/--unconfirm`.
- Fuera los gastos `🔗` contra un compromiso (`add --commit/--closes`): la
  factura va dentro de la folla (`edit --factura`). Fuera `ledger close`:
  cerrar es `edit --status cerrada`.

### Unreleased — folla con historia y facturas dentro (ADR-062)

- `ledger <p> edit E PDF [--status aceptada --id CM…]`: el PDF pasa al título y
  la versión anterior queda en la historia `📎` (sin `--force`, sin perder ☑️).
- `--status solicitada|aceptada|cerrada` (compromisos); `cerrada` con PDF = la
  factura (`🧾`) + 🔒. `--factura` añade una factura sin cerrar (varias por folla).
- Estado deducido (sin 🆔 / 🆔 / 🔒 / 🚫) en `ls ledger`; facturas debajo.
- `ledger <p> fold [--dry-run]`: gastos `🔗` → `🧾`, notas de justificante →
  `📎`, anuladas fuera, renumera libro y rastro del logbook.
- `ledger.json` v3 (`status`, `docs`, `invoices`, `mails`).
- `email <p> --ledger [E]`: el correo a la historia de la entrada (`✉️`) y
  `💶 ledger N` en su entrada del log; sin E, lista y pregunta.
- Historia de la entrada (`📎 🧾 ✉️`) como pila ordenada por fecha.
- **Facturada ≠ cerrada**: la 🧾 no cierra; el 🔒 lo pone usc-ledger
  (`--status cerrada`) o tú a mano; `--status aceptada` reabre. `fold` no cierra.
- `ls ledger`: tipo como icono (💰 📄 💸 🧾) con leyenda, importes alineados.

### Unreleased — email --task / --ms (ADR-061)

- `email --task` / `--ms` (+ `--date`, `--fup`) crea además una tarea / hito
  con el correo como ref `✉️` y 📝 / 📦 en el cuerpo; título = asunto sin
  `Re:`/`Fw:`; sin fecha ni ⏩ pregunta como `add -i`. `--fup` suelto es
  error. Con `--p`, la cita va a un proyecto.
- `--ev` lleva también 📝 / 📦 al evento.
- `day`: las citas con correo de origen muestran `[✉️]` clicable.
- `_generic_add` acepta `desc` como lista de líneas de cuerpo.
- ADR-061 recoge el diseño de las cuatro fases.

### Unreleased — email --p y completar entradas

- `email <p> --p otro…` registra el correo en varios proyectos: una entrada y
  una copia (📝 / 📦) por proyecto; el original se pide a Mail una sola vez.
  Con `--ev`, pregunta en qué proyecto va el evento.
- Un correo ya registrado + `--note` / `--keep` completa la entrada existente
  (antes de su 🆔); las entradas antiguas de una línea ganan 👤 📅 🆔.

### Unreleased — email --keep: el original en cloud/emails/

- `email --keep` guarda el correo original completo (adjuntos incluidos)
  como `cloud/emails/YYYY-MM-DD-<asunto>.eml` (mismo nombre base que la nota
  de `--note`) y lo enlaza en el cuerpo con `📦 [original](…)`. Fuente: Mail
  (`source` del mensaje seleccionado, comprobando el message-id) o `--eml`;
  Outlook avisa. Dedupe por contenido (`_2`). `ls email` muestra `📦`.

### Unreleased — email: entrada con cuerpo y `ls email`

- `email` escribe el título enlazando **siempre** el correo en Mail (sin
  «Email:») y un cuerpo con `👤 remitente · 📅 fecha del correo`, `📝 nota`
  (con `--note`) y `🆔 message-id`, para encontrarlo si el enlace falla.
  Desaparece el enlace secundario `✉️ [original]`.
- Un correo ya registrado en el proyecto no se repite.
- Nota de `--note`: el nombre ya no lleva `Re:`/`Fw:`/`RV:`.
- `email <texto>` explica que no busca: registra el correo seleccionado.
- Nuevo `ls email [proyecto|@familia] [texto]` (`views/emails.py`): fecha,
  remitente, asunto clicable → Mail, 📝 → nota; lee también las entradas
  antiguas. Diseño en `claude/notes/2026-10-26_email-diseno.md` (fase 1).

### Unreleased — day fup: `plan` para planificar lo que aflora por un ⏩

- En los lotes de `day fup` / `day @familia`, `3 plan` pone la tarea / hito
  en hoy y `3 5 plan mañana` en esa fecha; los ⏩ vencidos se borran. Antes,
  una fecha a una tarea que salía por un ⏩ solo movía el ⏩. Rechazado en
  eventos, recordatorios, recurrentes y con crono (ADR-060 §9).

### Unreleased — ledger: compromiso y facturas como una operación

- `ledger <p>` / `ls ledger` / lista de `edit`: cada gasto que consume un
  compromiso sale **debajo de él** (`└`); el compromiso lleva el importe entre
  paréntesis y, si sigue abierto, `⏳ pendiente X`. El libro no cambia: dos
  entradas, dos documentos (`--long` sigue siendo cronológico).

### Unreleased — crono: borrado al hacer drop y huérfanos en el doctor

- `task/ms drop` de un item con crono pregunta si borrar el fichero del crono
  (defecto No); al borrarlo, el item pierde el enlace. Sin terminal no se toca.
- `doctor` avisa de los cronos huérfanos (ningún item los enlaza) y
  `doctor --fix` propone borrarlos. `core.cronograma.orphan_cronos`.

### Unreleased — `day`: proyecto clicable

- En `day` (y `day fup`, `day @…`), el `[⚙️proyecto]` de cada fila es un
  enlace OSC 8 a su `project.md`; los relativos del título se resuelven
  contra ese proyecto. `core/termlink.py` gana el modo `day`.

### Unreleased — ledger: marcas, `edit --dry-run`, justificante repetido

- **Línea compacta** de `ledger <p>` / `ls ledger` / selector de `edit`: marcas
  `🔗 N` (compromiso que consume) y `🔒` (cierra / compromiso cerrado).
- **Fix**: `ledger <p> edit N … --dry-run` aplicaba los cambios y copiaba el
  justificante; ahora solo los enseña.
- **`edit --doc`** con un nombre ya importado en `ledger-logs/`: se reutiliza si
  es idéntico (hash) y si no se copia con sufijo `_2`; un justificante que
  falla ya no aborta el resto de campos. `link_import.apply_mode` gana
  `dedupe` y `dry_run`.

### Unreleased — triaje por familia (fase B) · ADR-060

- **`day @hk` / `day @hk @next` / `day @all`**: propuesta sobre ⚠️ y ⏩
  (al próximo día de la familia; ≥ 14 días → sin fecha, quitar ⏩ o a mano) y,
  después, lotes. `day fup @hk`: lotes sin propuesta.
- **Lotes**: rangos `1-5`, `fam`, `clean`; el lote se valida entero.
  **La fecha mueve lo que aflora**: una tarea vencida cambia de fecha, el resto
  recibe ⏩ (enmienda ADR-056/058 en lotes).
- **`organize @hk`**: revisión de todo lo pendiente de la familia.
- **`@familia` en `ls`** (`ls tasks @hk`, `ls cronos @hk`…).
- Antigüedad del ⏩ más viejo junto al recuento (`⏩4 (23 d)`).
- `day` el día de una familia: `💡 Hoy es día de … → day @hk`.
- **Retiradas** las formas antiguas de `organize` (`--triage`, `-P`,
  `--undated`, filtro de tipo) y el alias `reorganize`.

### Unreleased — familias de proyectos (fase A) · ADR-059

- **`families` en `orbit.json`**: grupos de proyectos (por nombre y/o por
  tipo) con sus días de la semana; un proyecto, una familia. `core/families.py`.
- **Hoja por familia** `📊panel/secretary/families/<familia>.md` (⏩ ·
  ⚠️ · 📅 30 días · 🗂️ sin fecha · 📊 cronos) en callouts plegables, abiertos
  el día de la familia. Carril hot, con `agenda.md`.
- **`agenda.md`**: línea `👥 Familias`, «Hoy es día de …» y ⏩ por triar
  agrupados por familia en callouts.
- **`day` / `day fup`**: ⏩ Decidir agrupado por familia, la del día primero.
- **Render**: callouts → `<details>`; las hojas de familia también van a la nube.
- **`doctor`**: avisa de miembros inexistentes y de duplicados.

### Unreleased — `ledger` en una línea por entrada

- **`ledger <p>` y `ls ledger`** imprimen el libro con la línea compacta del
  selector de `edit` (nº · fecha · tipo · importe · título · beneficiario ·
  ☑️/🚫), con el título enlazando el justificante (OSC 8 en terminal; también
  en `ledger <p>`, que antes sacaba el markdown crudo). La tabla anterior
  queda tras `--long`. Solo para proyectos con libro (ADR-054).

### Unreleased — calendario de carga en el secretario · ADR-056

- **`day` empieza por el bloque 🎯 Focus**: las tareas del focus day de hoy,
  en orden de la hoja y numeradas primero, aunque no tocaran hoy; las hechas
  se ven sin número. Línea con los bloques de la semana. **Hoy** pasa a
  ordenarse como en el secretario: por hora y lo sin hora debajo.
- **`focus day`: más candidatas** (ADR-057 §12). Grupos 📅 hoy/vencidas ·
  ⏩ followups ≤ hoy (tasks e hitos) · ⚓ tasks abiertas de los proyectos
  ancla de la focus week. Elegirlas no toca su fecha ni su ⏩.
- **`focus day` / `focus week` con hoja ya hecha muestran el focus** (estado
  en vivo: tareas del día; bloques por proyecto con día/hora y resumen de
  días) antes del menú. Enter sale sin tocar nada (antes: añadir / regenerar
  contador).
- **`day` / `organize` marcan 🎯 lo que está en focus hoy** (tareas del
  focus day y bloques de la focus week), delante del título.
- **Agenda del secretario sin H1: icono del workspace como marca de agua**
  en Obsidian. `agenda.md` lleva frontmatter `cssclasses: [orbit-secretary]`
  y el snippet `orbit.css` de cada vault pinta el 🚀/🌿 de fondo. El render
  a HTML quita el frontmatter.
- **`focus week` con hoja hecha: menú nuevo** `1) cambiar proyectos /
  fechas · 2) contar · 3) $EDITOR · Enter sale`. *Cambiar* = bucle
  `[a]ñadir proyecto · [q]uitar proyecto · [m]over bloque`. Quitar **borra**
  los bloques abiertos (no ❌; los cerrados quedan); mover cambia día/hora
  conservando el id. API: `reschedule_task` / `delete_task`. Retirada la
  opción «escribir retrospectiva» (va por el editor).
- **ADR-058: el ⏩ del triaje no mueve la cita.** `u` (y `day fup` por lotes)
  añade el ⏩ y deja la fecha; si la cita salía por un ⏩ vencido, lo mueve.
  Solo `none` deja sin fecha. Menú con iconos: ⏰ 🗓️ ⏩ 🧹 🏷️ ✅ ❌ ⏭️.
- **Triaje: 🏷️ `[t]ítulo`** cambia el título de la cita (título único, crono conservado).
- **`agenda … --sec`**: agenda de un día o un rango en formato secretario
  (tablas por día + mini-calendario de carga) en
  `📊panel/secretary/agenda-rango.md`, y la abre. Máx. 62 días.
- **`📊panel/secretary/calendar.md`** (3 meses) pinta la carga de cada día
  con el gris de `day fup` (5 niveles, `<span style="background:…">`); el nº
  de citas va en el `title` (al pasar el ratón). Días con hito abierto
  subrayados (la negrita no se ve sobre gris), hoy `[dd]`, días pasados tenues. Leyenda arriba.
- **`agenda.md` del secretario**: mini-calendario de hoy a +7 días con la
  misma carga, entre los contadores y `## 🎯 Focus`.
- **Título** `# <emoji> Agenda — <space>` en la agenda del secretario
  (distingue dos workspaces abiertos a la vez en Obsidian).
- **Siguiente paso del crono** (ADR-055): en la agenda del secretario, una
  tarea / hito con crono sin pasos activos ni vencidos lleva debajo
  `↳ <siguiente paso>` (el de fecha más temprana; sin fechas, el primero
  abierto del fichero). También en Próximos días y en las filas ⏩.
- **`ls cronos [p]`**: por crono, el nombre que acepta `crono edit` (enlace
  al fichero), progreso, item que lo lleva y `↳` siguiente paso. Solo lee.
  Fix: `crono edit … --open` sin editor pasaba `True` como editor.
- `core/loadcal.py`: `milestone_days`, `md_cell`, `md_legend`, `render_md`.
  Cuenta igual que `day fup`: proyectos propios, sin recordatorios (las
  citas federadas salen en las tablas pero no suman carga).

### v0.45.0 (2026-10-04) — focus week + focus day · ADR-057

Primera versión numerada desde v0.44.0: incluye también las entradas
*Unreleased* que siguen (ADR-052 → ADR-056).

- **`orbit focus day`**: hasta 5 tareas focus de hoy (tasks e hitos abiertos
  de hoy o vencidos; `+proyecto` amplía). Se apuntan en `## Días` de la hoja
  semanal; sin focus week se crea hoja mínima. Menú añadir/rehacer/abortar.
  Sustituye al pendiente `day top`.
- **Hoja semanal lunes–domingo** con símbolos por bloque/tarea (⬜ ✅ ❌ ❔,
  fecha `MM-DD` opcional) y línea `- Balance:`.
- **Balance en el primer save**: días (congela, sin drop) y semanas (drop de
  bloques abiertos en mission, `Balance: hecho`). Acción `focus_balance` en
  `commit_pre`. Hojas antiguas: una vez, sin drop.
- **Hook done/drop**: `task done`/`task drop` (y `organize`/triaje) marcan
  `✅/❌ MM-DD` en la hoja.
- **Secretario**: sección `## 🎯 Focus` entre los contadores y 📅 Hoy, con
  estado en vivo.
- **`orbit focus summary [--weeks N]`**: éxito 0–5 por día y, aparte, por
  semana; dígito + fondo gris.
- `focus year` y el contador leen la hoja balanceada (el histórico sobrevive
  a `archive`); columna Fechas lun–dom.
- Fix: "añadir bloques" (menú de semana existente) ya no reescribe la hoja
  ni pierde la retrospectiva.
- Interno: `core/focus.py` → paquete `core/focus/`; `api.ensure_orbit_id`.

### Unreleased — `day fup`: calendario de carga y ⏩ por lotes · ADR-056

- `day fup` pinta encima del prompt un calendario (semana en curso + 4) con la
  carga de cada día como fondo gris en 5 niveles (0 · 1–4 · 5–9 · 10–14 ·
  ≥15 citas); glifos `· ░ ▒ ▓ █` fuera de un terminal. Número entre
  paréntesis opcional: `"load_calendar": {"counts": true}`.
- ⏩ por lotes: `3 5 7 viernes`, `3:viernes 5:+7`, `3 5` (pide fecha), `none`;
  eco de lo entendido y confirmación; lote inválido no aplica nada.
- Nuevo `core/loadcal.py` (carga por día + render), reutilizable por el
  calendario del secretario.

### Unreleased — crono como atributo de tarea / hito (F1–F2 + triaje de F3) · ADR-055

- **F2 — pasos bajo su item**: en `day`/`organize` los pasos activos hoy o
  vencidos salen sangrados (`↳`) bajo la tarea / hito; un paso así hace
  aflorar el item (⚠️ Vencidas o Hoy). En el panel del secretario van en la
  misma celda (`<br>↳ …`) y el item entra en *Hoy*. El bloque 📊 Cronogramas
  queda solo para cronos sin item.
- `.ics`: un crono enlazado ya no se exporta; al calendario va solo el item.
- `--crono NOMBRE` adopta por coincidencia parcial única un crono existente.
- **F3 (triaje)**: un item con crono conserva su fecha con el `⏩` del
  triaje; `none` / `--fup none` se rechazan (excepción a ADR-052).

- **`--crono [NOMBRE]`** en `task add/edit` y `ms add/edit`: el item enlaza su
  cronograma al final de la cabecera (`[📊](cronos/crono-x.md)`); crea el
  fichero si falta (nombre = título sin tildes) o enlaza el existente.
  `edit --crono none` desenlaza sin borrar el fichero.
- Un crono ↔ un item abierto; rechazado en citas recurrentes. El enlace es por
  fichero: renombrar el item no lo rompe. El lector tolera el enlace al
  principio de la cabecera.
- **Porcentaje en las vistas** (derivado, nunca en la verdad): `day` /
  `organize`, `agenda`, `ls tasks`/`ls ms` (enlace clicable OSC 8), secretario (`agenda.md`, filas vencidas/⏩), `hitos.md`
  y echo del CLI.
- Aditivo: `crono add`, el bloque 📊 de `day`/`organize` y `deadline:` siguen
  igual (se retiran en F4).

### Unreleased — ledger: libro de contabilidad propio (F1) · ADR-054

- **`ledger.md` pasa a ser la verdad** cuando tiene cabecera de libro
  (🏷️ partida + 📆 validez): movimientos numerados, `🗂️` categoría, `☑️ fecha
  · ID`, `🚫` anulada, `📝` notas. Sin libro, todo sigue como en ADR-053.
- Verbos: `ledger <p> init | add [PDF] | edit N | close N | cancel N | check`.
  `add` pregunta lo que falte; `edit` deja nota automática y exige `--force`
  sobre una entrada confirmada (le quita el ☑️); `--confirm ID` para
  herramientas externas.
- Rastro en el logbook (`💶 título · ledger N #tipo`), justificantes en
  `cloud/ledger-logs/`, derivados `ledger-summary.md` + `ledger.json` v2.
- `check`/`doctor`: numeración, validez, categoría, beneficiario, `🔗`,
  justificantes; avisos de rastro y de PDFs sin entrada.
- `read_movements` despacha al libro; `archive` ya no ofrece arrastre si hay
  libro.
- **F2 — `ledger <p> migrate --from D --to D [--cats …] [--dry-run]`**:
  logbook → libro (numeración por fecha, `🔗` a nº, PDFs a `ledger-logs/` con
  enlaces reescritos en todo el proyecto, rastro en el logbook).
  Pendiente: F3 (retirar lo de ADR-048/053).

### Unreleased — ledger: la cuenta del proyecto (ingresos, compromisos, gastos) · ADR-053

- **Tres tipos**: `#ingreso`, `#compromiso` (reserva dinero; referencia `🆔`,
  provisional `P01` si no se da) y `#gasto`. Un gasto con `🔗 REF` consume un
  compromiso; **varios gastos** por compromiso; se cierra solo al cubrirlo, o
  con `🔒` (`log --cierra` en el último gasto, o `ledger <p> --close REF`).
- **Obligatorio**: beneficiario e importe (€). **Opcional**: justificante
  (se importa solo a `cloud/logs/`), referencia, nota (`--nota`, `📝`).
- `log --entry ledger` pregunta el tipo; al anotar un gasto lista los
  compromisos abiertos con lo pendiente.
- **`ledger.md`**: resumen y tabla de movimientos con **Gastado** y
  **Disponible** acumulados. **`ledger.json`** (contrato para herramientas de
  fuera, con `key` por movimiento).
- **Conciliado**: `☑️ <ref externa>`, puesto por una herramienta externa con
  `ledger <p> --mark <clave> <ref>` / `--unmark`.
- **`ledger <p> --check`**: errores (justificante que no existe, `🔗` roto,
  referencia repetida, entrada ilegible; también en `orbit doctor`) y dos
  avisos (compromiso abierto > 60 días, documento sin movimiento;
  `.ledger-ignore`).
- La revisión con la USC sale de orbit (herramienta `usc-ledger`).
  Provisionales hasta entonces: `--check <ficheros USC>` (informe en
  terminal) y `--export <dir>`.
- `archive` no parte un compromiso de sus gastos.
- Descartado en el camino: vocabulario de la USC en orbit (folla, dietas,
  factura, autorización), `#anulacion`, `#conciliacion`, moneda original,
  emparejado aproximado y comprobaciones heurísticas.

---

### Unreleased — `agenda clean [proyecto...] [--dry-run]`

Alias de `archive <proyecto> --agenda --months 0`: borra de la agenda lo
cerrado y lo pasado hasta hoy, con la misma confirmación. Sin proyecto usa el
del panel fijado (nunca barre el workspace desde un panel de proyecto).

La parte de agenda de `archive` (y por tanto `agenda clean`) **lista cada cita**
que borraría —antes solo daba el recuento— y la confirmación pasa a `[s/N]`:
Enter ya no borra.

---

### Unreleased — `archive --agenda` ya no borra series vivas ni eventos en curso

`archive` decidía si un evento era pasado por su fecha de **inicio**: borraba
una serie recurrente entera si su fecha base era antigua (aunque siguiera
viva) y un evento de varios días empezado antes del corte aunque terminara
después. Ahora (`_event_last_day`): varios días → fecha de fin; serie →
su `until`, y sin `until` no se archiva nunca.

---

### Unreleased — `--fup none`, `day fup`, verificación en el triaje, títulos únicos

- **`--fup none` / `<tipo> fup … none`**: la tarea o el hito queda sin fecha,
  hora, ring ni `⏩` (someday). Rechazado en eventos, recordatorios y
  recurrentes, y combinado con `--date`/`--time`/`--recur`/`--ring`.
- **`u` en `day`/`organize`** sobre una tarea o hito no recurrente con fecha:
  además de poner el `⏩`, **quita la fecha y la hora** (el `⏩` es cuándo volver
  a decidir). Acepta `none`. Eventos, recordatorios y recurrentes: solo `⏩`,
  como antes.
- **`day fup [proyecto]`**: la lista de `day`, sin menú; elegir un número pide
  la fecha del `⏩`.
- **Verificación**: tras cada acción del triaje se relee la agenda y se muestra,
  encima del prompt, el estado real de la cita (`→ cancelada`, `→ completada`,
  `→ sin fecha · ⏩ …`); un drop/done sin efecto se señala con `⚠️`.
- **Títulos únicos**: `add` y `edit --text` rechazan un título que ya tiene
  otra cita abierta del mismo tipo en la agenda (sin distinguir mayúsculas ni
  espacios). Las cerradas no cuentan. La API (`core/api.py`, que usa `focus`)
  no aplica la regla.

---

### Unreleased — `save` no pregunta; mensaje propio con `--commit`

`orbit save` ya no pide el mensaje ni la confirmación `[S/n]`: muestra los
ficheros modificados y guarda con `sync <fecha hora>`. Un mensaje propio solo
con `orbit save --commit "…"`; el mensaje posicional (`orbit save "…"`)
desaparece y ahora es un error de argumentos.

El save+push del arranque de la shell y de `end` (`startup_commit_offer`) sigue
la misma regla: ya no pregunta `[mensaje / Enter / n]`, guarda y empuja
directamente con `sync <fecha hora>`. Se corrige de paso que responder `s`
hacía un commit con el mensaje "s". Fuera de una tty no hace nada, como antes.

### Unreleased — `--end` en eventos recurrentes: rechazado si solapa la serie

`ev add … --recur weekly --end 2026-12-01` creaba un evento **de 76 días** que se
repetía cada semana: cada ocurrencia seguía "en curso" al llegar la siguiente y
el secretario lo pintaba todos los días, una vez por serie. Quería decir
`--until` (fin de la repetición).

- `overlaps_next_occurrence()` en `core/agenda/recurrence.py`: el fin del evento
  alcanza la siguiente ocurrencia calculada con la aritmética de siempre.
- `add` (vía `core/api.py`, así que cubre toda entrada por la API) y `edit`
  (sobre el resultado: fecha, fin y recurrencia efectivos) lo rechazan con un
  mensaje que propone `--until` (en `edit`, `--end none --until`).
- Un evento ya mal escrito se puede reparar con `ev edit … --end none --until`.

### Unreleased — `day` y `organize <proyecto>`: triaje del día y del proyecto

Dos comandos sobre un motor común (`core/triage.py`, ADR-051). Listan las citas
numeradas por bloques y abren el mismo menú sobre la elegida.

- `day [proyecto]`: **Hoy** (eventos, también los de varios días y las
  ocurrencias de recurrentes; tareas/hitos de hoy; sin hora primero, luego por
  hora) · **⚠️ Vencidas** · **⏩ Decidir** (followups ≤ hoy). Sin
  recordatorios ni tareas en reposo.
- `organize <proyecto>`: además **Próximas** y **Sin fecha**, con recordatorios.
- Menú: `[h]ora [f]echa [u] ⏩fup [c]lear-⏩ do[n]e [d]rop [s]kip`. `u` mueve
  los `⏩` vencidos o añade uno; `f`/`h` los resuelven; `h` sobre una cita que no
  es de hoy pide fecha (Enter = hoy); `drop` confirma (defecto No).
- Cronogramas debajo, **solo lectura**: pasos activos hoy o vencidos (en
  `organize`, además barra de progreso). Los pasos sin fecha propia —que
  heredarían "hoy" y saldrían a diario— no cuentan.
- Ambos funcionan en el panel de proyecto: `organize` sale de la lista de
  comandos bloqueados.
- Al salir con cambios refresca dash + ring + .ics (antes `organize` solo
  refrescaba dash).
- `organize` sin proyecto remite a `day`. Las formas antiguas (`--triage`, `-P`,
  `--undated`, filtro de tipo) siguen funcionando con aviso, hasta retirarlas.

### Unreleased — `ls log` y `ls ledger`: los cuatro ficheros, en terminal

Completa la familia `ls` con los dos fichero-verdad que faltaban. No hay verbo
nuevo (`show`/`cat`): `ls <cosa>` ya significa "vuelca en terminal los items de
un fichero", y duplicarlo obligaría a recordar cuál toca para cada uno.

- `orbit ls log [P] [--type T...] [--date D] [--from D] [--to D]`: cabeceras de
  entrada del logbook. Es la forma nombrada del fallback `ls <proyecto>`, que
  sigue funcionando pero no servía en el panel de proyecto — allí `ls` a secas
  resuelve a `ls projects`, que está bloqueado.
- `orbit ls ledger [P]`: movimientos y saldo **sin regenerar** `ledger.md`. Un
  `ls` que escribe ficheros sería una sorpresa; regenerar sigue siendo cosa de
  `orbit ledger <proyecto>` y del hook `commit_post`.
- Sin proyecto, ambos barren el workspace y saltan los proyectos sin nada que
  enseñar, igual que `ls hl`. Con proyecto fijado se acotan solos.
- `views/ledger.py` separa `print_ledger()` (imprimir) de `run_ledger()`
  (regenerar + imprimir); `core/list_entries.py` separa `_entries_for()` y
  `_block()` del volcado, y `list_entries()` pasa a usarlos.

---

### Unreleased — Panel de proyecto: shell fijado a un proyecto

La segunda ventana de `wks <proyecto>` arranca fijada a ese proyecto: los
comandos ya no llevan el nombre del proyecto y la ventana no puede tocar
ningún otro ([ADR-049](DECISIONS.md#adr-049--panel-de-proyecto-shell-fijado-a-un-proyecto-inmutable-y-en-modo-ligero)).

- `orbit shell --project X` (o `ORBIT_PROJECT=X`). Inmutable durante la
  sesión: no hay verbo para cambiar de proyecto — se abre otra ventana.
  Si el proyecto no resuelve, el shell **no arranca**.
- `core/context.py`: estado del proceso, resolución silenciosa de nombres,
  lista negra de comandos transversales, guardia contra proyectos ajenos y
  acotado de `agenda`/`report`/`ls`/`search` al proyecto fijado (con la
  federación apagada).
- `add_project_arg()` sustituye los ~40 sitios que declaraban el posicional
  `project`: fijados, el argumento desaparece de la gramática, así que
  `log "texto"` escribe en el proyecto en vez de leer *"texto"* como nombre
  de proyecto. Nombrar otro proyecto es error explícito, no cambio de destino.
- Bloqueados en el panel de proyecto: `dash`, `panel`, `cal`, `organize`,
  `focus`, `ring`, `mail`, `setup`, `cloud sync|imgs`, `project create|drop|type`,
  `ls projects`. `save`/`commit` siguen permitidos (son del repositorio).
- Arranque en modo ligero: la cadena `shell_start` no corre ninguna acción,
  ni la de medianoche, ni se consume el aviso del watchdog. Evita dos
  watchdogs, dos ofertas de commit y un `.doctor-pending` repartido entre
  ventanas — duplicación que ya existía al abrir dos shells.
- Historial de readline por panel (`~/.orbit_history-<proyecto>`):
  `write_history_file` reemplaza en vez de anexar, y la última ventana en
  cerrarse pisaba el historial de las demás.
- `wks` (repo `scripts`, fuera de este repositorio) pasa `--project` en sus
  dos modos, paneles y pestañas.

---

### Unreleased — Ledger: libro de caja por proyecto

Ingresos y gastos por proyecto, con justificante y saldo. La verdad son
entradas de logbook con tag `#gasto`/`#ingreso`; `ledger.md` es un derivado
regenerable ([ADR-048](DECISIONS.md#adr-048--el-libro-de-caja-vive-en-el-logbook-ledgermd-es-un-derivado)).

- `core/ledger.py`: importes en `Decimal` con parseo ES/anglosajón estricto,
  cuerpo del movimiento, lectura de la verdad, herencia de partida.
- `views/ledger.py`: `ledger.md` (partida en cabecera, tabla con saldo corrido,
  aviso de corte sin arrastre, entradas ilegibles cantadas) + verbo
  `orbit ledger <proyecto>` + acción `ledger_refresh` en `commit_post`.
- `log --entry gasto|ingreso [--amount N] [--payee P] [--tag PARTIDA]`, con
  interrogador en terminal (tipo → item → beneficiario → importe → fecha →
  enlace) y abortado explícito en batch.
- Emoji único 💶 para las dos direcciones: la dirección la llevan la tag y el
  signo, no el color ni la forma.

- `archive` sobre un proyecto con movimientos pregunta si consolidar el saldo
  archivado. Consolidar escribe una entrada `#arrastre` por partida (saldo
  intacto); declinar escribe una `#arrastre` de importe 0 y `ledger.md` avisa
  de que el histórico está truncado. Sin esto, archivar dejaba un saldo
  *incorrecto* —no incompleto— y sin avisar.

---

### Unreleased — Guard de fecha-pasada en DATE de citas y followups

Un año mal tecleado (p. ej. `2016` por `2026`) entraba silencioso en la verdad; para un followup `⏩` afloraba **de inmediato** en "Hoy — por triar" en vez de quedarse en el futuro (caso real detectado en `🌀next-topo`).

**Guard único** — helper `_confirm_past_date(date_iso, label=…)` en `core/agenda/lifecycle.py`: si la fecha ISO normalizada es estrictamente anterior a hoy **y** hay TTY, pregunta `Are you sure the <label> is <DATE>? [y/N]`. Devuelve proceder/abortar. Sin TTY (batch/import/tests) siempre procede — no bloquea flujos desatendidos. `none`/vacío/no-ISO pasan sin preguntar.

**Cobertura** — reemplaza el guard inline preexistente de `add` de cita (antes solo ahí) y lo extiende a: `edit` de cita (`new_date`), `<tipo> fup … DATE`, `--fup DATE` inline en `add` y `edit`, y el interrogador guiado `-i` (ahí la fecha pasada omite ese followup, no aborta el add). Mensajes de usuario en **inglés** (los vecinos en español son pre-existentes; pendiente barrido i18n).

**Tests** — `TestPastDateGuard` (helper: declina/acepta/futuro-no-pregunta/no-TTY-procede/`none`; e2e: fup y add/edit declinados devuelven 1 sin escribir, no-TTY procede). Suite 1883 pass.

---

### v0.44.0 (2026-07-23) — Nombres de fichero de proyecto genéricos (`agenda.md`, `logbook.md`, `highlights.md`, `project.md`)

Los cuatro ficheros de cada proyecto pasan de `<proyecto>-<kind>.md` a **genéricos** ([ADR-047](DECISIONS.md#adr-047--nombres-de-fichero-de-proyecto-genéricos-agendamd-en-vez-de-proyecto-agendamd)). Motivación: el prefijo `<proyecto>-` es redundante (la carpeta ya lo nombra) y alarga las tabs/quick-switcher de Obsidian usado como bóveda.

**Canónico genérico** — `project_file_path` devuelve `<kind>.md`; plantillas, bootstrap, pie de enlaces del índice y backlink de notas usan el genérico. Índice = `project.md` (no `main.md`: ya soportado y sin colisión con hermanos genéricos en el resolvedor).

**Sin ventana rota** — los `find_*` de `core/log.py` prueban canónico y **caen al `<base>-<kind>.md` legacy** (helper `_legacy_path`); los proyectos sin migrar siguen funcionando con el código nuevo. Corregidos los dos `_is_new_project` (log + project) que asumían el nombre viejo.

**Interno** — `_FILE_SUFFIXES` → `_FILE_NAMES`+`_LEGACY_SUFFIXES`; `find_proyecto_file` excluye stems genéricos en su glob-fallback; `render.py` localiza el índice vía `find_proyecto_file` (no `glob("*-project.md")`); `notes.py`/plantilla `project.md` con enlaces genéricos. Tests: fixtures legacy siguen pasando (validan el fallback), creación afirma genérico, +3 tests de naming. Suite 1872 pass. **Migración de datos** (renombrado + reescritura de enlaces embebidos) se hace aparte con `git mv` + verificación por `orbit doctor`.

---

### v0.43.0 (2026-07-23) — `highlights.md` al formato de item unificado (orbit-items, sin secciones)

Segundo fichero-verdad que adopta la gramática orbit-item de `agenda.md` ([ADR-046](DECISIONS.md#adr-046--highlightsmd-al-formato-de-item-unificado-retirada-de-las-secciones-por-tipo), extiende [ADR-045](DECISIONS.md#adr-045--formato-de-item-unificado-como-verdad--retirada-del-eje-ff)).

**Lista plana** — `highlights.md` deja de organizarse en secciones `## <emoji> <Tipo>` y pasa a una lista plana de orbit-items: `- <emoji-tipo> <texto|[link](url)> #primaria` a columna 0, con nota opcional indentada dos espacios (la nota ahora **sobrevive** al round-trip; antes se descartaba). El tipo vive en el ítem: el emoji lo discrimina y la etiqueta primaria lo duplica (redundante hoy, deja hueco a `#etiquetas` libres detrás).

**Tabla canónica de tipos** (emoji único por tipo, resuelve la colisión `📊` Resultados/Evaluaciones y la discrepancia código/plantilla): `refs`📎`#referencia` · `results`📊`#resultado` · `decisions`📌`#decisión` · `ideas`💡`#idea` · `evals`🔍`#evaluación` · `plans`🗓️`#plan` · `contacts`👥`#contacto`.

**Migración perezosa** — el lector reconoce las secciones legacy emparejando por la **palabra** del heading (no por el emoji, para absorber `📚/📎`, `🔬/📊`, `🏛️/📌`…) y reescribe plano en el primer `add/drop/edit`. Cabecera preservada.

**Interno** — modelo `{header, items:[…]}` (antes `{header, sections}`); serializador/parser nuevos + lector legacy en `core/highlights.py`; `_count_highlights` (stats) y `_check_highlights` (doctor: valida emoji-tipo reconocido + links balanceados) adaptados; import muerto retirado en `project_view.py`; plantilla `📐templates/highlights.md` reescrita. El auto-log `#headline` se conserva. Suite: 1868 pass. Sin cambios de CLI (`hl add/drop/edit/list` idénticos).

---

### v0.42.0 (2026-07-23) — Followups tipados: verbo `<type> fup`, `--fup` al alta/edición y `clean`

Ergonomía de los followups (`⏩`), sin cambiar el modelo de datos (siguen siendo líneas de cuerpo `⏩ FECHA [desc]`, ADR-043). Motivación: antes solo se podían añadir con el paraguas `cita fup` (español+inglés) o el interrogador `-i`, y borrar exigía la fecha exacta (`--drop DATE`).

**Verbo tipado `fup`** — `task fup` / `ms fup` / `ev fup` / `rem fup`: `<type> fup <project> "<text>" <DATE> [--desc]` añade un `⏩` acotado al tipo (un `task fup` nunca engancha un evento homónimo; localiza vía el mismo `_cita_locate` con filtro `kinds`). El tercer posicional doble como selector de verbo: la palabra reservada `clean` abre el **borrador numerado** (`clean` nunca es una fecha → sin colisión).

**`clean`** — `<type> fup <project> "<text>" clean` lista los `⏩` de la cita numerados y borra el elegido; si solo hay uno, lo borra directo. Borrado **posicional** por índice de cuerpo (`drop_followup_at`), preciso aun cuando varios followups comparten fecha (a diferencia de `--drop`, que borra por clave-fecha).

**`--fup DATE` al alta y edición** — flag nuevo en `add` y `edit` de los 4 tipos: cuelga **un** `⏩` (fecha sola, con proxies `today`/`monday`/`+N`) en la creación o edición no interactivas. Para varios o con descripción, el verbo `fup` o `-i`.

**`--des`** — alias de `--desc` en `add`/`edit`/`fup`.

**Retirada del paraguas `cita`** — con los verbos tipados en su sitio, el umbrella `cita` (v0.40) se elimina: `cita fup/done/drop` → verbos tipados (`task fup`, `task done`/`drop`, `ms done`/`drop`, `ev drop`, `rem drop`; localización cross-type ya no aplica, cada verbo trabaja sobre su tipo). Sobrevive **`clog`** (logbook de la cita activa ahora), reclasificado de trigger de citas a trigger de dash (solo escribe logbook, no muta citas). Borrados: `cmd_cita`, `run_cita_fup/done/drop`, el subparser `cita`; `register_cita` → `register_clog`. El locator compartido `_cita_locate` (ahora con filtro `kinds`) se conserva: lo usan el verbo tipado `fup` y `clog`.

Los verbos que mutan siguen imprimiendo el orbit-item desde el serializador único (ADR-044). Suite: 1863 passed, 1 skipped (+18 tests del verbo tipado/`--fup`/`clean`; −17 de `cita fup/done/drop`). Docs: CHULETA/README/TUTORIAL/CLAUDE/CHANGELOG.

---

### v0.41.0 (2026-07-09) — Formato de item unificado como verdad · retirada del eje `ff` (F5)

Flip del writer de `agenda.md` al **formato de item unificado** + retirada del campo `ff` y los verbos `plan`/`pending`. Diseño en `claude/designs/items_unified.md`; decisión completa en [ADR-045](DECISIONS.md#adr-045--formato-de-item-unificado-como-verdad--retirada-del-eje-ff).

**F1.1 · cronogramas desacoplados de agenda** — la tabla `## 📊 Cronogramas` incrustada era redundante (secretario/panel leen la verdad `cronos/crono-*.md`). Retirada su maquinaria (`_refresh_agenda_cronos_section` + acción de hook + 4 call sites); el writer nuevo no la emite y migra sola. (commit F1.1)

**F1.2 · flip del writer** — `_write_agenda` emite la gramática nueva (`core.agenda.newfmt`): `- [estado] <emoji> título #tag` + cuerpo indentado (`▶️`·`⏰`·`🔄`·`🔔`, desc, `links:`, followups `⏩`), sin cabeceras de sección. Lector tolerante (viejo+nuevo) → **migración perezosa** por fichero. `orbit_id` como comentario HTML invisible.

**F5 · retirada de `ff`** — el triaje pasa a ser exclusivamente el **followup** (`⏩` de cuerpo). Retirados: campo `ff`, verbos `plan`/`pending` (→ `edit --date` + `cita fup`), contadores `snooze`/`failed`, flag `--ff`, filtro `--pending`. `task_state` = `planned`/`someday`/`done`/`dropped`. Captura cruda sin fecha = **someday/reposo** (fin del auto-`⏩today`). "Decidir hoy" (secretario/panel/`organize --triage`) se alimenta solo de followups `⏩ ≤ today` sobre las 4 citas; el triaje interactivo ofrece 5 acciones (`plan`/`snooze`/`clear`/`done`/`drop`).

**Migración** — perezosa (cualquier reescritura convierte el fichero), validada end-to-end: secciones+`⏩ff`+tabla cronos → formato plano, `ff`→followup, tabla descartada. El lector viejo **no se retira** aún (vive hasta migración completa del workspace).

Tests: ~90 reescritos/retirados (asserts de formato, triaje/panel/secretario sobre followups; borrados los de `ff`/plan/pending/snooze/cronos-embebido). Suite: 1862 passed, 1 skipped.

---

### v0.40.1 (2026-07-02) — Limpieza del secretario · contador 🔔 en la cabecera de agenda.md

Higiene tras el dashboard refactor (v0.38→v0.39) + una línea nueva en el header de la agenda.

**Limpieza de huérfanos** — el refactor dejó ficheros derivados que ya nadie regenera. Borrados del vault: `📊panel/secretary/{agenda-next,agenda-today,decisions-next,panel,ring-next,ring-today,today}.md`, `📊panel/ring/{ring-next,ring-today}.md` y el directorio `📋secretary/` completo (set pre-refactor en la raíz). `run_dash` sólo escribe los 7 viewers actuales + `rings.md`; nada recrea lo borrado.

**`workspace.md` → `rings.md`** (`core/setup.py`) — el template de bootstrap enlazaba `ring-today.md`/`ring-next.md` (huérfanos) → unificados en `[🔔 Alarmas](📊panel/ring/rings.md)`. El `workspace.md` real, con el bloque Dashboard entero apuntando al set pre-refactor, reescrito a los 5 enlaces vivos con `agenda.md` de portada.

**Contador `🔔 Alarmas` en la cabecera de `agenda.md`** (`views/secretary/agenda.py`) — nueva línea tras `🗓 Hoy`: `🔔 Alarmas: N hoy · M próximos 7 días · [detalle](../ring/rings.md)`, enlazando el `rings.md` unificado (hoy + próximos). Conteos desde la **verdad** (heurística `bell_cell`: reminders siempre, task/ms/evento con hora), coherente con la columna 🔔; `rings.md` (ring.json) queda como contraste diagnóstico. Se omite si ambos son 0.

**Barrido de referencias fósiles** — mensajes de éxito de `dash` (`orbit.py`, `core/shell.py`) y docstrings (`_agenda_table.py`, `render.py`, `core/panel.py`, `views/ring/_ring_table.py`) que nombraban viewers difuntos (`ring-today/next`, `agenda-today/next`, `decisions-next`, `panel`, `today`) → actualizados al set real.

Tests: +5 (contador 🔔 + `_count_rings`), `test_workspace_bootstrap` actualizado. Suite: 1898 passed, 1 skipped.

---

### v0.40.0 (2026-05-29) — CLI-citas: followups ⏩ · paraguas `cita` · echo item-block · interrogador `-i`

Plan **CLI-citas** (diseño en `claude/notes/2026-05-29_cli_citas.md`). Dos ejes independientes — la sintaxis del orbit-item (truth) y la superficie de comandos (CLI); esto es el CLI. Aditivo: `ff`/`plan`/`pending`/contadores siguen vivos en paralelo (su retirada es una fase destructiva posterior, gated).

**Fase 0 — fix body-notes en reminders (`core/agenda/io.py`)** — `_write_agenda` descartaba en silencio las líneas de cuerpo indentadas de los recordatorios (⏩ followups, 📋 links): task/ms/ev las re-emitían, reminder no. Gate de todo lo demás (los followups cuelgan de cualquiera de las 4 citas).

**Fase 1 — followups + el paraguas aflora (`display.py`, `runners.py`, `views/secretary/agenda.py`)** — un **followup** es `⏩ FECHA [desc]` en una línea de cuerpo de cualquier cita: empujón blando que la hace aflorar en "Decidir hoy" del secretario cuando `fecha <= hoy`, sin marcarla vencida y sin estado. Verbo `cita fup <proj> "<text>" <date> [--desc] [--drop]` (mutación silenciosa, `--drop` con clave = fecha). Accessors `item_followups`/`add_followup`/`drop_followup` sobre `notes`; el `⏩` de cuerpo es inequívocamente followup (≠ `ff` de cabecera, desambiguado por posición). El secretario suma followups ≤ hoy a la superficie "por triar" junto a los pending-`ff`.

**Fase 2 — `cita done` / `cita drop` (`runners.py`)** — verbos genéricos del paraguas sobre el localizador compartido (`_cita_locate`): `done` (solo task/ms; rechaza ev/reminder) y `drop` (los 4 tipos). Delegan en el runner per-tipo → recurrencia (`-o`/`-s`/`--force`), ring y logbook idénticos a `<tipo> drop`.

**Fase 3 — echo del orbit-item (`format_item_block` en `display.py`)** — todo verbo que muta confirma imprimiendo la cita tal cual se escribe en `agenda.md`, desde el **mismo** serializador (sin formateador paralelo → no se desincroniza), con el cuerpo indentado; `[orbit:id]` oculto salvo `-v`. Aplicado a add/fup/edit/done/drop/plan/pending. Política híbrida en recurrencia: la acción va al banner, el side-info (→ próxima / serie / avance) a una sub-línea `↻`, y serie-eliminada conserva su nota en prosa. El logbook mantiene su prosa.

**Fase 4 — interrogador `-i`/`--ask` en add (`lifecycle.py`)** — rellena los huecos opcionales (ring/desc/room/date-time + followups en bucle), TTY-guard (scripts no cuelgan), inline-no-pregunta, defaults mostrados; required-by-type intacto. Knob `orbit.json "add_mode": "guided"` invierte el defecto.

Tests: +~60 (followups, cita verbs, item-block echo, interrogador). Suite: 1876 passed (2 fallos preexistentes date-dependent en `test_panel.py`).

---

### v0.39.0 (2026-05-21) — Ring fix: orbit_id backfill · columna 🔔 · rings.md unificado

Bug: alarmas no se programaban para items con `🔔` pero sin `[orbit:XXXX]` — el daemon necesita el id para idempotencia, y `views/ring/export.py:_iter_kind_items` los descartaba silenciosamente. Causa típica: eventos pegados a mano / importados, no creados por `ev add`.

**Fix backfill (`views/ring/export.py`)** — cuando un item tiene `ring` + `date` + `time` pero le falta `orbit_id`, el exportador genera un id (`secrets.token_hex(4)`) y reescribe la línea en el `<project>-agenda.md` antes de proyectar a `ring.json`. El refresh reporta el count (`🆔 N orbit_ids rellenados`). Excepción documentada a la regla "views no escriben verdad": el bug que arregla (perder alarmas) pesa más que la pureza arquitectónica; el alternativo "warn-and-skip" deja al usuario sin la alarma que pidió.

**Columna 🔔 en `agenda.md`** (`views/secretary/_agenda_table.py`) — tabla pasa de 6 a 7 columnas. Indicador local: `🔔` si el item lleva ring en el .md, vacío si no. Lee la verdad (agenda.md de cada proyecto), no `ring.json` — coherente con la regla "truth en agenda, view en panel". Para diagnosticar drift se mira `rings.md`.

**`rings.md` unificado** (`views/ring/rings.py`) — fusiona `ring-today.md` + `ring-next.md` en un solo fichero estilo `agenda.md`: counter telegráfico (`🔔 Hoy: N · Próximos 7d: M`), sección `## 🔔 Hoy — weekday DD/MM`, sección `## 🔔 Próximos días` con subsecciones `### YYYY-MM-DD · weekday`. `views/ring/ring_today.py` y `ring_next.py` borrados.

Tests: +backfill (7 casos + 1 round-trip), +bell column (3 casos), `test_ring_viewers.py` reescrito para `rings.py`. Suite: 1803 passed.

---

### v0.38.0 (2026-05-16) — Views architecture · save verb · secretary · wrap · watchdog

Bloque grande de pulido arquitectónico (74 commits desde v0.37, 5 ADRs nuevos). Tres ejes:

**1. Separación `core/` (writers) vs `views/` (readers) — [ADR-033](DECISIONS.md#adr-033--separación-core-writers-vs-views-readers)**

`render`, `doctor`, `ics`/`ics_share`, `ring`/`ring_export` salen de `core/` a `views/{render,doctor,cal,ring}/`. La verdad la escriben los writers; los derivados (HTML, validación, .ics, ring.json) los proyectan los viewers. Regla: `core/` no importa `views/` salvo lazy. Cuatro fases (`ec6a624`, `ce48e72`, `55c5ec2`, `e81b103`). Más [ADR-034](DECISIONS.md#adr-034--save-como-verbo-de-cierre--chain-commit_post-unificado) — `save` como verbo primario (alias legacy `commit`), `commit_pre`/`commit_post` chains con todas las acciones declarativas en `hooks_catalog.json`.

**2. Secretary + dashboard cloud unificado — [ADR-035](DECISIONS.md#adr-035--viewssecretary-como-viewers-del-workspace--dashboard-cloud-unificado)**

Nuevo `views/secretary/` con viewers puros del workspace (panel, agenda-next, calendar, projects, report-summary). Outputs en `📋secretary/*.md`. Front-page del workspace: `workspace.md` estático (bootstrappeado por `orbit setup`). En cloud: `workspace.md → workspace.html` + `index.html` como stub redirect (auto-open del browser preservado) + `📋secretary/*.html`. Eliminadas 230 ℓ de `render.py` (rendered dashboards ad-hoc duplicados).

Config nueva en `<workspace>/orbit.json`:
```json
"secretary": { "agenda_days": 14, "report_days": 14 }
```

**3. Wrap CLI + watchdog + pretty hooks — [ADR-036](DECISIONS.md#adr-036--wrap-de-refresh-tras-mutación-cli-matriz-por-comando-sin-render) + [ADR-037](DECISIONS.md#adr-037--watchdog-doctor--full-refresh-periódico-tras-edición-externa)**

Matriz por tipo de comando tras mutación CLI:
- Citas (`task`/`ms`/`ev`/`rem`/`crono`/`ics-import`/`email`) → dash (coalescido) + ring + ics(project_filter)
- log/hl/project → solo dash
- Render reservado para `save` (commit_post)

Bug histórico fixado: `_DASH_TRIGGERS` spawneaba threads que morían silenciosamente con `TypeError` por una `args=(True, hint)` obsoleta. Llevaba meses sin funcionar; el chain `commit_post` cubría el caso porque save = refresh completo. Helper `_run_full_refresh_coalesced` + `_run_dash_coalesced` (stamp <10s) sustituyen el patrón.

**Watchdog** (`core/shell.py`, ex `_dash_background_loop`): cada tick (defecto 60min, configurable) corre `doctor` primero. Si encuentra issues, escribe `.doctor-pending` y **no regenera derivados** (panel/agenda/ics/ring se congelan en su última versión limpia); el REPL prompt lo surface al siguiente input — una vez por sesión. Si limpio, `_run_full_refresh_coalesced`. Config:
```json
"watchdog": { "enabled": true, "interval_minutes": 60 }
```

**Modo pretty para hooks chains**: `shell_start`, `day_open`, `commit_pre`, `commit_post` ahora pintan en formato uniforme (banner + tick + emoji + label + msg). Catálogo de display per action/chain en `hooks_catalog.json`. Ejemplo:
```
━━━ Save · publicar ━━━
  ✓ 📋 Secretary       5 viewers
  ✓ 🔔 Ring            12 items
  ✓ 📅 Calendar (.ics) 8 buckets · 23 .ics
  ✓ ☁️ Render          29 .md → .html
```

**Simplificación (Phase 3 + 4 del plan, ya cerradas)**:
- Phase 3: `icalendar` (PyPI) para mecánica RFC 5545 ([ADR-029](DECISIONS.md#adr-029--migración-a-icalendar-pypi-para-mecánica-rfc-5545)), `python-dateutil` para recurrencia ([ADR-030](DECISIONS.md#adr-030--migración-a-python-dateutil-para-la-mecánica-de-recurrencia)), `core/agenda_cmds.py` partido en subpaquete `core/agenda/` ([ADR-031](DECISIONS.md#adr-031--partir-coreagenda_cmdspy-en-subpaquete-coreagenda)). Ahorro: −123 ℓ netas en mecánica.
- Phase 4: noun-verb convention (`orbit cloud {deliver,sync,imgs}`, `orbit tracked {add,drop,list}`), seam `core/api.py` con funciones puras + split parcial de `_build_parser` ([ADR-032](DECISIONS.md#adr-032--seam-coreapi--split-parcial-de-_build_parser)).

**Satellites consolidados**: `ring-daemon` y `cartero` movidos a `orbit/satellites/`, uno por workspace, cero imports cruzados con `core/`.

**link/import como verbos primarios** (alias de track/deliver).

**Limpieza**: borrados `gsync.py` + `calsync.py` (3673 ℓ AppleScript-write a Calendar, dormante desde v0.33; cierre de [ADR-018](DECISIONS.md#adr-018--sincronización-con-calendarapp-vía-ics-no-applescript-write)). Borrados también `recloud.py`, `core/reminders.py` dormant, una decena de one-shot migrations completadas.

**Doctor 3-way model**: sintaxis (existente) + refs (verifica que `[…](target)` existen) + entorno (cloud_root, federation, ring health, ics frescura).

**CI**: GitHub Actions workflow en `.github/workflows/tests.yml`, `pytest -q` en cada push/PR a `main`. 1594 tests, 1 skipped — 100% pasable en Linux (los stubs autouse de `conftest.py` neutralizan AppleScript/EventKit).

**Tests**: ~1594 (de ~989 en v0.36).

---

### v0.37.0 (2026-05-14) — Ring desacoplado: ring.json + daemon EventKit + launchd

Sustituto del backend `reminders_backend: "reminders"` dormante de v0.29. Cierra las fases B–F de [RING.md](docs/RING.md) (la fase A — mirror `.ics` + diff — ya estaba). [ADR-027](DECISIONS.md#adr-027--ring-desacoplado-ringjson--daemon-eventkit--launchd).

**Arquitectura declarativa**:
```
agenda.md (verdad)
   │
   ▼
orbit ring refresh / hook commit_post / hook shell_start
   │
   ▼
<workspace>/.reminders/ring.json   (gitignored, ventana rolling 7 días)
   │  (launchd WatchPaths o hook dispara el daemon)
   ▼
satellites/ring-daemon/daemon.py   (EventKit/PyObjC, NO AppleScript)
   │
   ▼
Reminders.app — lista por workspace (default: nombre del directorio del workspace)
   │  (iCloud sync gratis)
   ▼
iPhone / iPad
```

**Decisiones clave** (diff respecto a RING.md original):

- **Una lista por workspace** (`workspace_root.name`, e.g. `🚀orbit-ws`, `🌿orbit-ps`), no una única `Orbit Ring`. Coherente con "una vida = una lista" preexistente; permite silenciar contextos enteros.
- **EventKit/PyObjC**, no AppleScript: misma fiabilidad de Reminders.app (es el framework subyacente), sin timeouts de `osascript`, sin necesidad de app abierta, API estructurada testeable.
- **Items con orbit-tag únicamente**: el daemon **nunca** toca reminders sin `[orbit:xxx]` en notes. Items manuales del usuario en la misma lista están a salvo. Dedup defensivo si aparecen duplicados con mismo orbit_id.
- **Identidad por ocurrencia recurrente**: `<base_id>-<YYYY-MM-DD>`. Cada ocurrencia es un EKReminder distinto; `task done` regenera la siguiente ocurrencia y el próximo sweep limpia la vieja.

**Config en `orbit.json` del workspace**:
```json
"ring": {
  "enabled": true,
  "days":    7,
  "list":    "🚀orbit-ws"
}
```

**Componentes nuevos**:
- `core/ring_export.py` (~300 LOC; pasa a `views/ring/` en v0.38 con ADR-033): `build_payload`, `write_payload`, `refresh_all`, `invoke_daemon`, `run_ring_refresh/status/install/uninstall`, `_action_ring_refresh`, `_load_ring_config`.
- `orbit_ring_daemon.py` (~200 LOC, standalone; pasa a `satellites/ring-daemon/` en v0.38): EventKit upsert idempotente, dedup, agrupación por lista, manejo de TCC permission denied.
- `core/hooks_catalog.json`: acción `ring_refresh` añadida a `commit_post.post` y `shell_start.post`.
- `core/doctor.py::_check_ring_health`: avisa de plist no instalado, TCC denied en stderr log reciente, ring.json viejo (>24h).

**CLI**:
```
orbit ring refresh [--no-daemon]
orbit ring status
orbit ring install
orbit ring uninstall
```

**Triggers automáticos**:
- `shell_start` + `commit_post` (acción `ring_refresh`)
- `launchctl WatchPaths` sobre cada `ring.json` → daemon (si instalado)
- `StartCalendarInterval` 00:05 → sweep nocturno (si instalado)

**Caveat TCC**: primera vez tras `orbit ring install`, macOS bloquea EventKit hasta autorización en *System Settings → Privacy & Security → Reminders*. Doctor lo detecta.

**Tests**: `tests/test_ring_export.py` (45 tests). Suite: 1874 pass, 4 skipped.

**Dependencia nueva**: `pyobjc-framework-EventKit`.

---

### v0.36.0 (2026-05-14) — Notes: modelo propia/externa (refactor de tracked v0.34)

Reformulación del sistema de notes. **Todas las notas son markdown vivos**; la única distinción real es **dónde vive la verdad del fichero**.

- **Propia** — vive en `notes/<name>.md`, dentro del workspace. Tú la creas, la editas, la versiona git. Sin registry.
- **Externa** — la verdad vive fuera. En `notes/<basename>` orbit pone un **symlink relativo** al fuente. Editar = editar el fuente vía Obsidian.

**Por qué retiramos el modelo v0.34** (ADR-024 → derogada por ADR-026): dos fricciones reales durante el primer mes:
1. **Cross-links rotos**: si DECISIONS.md (tracked) linkea a RING.md (no tracked) → Obsidian no resuelve y cloud HTML idem.
2. **Edit accidental del mirror → abort en commit**: correcto pero friccional al editar desde Obsidian con frecuencia.

El precio (4-scenario detection + frontmatter + critical pre-commit + ~250 LOC) era alto para una característica usada con 3-4 ficheros típicos. v0.36 baja el coste a un symlink relativo + registry minimalista.

**Comandos**:
```
orbit track <proj> <fullpath>      # crear externa
orbit untrack <proj> <name>        # quitar (source intacto)
orbit tracked list [<proj>]        # listar con status
orbit tracked migrate [--dry-run]  # one-shot v0.34 → v0.36
note <proj> "<title>" --from PATH  # propia con contenido pre-cargado (Drive, email)
```

**Cambios técnicos**:
- `core/tracked.py` reescrito (~80 LOC): `track`, `untrack`, `load_registry`, `check_status`, `iter_tracked`, `resolve_target`, `is_external`. Registry schema `{"files": {<name>: <source_path>}}`.
- `core/tracked_migrate.py` nuevo (one-shot, ~150 LOC): por cada entry v0.34, si la copia es idéntica al fuente borra la copia y crea symlink; si diverge aborta para resolución manual.
- `core/commit.py`: `_action_tracked_files_refresh` eliminada; `hooks_catalog.json` la quita de `actions` y de `commit_pre.pre`. No hay acciones críticas en el catalog actualmente.
- `core/doctor.py`: chequeo simplificado — verifica que el symlink existe y target legible. Reporta `broken_link / missing_link / not_link`.
- `core/render.py:_resolve_external` lee el fuente al momento; mtime cache en `.cache/notes/<proj>/` (gitignored, patrón de `.cache/ics/`) actúa de fallback si el fuente no es accesible.
- `core/notes.py:run_note_create` añade `--from <path>` (cualquier extensión, escribe como .md, sin link al origen). `note edit` sobre externa abre el target real; `note drop` sobre externa = untrack.
- `core/highlights.py:run_hl_add` rama `--track` usa la nueva API (symlink en vez de copia).
- Tests: `tests/test_tracked.py` reescrito (25 tests), `tests/test_commit_hooks.py` quita los específicos de refresh. Suite: 1827 pass, 4 skipped, 2 pre-existing date-dep failures.

**Migración aplicada**: `~/🚀orbit-ws/💻software/💻orbit/` tenía 3 entries v0.34 (DECISIONS, RING, roadmap) → migradas a symlinks limpios.

**Memorias**:
- [[project_tracked_files_v034]] → marcar SUPERSEDED
- [[feedback_tracked_design]] → principio #1 (no symlinks) revisado en este refactor con las razones nuevas (workspace local-only, sin OneDrive del ws, repo público es `~/orbit/` no `~/🚀orbit-ws/`)
- Nuevo memo [[project_tracked_v036]] resume el cambio

**Commits**: 130ae36 (--from), d13fadb (refactor + tests).

### v0.34.0 (2026-05-13) — Tracked external files + local `.ics` mirror + `ics --diff`
- **Tracked external files** (4c1dc08 / 85d463b / 9e49b45):
  - `orbit track <proj> --file <md>` ≡ `orbit note <proj> --track --file <md>`. Importa un `.md` externo a `notes/`, lo registra como tracked, y refresca el contenido en cada `orbit commit` (origen externo → local). Aborta si hay conflicto (diverged) hasta resolución manual.
  - Marcadores de discoverability en `project.md` (`📎 Tracked files:`), alias `orbit track`, sección dedicada en panel.
  - Primer caso de uso: `DECISIONS.md`, `DORMANT.md`, `DEPENDENCIES.md` se tracken desde `~/🚀orbit-ws/💻software/💻orbit/notes/` → reflejan el repo de orbit sin duplicación.
  - Memorias: [[project_tracked_files_v034]], [[feedback_tracked_design]] (8 principios articulados durante el diseño).
- **Mirror local de `.ics` + `ics --diff`** (esta sesión):
  - **Motivación**: tener una "git history del calendario" sin contaminar git con artefactos derivados. El `.ics` es render de `agenda.md` (verdad) — versionarlo doblaría diffs por cambio lógico y permitiría drift entre `.ics` y `agenda.md` en commits. La solución: copia local gitignored + comando de preview.
  - `core/ics.py::write_workspace` ahora escribe a DOS sitios:
    - `<workspace>/.cache/ics/` — mirror canónico local (gitignored). Tiene `.ics` + `.ics.snapshot` (trail para diff).
    - `cloud_root/calendar/` — copia publicada para Calendar.app. **Solo** `.ics`, sin snapshots (no aportan valor a subscribers, ensucian OneDrive sync).
  - **`orbit ics --diff`** (nuevo): renderiza in-memory y compara contra el mirror local. Muestra added/removed/changed por UID con SUMMARY humano, deduplicado entre buckets y per-project. Equivalente al valor de `git diff` sobre un `.ics`, sin contaminar git.
  - **`.cache/` añadido a `.gitignore`** de `🚀orbit-ws` y `🌿orbit-ps`. Para workspaces nuevos: documentar en SETUP.md (pendiente).
  - **Tests**: actualizado `tests/test_ics.py::TestWriteWorkspace::test_writes_buckets_and_per_project` (snapshots en local, no en cloud); nueva clase `TestDiffWorkspace` con 4 tests (no-changes / added / changed / removed UID). Suite total: 1650 pass, 4 skipped.
- **Documentación nueva**:
  - **`RING.md`** — diseño cerrado de la arquitectura desacoplada para alarmas (sustituto del `reminders_backend: "reminders"` dormante). Pendiente de implementar (fases B–F). Decisión clave: daemon usa **EventKit vía PyObjC** (no AppleScript) — misma fiabilidad de Reminders.app, sin los problemas crónicos de `osascript` (timeouts, error -10025, escape de strings, app abierta requerida). Schema `ring.json`, ventana 7 días rolling, lista única `Orbit Ring`, plist `launchd` con `WatchPaths`.
  - **`ROADMAP.md`** — trabajo comprometido pendiente: tests CI GitHub Actions, revisión de auto-magia (qué hooks siguen vivos / útiles), fases B–F de Ring. Convención: distinto de `IDEAS.md` (sin decidir) y `ORBIT_REVISION.md` (revisión sistemática del código existente).

### v0.33.0 (2026-05-12) — Fase 2: AppleScript-write dormante + ics-only
- **Motivación**: validada la fase 1 (.ics emitido por orbit, Calendar.app suscrita a la URL pública de OneDrive en `🚀orbit-ws`), el camino AppleScript-write deja de tener sentido. Era una fuente recurrente de drift y `calsync` v0.31 fue un parche sobre el problema en vez de la solución. La verdad sigue siendo `agenda.md`, la presentación es `.ics`, y Calendar.app no edita nada porque la suscripción es read-only por construcción.
- **Flag `applescript_writes` en `calendar-sync.json`** (default `false`):
  - Helper: `core.gsync._applescript_writes_enabled(config=None)`.
  - Activo (`true`): camino legacy completo (sync_item AppleScript, calsync, ☁️ marker, gsync-failures journal, gsync_background, etc.).
  - Inactivo (`false`, default): early-return en `sync_item`, `reconcile_gsync_renames`, `check_gsync_drift`, `gsync_background`, `delete_gcal_event`, `run_gsync`, `run_calsync`. El doctor salta el pass de failures. Los helpers internos (`_create/update/delete_calendar_event`, `_sync_one_agenda_event`, etc.) siguen en el repo dormantes — sin tocar — siguiendo el patrón de [[feedback_dormant_deprecation]].
  - **Cómo revivir**: añade `"applescript_writes": true` a `calendar-sync.json` del workspace. No hace falta nada más; los entry points vuelven a hacer su antiguo trabajo.
- **Marker `☁️`**: deja de escribirse en formatters (`_format_task_line`, `_format_event_line`, `_format_reminder_line`). Parsers lo siguen reconociendo (para no romper agendas existentes) pero el campo `cloud_verified` queda vestigial. Existe un script one-shot: `python scripts/strip_cloud_marker.py` (con `--dry-run`) que round-tripéa cada agenda del workspace para eliminar el marker físicamente. Ya ejecutado en orbit-ws.
- **`orbit gsync` y `orbit calsync` siguen visibles en el CLI**, pero imprimen un aviso de deprecación y `return 0` cuando el flag está off. CLI usable solo si reactivas explícitamente.
- **Duraciones sintéticas en `.ics`** (`core/ics.py:_DEFAULT_DURATION_MIN`): event=60, milestone=60, task=60, cronograma=60, reminder=5. Aplican solo al `.ics` (no a `agenda.md`); permiten que los bloques sean visibles en cualquier cliente de calendar. Eventos con `--time HH:MM-HH:MM` o `--end-time` respetan la duración real.
- **`orbit_id` en `DESCRIPTION` del VEVENT**: añadido al final como `[orbit:xxxxxxxx]` para que sea referenciable desde la UI de cualquier calendario (Calendar.app no muestra `X-*` custom props). El `X-ORBIT-ID` y el UID (`<orbit_id>@orbit`) siguen presentes para parsers automatizados.
- **`orbit ics --validate`** (nuevo): dry-run. Renderiza buckets y per-project counting VEVENTs, no escribe nada. Útil para verificar el estado antes de un render real o para debugging de buckets.
- **`orbit doctor` añade check de frescura .ics**: avisa si algún bucket `.ics` tiene más de 24h sin actualizar (síntoma de que el hook render no se está disparando).
- **Buckets per-workspace finales en orbit-ws** (decididos durante validación de fase 1):
  ```json
  "ics_buckets": {
    "events": ["event"],
    "ms":     ["milestone"],
    "agenda": ["task", "reminder", "cronograma"]
  }
  ```
  Tres URLs públicos OneDrive distintos → Calendar.app los suscribe como tres calendarios separados, cada uno con su color. `ms` quedó como calendario propio para que los hitos destaquen visualmente; `cronograma` se movió de `events` a `agenda` (semánticamente: tarea con deadline, no bloque programado).
- **Receta OneDrive Share → suscripción** (USC tenant — `nubeusc-my.sharepoint.com`):
  1. En OneDrive web, click derecho sobre el `.ics` → Compartir → `Cualquiera con el enlace` (no `Personas de la USC`).
  2. Copia el enlace (formato `:u:/g/personal/.../<id>?e=<token>` — la `g` indica anonymous guest).
  3. Convierte: `https://` → `webcal://` + añade `&download=1` al final (fuerza SharePoint a devolver el .ics crudo en lugar del visor HTML).
  4. En Calendar.app: `Archivo → Nueva suscripción de calendario` → pega el `webcal://` → Ubicación: `En mi Mac` (Apple quitó iCloud del diálogo ~2023; para propagar a iPhone/iPad usa `icloud.com/calendar` web).
  5. Refresh: `Cada 5 minutos`. Color a elección.
- **Convivencia con la fase 1**: `core/ics.py` y `core/render.py` siguen idénticos. `_emit_ics` se sigue disparando en `render_all`/`render_changed`/`run_dash`. El cambio de fase 2 es puramente apagar el AppleScript-write — nada del render se ve afectado.
- **Tests**: TestSetCloudVerified en `tests/test_sync_verify.py` quedó marcada `@pytest.mark.skip` (documentación viva del contrato si se revive el marker). `conftest.py` patchea `_applescript_writes_enabled` a True por defecto para que los tests legacy de gsync sigan ejecutándose. Suite: 1579 pass, 4 skipped.

### v0.32.0 (2026-05-12) — Fase 1: export iCalendar (.ics) y subscripciones
- **Motivación**: independizarse del AppleScript-write de Calendar.app. iCalendar (RFC 5545) es universal — Calendar.app, Google Calendar, Outlook, Thunderbird todos lo entienden. La idea es: `orbit render` emite `.ics`, Calendar.app se suscribe, refresh automático cada 5 min (o `reload calendars` AppleScript de solo lectura para latencia inmediata). El `sync_item` AppleScript-write entra en deprecación natural en fase 2.
- **`core/ics.py`** (~570 líneas, autocontenido):
  - `render_vevent(item, kind, project_name, occurrence_date=...)` — serializa una cita a un bloque `VEVENT` con `UID`, `DTSTART`/`DTEND` (floating local), `SUMMARY`, `DESCRIPTION`, `URL`/`LOCATION` (meeting URLs), `VALARM`, y custom props `X-ORBIT-ID` / `X-ORBIT-PROJECT` / `X-ORBIT-KIND` / `CATEGORIES`.
  - `_expand_dates(item, window_start, window_end)` — expansión de recurrencia en VEVENTs individuales (no RRULE). Reutiliza `_next_occurrence` de `agenda_cmds`. Cap en 2000 iteraciones por seguridad. Ventana default: ±180 días.
  - Helpers RFC: `_escape` (TEXT-type), `_fold` (line folding ≤75 octets respetando UTF-8 multibyte), `_fmt_dt_local` (floating local sin TZ), `_fmt_date` (VALUE=DATE all-day).
  - `_calendar_wrapper(name, body)` — envuelve VEVENTs en `VCALENDAR` con `PRODID`, `VERSION:2.0`, `METHOD:PUBLISH`, `X-WR-CALNAME`.
- **Topología**: `cloud_root/calendar/`:
  - `<bucket>.ics` — agregadores de workspace (default: `agenda.ics` = task+rem, `events.ics` = ev+ms+crono)
  - `projects/<proyecto>.ics` — per-proyecto, TODAS las citas (compartir/refs puntuales)
- **`ics_buckets` configurable** en `calendar-sync.json`. `doctor` valida que cada kind aparezca en exactamente un bucket. Pegado al final del check de gsync drift.
- **Snapshot diff**: cada `.ics` escribe en paralelo un `.ics.snapshot` (versión anterior). `_parse_vevents` deserializa eventos a `{uid: {prop: val}}`, ignora `DTSTAMP` (UTC-now → no-determinismo) y `unfold`-ea las líneas plegadas. `diff_snapshot(current, snapshot)` devuelve `{added, removed, changed}` por UID. Permite saber "qué cambió desde el último render" sin invertir la dirección de verdad (agenda.md sigue siendo truth, .ics es transport + memory).
- **Hook en `core/render.py`**: `render_all` y `render_changed` llaman a `_emit_ics(cloud_root)` al final → `core.ics.write_workspace` → escribe todos los `.ics`, hace diff vs snapshot, imprime resumen, dispara `reload calendars` AppleScript (read-only, no escribe eventos). Fallos en `_emit_ics` no bloquean el render HTML.
- **`orbit ics` CLI**: `orbit ics <proyecto> [--out PATH]` para export ad-hoc; `orbit ics --bucket NAME` para un bucket; `orbit ics --workspace` para regenerar todo (usa `cloud_root`). Dispatcher: `cmd_ics` en `orbit.py:1003-1042`.
- **UIDs estables**: `<orbit_id>@orbit` (no recurrente) o `<orbit_id>-<date>@orbit` (occurrence). Critical para que Calendar.app vea "evento existente, posible update" en vez de "delete + create" (resetearía alarmas).
- **Decisiones de diseño confirmadas con el usuario**:
  - **Verdad sigue siendo `agenda.md`**, no `.ics` (el cambio inverso fue considerado y descartado: rompe editabilidad markdown, diffs git legibles, workflow móvil).
  - **Recurrencia = expansión** (no RRULE) — simplifica overrides single-occurrence sin EXDATE/RECURRENCE-ID.
  - **Floating local time** (no `TZID=` ni Z) — replica el modelo actual; cambiable cuando alguien use orbit viajando.
  - **Ventana ±180 días** — ~700KB peor caso para una serie diaria-año.
  - **Buckets per-workspace, no per-tipo de proyecto** — simplifica vs topología actual de Calendar.app, alinea con cómo el usuario piensa (por proyecto, no por tipo).
- **Tests**: `tests/test_ics.py` (40 tests) — escape/fold/dt format, UID stability, VEVENT por kind, alarm block, recurrence expansion, all-day, URL passthrough, bucket validation, snapshot diff (DTSTAMP ignored, added/removed/changed), write_workspace filesystem. Suite total: **1576 pass**.
- **Convivencia**: `gsync` (AppleScript-write) sigue corriendo en paralelo. La idea es validar fase 1 (subscripción + refresh) antes de marcar las funciones write como dormantes. Pasos para fase 2 (cuando se pruebe que funciona en `phd-diego` con creación/borrado/edit de serie y de ocurrencia única):
  1. Marcar dormante en `core/gsync.py`: `_create_calendar_event`, `_update_calendar_event`, `_delete_calendar_event`, todos los caminos write en `sync_item`.
  2. `calsync` mantiene su rol como auditor de calendarios externos (no orbit-managed) — el orbit-managed pasa a estar libre de drift por construcción.
  3. `ics-share` para compartir eventos puntuales por email/Slack.

### v0.31.0 (2026-05-12) — `orbit calsync`: auditoría + reconciliación atributo a atributo
- **Motivación**: `gsync` empuja en bloque y silenciosamente; cuando algo divergía (edit en iPhone, fallo de sync no recuperado, etc.) no había forma cómoda de cuadrarlo sin retipearlo. v0.30 dejó el ☁️ como señal visible pero no hay UI para resolver drifts. `calsync` es esa UI.
- **Comando nuevo**: `orbit calsync <proyecto> [--type LIST] [--all|--pending] [--dry-run]`.
- **Diseño "auditor con pull explícito" (opción B)**: orbit sigue siendo la verdad (v0.28), pero `2-cal` es azúcar sintáctico para "`3-input` precargado con el valor de Calendar" → cada adopción es decisión humana por atributo, no auto-pull. Pasa por la misma ruta que `3-input` (`_apply_pull`), así no se abre la puerta a un `gpull` futuro.
- **Flujo por cita**:
  1. Bulk read de cada calendario afectado (`_fetch_window`, 1 AppleScript por calendario, window `today-30d..today+365d`).
  2. Match por `orbit-id` (no por título+fecha → robusto a renames).
  3. Diff de `summary`, `start`, `end`, `description`. `end` sintético (`= start+1min` de tasks/ms/rem v0.29.9) se ignora; `2-cal` también bloqueado para `end` cuando el evento de Calendar es también sintético (evita adoptar el `+1min` ficticio).
  4. Tabla `attr | orbit | calendar`. Por atributo: `[1-orbit / 2-cal / 3-input / s-skip]`.
- **Modos** (mutex `--all`/`--pending`):
  - default: salta los ☁️ verificados.
  - `--all`: incluye verificados (auditoría completa).
  - `--pending`: subset → orbit-id sin ☁️ (los sospechosos según v0.30).
- **Filtros**: `--type task,ms,ev,rem,crono` (separados por coma). Aliases CLI mapean a internos vía `_TYPE_ALIASES`.
- **Cronogramas**: comparten flujo de diff pero solo aceptan `1-orbit` y `s-skip` (su verdad vive en `cronos/crono-<n>.md`, no en agenda.md → pull no aplica). Synthesis on-the-fly imita la de `gsync._sync_cronos_for_project`.
- **Huérfanos**: eventos en Calendar sin `[orbit:xxx]` → report-only al final con `summary`, `start_iso` y calendario. Sin auto-import en v1 (decisión explícita del usuario para evitar interrupciones no pedidas).
- **Resumen**: `N ☁️ / M corregidos / K skipped / E ausentes / F errores / H huérfanos`.
- **Implementación**: `core/calsync.py` (~570 líneas, autocontenido). Solo importa helpers existentes de `gsync` (`_osa`, `_esc`, `_FETCH_FIELD_SEP/SEP`, `_parse_orbit_tag`, `_project_description`, `_item_description`, `_load_config`, `_get_project_tipo`, `_agenda_calendar_name`, `sync_item`, `_calendar_app_running`). El push usa `sync_item` tal cual; el pull es `_apply_pull` que muta `agenda.md` y luego llama `sync_item` para empujar el nuevo valor.
- **Tests**: `tests/test_calsync.py` (51 tests) — parse de filtros, expected summary/start/end por tipo, diff (drift, ignore_end, strip orbit-tag), prompt routing (1/2/3/s y bloqueos), apply_pull para todas las attrs y kinds, run_calsync end-to-end con _fetch_window mockeado (mutex, verified short-circuit, orphan report, missing event). Suite total: 1536 pass.

### v0.30.0 (2026-05-11) — verificación post-sync con marker ☁️ y journal de fallos
- **Problema**: `sync_item` lanzaba AppleScript en daemon thread y devolvía inmediatamente. Cualquier error (start/end inválido, evento en otro calendario, ApleEventHandler error, etc.) se perdía silenciosamente. El usuario veía orbit decir "✓ Tarea actualizada" pero Calendar no cambiaba.
- **Solución (A+B)**:
  1. **Verify post-sync**: tras la AppleScript de update/create, el mismo daemon thread hace un read-back del evento por uid (`_verify_calendar_event`). Compara start_iso y summary contra lo esperado. Si coinciden → éxito.
  2. **Marker ☁️**: si verify pasa, se añade `☁️` a la línea de la cita en `agenda.md`, justo antes de `[orbit:xxx]`. Cualquier edit (`_apply_edits`) borra el ☁️ inmediatamente → reaparece tras el siguiente verify exitoso.
  3. **Journal de fallos** (`.gsync-failures.json` por proyecto): si verify falla, se escribe `{when, orbit_id, kind, reason, expected}`. El marker no se pone (la ausencia es el signo visible).
  4. **Doctor check**: `orbit doctor` ahora reporta cuántas citas tienen fallos pendientes con la razón. Sugiere re-editar para relanzar el sync.
- **Estados visibles del usuario**:
  - **Sin marker, sin orbit_id** → nunca sincronizada.
  - **Sin marker, con orbit_id** → cambio pendiente / fallo (revisa doctor).
  - **Con ☁️ y orbit_id** → orbit y Calendar coinciden, verificado.
- **Parser y formatter**: `_parse_task_line`/`_parse_event_line`/`_parse_reminder_line` reconocen `☁️` y exponen `cloud_verified: bool`. Los formatters lo escriben antes del orbit-id.
- **Done/cancelled**: borra el evento de Calendar y limpia ☁️ + journal entry.
- **Limitaciones (TODO)**:
  - Falta `orbit gsync --retry` para reintentar entries del journal en lote.
  - Verify solo en backend calendar; reminders legacy no lo tiene.
  - Tests cubren el grueso (15 en `tests/test_sync_verify.py`), pero el wiring de `sync_item` confía en los tests de integración existentes.

### v0.29.9 (2026-05-11) — fix Calendar.app error -10025 en updates
- **Root cause**: los eventos de agenda se creaban con `start == end` (0-min markers). `make new event` lo acepta, pero `set start date of ev` valida la transición a-estado y rechaza con `error -10025 ("La fecha de inicio debe ser anterior a la fecha de finalización")` si quedaría `start >= end` en cualquier estado intermedio. Resultado: **ningún edit de hora se propagaba al evento existente**. El usuario veía Calendar congelado en la hora de la creación inicial (a menudo 9:00 por defecto).
- **Fix 1** (`_agenda_props_for_calendar_app`): `end_iso = start + 1 minuto`. Los eventos quedan visualmente discretos (1-min) pero satisfacen `start < end` estricto. Aplica también para nuevos eventos.
- **Fix 2** (`_update_calendar_event`): orden de actualización seguro. Antes de tocar start/end, se empuja `end` a un sentinel lejano (2099-12-31 23:59), luego se setea `start`, luego el `end` real. Cada paso intermedio mantiene `start < end` invariante, sin importar si la nueva hora es anterior o posterior a la existente.
- **Scripts/diagnóstico** (`scripts/`): nuevos `diagnose_calendar_sync.py` y `try_update_calendar_event.py` para futuros bugs de sync (no se distribuyen, viven en `scripts/`).
- **Tests**: actualizados los dos tests que asumían `end_iso == start_iso`. Suite: 1534 pasan.

### v0.29.8 (2026-05-11) — `reconcile_gsync_renames` respeta el prefijo `kind::`
- **Bug**: `reconcile_gsync_renames` (corre en cada `orbit commit`) calculaba `current_key = _item_key(item)` (formato legacy `desc::date`). Para tareas/ms/rem cuyo entry estaba en formato v0.29 (`task::desc::date` / `task::desc::🔄recur::date`), detectaba "rename" y revertía el entry al formato legacy — deshaciendo la migración de v0.29.6 en cada commit. Bucle infinito: sync_item migra a prefijo, commit revierte, etc.
- **Fix** (`core/gsync.py`): nuevo helper `_canonical_storage_key(item, kind)` que devuelve `_agenda_storage_key` para task/ms/rem y `_item_key` para event. `reconcile_gsync_renames` ahora compara contra el canónico, y el set `current_keys` (usado por el orphan detection del pass 2) también usa el canónico.
- **Tests**: `tests/test_v0230_improvements.py` añade 3 casos (migración legacy→prefijo, prefijo se mantiene, events siguen en formato legacy). Suite: 1534 pasan.

### v0.29.7 (2026-05-11) — fix orbit-id lookup en eventos de Calendar para recurrentes
- **Bug**: para tareas/ms/rem recurrentes, el tag en la descripción del evento de Calendar es `[orbit:xxx@date]` (con sufijo `@date` por ocurrencia). `_find_calendar_event_by_orbit_id` buscaba `[orbit:xxx]` (con `]` justo después del id) — sustring que no aparece en el tag recurrente. Resultado: editar tiempo/título de una tarea recurrente no encontraba el evento por orbit-id, caía a la búsqueda título+fecha con la **nueva** hora (que no matchea el evento existente con la vieja hora) y creaba un duplicado en Calendar.
- **Fix** (`core/gsync.py:_find_calendar_event_by_orbit_id`): la needle ahora es `[orbit:xxx` sin `]`, igual que `_find_reminder_by_orbit_id`. Matchea ambos formatos. El riesgo de falso positivo con 8 hex chars es despreciable.
- **Tests**: `tests/test_gsync_calendar_app.py::TestFindCalendarEventByOrbitIdNeedle`. Suite: 1531 pasan.

### v0.29.6 (2026-05-11) — fallback legacy-key en `sync_item`
- **Bug**: tareas/ms/rem cuyo entry en `.gsync-ids.json` quedó bajo la key legacy `desc::date` (pre-v0.29, o que escapó del `--migrate-rem-to-calendar`) no se reconocían en sync_item — el código nuevo buscaba `kind::desc::date`. Resultado: editar tiempo/título/etc no actualizaba el evento en Calendar (o creaba un duplicado al caer en la rama "create new").
- **Fix** (`core/gsync.py:sync_item`): si no hay entry bajo `_agenda_storage_key(item, kind)` pero sí hay uno bajo `_item_key(item)` con `gcal_id`, usarlo como `existing`. El siguiente save migra el entry al formato nuevo y `_purge_orbit_orphans` borra el legacy. Migración silenciosa, sin comando.
- **Save también detecta drift de snapshot**: antes la condición de save era `new_uid != existing.gcal_id` — perdía cambios de tiempo/desc cuando el uid se mantenía. Ahora se guarda cuando `gcal_id`, `snapshot` u `orbit_id` divergen del estado en `storage_key`. Cubre también el caso legacy donde el uid no cambia pero la key sí.
- **Tests**: `tests/test_gsync_agenda.py::TestLegacyKeyFallback` (2 tests). Suite: 1530 pasan.

### v0.29.5 (2026-05-11) — `ev log` propaga agenda y zoom al logbook
- **`ev log`**: cuando el evento tiene notas `📋` (agenda/indico) o `🚪` (room/zoom), aparecen como líneas indentadas debajo de la entrada principal del logbook. Formato:
  ```
  2026-05-10 📅 Project kickoff #evento
    [📋](https://indico.cern.ch/event/12345)
    [📹](https://zoom.us/j/9999)
  ```
  Los iconos son markdown clickable (misma convención que `event_indicators(markdown=True)` y que el panel/agenda renders). Para rooms físicos (texto plano, sin URL) se escribe `  🚪 Aula A1-01` sin link.
- **API**: `format_entry`/`add_entry` reciben un parámetro nuevo `continuations: Optional[list[str]]`. Es general — cualquier tipo de entrada puede llevar continuations, pero hoy solo `ev log` las usa.

### v0.29.4 (2026-05-11) — sin link de GitHub en descripciones
- **`_project_description`** ahora devuelve solo `Proyecto: <name>` — el link a GitHub ya no se incluye. Aplica a partir de la próxima sincronización: los eventos ya existentes mantienen su URL hasta que se vuelvan a sincronizar (sin migración explícita).
- **`_project_url`** queda dormante en código por si se quiere reutilizar el scaffolding para un futuro `cloud_url` u otro link. La config `repo_url` en `calendar-sync.json` se ignora silenciosamente; se puede borrar a mano si se quiere.

### v0.29.3 (2026-05-11) — cronogramas al calendario de events
- **Routing**: `_sync_cronos_for_project` ahora soporta dos backends. Bajo `reminders_backend: "calendar"` (default v0.29) cada cronograma se sube como evento 0-min al calendario per-tipo de events (`config["calendars"][tipo]`, fallback `default`). Bajo `"reminders"` mantiene la rama legacy a Reminders.app.
- **Render**: igual que antes — 1 evento por cronograma con desc `[proj] 📊 crono-<n>: <leaf desc>` y due = deadline de la próxima hoja abierta. Vencidas no avanzan (siguen viéndose en su fecha original).
- **All done**: en backend calendar, borra el evento del calendario y limpia `ids["_cronos"][name]`. En backend reminders, marca el reminder completed (comportamiento legacy).
- **Migración auto**: si `_cronos[name]` tiene `gtask_id` legacy y Reminders.app está corriendo, lo borra de Reminders por orbit-id (best-effort), pone el `gcal_id` nuevo en su lugar y elimina el `gtask_id` del JSON. Si Reminders.app está cerrado, salta el cleanup y solo crea en Calendar (el orphan en Reminders se irá cuando esté abierta).
- **Storage**: misma namespace `ids["_cronos"][crono_name]`. Campos: `gcal_id` (nuevo) o `gtask_id` (legacy), `orbit_id`, `leaf`.
- **`orbit gsync` gating**: la llamada a `_sync_cronos_for_project` ya no está dentro de `if rem_app_ok:` — corre cuando hay Calendar.app O Reminders.app disponible.

### v0.29.2 (2026-05-11) — milestones al calendario de events
- **Routing**: `sync_item(item, "milestone")` ahora va al calendario per-tipo de events (`config["calendars"][tipo]`, fallback a `default`), no al calendario "agenda" del workspace. Las ms ya no se pierden entre tasks/reminders en el calendario común.
- **Render**: idéntico al anterior — 0-min event con prefijo `🏁` (vía `_sync_one_agenda_event` / `_agenda_props_for_calendar_app`). Sin RRULE (orbit avanza ocurrencias localmente). Alarma al inicio o según `--ring`.
- **Storage**: `_agenda_storage_key(item, "milestone")` sigue siendo `milestone::desc::date` — no choca con events del mismo desc+date en el mismo proyecto.
- **Migración auto**: cuando `sync_item(ms)` ve un `gcal_id` previo y crea uno nuevo (señal de que el viejo apuntaba al calendario agenda), borra el viejo de `agenda_cal` automáticamente. Idempotente. En terminal (`done`/`cancelled`), intenta borrar de ambos calendarios. Sin comando extra.
- **Tareas y reminders**: sin cambios — siguen en el calendario agenda del workspace.

### v0.29.1 (2026-05-11) — fix: sync inmediato de siguiente ocurrencia
- **Bug**: al completar (`task done`/`ms done`) o avanzar (drop) una cita recurrente, orbit creaba la siguiente ocurrencia en `agenda.md` pero no la sincronizaba a Calendar — solo aparecía tras `gsync` o reinicio. En v0.29 (backend=calendar) esto rompía el contrato "calendar = render en vivo de lo pending".
- **Fix** (`core/agenda_cmds.py`): `run_task_done`, `run_ms_done`, `run_reminder_drop` y `_generic_drop` ahora llaman `sync_item` también sobre la nueva ocurrencia, después de sincronizar la antigua (orden: vieja → libera slot → nueva crea evento limpio).
- **`run_ms_done`**: además ahora avanza recurrencia (antes solo marcaba done). Mismo patrón que `run_task_done`.
- **API**: `_advance_recurrence` ahora devuelve `(info_str, new_item or None)` para que el caller pueda sincronizar el nuevo item.
- **Tests**: `tests/test_recurrence_sync.py` (8 tests) cubre task/ms done, task drop recurrente, reminder advance, y casos sin recur o pasando `until`.

### v0.29.0 (2026-05-10) — agenda backend = Calendar.app
- **Nuevo backend único**: tasks/ms/reminders → eventos de 0 min en un calendario "agenda" por workspace (e.g. `🚀orbit-ws-rem`). Alarma vía `display alarm` del evento + CalendarAgent del sistema. Calendar.app no necesita estar abierta. Reminders.app deja de usarse (excepto cronogramas, todavía).
- **Config**: `reminders_backend: "calendar" | "reminders"` y `agenda_calendar: "<nombre>"` en `calendar-sync.json`. Default `"calendar"` para fresh installs y configs sin la key.
- **Coexistencia**: el backend `"reminders"` queda dormante en código (rama legacy en `_sync_one_to_reminders` y todo el path `core/ring.py`/`agenda_cmds.py` con guard `_agenda_via_calendar()`). Se puede revertir cambiando el flag.
- **Migración one-shot**: `orbit gsync --migrate-rem-to-calendar [--dry-run]`. Sube items pending a Calendar, borra los equivalentes en Reminders.app por orbit-id, mueve `gtask_id` → `gcal_id` en `.gsync-ids.json` con prefijo `task::`/`milestone::`/`reminder::`. Idempotente.
- **Recurrencia**: orbit avanza ocurrencias localmente (un evento por ocurrencia). No se usa RRULE para tasks/ms/rem — solo eventos. Razón: orbit es la verdad y `task done` ya genera la siguiente.
- **Alarmas**: por defecto al inicio (`alarm_minutes=0`). `--ring 15m` → alarma 15 min antes (mismo cálculo que para events).
- **Storage key**: `f"{kind}::{_item_key(item)}"` en `.gsync-ids.json` para evitar colisión con events que compartan desc+date.
- **Done/cancelled → delete**: cuando una task/ms se marca `done`/`cancelled` (o reminder `cancelled`), `sync_item` borra el evento del calendario y limpia su entry de `.gsync-ids.json`. El calendario refleja sólo lo pending.

## Estado anterior (v0.26.0, 2026-03-26)

### Deprecado: Buzón (inbox)
- `core/inbox.py` sigue en el repo pero ya no se llama desde shell/render/cloudsync
- Motivo: los visores móviles de Drive/OneDrive no permiten editar `inbox.txt` cómodamente
- Reactivar requiere: restaurar `startup_inbox_check()` en shell, `ensure_cloud_inboxes()` en render/cloudsync, link "📬 Buzón" en nav/dashboard

### Próximo: Cronogramas (diseño cerrado, pendiente de implementar)
- Nuevo tipo: cronograma = tareas anidadas con dependencias y duración temporal
- Fichero propio: `cronos/crono-<nombre>.md`, enlazado desde `## 📊 Cronogramas` en agenda.md
- Formato lista indentada: `- [ ] 1.1 Título | inicio | duración`
- Inicio: fecha ISO, semana ISO, semana+día (`2026-W12-wed`), o `after:<índice>`
- Duración: `Nd`, `NW`; tareas padre se calculan de hijas
- Doctor: índices únicos, deps válidas, sin ciclos, hojas con inicio+duración
- Fase 1: parser, cálculo fechas, doctor, `crono show/add/list/done/check` ✅
- Fase 2: Gantt ANSI terminal, reindex, edit, after herencia, panel progress, done interactivo ✅
- Fase 3: gsync (pendiente de decisión)
- Diseño completo en `~/🚀orbit-ws/💻software/💻orbit/notes/2026-03-21_output_cronograma.md`

### v0.28.0 (2026-05-10)
- **`orbit reorganize`** — modo interactivo para triage de pendientes (drop/done/fecha/hora/skip), con filtros `type`, `--project`, `--period`, y `--undated` para mostrar undated. Refresca dash al salir. Llama por debajo a los runners ya existentes.
- **`orbit-id` como identidad estable**: tag `[orbit:xxx]` (8 hex) embebido en `agenda.md`, body de Reminder y description de Calendar. Match por id sobrevive renames, cambios de fecha, recurrencia, timeouts AppleScript. Resuelve el bug crónico de duplicados.
- **Migración de keys recurrentes v1→v2** (`desc::🔄recur::date`): permite múltiples series con el mismo título (e.g. natación lun/mié/vie). `_migrate_recurring_keys` cubre la transición automáticamente.
- **Drop de markers redundantes**: ☁️/synced y prefijo `🚀`/`🌿` ya no se escriben en agenda.md ni en summaries de Reminder/Calendar (la lista/calendar ya identifica el workspace).
- **Phase 2A complete**: tasks/ms/reminders/cronogramas → Reminders.app vía AppleScript. Cronograma G: 1 reminder por crono con due = próxima hoja no completada (vencidas no avanzan).
- **`📹` para meeting URLs**: `--room URL` muestra cámara, `--room "Aula A1-01"` muestra puerta 🚪.
- **Auto-advance recurrentes vencidas en startup/00:00** (cambio de día detectado al volver al prompt) + gsync_background tras avance.
- **Fuente de verdad**: orbit es la verdad, Calendar/Reminders son render + alarmas. Reverse-sync (`gpull`) implementado y descartado en la misma sesión — código queda dormante en `core/gimport.py`.
- **Performance**: `_SYNC_TIMEOUT` reducido a 2s (sync continúa en bg), `gpull` optimizado a 3-5s con server-side filter.
- **`gsync <project>`**: filtro por proyecto en push.
- **Parser**: índices con punto final (`1.`), `+N`/`-N` short-form para fechas (suma N días desde hoy), `viernes`/`hoy` ya soportados consistentemente en todos los entry points.

### v0.27.0 (2026-04-16)
- **Cronogramas fase 2**: gantt, reindex, edit, after herencia, panel progress, done interactivo
  - `crono gantt`: vista progreso (DAG) o timeline (fechas), `--progress`/`--timeline`
  - `crono reindex`: renumera índices y actualiza `after:` automáticamente
  - `crono edit`: abre cronograma en editor
  - `crono done` interactivo: sin índice muestra lista, acepta texto parcial
  - Herencia de `after:` del padre a hojas sin inicio propio
  - Indentación flexible: 2-space, 4-space, tabs (autodetección)
  - Panel: sección `📊 Cronogramas` con barra de progreso por cronograma
  - Colores daltonismo-safe: azul/amarillo/gris (sin rojo/verde)
- **gsync**: flags `sync_tasks`/`sync_milestones` independientes en `google-sync.json`
  - Permite desactivar tasks pero mantener milestones en Google Tasks

### v0.26.0 (2026-03-26)
- **Federación de workspaces**: lectura cruzada entre workspaces via `federation.json`
  - Comandos de lectura (panel, agenda, report, ls, search) incluyen federados por defecto
  - `--no-fed` para desactivar; escritura siempre local
  - Items federados con emoji del workspace (🌿); proyectos locales con link a project.md
  - Ring startup programa recordatorios de ambos workspaces
- **Panel y agenda en formato tabla markdown** (prioridad, agenda por día)
- **Vencidas agrupadas en hoy** con fecha original: `(📅2026-03-22) ⚠️`
- **`orbit agenda --open`** escribe a `agenda.md` (fijable en Obsidian)
- **Editor configurable en `orbit.json`**: `"editor": "obsidian"`
  - Prioridad: `ORBIT_EDITOR` env → `orbit.json` → sistema
- **Limpieza Typora → Obsidian** en comentarios y help text
- **Secciones con separadores** (`---`) en panel y agenda markdown
- **`## Calendario`** como sección explícita en panel y agenda
- **Exact match ignora emoji de tipo**: `igfae` → `⚙️igfae` sin ambigüedad
- **`project create`**: avisa si nombre similar a proyecto existente
- **Doctor**: muestra preview del texto de la línea problemática

### v0.23.0 (2026-03-21)
- `ev add/edit --end-date` — alias explícito de `--end` (claridad)
- `ev add/edit --end-time HH:MM` — hora de fin separada (se combina con `--time` → `HH:MM-HH:MM`)
  - Si no hay `--time`, usa `09:00` como inicio por defecto
- `orbit ls tasks --unplanned` — filtra tareas sin fecha (futuribles)
- Doctor pre-check en `orbit commit`:
  - Valida agendas/logbooks antes de commitear
  - Muestra problemas y pregunta si continuar `[s/N]`
  - Ejecuta reconciliación gsync y reporta drift
- Reconciliación gsync por título (`reconcile_gsync_renames`):
  - Detecta cuando el usuario cambia el título de una cita editando el markdown
  - Matchea keys huérfanas con items que comparten fecha/recur pero título diferente
  - Migra Google IDs al nuevo key, actualiza snapshot, re-sincroniza
  - Se ejecuta automáticamente en cada commit

### v0.22.0 (2026-03-20)
- `orbit panel [week|month]` — dashboard dinámico (prioridad, agenda, actividad)
  - Calendario ANSI en terminal, markdown table para `--open` (Typora)
  - Prioridad: alta (con motivo), urgente (tareas/eventos en periodo), hitos del mes
  - Agenda: ordenada por hora, agrupada por día en semana/mes. Tareas como `[ ]`
  - Actividad: logbook entries del periodo por proyecto
  - `--open` escribe a `panel.md` (no `cmd.md`)
- `project priority` pregunta motivo al poner alta (`--reason`)
  - Motivo en `project.md`: `- Prioridad: 🔴 Alta — Paper deadline`
- `--append proyecto:nota` en report, agenda, view, search, ls, panel — añade salida a nota

### v0.21.0 (2026-03-20)
- `orbit date` — fecha YYYY-MM-DD al portapapeles
- `orbit week` — semana ISO YYYY-Wnn al portapapeles
- `orbit report today/week/month` — atajos de periodo
- `orbit link proj file --from otro_proj` — enlaces relativos entre proyectos (Typora)
- `orbit note --no-date` — sin prefijo de fecha, sigue registrando en logbook
- Eliminado `--no-log` de note (siempre registra)
- `_parse_period` soporta ISO week (`YYYY-Wnn`)
- Fix: `NameError: time` en edición de recordatorios
- Fix: tests preexistentes en `test_notes_commit.py` (prefijo de fecha)

### v0.20.0 (2026-03-19)
- `orbit render` — renderizado estático MD→HTML al cloud para acceso móvil
  - `core/render.py`: conversor con KaTeX (LaTeX), CSS académico responsive
  - `core/orbit.css`: estilo compartido en la raíz del cloud
  - Dashboard: `index.html` (hub), `agenda.html` (calendario 2 semanas), `proyectos.html`
  - Auto-render en background tras cada `commit` (`cloudsync.py`)
  - `orbit render [project] [--full]` para renderizado manual
- Cloud inbox: `inbox.txt` (no .md) para edición desde móvil (Drive/OneDrive Android)
  - `inbox.py` busca `inbox.txt` primero, fallback a `inbox.md`
  - Orbit los recoge al arrancar la shell
- `orbit link <proyecto>` — link markdown al portapapeles
- Fix: `_reminders_on()` no evaluaba recurrencia (`🔄weekdays`) — ahora usa `_next_occurrence()`
- Cloud solo tiene HTML + inbox.txt — los .md no se copian
- Limitación: visores de Drive/OneDrive Android no siguen links entre HTMLs

### v0.19.1 (2026-03-18)
- Fix: `_build_parser()` — `main()` shadowed causaba `NameError` al arrancar
- Fix: `edit` en citas recurrentes ahora pregunta ocurrencia vs serie (`-o`/`-s`/`--force`)
  - `-o`: crea copia no-recurrente con edits + avanza la serie
  - `-s`: edita la serie en sitio
  - `--force`: equivale a `-o` (opción segura)
  - Helper compartido: `_ask_edit_occurrence_or_series()`
- Migración de agendas de orbit-ps al formato emoji (⏰🔄🔔☁️)

### v0.19.0 (2026-03-18)
- `reminder` promovido a ciudadano de primera clase (edit, drop, log, ls, --desc)
- Flags `-o`/`-s` en todos los drop para recurrentes
- Disambiguación interactiva cuando hay múltiples coincidencias
- Mac Reminders: formato con emojis, sync en edit/drop, startup programa las 4 citas
- gsync resiliente (error por item, no por lote)
- Doctor muestra línea problemática
- Prompt de ring al crear citas con hora
- Deliver a cloud por defecto al adjuntar fichero
- `task log` / `ms log` / `reminder log` (crear logbook entry desde cita)
- Alias `rem` para `reminder`
- Refactorización: `run_command()`, `track_operation`, `_validate_add_params`,
  `_select_from_list`, dispatchers simplificados, args unificados
