import os
import re
import shutil
import subprocess
import sys
import unicodedata
from datetime import date
from pathlib import Path
from typing import Optional
from urllib.parse import quote

from core.log import find_logbook_file, find_proyecto_file, resolve_file
from core.tasks import TYPE_MAP, PRIORITY_MAP, normalize
from core.open import open_file

from core.config import (ORBIT_HOME, PANEL_DIRNAME, TEMPLATES_DIR, get_type_label,
                         iter_project_dirs, type_dir_path, get_type_emojis)

TYPE_LABEL = get_type_label()

# ── Status inference thresholds ───────────────────────────────────────────────
_ACTIVE_DAYS  = 14
_PAUSED_DAYS  = 60

_STATUS_EMOJI = {
    "new":      "⬜",
    "active":   "▶️",
    "paused":   "⏸️",
    "sleeping": "💤",
}
_STATUS_LABEL = {
    "new":      "Nuevo",
    "active":   "Activo",
    "paused":   "Pausado",
    "sleeping": "Durmiendo",
}
_STATUS_VALID = {"active", "paused", "sleeping", "activo", "pausado", "durmiendo"}
_STATUS_NORM  = {
    "activo":    "active",
    "pausado":   "paused",
    "durmiendo": "sleeping",
    "active":    "active",
    "paused":    "paused",
    "sleeping":  "sleeping",
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _is_new_project(project_dir: Path) -> bool:
    """New-model project: has project.md (canonical) or {name}-project.md (legacy)."""
    from core.log import project_file_path, _legacy_path
    return (project_file_path(project_dir, "project").exists()
            or _legacy_path(project_dir, "project").exists())


def _infer_status(project_dir: Path) -> tuple:
    """Return (status_key, days_since_last_entry) from logbook activity."""
    logbook = find_logbook_file(project_dir)
    if not logbook or not logbook.exists():
        return "new", 0

    today    = date.today()
    last_day = None
    date_re  = re.compile(r"^(\d{4}-\d{2}-\d{2})\s")

    for line in logbook.read_text().splitlines():
        m = date_re.match(line)
        if m:
            try:
                d = date.fromisoformat(m.group(1))
                if last_day is None or d > last_day:
                    last_day = d
            except ValueError:
                pass

    if last_day is None:
        return "new", 0

    days = (today - last_day).days
    if days <= _ACTIVE_DAYS:
        return "active", days
    elif days <= _PAUSED_DAYS:
        return "paused", days
    else:
        return "sleeping", days


def _read_project_meta(project_dir: Path) -> dict:
    """Read metadata from new-format project.md. Returns dict with keys:
    name, tipo_emoji, tipo_label, prioridad, estado_raw."""
    project_file = find_proyecto_file(project_dir)
    meta = {
        "name":       project_dir.name,
        "tipo_emoji": "",
        "tipo_label": "",
        "prioridad":  "media",
        "prioridad_motivo": "",
        "estado_raw": "[auto]",
    }
    if not project_file or not project_file.exists():
        return meta

    for line in project_file.read_text().splitlines():
        s = line.strip()
        if s.startswith("# "):
            meta["name"] = s[2:].strip()
        elif s.startswith("- Tipo:"):
            tipo_val = s[7:].strip()       # e.g. "🌀 Investigación"
            parts = tipo_val.split(None, 1)
            meta["tipo_emoji"] = parts[0] if parts else ""
            meta["tipo_label"] = parts[1] if len(parts) > 1 else tipo_val
        elif s.startswith("- Estado:"):
            raw = s[9:].strip()
            # Strip emoji prefix if present (e.g. "▶️ Activo" → normalize to key)
            for key, emoji in _STATUS_EMOJI.items():
                if raw.startswith(emoji):
                    raw = key
                    break
            else:
                # Also accept label (e.g. "Activo" → "active")
                for key, label in _STATUS_LABEL.items():
                    if raw.lower() == label.lower():
                        raw = key
                        break
            meta["estado_raw"] = raw
        elif s.startswith("- Prioridad:"):
            raw = s[12:].strip()
            # Strip emoji prefix if present (e.g. "🔴 Alta" → "Alta")
            for emoji in PRIORITY_MAP.values():
                if raw.startswith(emoji):
                    raw = raw[len(emoji):].strip()
                    break
            # Extract motive after — (e.g. "Alta — Paper deadline")
            if "—" in raw:
                prio_part, motivo = raw.split("—", 1)
                meta["prioridad"] = prio_part.strip()
                meta["prioridad_motivo"] = motivo.strip()
            elif " - " in raw:
                prio_part, motivo = raw.split(" - ", 1)
                meta["prioridad"] = prio_part.strip()
                meta["prioridad_motivo"] = motivo.strip()
            else:
                meta["prioridad"] = raw

    return meta


def _resolve_status(meta: dict, project_dir: Path) -> tuple:
    """Return (status_key, display_str, is_auto) for a project."""
    raw = meta.get("estado_raw", "[auto]")
    if raw == "[auto]":
        status, days = _infer_status(project_dir)
        label   = f"{_STATUS_EMOJI[status]} {_STATUS_LABEL[status]}"
        display = f"{label} (auto, {days}d)"
        return status, display, True
    else:
        key     = _STATUS_NORM.get(raw.lower(), raw.lower())
        emoji   = _STATUS_EMOJI.get(key, "❓")
        label   = _STATUS_LABEL.get(key, raw)
        display = f"{emoji} {label}"
        return key, display, False


# ── project create ────────────────────────────────────────────────────────────

def run_project_create(name: str, tipo: str, prioridad: str) -> int:
    """Create a new project with the new file structure."""
    tipo_key = normalize(tipo)
    if tipo_key not in TYPE_MAP:
        valid = ", ".join(k for k in TYPE_MAP if "ó" not in k)
        print(f"Error: tipo '{tipo}' no válido. Opciones: {valid}")
        return 1

    prio_key = normalize(prioridad)
    if prio_key not in PRIORITY_MAP:
        print(f"Error: prioridad '{prioridad}' no válida. Opciones: alta, media, baja")
        return 1

    tipo_emoji = TYPE_MAP[tipo_key]
    tipo_label = TYPE_LABEL.get(tipo_key, tipo.capitalize())
    prio_emoji = PRIORITY_MAP[prio_key]
    prio_label = prio_key.capitalize()

    dir_name    = f"{tipo_emoji}{name.lower()}"
    project_dir = type_dir_path(tipo_key) / dir_name

    if project_dir.exists():
        print(f"Error: ya existe el proyecto en {project_dir}")
        return 1

    # Warn if another project name contains or is contained in this one
    name_low = name.lower()
    similar = [d.name for d in iter_project_dirs() if _is_new_project(d)
               and (name_low in _strip_type_emoji(d.name).lower()
                    or _strip_type_emoji(d.name).lower() in name_low)]
    if similar:
        print(f"⚠️  Nombre similar a proyecto(s) existente(s): {', '.join(similar)}")
        print("   Esto causará ambigüedad en comandos con coincidencia parcial.")
        try:
            ans = input("   ¿Continuar? [s/N]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return 1
        if ans not in ("s", "si", "sí", "y", "yes"):
            return 1

    for tpl in ["project.md", "logbook.md", "highlights.md", "agenda.md"]:
        if not (TEMPLATES_DIR / tpl).exists():
            print(f"Error: plantilla '{tpl}' no encontrada en {TEMPLATES_DIR}")
            return 1

    print(f"\nObjetivo del proyecto (intro para dejarlo en blanco):")
    try:
        objetivo = input("> ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        objetivo = ""

    from core.undo import save_snapshot
    from core.log import project_file_path, _base_name

    project_dir.mkdir(parents=True)
    (project_dir / "notes").mkdir()

    base = _base_name(project_dir)

    # Compute cloud directory for this project
    from core.deliver import CLOUD_SUBDIR
    cloud_dir_str = f"./{CLOUD_SUBDIR}"

    subs = {
        "{{PROJECT_NAME}}":    dir_name,
        "{{BASE_NAME}}":       base,
        "{{TYPE_EMOJI}}":      tipo_emoji,
        "{{TYPE_LABEL}}":      tipo_label,
        "{{PRIORITY_EMOJI}}":  prio_emoji,
        "{{PRIORITY_LABEL}}":  prio_label,
        "{{OBJECTIVE}}":       objetivo or "Descripción breve del objetivo.",
        "{{CLOUD_DIR}}":       cloud_dir_str,
    }

    for kind in ["project", "logbook", "highlights", "agenda"]:
        content = (TEMPLATES_DIR / f"{kind}.md").read_text()
        for k, v in subs.items():
            content = content.replace(k, v)
        dest = project_file_path(project_dir, kind)
        save_snapshot(dest)
        dest.write_text(content)

    print(f"✓ Proyecto creado: {project_dir}")
    for kind in ["project", "logbook", "highlights", "agenda"]:
        print(f"  {project_file_path(project_dir, kind)}")
    print(f"  {project_dir / 'notes/'}")
    return 0


# ── project list ──────────────────────────────────────────────────────────────

_PRIO_ORDER = {"alta": 0, "media": 1, "baja": 2}
_STATUS_ORDER = {"active": 0, "paused": 1, "new": 2, "sleeping": 3}


def run_project_list(status_filter: Optional[str] = None,
                     tipo_filter:   Optional[str] = None,
                     sort_by:       Optional[str] = None,
                     name_filter:   Optional[str] = None) -> int:
    """List projects with emoji-only columns for tipo, estado, prioridad."""
    rows = []
    for d in iter_project_dirs():
        if not _is_new_project(d):
            continue

        meta             = _read_project_meta(d)
        status, _, _ = _resolve_status(meta, d)

        # Apply filters
        if status_filter:
            sf = _STATUS_NORM.get(status_filter.lower(), status_filter.lower())
            if status != sf:
                continue
        if tipo_filter:
            if tipo_filter.lower() not in meta.get("tipo_label", "").lower():
                continue
        if name_filter:
            if name_filter.lower() not in meta["name"].lower():
                continue

        prio_key = normalize(meta["prioridad"])
        prio_emoji = PRIORITY_MAP.get(prio_key, "")
        status_emoji = _STATUS_EMOJI.get(status, "❓")
        tipo_emoji = meta["tipo_emoji"] or "❓"

        rows.append({
            "name":         meta["name"],
            "tipo_emoji":   tipo_emoji,
            "status_emoji": status_emoji,
            "prio_emoji":   prio_emoji,
            "status_key":   status,
            "prio_key":     prio_key,
            "tipo_label":   meta.get("tipo_label", ""),
        })

    if not rows:
        print("No se encontraron proyectos" +
              (f" con estado '{status_filter}'" if status_filter else "") + ".")
        return 0

    # Sort
    if sort_by == "type":
        rows.sort(key=lambda r: r["tipo_label"].lower())
    elif sort_by == "status":
        rows.sort(key=lambda r: _STATUS_ORDER.get(r["status_key"], 9))
    elif sort_by == "priority":
        rows.sort(key=lambda r: _PRIO_ORDER.get(r["prio_key"], 9))

    def _display_width(s: str) -> int:
        """Compute terminal display width accounting for wide chars/emojis."""
        w = 0
        chars = list(s)
        for i, ch in enumerate(chars):
            if ch == '\ufe0f':  # variation selector: previous char renders wide
                if w > 0:
                    w += 1    # promote previous narrow char to width 2
                continue
            if ch == '\u200d':  # zero-width joiner
                continue
            cat = unicodedata.east_asian_width(ch)
            w += 2 if cat in ('W', 'F') else 1
        return w

    w_name = max(_display_width(r["name"]) for r in rows)

    print()
    hdr = "Proyecto"
    print(f"| {hdr}{' ' * (w_name - len(hdr))} | Tipo | Estado | Prioridad |")
    print(f"|{'-' * (w_name + 2)}|------|--------|-----------|")
    for r in rows:
        pad = w_name - _display_width(r["name"])
        print(f"| {r['name']}{' ' * pad} | {r['tipo_emoji']}   | {r['status_emoji']}     | {r['prio_emoji']}        |")
    print()
    return 0


def generate_proyectos_md() -> Path:
    """Regenerate proyectos.md — project index with relative links."""
    from core.config import PROYECTOS_MD
    lines = ["# Proyectos", ""]

    rows = []
    for d in iter_project_dirs():
        if not _is_new_project(d):
            continue
        meta = _read_project_meta(d)
        status, _, _ = _resolve_status(meta, d)
        prio_key = normalize(meta["prioridad"])
        rows.append({
            "name":       meta["name"],
            "dir":        d.name,
            "type_dir":   d.parent.name,
            "path":       d,
            "tipo_emoji": meta["tipo_emoji"] or "❓",
            "status":     _STATUS_EMOJI.get(status, "❓"),
            "prio":       PRIORITY_MAP.get(prio_key, ""),
            "project_f":  find_proyecto_file(d),
        })

    if not rows:
        lines.append("No hay proyectos.")
    else:
        for r in rows:
            rel = f"{r['type_dir']}/{r['dir']}"
            project_link = f"[{r['name']}]({rel}/)" if not r["project_f"] \
                else f"[{r['name']}]({rel}/{r['project_f'].name})"
            # Collect links to sections that exist
            section_links = []
            for kind, label in [("agenda", "📅"), ("logbook", "📓"),
                                ("highlights", "⭐")]:
                f = resolve_file(r["path"], kind)
                if f.exists():
                    section_links.append(f"[{label}]({rel}/{f.name})")
            # Notes directory
            notes_dir = r["path"] / "notes"
            if notes_dir.exists() and any(notes_dir.glob("*.md")):
                section_links.append(f"[📝]({rel}/notes/)")
            parts = " ".join(section_links)
            lines.append(f"- {r['tipo_emoji']} {project_link}  {r['status']} {r['prio']}  {parts}")

        lines.append("")

    PROYECTOS_MD.write_text("\n".join(lines) + "\n")
    return PROYECTOS_MD


# ── project status ────────────────────────────────────────────────────────────

def run_project_status(name: str, set_status: Optional[str] = None) -> int:
    """Show or set the status of a project."""
    project_dir = _find_new_project(name)
    if project_dir is None:
        return 1

    project_file = resolve_file(project_dir, "project")
    meta         = _read_project_meta(project_dir)
    status, display, is_auto = _resolve_status(meta, project_dir)

    if set_status is None:
        # Just show
        src = "auto" if is_auto else "declarado"
        print(f"\n{meta['name']}: {display}  ({src})\n")
        return 0

    # Set status
    from core.undo import save_snapshot
    save_snapshot(project_file)
    if set_status == "[auto]":
        _set_estado_in_file(project_file, "[auto]")
        print(f"✓ {meta['name']}: estado → [auto] (inferido por Orbit)")
        return 0

    norm = _STATUS_NORM.get(set_status.lower())
    if norm is None:
        print(f"Error: estado '{set_status}' no válido. Opciones: active/activo, paused/pausado, sleeping/durmiendo, [auto]")
        return 1

    _set_estado_in_file(project_file, norm)
    label = _STATUS_LABEL.get(norm, norm)
    print(f"✓ {meta['name']}: estado → {label} (declarado)")
    return 0


def _set_estado_in_file(project_file: Path, value: str) -> None:
    """Replace the Estado line in project.md (stores with emoji)."""
    if value == "[auto]":
        display = "[auto]"
    else:
        norm  = _STATUS_NORM.get(value.lower(), value.lower())
        emoji = _STATUS_EMOJI.get(norm, "")
        label = _STATUS_LABEL.get(norm, value)
        display = f"{emoji} {label}" if emoji else value
    lines = project_file.read_text().splitlines()
    out   = []
    for line in lines:
        if line.strip().startswith("- Estado:"):
            out.append(f"- Estado: {display}")
        else:
            out.append(line)
    project_file.write_text("\n".join(out) + "\n")


# ── project priority ──────────────────────────────────────────────────────────

def run_project_priority(name: str, new_priority: str, reason: str = None) -> int:
    """Change the priority of a project."""
    project_dir = _find_new_project(name)
    if project_dir is None:
        return 1

    prio_key = normalize(new_priority)
    if prio_key not in PRIORITY_MAP:
        print(f"⚠️  Prioridad '{new_priority}' no válida. Opciones: alta, media, baja")
        return 1

    # Ask for reason interactively if alta and not provided
    if prio_key == "alta" and not reason and sys.stdin.isatty():
        try:
            reason = input("Motivo de la prioridad alta (Enter para omitir): ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            reason = ""

    project_file = resolve_file(project_dir, "project")
    from core.undo import save_snapshot
    save_snapshot(project_file)
    prio_emoji = PRIORITY_MAP[prio_key]
    new_value = f"{prio_emoji} {new_priority.capitalize()}"
    if reason:
        new_value += f" — {reason}"

    lines = project_file.read_text().splitlines()
    out = []
    for line in lines:
        if line.strip().startswith("- Prioridad:"):
            out.append(f"- Prioridad: {new_value}")
        else:
            out.append(line)
    project_file.write_text("\n".join(out) + "\n")
    print(f"✓ [{project_dir.name}] Prioridad → {new_value}")
    return 0


# ── project edit ──────────────────────────────────────────────────────────────

def run_project_edit(name: str, editor: str = "") -> int:
    """Open project.md in editor."""
    project_dir = _find_new_project(name)
    if project_dir is None:
        return 1
    open_file(resolve_file(project_dir, "project"), editor)
    return 0


# ── finder ────────────────────────────────────────────────────────────────────

def _strip_type_emoji(name: str) -> str:
    """Strip leading type emoji from a project directory name."""
    for emoji in get_type_emojis():
        if name.startswith(emoji):
            return name[len(emoji):]
    return name


def _find_new_project(name: str) -> Optional[Path]:
    """Find a new-format project directory by partial name match.
    Exact match (case-insensitive, ignoring type emoji) takes priority
    over partial matches."""
    name_low = name.lower()
    candidates = [
        d for d in iter_project_dirs()
        if _is_new_project(d)
    ]
    # Prefer exact match (with or without type emoji)
    exact = [d for d in candidates
             if d.name.lower() == name_low
             or _strip_type_emoji(d.name).lower() == name_low]
    if exact:
        return exact[0]
    # Fall back to partial match
    matches = [d for d in candidates if name_low in d.name.lower()]
    if not matches:
        print(f"Error: proyecto '{name}' no encontrado.")
        return None
    if len(matches) > 1:
        sorted_matches = sorted(matches, key=lambda m: m.name)
        print(f"Múltiples proyectos coinciden con '{name}':")
        for j, m in enumerate(sorted_matches, 1):
            print(f"  {j}. {m.name}")
        if not sys.stdin.isatty():
            return None
        try:
            raw = input("Selecciona (#): ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return None
        if not raw.isdigit() or not (1 <= int(raw) <= len(sorted_matches)):
            print("Selección no válida.")
            return None
        return sorted_matches[int(raw) - 1]
    return matches[0]


# ── project rename ────────────────────────────────────────────────────────────

# Derivados (se regeneran con el nombre nuevo) o git: no se reescriben.
_RENAME_SKIP_DIRS = {".git", ".cache", PANEL_DIRNAME}
# Registro de lo que se tecleó en su día: es historia, no referencias.
_RENAME_SKIP_ROOT_FILES = {"history.md", "cmd.md"}


def _rename_subber(old_dir: str, old_key: str, new_dir: str, new_key: str):
    """``sub(text) → (text, n)``: cambia las referencias exactas al proyecto.

    Solo el nombre con emoji (también percent-encoded) o ``[[nombre]]`` sin
    emoji: la palabra suelta en un texto no es una referencia.
    """
    table = {old_dir: new_dir, quote(old_dir): quote(new_dir), old_key: new_key}
    pattern = re.compile(
        rf"(?:{re.escape(old_dir)}|{re.escape(quote(old_dir))})(?![\w-])"
        rf"|(?<=\[\[){re.escape(old_key)}(?=[\]|#])")
    return lambda text: pattern.subn(lambda m: table[m.group(0)], text)


def _rename_scan(project_dir: Path, old_key: str, new_key: str, sub,
                 cloud_src: Optional[Path]) -> tuple:
    """``(edits, links)`` a aplicar: ``[(fichero, n, texto)]``, ``[(link, destino)]``."""
    from core import config as _config
    home = _config.ORBIT_HOME
    index = project_dir / "project.md"
    edits, links = [], []

    def scan_links(root: Path, names: list) -> None:
        for n in names:
            p = root / n
            if p.is_symlink():
                target, count = sub(os.readlink(p))
                if count:
                    links.append((p, target))

    for root, dirs, files in os.walk(home):
        rootp = Path(root)
        dirs[:] = [d for d in dirs if d not in _RENAME_SKIP_DIRS]
        scan_links(rootp, dirs + files)
        for n in files:
            p = rootp / n
            if (p.is_symlink() or p.suffix not in (".md", ".json")
                    or (rootp == home and n in _RENAME_SKIP_ROOT_FILES)):
                continue
            try:
                text = p.read_bytes().decode("utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            new_text, count = sub(text)
            if p == index:  # cabecera sin emoji
                new_text, n_head = re.subn(
                    rf"^# {re.escape(old_key)}[ \t]*$", f"# {new_key}",
                    new_text, count=1, flags=re.MULTILINE)
                count += n_head
            if count:
                edits.append((p, count, new_text))

    if cloud_src is not None:
        for root, dirs, files in os.walk(cloud_src):
            scan_links(Path(root), dirs + files)
    return edits, links


def _rename_in_families(config: dict, old_key: str, new_key: str) -> list:
    """Cambia el proyecto en ``families.*.projects``; devuelve las familias tocadas."""
    touched = []
    for fam_name, fam in (config.get("families") or {}).items():
        projects = fam.get("projects") if isinstance(fam, dict) else None
        if isinstance(projects, list) and old_key in projects:
            fam["projects"] = [new_key if p == old_key else p for p in projects]
            touched.append(fam_name)
    return touched


def _move_project_dir(src: Path, dst: Path) -> str:
    """``git mv`` si se puede (conserva historial); si no, rename. Devuelve cuál."""
    try:
        done = subprocess.run(["git", "mv", str(src), str(dst)], cwd=src.parent,
                              capture_output=True).returncode == 0
    except OSError:
        done = False
    if done:
        return "git mv"
    src.rename(dst)
    return "mv"


def run_project_rename(name: str, new_name: str, dry_run: bool = False) -> int:
    """Renombra un proyecto y todo lo que depende de su nombre.

    Mueve el directorio y su carpeta en la nube, y actualiza enlaces, wikilinks,
    symlinks, familias, los ``.ics`` y el historial del panel. No hace commit:
    de eso (y de regenerar los derivados) se encarga ``orbit save``.
    """
    from core import config as _config
    from core.config import _load_orbit_json, _save_orbit_json
    from core.deliver import _find_cloud_root, _project_cloud_dir
    from core.log import _LEGACY_SUFFIXES, _legacy_path

    project_dir = _find_new_project(name)
    if project_dir is None:
        return 1

    old_dir = project_dir.name
    old_key = _strip_type_emoji(old_dir)
    emoji = old_dir[:len(old_dir) - len(old_key)]
    new_key = _strip_type_emoji(new_name.strip()).lower()
    new_dir = f"{emoji}{new_key}"

    if not new_key or new_key.startswith(".") or re.search(r"[\s/\\]", new_key):
        print(f"Error: nombre '{new_name}' no válido "
              "(sin espacios ni barras, y sin empezar por punto).")
        return 1
    if new_key == old_key.lower():
        print(f"Error: el proyecto ya se llama '{old_key}'.")
        return 1
    target_dir = project_dir.with_name(new_dir)
    if target_dir.exists():
        print(f"Error: ya existe el proyecto en {target_dir}")
        return 1
    if any(_legacy_path(project_dir, kind).exists() for kind in _LEGACY_SUFFIXES):
        print(f"Error: {old_dir} aún usa ficheros <nombre>-<tipo>.md; "
              "renombrarlo los dejaría sin encontrar. Migra antes a nombres genéricos.")
        return 1

    cloud_src = cloud_dst = None
    ics_moves = []
    cloud_root = _find_cloud_root()
    if cloud_root:
        src = _project_cloud_dir(project_dir, cloud_root)
        dst = _project_cloud_dir(target_dir, cloud_root)
        if src and dst and src.is_dir():
            if dst.exists():
                print(f"Error: ya existe en la nube {dst}")
                return 1
            cloud_src, cloud_dst = src, dst
        ics_dirs = [cloud_root / "calendar" / "projects"]
    else:
        ics_dirs = []
    ics_dirs.append(_config.ORBIT_HOME / ".cache" / "ics" / "projects")
    for d in ics_dirs:
        if (d / f"{old_dir}.ics").exists() and not (d / f"{new_dir}.ics").exists():
            ics_moves.append((d / f"{old_dir}.ics", d / f"{new_dir}.ics"))

    sub = _rename_subber(old_dir, old_key, new_dir, new_key)
    edits, links = _rename_scan(project_dir, old_key, new_key, sub, cloud_src)

    config = _load_orbit_json()
    families = _rename_in_families(config, old_key, new_key)

    history_src = Path.home() / f".orbit_history-{old_key}"
    history_dst = Path.home() / f".orbit_history-{new_key}"
    move_history = history_src.exists() and not history_dst.exists()

    # ── Plan: se enseña siempre, también al aplicar ──
    home = _config.ORBIT_HOME
    print(f"\n{'Plan' if dry_run else 'Renombrando'}: {old_dir} → {new_dir}  "
          f"({project_dir.parent.name})")
    if cloud_src:
        print(f"  ☁️  nube: {cloud_src} → {cloud_dst.name}")
    if edits:
        total = sum(n for _, n, _ in edits)
        print(f"  📝 {total} referencia(s) en {len(edits)} fichero(s):")
        for path, count, _ in edits:
            print(f"       {path.relative_to(home)} ({count})")
    if links:
        print(f"  🔗 {len(links)} symlink(s) reapuntado(s)")
    if families:
        print(f"  👥 familia(s) en orbit.json: {', '.join(families)}")
    if ics_moves:
        print(f"  📅 {len(ics_moves)} .ics renombrado(s) "
              "(si tienes suscrito el del proyecto, suscribe el nuevo)")
    if move_history:
        print(f"  ⌨️  historial del panel: {history_dst.name}")
    similar = [d.name for d in iter_project_dirs()
               if d != project_dir and (new_key in _strip_type_emoji(d.name).lower()
                                        or _strip_type_emoji(d.name).lower() in new_key)]
    if similar:
        print(f"  ⚠️  Nombre parecido a: {', '.join(similar)}. "
              "La búsqueda parcial te pedirá elegir.")

    if dry_run:
        print("\nDry-run: no se ha cambiado nada.\n")
        return 0

    # ── Aplicar: primero lo que puede fallar, con vuelta atrás ──
    def relocate(p: Path) -> Path:
        for src, dst in ((project_dir, target_dir), (cloud_src, cloud_dst)):
            if src is not None and src in p.parents:
                return dst / p.relative_to(src)
        return p

    try:
        if cloud_src:
            shutil.move(str(cloud_src), str(cloud_dst))
    except OSError as e:
        print(f"Error: no se pudo mover la carpeta de la nube ({e}). No se ha cambiado nada.")
        return 1
    try:
        method = _move_project_dir(project_dir, target_dir)
    except OSError as e:
        if cloud_src:
            shutil.move(str(cloud_dst), str(cloud_src))
        print(f"Error: no se pudo mover el proyecto ({e}). No se ha cambiado nada.")
        return 1

    for path, _, text in edits:
        relocate(path).write_bytes(text.encode("utf-8"))
    for link, link_target in links:
        link = relocate(link)
        link.unlink()
        link.symlink_to(link_target)
    if families:  # después de los edits: orbit.json puede estar entre ellos
        config = _load_orbit_json()
        _rename_in_families(config, old_key, new_key)
        _save_orbit_json(config)
    for src, dst in ics_moves:
        src.rename(dst)
    if move_history:
        history_src.rename(history_dst)

    print(f"\n✓ Proyecto renombrado ({method}): {old_dir} → {new_dir}")
    print("  Falta `orbit save`: comprueba, hace commit y regenera los derivados.\n")
    return 0


# ── project link ──────────────────────────────────────────────────────────────

def run_link(name: str, file: str = None, from_project: str = None) -> int:
    """Print and copy to clipboard a markdown link to a project or file within it.

    If from_project is given, the path is relative to that project's notes/ dir
    so that editors (Obsidian, etc.) resolve it correctly.
    """
    import subprocess
    from pathlib import PurePosixPath

    project_dir = _find_new_project(name)
    if project_dir is None:
        return 1

    if file:
        target = project_dir / file
        if not target.exists():
            print(f"Error: no existe {file} en {project_dir.name}")
            return 1
        target_rel = target.relative_to(ORBIT_HOME)
        label = target.stem
    else:
        project_file = find_proyecto_file(project_dir)
        if project_file is None:
            print(f"Error: no se encontró fichero de proyecto en {project_dir.name}")
            return 1
        target_rel = project_file.relative_to(ORBIT_HOME)
        label = project_dir.name

    if from_project:
        from_dir = _find_new_project(from_project)
        if from_dir is None:
            return 1
        # Relative from source project root (highlights, agenda, logbook, etc.)
        from_root = from_dir.relative_to(ORBIT_HOME)
        rel = PurePosixPath(os.path.relpath(target_rel, from_root))
    else:
        rel = target_rel

    link = f"[{label}]({rel})"
    print(link)
    try:
        subprocess.run(["pbcopy"], input=link.encode(), check=True)
        print("  (copiado al portapapeles)")
    except (FileNotFoundError, subprocess.CalledProcessError):
        pass
    return 0


# ── project drop ──────────────────────────────────────────────────────────────

def run_project_drop(name: str, force: bool = False) -> int:
    """Drop a project directory after confirmation (or --force)."""
    project_dir = _find_new_project(name)
    if project_dir is None:
        return 1

    print(f"\nProyecto a eliminar: {project_dir}")
    print("  Esto borrará todos los ficheros del proyecto (logbook, agenda, notas, etc.).")

    if not force:
        if not sys.stdin.isatty():
            print("Error: usa --force para confirmar el borrado en modo no interactivo.")
            return 1
        try:
            ans = input("¿Seguro que quieres eliminar este proyecto? [s/N]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return 1
        if ans not in ("s", "si", "sí", "y", "yes"):
            print("Cancelado.")
            return 0

    from core.undo import save_snapshot
    for f in project_dir.rglob("*.md"):
        save_snapshot(f)
    shutil.rmtree(project_dir)
    print(f"✓ Proyecto eliminado: {project_dir.name}")
    return 0


