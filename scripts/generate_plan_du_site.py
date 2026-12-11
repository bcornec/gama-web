#!/usr/bin/env python3
"""
Générateur automatique de `plan-du-site.shtml` (avec SSI) et `sitemap.xml`
pour l'association GAMA.

Les catégories sont chargées dynamiquement depuis `categories.yml` et la
structure des rubriques / priorités SEO depuis `gama/sitemap.yml`.

Usage (depuis n'importe quel répertoire : la racine du site est déduite de l'emplacement du script) :
    python3 scripts/generate_plan_du_site.py
    python3 scripts/generate_plan_du_site.py --site-root /chemin/du/site

Sorties par défaut : <racine>/gama/plan-du-site.shtml et <racine>/sitemap.xml
Sources : activites/categories.yml, gama/sitemap.yml, les pages .shtml existantes et les .yml d'activités / partenaires.
"""

import argparse
from datetime import datetime, timezone
import html
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None


# Racine du site : dossier parent de scripts/ (indépendante du répertoire courant ; modifiable avec --site-root)
RACINE = Path(__file__).resolve().parent.parent

DEFAULT_SITE_URL = "https://www.assoc-gama.fr"

# Emplacement par défaut de la page plan du site (lien du pied de page : /gama/plan-du-site.shtml)
PLAN_REL_DEFAUT = "gama/plan-du-site.shtml"

# Pages / fichiers d'exemple ou de configuration : jamais listés dans le plan ni dans le sitemap
EXCLUDED_SLUGS = {"exemple"}

# Valeurs de repli minimales uniquement si gama/sitemap.yml est absent
FALLBACK_RUBRIQUES = {
    "autres": {
        "titre": "Autres pages",
        "ordre": 99,
        "ouvert": True,
        "priority": "0.5",
        "changefreq": "monthly",
    }
}

EXCLUDED_DIRS = {
    "includes",
    ".git",
    ".github",
    "node_modules",
    "__pycache__",
    "bundles",
    "scripts",
    "upload",
    "images",
    "css",
    "js",
    "vendor",
}

EXCLUDED_FILENAMES = {
    "plan-du-site.shtml",
    "exemple.shtml",
    "exemple.html",
    "categories.shtml",
    "categories.html",
    "plan-du-site.html",
    "404.shtml",
    "404.html",
    "500.shtml",
    "500.html",
}


HTML_TEMPLATE = """<!DOCTYPE html>
<!-- Fichier généré par scripts/generate_plan_du_site.py à partir de activites/categories.yml, gama/sitemap.yml et des pages du site : ne pas modifier à la main. -->
<html lang="fr" class="no-js">
<head>
<!--#include virtual="/includes/head.html" -->
    <meta name="description" content="Plan du site de l'association GAMA (GrandAlpe Multi-Activités) : accès rapide à toutes les rubriques, activités, services et partenaires.">
    <title>Plan du site - Association GAMA</title>
    <link rel="canonical" href="{site_url}{plan_url_path}">
<!--#include virtual="/includes/style.html" -->
</head>
<body class="activite-page">

<!--#include virtual="/includes/menu.html" -->

<div id="gama-site-body">
<div id="gama-site-container">
<div id="gama-site-content">
<div class="activite cat-gama">
<div class="activite-bandeau no-img"></div>
<div class="gama-conteneur">
<header class="activite-entete">
<h1>Plan du site</h1>
<p class="activite-accroche">Retrouvez l'ensemble des pages, activités sportives, culturelles et de loisirs, ainsi que les services et partenaires de l'association GAMA.</p>
</header>
<div class="activite-actions">
<button type="button" id="acc-toggle-all" hidden>Tout déplier</button>
</div>
<div class="accordeon">
{sections_html}
</div>
<p class="activite-retour"><a class="boutonContenu back" href="/index.shtml">&lt; Retour à l'accueil</a></p>
</div>
</div>
</div>
</div>
</div>
<!--#include virtual="/includes/footer.html" -->
</body>
</html>
"""


def _resolve_config_file(explicit: Path | None, candidates: list[Path]) -> Path | None:
    if explicit is not None:
        return explicit if explicit.exists() and explicit.is_file() else None
    for p in candidates:
        if p.exists() and p.is_file():
            return p
    return None


def load_sitemap_rubriques(sitemap_config: Path | None, site_root: Path) -> dict[str, dict]:
    """
    Charge la configuration des rubriques depuis `gama/sitemap.yml`.
    Retourne un dictionnaire indexé par identifiant de rubrique.
    """
    chosen = _resolve_config_file(
        sitemap_config,
        [
            site_root / "gama" / "sitemap.yml",
            site_root / "sitemap.yml",
            Path("gama/sitemap.yml"),
            Path("sitemap.yml"),
        ],
    )
    if chosen is None:
        print("Avertissement : gama/sitemap.yml introuvable, utilisation d'une rubrique par défaut.", file=sys.stderr)
        return dict(FALLBACK_RUBRIQUES)

    if yaml is None:
        print("Avertissement : PyYAML n'est pas installé, impossible de lire gama/sitemap.yml.", file=sys.stderr)
        return dict(FALLBACK_RUBRIQUES)

    try:
        raw = yaml.safe_load(chosen.read_text(encoding="utf-8")) or {}
    except Exception as exc:
        print(f"Erreur de lecture de {chosen} : {exc}", file=sys.stderr)
        return dict(FALLBACK_RUBRIQUES)

    raw_rubriques = raw.get("rubriques") if isinstance(raw, dict) else None
    if not isinstance(raw_rubriques, dict) or not raw_rubriques:
        return dict(FALLBACK_RUBRIQUES)

    loaded: dict[str, dict] = {}
    for idx, (key, meta) in enumerate(raw_rubriques.items(), start=1):
        if not isinstance(meta, dict):
            continue
        rub_key = str(key).strip()
        loaded[rub_key] = {
            "titre": str(meta.get("titre") or rub_key.capitalize()).strip(),
            "ordre": int(meta.get("ordre", idx)),
            "ouvert": bool(meta.get("ouvert", False)),
            "priority": str(meta.get("priority") or "0.6").strip(),
            "changefreq": str(meta.get("changefreq") or "monthly").strip(),
        }

    if "autres" not in loaded:
        loaded["autres"] = FALLBACK_RUBRIQUES["autres"]

    return loaded


def load_categories(categories_file: Path | None, site_root: Path) -> dict[str, dict]:
    """
    Charge la configuration des catégories depuis `categories.yml`.
    Retourne un dictionnaire indexé par `slug` (en minuscules).
    """
    chosen = _resolve_config_file(
        categories_file,
        [
            site_root / "activites" / "categories.yml",
            site_root / "categories.yml",
            Path("categories.yml"),
        ],
    )
    if chosen is None or yaml is None:
        return {}

    try:
        raw = yaml.safe_load(chosen.read_text(encoding="utf-8")) or {}
    except Exception as exc:
        print(f"Erreur de lecture du fichier de catégories ({chosen}) : {exc}", file=sys.stderr)
        return {}

    raw_list = raw.get("categories") if isinstance(raw, dict) else raw
    if not isinstance(raw_list, list):
        return {}

    loaded: dict[str, dict] = {}
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        slug = str(item.get("slug") or "").strip().lower()
        if not slug:
            continue
        loaded[slug] = {
            "slug": slug,
            "label": str(item.get("label") or slug.replace("-", " ").capitalize()).strip(),
            "image": str(item.get("image") or "").strip(),
            "couleur": str(item.get("couleur") or "").strip(),
            "rangee": str(item.get("rangee") or "").strip().lower(),
        }
    return loaded


def _clean_title(raw_title: str, fallback_slug: str) -> str:
    title = html.unescape(raw_title or "").strip()
    title = re.sub(r"\s*-\s*Association\s+GAMA\s*$", "", title, flags=re.I).strip()
    title = re.sub(r"\s+", " ", title)
    if not title or title.lower() in {"association gama", "sans titre"}:
        return fallback_slug.replace("-", " ").replace("_", " ").capitalize()
    return title


def _extract_html_metadata(file_path: Path) -> tuple[str, str | None]:
    """Extrait le titre (<title> ou <h1>) et la catégorie CSS éventuelle d'un fichier .shtml/.html."""
    try:
        content = file_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return _clean_title("", file_path.stem), None

    title = ""
    m_h1 = re.search(r"<h1[^>]*>(.*?)</h1>", content, flags=re.I | re.S)
    if m_h1:
        title = re.sub(r"<[^>]+>", "", m_h1.group(1)).strip()

    if not title:
        m_title = re.search(r"<title[^>]*>(.*?)</title>", content, flags=re.I | re.S)
        if m_title:
            title = re.sub(r"<[^>]+>", "", m_title.group(1)).strip()

    cat_match = re.search(r'class="[^"]*\bcat-([a-z0-9_-]+)\b', content, flags=re.I)
    cat_hint = cat_match.group(1).lower() if cat_match else None

    return _clean_title(title, file_path.stem), cat_hint


def _classify_route(
    web_path: str,
    cat_hint: str | None = None,
    categories: dict[str, dict] | None = None,
) -> str:
    """
    Détermine la rubrique du plan du site à partir du chemin URL, de la catégorie
    et des catégories définies dans `categories.yml`.
    """
    categories = categories or {}
    p = web_path.lstrip("/")
    parts = p.split("/")
    stem = Path(p).stem.lower()

    if len(parts) == 1:
        if stem in {"index", "accueil"}:
            return "accueil"
        if "bon-plan" in stem or "partenaire" in stem:
            return "bons-plans"
        return "accueil"

    top_dir = parts[0].lower()
    if top_dir == "gama":
        if "bon-plan" in stem or "partenaire" in stem:
            return "bons-plans"
        return "gama"

    if top_dir in {"bons-plans", "partenaires"}:
        return "bons-plans"

    if top_dir == "activites":
        if stem in categories:
            return "activites-hubs"

        cat = (cat_hint or "").strip().lower()
        cat_meta = categories.get(cat)
        if cat_meta:
            rangee = cat_meta.get("rangee", "")
            if rangee == "sports" or cat.startswith("sport"):
                return "sports"
            if "culture" in cat or "musique" in cat:
                return "culture"
            if "loisir" in cat:
                return "loisirs"

        if "sport" in cat:
            return "sports"
        if "culture" in cat or "musique" in cat:
            return "culture"
        if "loisir" in cat:
            return "loisirs"
        return "activites-autres"

    return "autres"


def _file_lastmod_iso(file_path: Path) -> str:
    try:
        ts = file_path.stat().st_mtime
        return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")
    except OSError:
        return datetime.now(tz=timezone.utc).strftime("%Y-%m-%d")


def collect_from_existing_pages(
    site_root: Path, categories: dict[str, dict] | None = None
) -> dict[str, dict]:
    """Scanne les fichiers .shtml et .html existants sous `site_root`."""
    entries: dict[str, dict] = {}

    for ext in ("*.shtml", "*.html"):
        for path in sorted(site_root.rglob(ext)):
            rel = path.relative_to(site_root)
            if any(part in EXCLUDED_DIRS or part.startswith(".") for part in rel.parts[:-1]):
                continue
            if path.name.lower() in EXCLUDED_FILENAMES:
                continue

            web_path = "/" + rel.as_posix()
            shtml_equiv = "/" + rel.with_suffix(".shtml").as_posix()
            if path.suffix.lower() == ".html" and shtml_equiv in entries:
                continue

            title, cat_hint = _extract_html_metadata(path)
            stem_lower = path.stem.lower()
            if rel.as_posix().lower() == "index.shtml":
                title = "Accueil — Association GAMA"
            elif categories and stem_lower in categories and path.parent.name.lower() == "activites":
                cat_label = categories[stem_lower].get("label")
                if cat_label and title == stem_lower.replace("-", " ").capitalize():
                    title = cat_label

            rubrique = _classify_route(web_path, cat_hint=cat_hint, categories=categories)
            entries[web_path] = {
                "url": web_path,
                "titre": title,
                "rubrique": rubrique,
                "lastmod": _file_lastmod_iso(path),
                "source": "html",
            }

    return entries


def _infer_yaml_target_url(
    yaml_path: Path, data: dict, site_root: Path, default_target_dir: str = "activites"
) -> str:
    """Déduit l'URL cible (.shtml) d'un fichier YAML d'activité ou de bon plan/partenaire."""
    explicit_url = str(data.get("url") or data.get("canonical") or data.get("output_url") or "").strip()
    if explicit_url:
        explicit_url = re.sub(r"^https?://[^/]+", "", explicit_url)
        if not explicit_url.startswith("/"):
            explicit_url = "/" + explicit_url
        return explicit_url

    slug = yaml_path.stem
    try:
        rel = yaml_path.resolve().relative_to(site_root.resolve())
        if len(rel.parts) > 1 and rel.parts[0] in {"activites", "gama", "bons-plans", "partenaires"}:
            return "/" + rel.with_suffix(".shtml").as_posix()
    except ValueError:
        pass

    is_partner = (
        any(k in data for k in ("partenaire", "reduction", "remise", "code_promo", "validite", "enseigne"))
        or "partenaire" in str(yaml_path).lower()
        or "bon-plan" in str(yaml_path).lower()
    )

    if is_partner:
        return f"/partenaires/{slug}.shtml"

    return f"/{default_target_dir.strip('/')}/{slug}.shtml"


def collect_from_yaml_files(
    yaml_dirs: list[Path],
    site_root: Path,
    include_brouillons: bool = False,
    default_target_dir: str = "activites",
    categories: dict[str, dict] | None = None,
) -> dict[str, dict]:
    """Scanne les fichiers .yml / .yaml pour inclure les pages générées (hors brouillons)."""
    if yaml is None:
        print("Avertissement : PyYAML n'est pas installé, les fichiers .yml sont ignorés.", file=sys.stderr)
        return {}

    entries: dict[str, dict] = {}
    for base_dir in yaml_dirs:
        if not base_dir.exists():
            continue
        for ext in ("*.yml", "*.yaml"):
            for yml in sorted(base_dir.rglob(ext)):
                if yml.name.lower() in {"categories.yml", "sitemap.yml"} or yml.stem.lower() in EXCLUDED_SLUGS:
                    continue
                try:
                    data = yaml.safe_load(yml.read_text(encoding="utf-8")) or {}
                except Exception as exc:
                    print(f"Erreur de lecture YAML ({yml}) : {exc}", file=sys.stderr)
                    continue

                if not isinstance(data, dict):
                    continue
                # Ignorer les fichiers purement déclaratifs de configuration
                if set(data.keys()) <= {"categories"} or set(data.keys()) <= {"rubriques"}:
                    continue

                if bool(data.get("brouillon", False)) and not include_brouillons:
                    continue

                web_path = _infer_yaml_target_url(yml, data, site_root, default_target_dir)
                titre = _clean_title(
                    str(data.get("titre") or data.get("nom") or data.get("title") or ""),
                    yml.stem,
                )
                cat_hint = str(data.get("categorie") or data.get("css_class") or "").strip().lower()
                rubrique = _classify_route(web_path, cat_hint=cat_hint, categories=categories)

                entries[web_path] = {
                    "url": web_path,
                    "titre": titre,
                    "rubrique": rubrique,
                    "lastmod": _file_lastmod_iso(yml),
                    "source": "yaml",
                }

    return entries


def render_plan_du_site(
    entries: dict[str, dict],
    rubriques_meta: dict[str, dict],
    site_url: str,
    plan_url_path: str = "/" + PLAN_REL_DEFAUT,
) -> str:
    grouped: dict[str, list[dict]] = {k: [] for k in rubriques_meta}

    for item in entries.values():
        rub = item["rubrique"] if item["rubrique"] in grouped else "autres"
        grouped[rub].append(item)

    sections_blocks = []
    for rub_key, meta in sorted(rubriques_meta.items(), key=lambda kv: kv[1]["ordre"]):
        items = grouped.get(rub_key, [])
        if not items:
            continue

        items.sort(key=lambda x: (0 if x["url"] == "/index.shtml" else 1, x["titre"].lower()))

        li_lines = [
            f'<li><a href="{html.escape(it["url"], quote=True)}">{html.escape(it["titre"])}</a></li>'
            for it in items
        ]
        open_attr = " open" if meta.get("ouvert", False) else ""
        sections_blocks.append(
            f'<details id="plan-{html.escape(rub_key)}"{open_attr}>'
            f'<summary><h2 class="acc-titre">{html.escape(meta["titre"])} ({len(items)})</h2></summary>'
            f'<div class="acc-corps">'
            f"<ul>" + " ".join(li_lines) + "</ul>"
            f"</div>"
            f"</details>"
        )

    return HTML_TEMPLATE.format(
        site_url=site_url.rstrip("/"),
        plan_url_path=plan_url_path,
        sections_html=" ".join(sections_blocks),
    )


def render_sitemap_xml(
    entries: dict[str, dict],
    rubriques_meta: dict[str, dict],
    site_url: str,
    plan_url_path: str = "/plan-du-site.shtml",
) -> str:
    """Génère le fichier sitemap.xml standard (protocole sitemaps.org 0.9)."""
    base = site_url.rstrip("/")
    today = datetime.now(tz=timezone.utc).strftime("%Y-%m-%d")

    all_items: list[dict] = list(entries.values())
    if plan_url_path and plan_url_path not in entries:
        all_items.append(
            {
                "url": plan_url_path,
                "rubrique": "accueil",
                "lastmod": today,
            }
        )

    def _sort_key(item: dict):
        rub = item.get("rubrique", "autres")
        meta = rubriques_meta.get(rub) or rubriques_meta.get("autres") or {"ordre": 99}
        is_home = 0 if item["url"] == "/index.shtml" else 1
        return (is_home, meta.get("ordre", 99), item["url"])

    all_items.sort(key=_sort_key)

    url_blocks = []
    for item in all_items:
        rub = item.get("rubrique", "autres")
        meta = rubriques_meta.get(rub) or rubriques_meta.get("autres") or {}
        priority = "1.0" if item["url"] == "/index.shtml" else str(meta.get("priority", "0.6"))
        changefreq = str(meta.get("changefreq", "monthly"))
        lastmod = item.get("lastmod") or today
        loc = f"{base}{item['url']}"

        url_blocks.append(
            "  <url>"
            f"    <loc>{html.escape(loc)}</loc>"
            f"    <lastmod>{html.escape(lastmod)}</lastmod>"
            f"    <changefreq>{html.escape(changefreq)}</changefreq>"
            f"    <priority>{html.escape(priority)}</priority>"
            "  </url>"
        )

    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + " ".join(url_blocks) + "</urlset>"
    )


def main():
    parser = argparse.ArgumentParser(
        description="Génère plan-du-site.shtml (avec SSI) et sitemap.xml à partir des pages et fichiers YAML."
    )
    parser.add_argument(
        "--site-root",
        type=Path,
        default=RACINE,
        help="Racine du site web contenant les fichiers .shtml/.html (défaut : dossier parent de scripts/)",
    )
    parser.add_argument(
        "--site-url",
        default=DEFAULT_SITE_URL,
        help=f"URL publique de base du site (défaut : {DEFAULT_SITE_URL})",
    )
    parser.add_argument(
        "--categories-file",
        type=Path,
        default=None,
        help="Chemin vers categories.yml (défaut : recherche automatique)",
    )
    parser.add_argument(
        "--sitemap-config",
        type=Path,
        default=None,
        help="Chemin vers gama/sitemap.yml définissant les rubriques (défaut : gama/sitemap.yml)",
    )
    parser.add_argument(
        "--yaml-dirs",
        nargs="*",
        type=Path,
        default=None,
        help="Dossiers contenant les fichiers .yml/.yaml (défaut : scan de --site-root)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help=f"Chemin du fichier plan-du-site.shtml généré (défaut : <site-root>/{PLAN_REL_DEFAUT})",
    )
    parser.add_argument(
        "--sitemap-xml",
        type=Path,
        default=None,
        help="Chemin du fichier sitemap.xml généré (défaut : <site-root>/sitemap.xml)",
    )
    parser.add_argument(
        "--include-brouillons",
        action="store_true",
        help="Inclut également les fiches YAML marquées `brouillon: true`",
    )
    args = parser.parse_args()

    site_root = args.site_root.resolve()
    output_path = args.output or (site_root / PLAN_REL_DEFAUT)
    sitemap_xml_path = args.sitemap_xml or (site_root / "sitemap.xml")

    rubriques_meta = load_sitemap_rubriques(args.sitemap_config, site_root)
    categories = load_categories(args.categories_file, site_root)

    if args.yaml_dirs is not None:
        yaml_dirs = [d if d.is_absolute() else (site_root / d) for d in args.yaml_dirs]
    else:
        yaml_dirs = [site_root]

    yaml_entries = collect_from_yaml_files(
        yaml_dirs,
        site_root=site_root,
        include_brouillons=args.include_brouillons,
        categories=categories,
    )

    html_entries = collect_from_existing_pages(site_root, categories=categories)

    merged: dict[str, dict] = {}
    merged.update(html_entries)
    merged.update(yaml_entries)

    if yaml is not None and not args.include_brouillons:
        for base_dir in yaml_dirs:
            if not base_dir.exists():
                continue
            for ext in ("*.yml", "*.yaml"):
                for yml in base_dir.rglob(ext):
                    if yml.name.lower() in {"categories.yml", "sitemap.yml"}:
                        continue
                    try:
                        data = yaml.safe_load(yml.read_text(encoding="utf-8")) or {}
                    except Exception:
                        continue
                    if isinstance(data, dict) and bool(data.get("brouillon", False)):
                        draft_url = _infer_yaml_target_url(yml, data, site_root)
                        merged.pop(draft_url, None)

    try:
        plan_rel = "/" + output_path.resolve().relative_to(site_root).as_posix()
    except ValueError:
        plan_rel = "/" + PLAN_REL_DEFAUT

    rendered_shtml = render_plan_du_site(merged, rubriques_meta, args.site_url, plan_url_path=plan_rel)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(rendered_shtml, encoding="utf-8")

    rendered_xml = render_sitemap_xml(merged, rubriques_meta, args.site_url, plan_url_path=plan_rel)
    sitemap_xml_path.parent.mkdir(parents=True, exist_ok=True)
    sitemap_xml_path.write_text(rendered_xml, encoding="utf-8")

    print(f"Plan du site généré : {output_path} ({len(merged)} pages référencées)")
    print(f"Sitemap XML généré  : {sitemap_xml_path}")


if __name__ == "__main__":
    main()
