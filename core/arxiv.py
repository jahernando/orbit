"""arxiv.py — feed diario de arXiv por proyecto (fetch → bandeja → triaje).

Cuatro ficheros en juego, todos en ``notes/`` del proyecto:

  arxiv-temas.md         config escrita a mano. **Orbit sólo lee.**
  arxiv.md               bandeja de entrada. Orbit inserta por arriba un bloque
                         por barrido, con una casilla `🗂️ día triado`.
  arxiv-curated.md       lo aceptado: artículos marcados de un día triado.
  arxiv-descartados.md   lo demás de un día triado (red de seguridad).

El triaje es **por días** (ADR-063): marcar la casilla del día significa "este
día está mirado"; al procesarlo, los artículos marcados pasan a curados, el
resto a descartados, y el bloque sale de la bandeja.

El barrido corre en la cadena `shell_start` (action ``arxiv_fetch``) y, si se
instala, a las 09:00 de los días laborables vía launchd (``arxiv install``).
En ambos casos: días laborables, una vez al día, y sólo en los proyectos que
tengan fichero de temas. La marca de agua vive en ``ORBIT_HOME/.arxiv-state.json`` y sólo avanza
si la descarga fue bien, de modo que un arXiv caído se reintenta al día
siguiente sin perder artículos.

Filtro en capas: categorías de arXiv → puntuación por términos → autores
vigilados → exclusiones. El hueco para una pasada de LLM está marcado en
``_score_entry``; hoy no se usa (decisión: medir el ruido antes).

Ver ADR-050 y ADR-063.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from core.config import ORBIT_HOME, normalize as _normalize

# ── Constantes ───────────────────────────────────────────────────────────────

TOPICS_FILENAME  = "arxiv-temas.md"
INBOX_FILENAME   = "arxiv.md"
CURATED_FILENAME = "arxiv-curated.md"
DISCARD_FILENAME = "arxiv-descartados.md"
STATE_PATH      = ORBIT_HOME / ".arxiv-state.json"

API_URL     = "https://export.arxiv.org/api/query"
USER_AGENT  = "orbit/arxiv-feed (single-user research digest)"
PAGE_SIZE   = 100          # arXiv recomienda no pasar de 2000 por petición
PAGE_PAUSE  = 3.0          # segundos entre peticiones (política de arXiv)
MAX_PAGES   = 10
HTTP_TIMEOUT = 60          # arXiv tarda hasta 30 s en devolver el propio 429
RETRY_PAUSES = (10, 30)     # espera antes de cada reintento
COOLDOWN_HOURS = 6          # tras un rechazo por ritmo, no volver a intentarlo

MARK_TAG    = "#relevante"
SENTINEL    = "<!-- orbit:arxiv-inbox"
CURATED_SENTINEL = "<!-- orbit:arxiv-curated"
DISCARD_SENTINEL = "<!-- orbit:arxiv-descartados"
DAY_MARK    = "- [ ] 🗂️ día triado"
ITEM_EMOJI  = "📎"

SEEN_CAP    = 3000         # ids recordados por proyecto (FIFO)

DEFAULTS = {
    "tope": 15,            # artículos escritos por barrido
    "umbral": 3,           # puntuación mínima para entrar
    "retroceso": 7,        # días que mira atrás el primer barrido
    "aviso": 100,          # artículos sin triar a partir de los que se avisa
}

_ATOM = "{http://www.w3.org/2005/Atom}"
_ARXV = "{http://arxiv.org/schemas/atom}"


# ── Modelo de configuración ──────────────────────────────────────────────────

@dataclass
class Theme:
    name: str
    tag: str
    terms: list = field(default_factory=list)
    companion: bool = False   # sólo cuenta si además acierta otro tema


@dataclass
class TopicConfig:
    categories: list = field(default_factory=list)
    authors: list = field(default_factory=list)
    themes: list = field(default_factory=list)
    excludes: list = field(default_factory=list)
    settings: dict = field(default_factory=dict)

    def setting(self, key: str) -> int:
        try:
            return int(self.settings.get(key, DEFAULTS[key]))
        except (TypeError, ValueError):
            return DEFAULTS[key]


def _slug_tag(name: str) -> str:
    """`Detectores de Xenón` → `#detectores-de-xenon`."""
    text = _normalize(name)
    text = re.sub(r"[^\w\s-]", "", text)
    return "#" + re.sub(r"[\s_]+", "-", text).strip("-")


def _strip_bullet(line: str) -> str:
    return re.sub(r"^\s*[-*+]\s*", "", line).strip()


def parse_topics(text: str) -> TopicConfig:
    """Parse `arxiv-temas.md` → TopicConfig. Tolerante: ignora lo que no entiende.

    Secciones reconocidas (por el encabezado `##`, sin distinguir acentos):

      ## Categorías        lista separada por comas y/o líneas
      ## Autores           un nombre por línea o por comas
      ## Tema: <nombre> #<etiqueta>   viñetas con los términos
      ## Excluir           viñetas con términos que tumban la entrada
      ## Ajustes           `clave: valor`
    """
    cfg = TopicConfig()
    section = None
    theme: Optional[Theme] = None

    for raw in text.splitlines():
        line = raw.rstrip()
        if line.lstrip().startswith("<!--"):
            continue
        if line.startswith("#") and not line.startswith("#" * 4):
            head = line.lstrip("#").strip()
            head_n = _normalize(head)
            if head_n.startswith("tema:") or head_n.startswith("tema "):
                label = head.split(":", 1)[1].strip() if ":" in head else head[4:].strip()
                companion = False
                for mark in ("+acompaña", "+acompana", "+companion"):
                    if _normalize(mark) in _normalize(label):
                        companion = True
                        label = re.sub(re.escape(mark), "", label,
                                       flags=re.IGNORECASE).strip()
                tag_match = re.search(r"(#[\w\-/]+)\s*$", label)
                if tag_match:
                    tag = tag_match.group(1)
                    label = label[:tag_match.start()].strip()
                else:
                    tag = _slug_tag(label)
                theme = Theme(name=label, tag=tag, companion=companion)
                cfg.themes.append(theme)
                section = "tema"
            elif head_n.startswith("categoria"):
                section, theme = "categorias", None
            elif head_n.startswith("autor"):
                section, theme = "autores", None
            elif head_n.startswith("excluir") or head_n.startswith("exclusion"):
                section, theme = "excluir", None
            elif head_n.startswith("ajuste"):
                section, theme = "ajustes", None
            else:
                section, theme = None, None
            continue

        if not line.strip() or section is None:
            continue

        body = _strip_bullet(line)
        if not body:
            continue

        if section == "categorias":
            cfg.categories.extend(c.strip() for c in body.split(",") if c.strip())
        elif section == "autores":
            cfg.authors.extend(a.strip() for a in body.split(",") if a.strip())
        elif section == "excluir":
            cfg.excludes.append(body)
        elif section == "tema" and theme is not None:
            theme.terms.append(body)
        elif section == "ajustes" and ":" in body:
            key, val = body.split(":", 1)
            cfg.settings[_normalize(key)] = val.strip()

    cfg.themes = [t for t in cfg.themes if t.terms]
    return cfg


def load_topics(project_dir: Path) -> Optional[TopicConfig]:
    """Read the project's topic file, or None if it doesn't exist."""
    path = project_dir / "notes" / TOPICS_FILENAME
    if not path.exists():
        return None
    try:
        return parse_topics(path.read_text())
    except OSError:
        return None


# ── Coincidencia de términos ─────────────────────────────────────────────────

def _term_matches(term: str, raw: str, norm: str) -> bool:
    """¿Aparece *term* en el texto?

    Un término entre comillas es **acrónimo estricto**: se busca sobre el texto
    original, respetando mayúsculas y con límite de palabra. Así `"TPC"` no
    dispara con *tpc* dentro de otra palabra ni con minúsculas sueltas. El
    resto se busca sin acentos ni mayúsculas, también con límite de palabra.
    """
    term = term.strip()
    if len(term) >= 2 and term[0] in "\"'" and term[-1] == term[0]:
        inner = term[1:-1].strip()
        if not inner:
            return False
        return re.search(rf"(?<![\w]){re.escape(inner)}(?![\w])", raw) is not None
    needle = _normalize(term)
    if not needle:
        return False
    return re.search(rf"(?<![\w]){re.escape(needle)}(?![\w])", norm) is not None


def _author_matches(watch: str, authors: list) -> bool:
    needle = _normalize(watch)
    return any(needle in _normalize(a) for a in authors)


TITLE_WEIGHT = 2       # un acierto en el título pesa el doble que en el resumen
ABSTRACT_WEIGHT = 1
AUTHOR_WEIGHT = 5


def _score_entry(entry: dict, cfg: TopicConfig) -> dict:
    """Puntúa una entrada. Devuelve {'score', 'tags', 'matched'} (score 0 = fuera).

    Un término acertado en el **título** vale el doble que en el resumen: es lo
    que separa un artículo *sobre* el tema de otro que lo menciona de pasada.
    Sin ese peso, cualquier artículo de astrofísica que cite "deep learning" en
    el resumen adelanta a un artículo de doble beta.

    Enganche para el LLM: aquí es donde entraría una segunda pasada que
    reordene y explique. Hoy la explicación es la lista de términos acertados,
    que sale gratis y es auditable.
    """
    raw_title = entry["title"]
    norm_title = _normalize(raw_title)
    raw  = f"{raw_title}\n{entry['summary']}"
    norm = _normalize(raw)

    for bad in cfg.excludes:
        if _term_matches(bad, raw, norm):
            return {"score": 0, "tags": [], "matched": [], "excluded": bad}

    per_theme = []
    for theme in cfg.themes:
        hits = [t for t in theme.terms if _term_matches(t, raw, norm)]
        if hits:
            per_theme.append((theme, hits))

    # Un tema acompañante (p. ej. "IA") describe el *método*, no el campo: sin
    # ningún tema propio acertado, el artículo es de otra disciplina y se cae.
    if not any(not th.companion for th, _ in per_theme):
        per_theme = []

    tags, matched, score = [], [], 0
    for theme, hits in per_theme:
        tags.append(theme.tag)
        matched.extend(hits)
        for hit in hits:
            score += (TITLE_WEIGHT
                      if _term_matches(hit, raw_title, norm_title)
                      else ABSTRACT_WEIGHT)

    hit_authors = [a for a in cfg.authors if _author_matches(a, entry["authors"])]
    if hit_authors:
        tags.append("#autor-vigilado")
        matched.extend(hit_authors)
        score += AUTHOR_WEIGHT * len(hit_authors)

    return {"score": score, "tags": tags, "matched": matched, "excluded": None}


# ── Descarga ─────────────────────────────────────────────────────────────────

def _build_query(categories: list, since: datetime, until: datetime) -> str:
    cats = " OR ".join(f"cat:{c}" for c in categories) or "cat:hep-ex"
    window = (f"submittedDate:[{since.strftime('%Y%m%d%H%M')}"
              f" TO {until.strftime('%Y%m%d%H%M')}]")
    return f"({cats}) AND {window}"


def _parse_feed(xml_text: str) -> list:
    """Atom → lista de dicts. Devuelve [] si el XML viene roto."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []

    out = []
    for node in root.findall(f"{_ATOM}entry"):
        raw_id = (node.findtext(f"{_ATOM}id") or "").strip()
        if not raw_id:
            continue
        base_id = re.sub(r"v\d+$", "", raw_id.rsplit("/", 1)[-1])
        title   = " ".join((node.findtext(f"{_ATOM}title") or "").split())
        summary = " ".join((node.findtext(f"{_ATOM}summary") or "").split())
        authors = [(a.findtext(f"{_ATOM}name") or "").strip()
                   for a in node.findall(f"{_ATOM}author")]
        cats    = [c.get("term", "") for c in node.findall(f"{_ATOM}category")]
        prim    = node.find(f"{_ARXV}primary_category")
        primary = prim.get("term", "") if prim is not None else (cats[0] if cats else "")
        pdf = ""
        for link in node.findall(f"{_ATOM}link"):
            if link.get("title") == "pdf":
                pdf = link.get("href", "")
        published = (node.findtext(f"{_ATOM}published") or "")[:10]

        out.append({
            "id": base_id,
            "title": title,
            "summary": summary,
            "authors": [a for a in authors if a],
            "categories": [c for c in cats if c],
            "primary": primary,
            "published": published,
            "abs": f"https://arxiv.org/abs/{base_id}",
            "pdf": pdf or f"https://arxiv.org/pdf/{base_id}",
        })
    return out


def _read_url(url: str, timeout: int) -> str:
    """GET con reintento ante 429/503.

    arXiv limita el ritmo y responde 429 cuando se le pide demasiado seguido.
    No es un fallo del que haya que rendirse: se espera y se reintenta, igual
    que ante un corte de red o una espera agotada. Bajo penalización tarda
    hasta 30 s en contestar el propio 429, de ahí que el timeout sea holgado:
    con uno corto, un rechazo por ritmo se disfrazaba de caída.

    El resto de errores HTTP suben tal cual, que sí son problema nuestro: una
    query mal formada da 400 y reintentarla es perder el tiempo.
    """
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last: Optional[Exception] = None
    for pause in (0,) + RETRY_PAUSES:
        if pause:
            time.sleep(pause)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 503):
                raise
            last = exc
            hinted = exc.headers.get("Retry-After") if exc.headers else None
            if hinted and str(hinted).strip().isdigit():
                # arXiv dice cuánto esperar: hacerle caso y no insistir antes.
                raise
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc                            # corte de red o espera agotada
    raise last                                    # type: ignore[misc]


def fetch_entries(categories: list, since: datetime, until: datetime, *,
                  timeout: int = HTTP_TIMEOUT, max_pages: int = MAX_PAGES,
                  truncated: Optional[list] = None) -> list:
    """Pide a la API de arXiv los artículos del rango. Lanza OSError si falla.

    Trae como mucho ``max_pages`` × ``PAGE_SIZE`` artículos, los más recientes
    primero. Si el rango contiene más, los viejos se quedan fuera; ``truncated``
    (una lista que el llamante pasa) recibe un True para que pueda decirlo en
    vez de callárselo.
    """
    entries, start = [], 0
    for page_no in range(max_pages):
        params = {
            "search_query": _build_query(categories, since, until),
            "start": start,
            "max_results": PAGE_SIZE,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        }
        page = _parse_feed(
            _read_url(f"{API_URL}?{urllib.parse.urlencode(params)}", timeout))
        entries.extend(page)
        if len(page) < PAGE_SIZE:
            break
        if page_no == max_pages - 1 and truncated is not None:
            truncated.append(True)
        start += PAGE_SIZE
        time.sleep(PAGE_PAUSE)
    return entries


# ── Estado ───────────────────────────────────────────────────────────────────

def _load_state() -> dict:
    if not STATE_PATH.exists():
        return {"projects": {}}
    try:
        data = json.loads(STATE_PATH.read_text())
        data.setdefault("projects", {})
        return data
    except (json.JSONDecodeError, OSError):
        return {"projects": {}}


def _save_state(state: dict) -> None:
    try:
        STATE_PATH.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _project_state(state: dict, key: str) -> dict:
    return state["projects"].setdefault(
        key, {"last_run": None, "watermark": None, "seen": [], "cooldown_until": None})


def _in_cooldown(st: dict) -> Optional[str]:
    """Devuelve la hora hasta la que hay que esperar, o None si se puede pedir.

    arXiv bloquea por dirección IP cuando se le insiste, y el bloqueo dura
    horas: responde 429 al instante, sin llegar a mirar la query. Reintentar
    dentro de ese plazo no sólo es inútil, sino que lo alimenta. Por eso el
    rechazo por ritmo se recuerda entre ejecuciones, no sólo dentro de una.
    """
    mark = st.get("cooldown_until")
    if not mark:
        return None
    try:
        until = datetime.fromisoformat(mark)
    except ValueError:
        return None
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    return mark if datetime.now(timezone.utc) < until else None


# ── Bandeja ──────────────────────────────────────────────────────────────────

_INBOX_HOWTO = (
    "*Triaje por días: marca los artículos que quieras conservar y luego la "
    "casilla `🗂️ día triado` del bloque. Al procesarse (barrido de las 09:00, "
    "arranque de orbit o `arxiv triage`) lo marcado pasa a "
    f"[{CURATED_FILENAME}](./{CURATED_FILENAME}), el resto a "
    f"[{DISCARD_FILENAME}](./{DISCARD_FILENAME}), y el día sale de aquí.*")

# Instrucciones de la bandeja anteriores a ADR-063: se sustituyen al migrar.
_OLD_HOWTO_PREFIX = "*Marca la casilla de lo que quieras conservar y ejecuta"


def _inbox_header(project_name: str) -> str:
    return (
        f"# arXiv — {project_name}\n"
        f"\n"
        f"*Bandeja de entrada. Lo más reciente arriba.*\n"
        f"*Temas y palabras clave: [{TOPICS_FILENAME}](./{TOPICS_FILENAME}) "
        f"— ese fichero lo escribes tú, orbit sólo lo lee.*\n"
        f"{_INBOX_HOWTO}\n"
        f"\n"
        f"{SENTINEL} — orbit inserta las entradas nuevas justo debajo. "
        f"No borres esta línea. -->\n"
    )


def item_header(entry: dict, scored: dict) -> str:
    """`- [ ] 📎 [título](url) #tema` — la casilla es la marca de relevancia."""
    tags = " ".join(scored["tags"])
    return f"- [ ] {ITEM_EMOJI} [{entry['title']}]({entry['abs']}) {tags}".rstrip()


def render_entry(entry: dict, scored: dict) -> str:
    """Una entrada de la bandeja: cabecera de item + dos líneas de contexto."""
    tags = " ".join(scored["tags"])
    authors = entry["authors"]
    who = ", ".join(authors[:3])
    if len(authors) > 3:
        who += f" +{len(authors) - 3}"
    lines = [item_header(entry, scored)]
    lines.append(f"  - {entry['id']} · {entry['primary']} · {entry['published']} · {who}")
    if scored["matched"]:
        seen, uniq = set(), []
        for m in scored["matched"]:
            if m not in seen:
                seen.add(m)
                uniq.append(m)
        lines.append("  - coincide: " + ", ".join(uniq[:6]))
    return "\n".join(lines)


def render_block(entries: list, day: str, total_seen: int, dropped: int,
                 window: str = "") -> str:
    """Bloque de un barrido: encabezado + entradas.

    El encabezado lleva la fecha del barrido **y la ventana que cubre**. Sin la
    ventana, recuperar tramos viejos deja varios bloques con la misma fecha de
    hoy y sin forma de saber a qué semana corresponde cada uno.
    """
    n = len(entries)
    head = f"## {day}"
    if window:
        head += f" · {window}"
    head += f" · {n} artículo{'s' if n != 1 else ''}"
    if dropped:
        head += f" · {dropped} más por debajo del tope"
    head += f" · {total_seen} revisados"
    return head + "\n\n" + DAY_MARK + "\n" + "\n".join(entries) + "\n"


def _curated_header(project_name: str) -> str:
    return (
        f"# arXiv curado — {project_name}\n"
        f"\n"
        f"*Artículos aceptados en el triaje de [{INBOX_FILENAME}](./{INBOX_FILENAME}), "
        f"agrupados por el día de la bandeja. Lo más reciente arriba. "
        f"Este fichero es tuyo: orbit sólo añade.*\n"
        f"\n"
        f"{CURATED_SENTINEL} — orbit inserta los días triados justo debajo. "
        f"No borres esta línea. -->\n"
    )


def _discard_header(project_name: str) -> str:
    return (
        f"# arXiv descartados — {project_name}\n"
        f"\n"
        f"*Lo no marcado de cada día triado en [{INBOX_FILENAME}](./{INBOX_FILENAME}). "
        f"Red de seguridad: si descartaste algo por error, cópialo a "
        f"[{CURATED_FILENAME}](./{CURATED_FILENAME}). Se puede vaciar cuando quieras.*\n"
        f"\n"
        f"{DISCARD_SENTINEL} — orbit inserta los días triados justo debajo. "
        f"No borres esta línea. -->\n"
    )


def prepend_block(inbox_path: Path, project_name: str, block: str, *,
                  sentinel: str = SENTINEL, header=None) -> None:
    """Inserta *block* justo debajo del centinela, creando el fichero si falta.

    Sirve para los tres ficheros que orbit escribe (bandeja, curados,
    descartados): cada uno con su centinela y su cabecera.
    """
    if not inbox_path.exists():
        inbox_path.parent.mkdir(parents=True, exist_ok=True)
        inbox_path.write_text((header or _inbox_header)(project_name))

    text  = inbox_path.read_text()
    lines = text.splitlines()
    idx = next((i for i, l in enumerate(lines) if sentinel in l), None)
    if idx is None:
        # Sin centinela (el usuario lo borró): añadimos al principio del cuerpo.
        inbox_path.write_text(block + "\n" + text)
        return
    head = lines[: idx + 1]
    tail = lines[idx + 1:]
    while tail and not tail[0].strip():
        tail.pop(0)
    new = head + ["", block.rstrip(), ""] + tail
    inbox_path.write_text("\n".join(new).rstrip() + "\n")


# ── Plantilla de temas ───────────────────────────────────────────────────────

_TOPICS_TEMPLATE = """\
# Temas arXiv — {project}

<!-- Este fichero lo escribes tú. Orbit sólo lo lee.
     Términos entre comillas = acrónimo estricto (mayúsculas exactas).
     Un acierto en el título vale el doble que en el resumen.
     `+acompaña` en la cabecera de un tema = sólo cuenta si además acierta
     otro tema propio (así "deep learning" no trae papers de otro campo). -->

## Categorías
hep-ex, hep-ph, astro-ph.CO, astro-ph.HE, astro-ph.IM
physics.ins-det, physics.data-an

## Autores vigilados

## Tema: neutrinos #neutrinos
- neutrino
- neutrinoless double beta
- double beta decay
- neutrino oscillation
- sterile neutrino

## Tema: Higgs #higgs
- higgs boson
- electroweak symmetry breaking

## Tema: materia oscura #dark-matter
- dark matter
- WIMP
- axion
- direct detection

## Tema: detectores #detectores
- time projection chamber
- "TPC"
- liquid xenon
- gaseous xenon
- liquid argon
- dual-phase
- electroluminescence

## Tema: reconstrucción e identificación #reconstruccion
- event reconstruction
- particle identification
- track reconstruction
- calorimeter reconstruction
- vertex reconstruction
- topological signature

## Tema: estadística #estadistica
- statistical method
- likelihood
- bayesian
- confidence interval
- unfolding
- systematic uncertainty

## Tema: redes neuronales e IA #ia +acompaña
- machine learning
- deep learning
- neural network
- graph neural network
- transformer
- generative model
- normalizing flow

## Excluir
- string landscape
- swampland

## Ajustes
tope: 15
umbral: 3
retroceso: 7
"""


def _resolve_project(project: str) -> Optional[Path]:
    from core.project import _find_new_project
    return _find_new_project(project)


def _hl_linked(project_dir: Path, filename: str) -> bool:
    """¿Hay ya una referencia a `notes/<filename>` en highlights.md?"""
    from core.log import resolve_file
    hl = resolve_file(project_dir, "highlights")
    if not hl.exists():
        return False
    return f"./notes/{filename}" in hl.read_text()


def _inbox_linked(project_dir: Path) -> bool:
    """¿Hay ya una referencia a la bandeja en highlights.md?"""
    return _hl_linked(project_dir, INBOX_FILENAME)


def run_init(project: str) -> int:
    """Create `notes/arxiv-temas.md` + the inbox, and link the inbox from highlights."""
    project_dir = _resolve_project(project)
    if project_dir is None:
        return 1

    notes_dir = project_dir / "notes"
    notes_dir.mkdir(parents=True, exist_ok=True)
    topics = notes_dir / TOPICS_FILENAME
    inbox  = notes_dir / INBOX_FILENAME

    if topics.exists():
        print(f"⚠️  Ya existe {topics.relative_to(project_dir)} — no lo toco.")
    else:
        topics.write_text(_TOPICS_TEMPLATE.format(project=project_dir.name))
        print(f"✓ [{project_dir.name}] temas creados: notes/{TOPICS_FILENAME}")

    if inbox.exists():
        print(f"⚠️  Ya existe {inbox.relative_to(project_dir)} — no lo toco.")
    else:
        inbox.write_text(_inbox_header(project_dir.name))
        print(f"✓ [{project_dir.name}] bandeja creada: notes/{INBOX_FILENAME}")

    # El enlace en highlights se añade una sola vez en la vida del proyecto:
    # `init` sobre una bandeja borrada a mano no debe duplicar la referencia.
    if not _inbox_linked(project_dir):
        from core.highlights import run_hl_add
        run_hl_add(project_dir.name, "Feed de arXiv", "refs",
                   link=f"./notes/{INBOX_FILENAME}")

    print()
    print(f"   Edita notes/{TOPICS_FILENAME} y lanza `arxiv fetch {project_dir.name}`.")
    return 0


# ── Barrido ──────────────────────────────────────────────────────────────────

def _parse_day(arg: Optional[str]) -> Optional[datetime]:
    """`2026-08-01`, `today`, `-7d`… → datetime en UTC, o None."""
    if not arg:
        return None
    from core.dateparse import parse_date
    resolved = parse_date(arg)
    if not resolved:
        return None
    return datetime.fromisoformat(resolved).replace(tzinfo=timezone.utc)


def _since_from(state_p: dict, cfg: TopicConfig, since_arg: Optional[str]) -> datetime:
    if since_arg:
        parsed = _parse_day(since_arg)
        if parsed:
            return parsed
    mark = state_p.get("watermark")
    if mark:
        try:
            parsed = datetime.fromisoformat(mark)
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return datetime.now(timezone.utc) - timedelta(days=cfg.setting("retroceso"))


def fetch_for_project(project_dir: Path, *, since_arg: Optional[str] = None,
                      until_arg: Optional[str] = None,
                      max_n: Optional[int] = None, dry_run: bool = False,
                      quiet: bool = False, force: bool = False) -> dict:
    """Un barrido sobre un proyecto ya resuelto. Devuelve un resumen.

    Claves del resumen: ``ok``, ``written``, ``scanned``, ``dropped``, ``msg``.
    No lanza: los fallos de red vuelven como ``ok=False`` y dejan la marca de
    agua intacta para reintentar mañana.
    """
    cfg = load_topics(project_dir)
    if cfg is None:
        return {"ok": False, "written": 0, "scanned": 0, "dropped": 0,
                "msg": f"sin notes/{TOPICS_FILENAME}"}

    state   = _load_state()
    st      = _project_state(state, project_dir.name)

    waiting = None if force else _in_cooldown(st)
    if waiting:
        local = datetime.fromisoformat(waiting).astimezone()
        return {"ok": False, "written": 0, "scanned": 0, "dropped": 0,
                "cooldown": True,
                "msg": f"arXiv nos bloqueó por ritmo; en espera hasta "
                       f"{local:%H:%M} ({local:%d-%m}). `--force` lo ignora"}

    since   = _since_from(st, cfg, since_arg)
    until   = _parse_day(until_arg) or datetime.now(timezone.utc)
    seen    = set(st.get("seen", []))

    trunc: list = []
    try:
        raw = fetch_entries(cfg.categories, since, until, truncated=trunc)
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            until = datetime.now(timezone.utc) + timedelta(hours=COOLDOWN_HOURS)
            hinted = exc.headers.get("Retry-After") if exc.headers else None
            if hinted and str(hinted).strip().isdigit():
                until = datetime.now(timezone.utc) + timedelta(seconds=int(hinted))
            st["cooldown_until"] = until.isoformat(timespec="minutes")
            _save_state(state)
            local = until.astimezone()
            return {"ok": False, "written": 0, "scanned": 0, "dropped": 0,
                    "cooldown": True,
                    "msg": f"arXiv limita el ritmo (429): en espera hasta "
                           f"{local:%H:%M} ({local:%d-%m})"}
        return {"ok": False, "written": 0, "scanned": 0, "dropped": 0,
                "msg": f"arXiv responde {exc.code}"}
    except Exception as exc:                       # red, DNS, timeout
        return {"ok": False, "written": 0, "scanned": 0, "dropped": 0,
                "msg": f"arXiv no responde ({type(exc).__name__})"}

    since_day = since.date().isoformat()
    candidates = []
    for entry in raw:
        if entry["id"] in seen:
            continue
        if entry["published"] and entry["published"] < since_day:
            continue                                # reemplazo de un v1 antiguo
        scored = _score_entry(entry, cfg)
        if scored["score"] >= cfg.setting("umbral"):
            candidates.append((entry, scored))

    candidates.sort(key=lambda p: (p[1]["score"], p[0]["published"]), reverse=True)

    tope    = max_n if max_n is not None else cfg.setting("tope")
    chosen  = candidates[:tope]
    dropped = len(candidates) - len(chosen)

    if not dry_run:
        if chosen:
            window = f"{since:%d-%m} → {until:%d-%m}"
            block = render_block([render_entry(e, s) for e, s in chosen],
                                 date.today().isoformat(), len(raw), dropped,
                                 window=window)
            prepend_block(project_dir / "notes" / INBOX_FILENAME,
                          project_dir.name, block)
        st["seen"] = (st.get("seen", []) + [e["id"] for e, _ in candidates])[-SEEN_CAP:]
        # La marca de agua sólo avanza. Recuperar un tramo viejo con --until no
        # debe hacerla retroceder: el barrido de mañana volvería a mirar semanas
        # ya vistas y el día pendiente se quedaría sin cubrir.
        mark = until.strftime("%Y-%m-%dT%H:%M")
        st["watermark"] = max(mark, st.get("watermark") or "")
        st["last_run"] = date.today().isoformat()
        _save_state(state)

    if not quiet:
        for entry, scored in chosen:
            print("  " + item_header(entry, scored).split("] ", 1)[-1])

    return {"ok": True, "written": len(chosen), "scanned": len(raw),
            "dropped": dropped, "truncated": bool(trunc),
            "msg": f"{len(chosen)} nuevos de {len(raw)} revisados"}


def run_fetch(project: Optional[str] = None, *, since: Optional[str] = None,
              until: Optional[str] = None,
              max_n: Optional[int] = None, dry_run: bool = False,
              force: bool = False) -> int:
    """Barrido manual. Sin proyecto, barre todos los que tengan fichero de temas."""
    if project is None:
        targets = feed_projects()
        if not targets:
            print(f"Ningún proyecto tiene notes/{TOPICS_FILENAME}.")
            print("  Créalo con: arxiv init <proyecto>")
            return 1
        rc = 0
        for d in targets:
            rc |= _fetch_one(d, since=since, until=until, max_n=max_n,
                             dry_run=dry_run, force=force)
        return rc

    project_dir = _resolve_project(project)
    if project_dir is None:
        return 1

    if load_topics(project_dir) is None:
        print(f"Error: [{project_dir.name}] no tiene notes/{TOPICS_FILENAME}.")
        print(f"  Créalo con: arxiv init {project_dir.name}")
        return 1

    return _fetch_one(project_dir, since=since, until=until, max_n=max_n,
                      dry_run=dry_run, force=force)


def _fetch_one(project_dir: Path, *, since: Optional[str] = None,
               until: Optional[str] = None,
               max_n: Optional[int] = None, dry_run: bool = False,
               force: bool = False) -> int:
    res = fetch_for_project(project_dir, since_arg=since, until_arg=until,
                            max_n=max_n, dry_run=dry_run, force=force)
    if not res["ok"]:
        print(f"⚠️  [{project_dir.name}] {res['msg']} — la marca de agua no avanza.")
        return 1

    tail = f" · {res['dropped']} por debajo del tope" if res["dropped"] else ""
    prefix = "(simulación) " if dry_run else ""
    print(f"✓ {prefix}[{project_dir.name}] {res['written']} en la bandeja, "
          f"{res['scanned']} revisados{tail}")
    if res.get("truncated"):
        print(f"   ⚠️  La ventana daba para más de {MAX_PAGES * PAGE_SIZE} "
              f"artículos: sólo se han mirado los más recientes.")
        print("   Repítela por tramos con --since y --until (una o dos semanas).")
    if res["written"] and not dry_run:
        print(f"   notes/{INBOX_FILENAME} — marca lo que valga y la casilla `🗂️ día triado`")
    return 0


# ── Triaje ───────────────────────────────────────────────────────────────────

_ITEM_RE = re.compile(
    rf"^-\s+(?:\[(?P<check>.)\]\s+)?{re.escape(ITEM_EMOJI)}\s+"
    rf"\[(?P<title>.+?)\]\((?P<url>[^)]+)\)(?P<rest>.*)$")


@dataclass
class InboxItem:
    title: str
    url: str
    tags: list
    marked: bool
    start: int          # índice de la línea de cabecera
    end: int            # índice de la última línea del item (inclusive)


def parse_inbox(lines: list) -> list:
    """Localiza los items de la bandeja y si llevan la marca de relevancia."""
    items = []
    for i, line in enumerate(lines):
        m = _ITEM_RE.match(line)
        if not m:
            continue
        j = i + 1
        while j < len(lines) and (lines[j].startswith("  ") or not lines[j].strip()):
            if not lines[j].strip():
                # Una línea en blanco sólo pertenece al item si hay más cuerpo debajo.
                k = j
                while k < len(lines) and not lines[k].strip():
                    k += 1
                if k >= len(lines) or not lines[k].startswith("  "):
                    break
                j = k
                continue
            j += 1
        rest = m.group("rest")
        tags = re.findall(r"(#[\w\-/áéíóúñÁÉÍÓÚÑ]+)", rest)
        items.append(InboxItem(
            title=m.group("title").strip(),
            url=m.group("url").strip(),
            tags=[t for t in tags if _normalize(t) != _normalize(MARK_TAG)],
            marked=((m.group("check") or " ").strip().lower() not in ("", "-")
                    or any(_normalize(t) == _normalize(MARK_TAG) for t in tags)),
            start=i, end=j - 1,
        ))
    return items


# ── Triaje por días (ADR-063) ────────────────────────────────────────────────

_DAY_MARK_RE = re.compile(r"^-\s+\[(?P<check>.)\]\s+🗂️?\s*(?:día\s+)?triado", re.IGNORECASE)


@dataclass
class DayBlock:
    head: str           # la línea `## …` tal cual
    start: int          # índice de la cabecera
    end: int            # índice de la última línea del bloque (inclusive)
    triaged: bool
    has_mark: bool      # ¿lleva ya la casilla del día?
    items: list         # InboxItem con índices absolutos


def _is_checked(check: Optional[str]) -> bool:
    return (check or " ").strip().lower() not in ("", "-")


def parse_blocks(lines: list) -> list:
    """Los bloques de día de la bandeja: desde cada `## ` hasta el siguiente."""
    heads = [i for i, l in enumerate(lines) if l.startswith("## ")]
    blocks = []
    for n, start in enumerate(heads):
        end = (heads[n + 1] if n + 1 < len(heads) else len(lines)) - 1
        while end > start and not lines[end].strip():
            end -= 1
        body = lines[start + 1:end + 1]
        mark = next((m for m in (_DAY_MARK_RE.match(l) for l in body) if m), None)
        items = parse_inbox(body)
        for it in items:
            it.start += start + 1
            it.end += start + 1
        blocks.append(DayBlock(head=lines[start], start=start, end=end,
                               triaged=bool(mark) and _is_checked(mark.group("check")),
                               has_mark=bool(mark), items=items))
    return blocks


def _item_lines(lines: list, it: InboxItem) -> list:
    """Las líneas de un item, sin blancos de cola."""
    out = lines[it.start:it.end + 1]
    while out and not out[-1].strip():
        out.pop()
    return out


def _curated_item(lines: list, it: InboxItem) -> list:
    """Item aceptado: sin casilla ni `#relevante` ni la fecha de Obsidian Tasks."""
    tags = " ".join(it.tags)
    head = f"- {ITEM_EMOJI} [{it.title}]({it.url}) {tags}".rstrip()
    return [head] + _item_lines(lines, it)[1:]


def _discard_item(it: InboxItem) -> str:
    tags = " ".join(it.tags)
    return f"- [{it.title}]({it.url}) {tags}".rstrip()


def migrate_inbox(inbox: Path) -> int:
    """Pone la casilla del día a los bloques que no la tienen. Idempotente.

    También sustituye las instrucciones de la cabecera anteriores a ADR-063.
    Devuelve cuántos bloques ha tocado.
    """
    if not inbox.exists():
        return 0
    lines = inbox.read_text().splitlines()
    touched = 0
    header_fixed = False
    for i, l in enumerate(lines):
        if l.startswith(_OLD_HOWTO_PREFIX):
            lines[i] = _INBOX_HOWTO
            header_fixed = True
            break
    for blk in reversed(parse_blocks(lines)):
        if blk.has_mark:
            continue
        # Debajo de la cabecera, saltando el blanco que la separa del primer item.
        at = blk.start + 1
        if at < len(lines) and not lines[at].strip():
            at += 1
        lines.insert(at, DAY_MARK)
        touched += 1
    if touched or header_fixed:
        inbox.write_text("\n".join(lines).rstrip() + "\n")
    return touched


def process_triaged(project_dir: Path) -> dict:
    """Saca de la bandeja los días con la casilla marcada.

    Orden de escritura: primero curados y descartados, después la bandeja. Si
    algo falla a mitad, como mucho queda un día duplicado, nunca uno perdido.
    """
    inbox = project_dir / "notes" / INBOX_FILENAME
    res = {"days": 0, "kept": 0, "dropped": 0}
    if not inbox.exists():
        return res
    migrate_inbox(inbox)
    lines = inbox.read_text().splitlines()
    done = [b for b in parse_blocks(lines) if b.triaged]
    if not done:
        return res

    curated_parts, discard_parts = [], []
    for blk in done:
        kept    = [it for it in blk.items if it.marked]
        dropped = [it for it in blk.items if not it.marked]
        if kept:
            body = []
            for it in kept:
                body.extend(_curated_item(lines, it))
            curated_parts.append(blk.head + "\n\n" + "\n".join(body))
        if dropped:
            discard_parts.append(blk.head + "\n\n"
                                 + "\n".join(_discard_item(it) for it in dropped))
        res["kept"] += len(kept)
        res["dropped"] += len(dropped)
    res["days"] = len(done)

    notes = project_dir / "notes"
    if curated_parts:
        curated = notes / CURATED_FILENAME
        first_time = not curated.exists()
        prepend_block(curated, project_dir.name, "\n\n".join(curated_parts) + "\n",
                      sentinel=CURATED_SENTINEL, header=_curated_header)
        if first_time and not _hl_linked(project_dir, CURATED_FILENAME):
            from core.highlights import run_hl_add
            run_hl_add(project_dir.name, "arXiv curado", "refs",
                       link=f"./notes/{CURATED_FILENAME}")
    if discard_parts:
        prepend_block(notes / DISCARD_FILENAME, project_dir.name,
                      "\n\n".join(discard_parts) + "\n",
                      sentinel=DISCARD_SENTINEL, header=_discard_header)

    doomed = set()
    for blk in done:
        doomed.update(range(blk.start, blk.end + 1))
    kept_lines = [l for i, l in enumerate(lines) if i not in doomed]
    # Colapsa los blancos dobles que deja un bloque arrancado.
    out = []
    for l in kept_lines:
        if not l.strip() and out and not out[-1].strip():
            continue
        out.append(l)
    inbox.write_text("\n".join(out).rstrip() + "\n")
    return res


def pending_stats(project_dir: Path) -> dict:
    """Artículos y días sin triar en la bandeja."""
    inbox = project_dir / "notes" / INBOX_FILENAME
    if not inbox.exists():
        return {"articles": 0, "days": 0}
    blocks = [b for b in parse_blocks(inbox.read_text().splitlines()) if not b.triaged]
    return {"articles": sum(len(b.items) for b in blocks),
            "days": sum(1 for b in blocks if b.items)}


def pending_warning(project_dir: Path) -> Optional[str]:
    """Texto del aviso si los artículos sin triar llegan al umbral `aviso`."""
    cfg = load_topics(project_dir)
    limit = cfg.setting("aviso") if cfg else DEFAULTS["aviso"]
    st = pending_stats(project_dir)
    if limit <= 0 or st["articles"] < limit:
        return None
    return (f"arXiv [{project_dir.name}]: {st['articles']} artículos sin triar "
            f"en {st['days']} día{'s' if st['days'] != 1 else ''} "
            f"(aviso desde {limit})")


def _report_triage(project_dir: Path, res: dict) -> None:
    if not res["days"]:
        return
    print(f"✓ [{project_dir.name}] {res['days']} día{'s' if res['days'] != 1 else ''} "
          f"triado{'s' if res['days'] != 1 else ''}: "
          f"{res['kept']} a notes/{CURATED_FILENAME}, "
          f"{res['dropped']} a notes/{DISCARD_FILENAME}")


def run_triage(project: Optional[str] = None) -> int:
    """Procesa ya los días marcados como triados (sin esperar al barrido)."""
    if project is None:
        targets = feed_projects()
        if not targets:
            print(f"Ningún proyecto tiene notes/{TOPICS_FILENAME}.")
            return 1
    else:
        project_dir = _resolve_project(project)
        if project_dir is None:
            return 1
        targets = [project_dir]

    for project_dir in targets:
        inbox = project_dir / "notes" / INBOX_FILENAME
        if not inbox.exists():
            print(f"Error: [{project_dir.name}] no tiene notes/{INBOX_FILENAME}.")
            return 1
        res = process_triaged(project_dir)
        if not res["days"]:
            print(f"[{project_dir.name}] ningún día con la casilla `🗂️ día triado` marcada.")
        _report_triage(project_dir, res)
        st = pending_stats(project_dir)
        if st["articles"]:
            print(f"   Quedan {st['articles']} sin triar en {st['days']} "
                  f"día{'s' if st['days'] != 1 else ''}.")
    return 0


# ── Hook action (cadena `shell_start`) ───────────────────────────────────────

def feed_projects() -> list:
    """Proyectos del workspace con fichero de temas."""
    from core.project import iter_project_dirs, _is_new_project
    out = []
    for d in iter_project_dirs():
        if _is_new_project(d) and (d / "notes" / TOPICS_FILENAME).exists():
            out.append(d)
    return out


def daily_sweep(projects: Optional[list] = None) -> dict:
    """Lo que hace el barrido diario, venga del arranque o de launchd.

    1. Procesa los días triados (siempre, también en fin de semana: es una
       decisión que el usuario ya tomó y no depende de arXiv).
    2. Barre arXiv los días laborables, una vez al día por proyecto.
    3. Calcula el aviso de artículos sin triar.

    Nunca lanza. Devuelve ``ok``, ``msg``, ``lines`` (informe para el usuario),
    ``warnings``, ``written`` y ``skipped``.
    """
    out = {"ok": True, "msg": "", "lines": [], "warnings": [], "written": 0}
    try:
        projects = feed_projects() if projects is None else projects
    except Exception as exc:
        return {**out, "ok": False, "msg": f"{type(exc).__name__}: {exc}"}
    if not projects:
        return {**out, "msg": "sin proyectos con feed", "skipped": True}

    failed = []
    for project_dir in projects:
        try:
            res = process_triaged(project_dir)
        except Exception as exc:
            failed.append(f"{project_dir.name}: triaje {type(exc).__name__}")
            continue
        if res["days"]:
            out["lines"].append(
                f"🗂️ [{project_dir.name}] {res['days']} día{'s' if res['days'] != 1 else ''} "
                f"triado{'s' if res['days'] != 1 else ''}: {res['kept']} curado"
                f"{'s' if res['kept'] != 1 else ''}, {res['dropped']} descartado"
                f"{'s' if res['dropped'] != 1 else ''}")

    today = date.today()
    if today.weekday() >= 5:
        out["msg"] = "fin de semana"
    else:
        state = _load_state()
        pending = [d for d in projects
                   if _project_state(state, d.name).get("last_run") != today.isoformat()]
        if not pending:
            out["msg"] = "ya barrido hoy"
        for project_dir in pending:
            try:
                res = fetch_for_project(project_dir, quiet=True)
            except Exception as exc:
                failed.append(f"{project_dir.name}: {type(exc).__name__}")
                continue
            if not res["ok"]:
                if not res.get("cooldown"):
                    failed.append(f"{project_dir.name}: {res['msg']}")
                continue
            out["written"] += res["written"]
            if res["written"]:
                out["lines"].append(
                    f"📎 {res['written']} artículo{'s' if res['written'] != 1 else ''} "
                    f"nuevo{'s' if res['written'] != 1 else ''} en "
                    f"[{project_dir.name}] notes/{INBOX_FILENAME}")
        if pending:
            out["msg"] = f"{out['written']} nuevos"

    for project_dir in projects:
        try:
            w = pending_warning(project_dir)
        except Exception:
            w = None
        if w:
            out["warnings"].append(w)

    if failed:
        out["ok"] = False
        out["msg"] = "; ".join(failed)
    return out


def _action_arxiv_fetch(ctx):
    """Acción de `shell_start`: triaje de días marcados + barrido + aviso.

    Silencioso cuando no hay nada que hacer. Nunca rompe el arranque: un fallo
    de red deja la marca de agua quieta y se reintenta mañana.
    """
    res = daily_sweep()
    for line in res["lines"]:
        print(f"  {line}")
    for w in res["warnings"]:
        print(f"  ⚠️  {w}")
    keep = {"ok": res["ok"], "msg": res["msg"]}
    if res.get("skipped"):
        keep["skipped"] = True
    return keep


# ── Disparo a hora fija (launchd) ────────────────────────────────────────────

LAUNCHD_HOUR   = 9
LAUNCHD_MINUTE = 0


def _ws_slug() -> str:
    """`🚀orbit-ws` → `orbit-ws`: etiqueta de launchd estable y en ASCII."""
    text = unicodedata.normalize("NFKD", Path(ORBIT_HOME).name)
    text = re.sub(r"[^A-Za-z0-9_.-]+", "", text.encode("ascii", "ignore").decode())
    return text.strip(".-") or "workspace"


def launchd_label() -> str:
    return f"com.orbit.arxiv.{_ws_slug()}"


def launchd_plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{launchd_label()}.plist"


def _log_path() -> Path:
    return Path.home() / "Library" / "Logs" / "orbit" / f"arxiv-{_ws_slug()}.log"


def generate_plist(python_path: str, orbit_py: Path) -> str:
    """Plist de launchd: lunes a viernes a las 09:00, `orbit arxiv daily`.

    Si el Mac está dormido a esa hora, launchd lo lanza al despertar. Si está
    apagado no hay disparo: lo cubre el arranque de orbit.
    """
    import xml.sax.saxutils as _x
    args = [python_path, str(orbit_py), "arxiv", "daily"]
    args_xml = "\n".join(f"    <string>{_x.escape(a)}</string>" for a in args)
    days_xml = "\n".join(
        f"    <dict>\n"
        f"      <key>Weekday</key><integer>{wd}</integer>\n"
        f"      <key>Hour</key><integer>{LAUNCHD_HOUR}</integer>\n"
        f"      <key>Minute</key><integer>{LAUNCHD_MINUTE}</integer>\n"
        f"    </dict>" for wd in range(1, 6))
    log = _x.escape(str(_log_path()))
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>{launchd_label()}</string>

  <key>ProgramArguments</key>
  <array>
{args_xml}
  </array>

  <key>EnvironmentVariables</key>
  <dict>
    <key>ORBIT_HOME</key>
    <string>{_x.escape(str(ORBIT_HOME))}</string>
  </dict>

  <key>StartCalendarInterval</key>
  <array>
{days_xml}
  </array>

  <key>StandardOutPath</key>
  <string>{log}</string>

  <key>StandardErrorPath</key>
  <string>{log}</string>
</dict>
</plist>
"""


def _launchctl(*args: str) -> tuple:
    import subprocess
    try:
        r = subprocess.run(["launchctl", *args], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    return r.returncode == 0, (r.stdout or r.stderr or "ok").strip()


def _gui_domain() -> str:
    return f"gui/{os.getuid()}"


def run_install() -> int:
    """`arxiv install`: barrido a las 09:00 de los días laborables (launchd)."""
    if not feed_projects():
        print(f"Ningún proyecto de este workspace tiene notes/{TOPICS_FILENAME}; no instalo nada.")
        return 1
    orbit_py = Path(__file__).resolve().parent.parent / "orbit.py"
    plist = launchd_plist_path()
    plist.parent.mkdir(parents=True, exist_ok=True)
    _log_path().parent.mkdir(parents=True, exist_ok=True)
    if plist.exists():
        _launchctl("bootout", f"{_gui_domain()}/{launchd_label()}")
    plist.write_text(generate_plist(sys.executable, orbit_py))
    ok, msg = _launchctl("bootstrap", _gui_domain(), str(plist))
    if not ok:
        print(f"✗ launchctl bootstrap falló: {msg}")
        return 1
    print(f"✓ arXiv programado: lunes a viernes a las {LAUNCHD_HOUR:02d}:{LAUNCHD_MINUTE:02d} "
          f"({launchd_label()})")
    print(f"   plist: {plist}")
    print(f"   log:   {_log_path()}")
    print("   Mac dormido a esa hora → corre al despertar; apagado → lo cubre el arranque de orbit.")
    return 0


def run_uninstall() -> int:
    plist = launchd_plist_path()
    if not plist.exists():
        print("ℹ️  arXiv no estaba programado en este workspace.")
        return 0
    _launchctl("bootout", f"{_gui_domain()}/{launchd_label()}")
    plist.unlink()
    print(f"✓ arXiv desprogramado ({launchd_label()}). El arranque de orbit sigue barriendo.")
    return 0


def _notify(title: str, text: str) -> None:
    """Globo de macOS. Silencioso si no se puede (no es macOS, sin osascript…)."""
    import subprocess
    esc = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')
    try:
        subprocess.run(["osascript", "-e",
                        f'display notification "{esc(text)}" with title "{esc(title)}"'],
                       capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        pass


def run_daily() -> int:
    """`arxiv daily`: lo que lanza launchd. Informe al log + globo si hay algo."""
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    res = daily_sweep()
    print(f"[{stamp}] {res['msg'] or 'sin barrido'}")
    for line in res["lines"]:
        print(f"  {line}")
    for w in res["warnings"]:
        print(f"  ⚠️  {w}")
    bits = []
    if res["written"]:
        bits.append(f"{res['written']} artículo{'s' if res['written'] != 1 else ''} "
                    f"nuevo{'s' if res['written'] != 1 else ''}")
    bits.extend(res["warnings"])
    if bits:
        _notify("orbit · arXiv", " · ".join(bits))
    return 0 if res["ok"] else 1
