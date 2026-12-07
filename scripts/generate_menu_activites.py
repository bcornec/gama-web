#!/usr/bin/env python3
"""Génère l'include SSI de la zone « Mes activités » de la page d'accueil
(includes/activites.shtml : les 6 pavés Culture / Loisirs / Sports).

Sources de données (plus aucune saisie à la main dans index.shtml) :

  activites/categories.yml   -> les pavés : ordre, libellé, image, couleur, rangée
  activites/<slug>.yml       -> les activités de chaque pavé, via les clés :
        categorie: sports-indoor     (slug d'un pavé de categories.yml)
        libelle:   Tai Chi           (optionnel : texte du lien ; défaut = titre)
        ordre:     30                (optionnel : tri dans le pavé ; défaut 1000, puis alphabétique)
        menu:      false             (optionnel : n'apparaît pas dans les pavés)
        brouillon: true              (ignoré aussi)

Ce module est appelé par generate_activite.py et generate_categories.py ;
il peut aussi être lancé seul :   python3 scripts/generate_menu_activites.py [racine_du_site]
"""
import html
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit("Erreur : le module PyYAML est requis (installez-le via 'pip install pyyaml').")

INCLUDE_REL = Path("includes") / "activites.shtml"
CATEGORIES_REL = Path("activites") / "categories.yml"

BANDEAU_EN_TETE = (
    "<!-- Fichier généré par scripts/generate_menu_activites.py à partir de activites/categories.yml "
    "et des activites/*.yml : ne pas modifier à la main. -->\n"
)

# --- gabarits : repris à l'identique du balisage historique de index.shtml (le CSS du thème en dépend) ---
TUILE = (
    '<div class="col-md-3 col-12 {couleur} col-lg-4" id="pave" style="">'
    '<div class="gama-contenu">'
    '<div class="pave-contenu">\n'
    '<div class="pave-corps"><span class="content-img"><img src="{image}" width="100%" height="auto">&nbsp;</span>'
    '<span class="content-title"><span class="title"><a href="activites/{slug}.shtml">{label}</a><br></span> '
    '<span class="content-link">{liens}</span> </span></div>\n'
    '</div>\n<p></p></div></div>'
)
LIEN = '<a href="activites/{slug}.shtml" class="pave-lien">{libelle}</a>'

RANGEES = {
    "activites": (
        '<div class="gama-bloc gama-bloc-large gama-bloc-grille-large" id="container-mes-activites">'
        '<div class="row"><div class="col-md-3 col-12 col-lg-12" style="">'
        '<div class="gama-contenu"></div></div>{tuiles}</div></div>'
    ),
    "sports": (
        '<div class="gama-bloc" id="container-mes-sports" style="">'
        '<div class="row">{tuiles}</div></div>'
    ),
}


def racine_par_defaut() -> Path:
    return Path(__file__).resolve().parent.parent


def charger_categories(root: Path) -> list[dict]:
    """Liste ordonnée des pavés (activites/categories.yml). Chaque entrée : slug, label, image, couleur, rangee."""
    path = root / CATEGORIES_REL
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    cats = data.get("categories", data) if isinstance(data, dict) else data
    out = []
    for c in cats:
        c = dict(c)
        c.setdefault("couleur", "")
        c.setdefault("rangee", "activites")
        c["slug"] = str(c["slug"]).strip()
        c.setdefault("label", c["slug"].replace("-", " ").capitalize())
        out.append(c)
    return out


def info_categorie(root: Path, slug: str) -> dict | None:
    """Infos d'une catégorie pour les pages d'activités (retour, classe CSS) ; None si inconnue."""
    for c in charger_categories(root):
        if c["slug"] == slug:
            return {"label": c["label"], "url": f"{slug}.shtml", "css_class": f"cat-{slug}"}
    return None


def charger_activites(root: Path) -> dict[str, list[dict]]:
    """Activités regroupées par catégorie, déjà triées (ordre, puis libellé)."""
    groupes: dict[str, list[dict]] = {}
    for yml in sorted((root / "activites").glob("*.yml")):
        if yml.name == CATEGORIES_REL.name:
            continue
        data = yaml.safe_load(yml.read_text(encoding="utf-8")) or {}
        if data.get("brouillon") or data.get("menu") is False:
            continue
        cat = str(data.get("categorie", "")).strip().lower()
        if not cat:
            continue
        slug = yml.stem
        titre = data.get("titre") or slug.replace("-", " ").title()
        groupes.setdefault(cat, []).append({
            "slug": slug,
            "libelle": str(data.get("libelle") or titre),
            "titre": str(titre),
            "accroche": str(data.get("accroche") or ""),
            "ordre": data.get("ordre", 1000),
        })
    for liste in groupes.values():
        liste.sort(key=lambda a: (a["ordre"] if isinstance(a["ordre"], (int, float)) else 1000, a["libelle"].casefold()))
    return groupes


def rendre_include(root: Path) -> str:
    cats = charger_categories(root)
    if not cats:
        raise SystemExit(f"Aucune catégorie : {root / CATEGORIES_REL} est absent ou vide.")
    groupes = charger_activites(root)
    connues = {c["slug"] for c in cats}
    for cat in sorted(set(groupes) - connues):
        print(f"Attention : catégorie « {cat} » absente de categories.yml "
              f"(activités ignorées : {', '.join(a['slug'] for a in groupes[cat])})", file=sys.stderr)

    rangees: dict[str, list[str]] = {}
    for c in cats:
        liens = "".join(
            LIEN.format(slug=html.escape(a["slug"]), libelle=html.escape(a["libelle"], quote=False))
            for a in groupes.get(c["slug"], []))
        rangees.setdefault(c["rangee"], []).append(TUILE.format(
            couleur=html.escape(c["couleur"]), image=html.escape(c.get("image", "")),
            slug=html.escape(c["slug"]), label=html.escape(c["label"], quote=False), liens=liens))
    sortie = [BANDEAU_EN_TETE]
    for nom, modele in RANGEES.items():           # ordre fixe : « activites » puis « sports »
        if nom in rangees:
            sortie.append(modele.format(tuiles="".join(rangees.pop(nom))) + "\n")
    if rangees:
        raise SystemExit(f"Rangée inconnue dans categories.yml : {', '.join(rangees)} (valeurs : {', '.join(RANGEES)})")
    return "".join(sortie)


def ecrire_include(root: Path | None = None, quiet: bool = False) -> bool:
    """Écrit includes/activites.shtml ; retourne True si le fichier a changé."""
    root = root or racine_par_defaut()
    contenu = rendre_include(root)
    cible = root / INCLUDE_REL
    cible.parent.mkdir(parents=True, exist_ok=True)
    if cible.exists() and cible.read_text(encoding="utf-8") == contenu:
        if not quiet:
            print(f"Inchangé : {INCLUDE_REL}")
        return False
    cible.write_text(contenu, encoding="utf-8")
    if not quiet:
        print(f"Généré : {INCLUDE_REL}")
    return True


if __name__ == "__main__":
    ecrire_include(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
