#!/usr/bin/env python3
"""
Générateur de pages d'activités GAMA à partir de fichiers YAML (HTML brut ou Markdown).

Usage :
    python3 generate_activite.py aviron.yml
    python3 generate_activite.py *.yml
    python3 generate_activite.py data/*.yml --out-dir activites/

Chaque génération met aussi à jour includes/activites.shtml (pavés de l'accueil) à partir des .yml
(clés categorie / libelle / ordre / menu) : voir scripts/generate_menu_activites.py.
"""

import argparse
import html
import re
import sys
from pathlib import Path
from urllib.parse import quote

try:
    import yaml
except ImportError:
    sys.exit("Erreur : le module PyYAML est requis (installez-le via 'pip install pyyaml').")

try:
    import markdown as _md_lib
except ImportError:
    _md_lib = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
import courriel  # adresses e-mail masquées contre le spam (data-mel-*, voir scripts/courriel.py)
import a11y_tableaux  # <caption> et scope des tableaux (accessibilité)
import generate_menu_activites  # liste des pavés de l'accueil + catégories (activites/categories.yml)

# Racine du site (contient activites/ et includes/) ; modifiable avec --root
RACINE = generate_menu_activites.racine_par_defaut()


# Repli si activites/categories.yml est absent. La source de vérité est activites/categories.yml
# (voir scripts/generate_menu_activites.py) : une catégorie y est décrite une seule fois.
CATEGORIES = {}

# Adresse de contact par défaut (clé « email_contact » d'un .yml pour la remplacer)
EMAIL_CONTACT_DEFAUT = "contact_at_assoc-gama.fr"

# Libellé du bouton d'inscription HelloAsso (remplaçable par « formulaire_titre » / « label » dans le .yml)
LIBELLE_HELLOASSO = "S'inscrire sur HelloAsso"

# Fichiers .yml de configuration du dossier activites/ : ce ne sont pas des activités (aucune page à générer)
FICHIERS_CONFIG = {"categories.yml"}


HTML_TEMPLATE = """<!DOCTYPE html>
<!-- Fichier généré par scripts/generate_activite.py à partir de activites/{slug}.yml : ne pas modifier à la main. -->
<html lang="fr" class="no-js">
<head>
<!--#include virtual="/includes/head.html" -->
    <meta name="description" content="{meta_description}">
    <title>{titre_escaped} - Association GAMA</title>
    <link rel="canonical" href="https://www.assoc-gama.fr/activites/{slug}.shtml">
<!--#include virtual="/includes/style.html" -->
</head>
<body class="body-sf body-rwd activite-page">

<!--#include virtual="/includes/menu.html" -->

<div id="gama-site-body">

<div id="gama-site-container">
<div id="gama-site-content">
<div class="activite {cat_class}">
<div class="activite-bandeau"><img src="{bandeau}" alt="" onerror="this.parentNode.className+=' no-img';this.parentNode.removeChild(this)"></div>
<div class="gama-conteneur">
<header class="activite-entete">
<h1>{titre_escaped}</h1>
<p class="activite-accroche">{accroche_escaped}</p>
</header>
<div class="activite-actions">
<a class="lien-ancre" href="#inscription">S'inscrire &darr;</a>
<button type="button" id="acc-toggle-all" hidden>Tout déplier</button>
</div>
<div class="accordeon">
{acc_descriptif}{acc_tarifs}{acc_infos}{acc_contact}</div>

<section class="activite-inscription" id="inscription">
<!-- Ancienne inscription via le CMS : /com/page/1584 (remplacée par HelloAsso). -->
<h2>S'inscrire</h2>
<!-- helloasso:adhesion:debut -->
<h3>1. Adhérer à GAMA</h3>
<div class="boutons"><a class="boutonContenu" href="{helloasso_adhesion_url}" target="_blank" rel="noopener noreferrer">Adhérer à GAMA sur HelloAsso</a></div>
{info_enfants_helloasso}
<p class="info-helloasso">Besoin d'en savoir plus ? <a href="/gama/pourquoi-adherer.shtml">Pourquoi adhérer à l'association GAMA</a></p>
<!-- helloasso:adhesion:fin -->
<!-- helloasso:activite:debut -->
{helloasso_activites_html}
<!-- helloasso:activite:fin -->
</section>
<p class="activite-retour"><a class="boutonContenu back" href="{cat_url}">&lt; Retour</a></p>
</div>
</div>
</div>
</div>
</div>
<!--#include virtual="/includes/footer.html" -->
</body>
</html>
"""


def _inline_markdown(text: str) -> str:
    """Convertit la syntaxe Markdown en ligne (**gras**, *italique*, [lien](url))."""
    # Liens [texte](url)
    text = re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)",
        lambda m: f'<a href="{html.escape(m.group(2), quote=True)}">{m.group(1)}</a>',
        text,
    )
    # Gras **texte**
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    # Italique *texte*
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)
    return text


def _simple_markdown_to_html(md_text: str) -> str:
    """Convertisseur Markdown léger sans dépendance externe (compatible HTML mixte)."""
    lines = md_text.strip().splitlines()
    out = []
    in_ul = False
    in_ol = False
    para_buf = []

    def flush_para():
        nonlocal para_buf
        if para_buf:
            joined = " ".join(para_buf).strip()
            if joined.startswith("<") and joined.endswith(">"):
                out.append(joined)
            else:
                out.append(f"<p>{_inline_markdown(joined)}</p>")
            para_buf = []

    def close_lists():
        nonlocal in_ul, in_ol
        if in_ul:
            out.append("</ul>")
            in_ul = False
        if in_ol:
            out.append("</ol>")
            in_ol = False

    for raw in lines:
        line = raw.strip()
        if not line:
            flush_para()
            close_lists()
            continue

        # Ligne HTML bloc directe (<p>, <h3>, <ul>, <div>, etc.)
        if re.match(r"^<(p|h[1-6]|ul|ol|li|div|blockquote|table|hr)\b", line, re.I):
            flush_para()
            close_lists()
            out.append(line)
            continue

        # Titres Markdown (#, ##, ###, ####)
        m_head = re.match(r"^(#{1,4})\s+(.+)$", line)
        if m_head:
            flush_para()
            close_lists()
            lvl = len(m_head.group(1))
            out.append(f"<h{lvl}>{_inline_markdown(m_head.group(2))}</h{lvl}>")
            continue

        # Liste à puces (- ou *)
        m_ul = re.match(r"^[-*]\s+(.+)$", line)
        if m_ul:
            flush_para()
            if in_ol:
                out.append("</ol>")
                in_ol = False
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append(f"  <li>{_inline_markdown(m_ul.group(1))}</li>")
            continue

        # Liste numérotée (1. ...)
        m_ol = re.match(r"^\d+\.\s+(.+)$", line)
        if m_ol:
            flush_para()
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if not in_ol:
                out.append("<ol>")
                in_ol = True
            out.append(f"  <li>{_inline_markdown(m_ol.group(1))}</li>")
            continue

        close_lists()
        para_buf.append(line)

    flush_para()
    close_lists()
    return "\n".join(out)


def bloc_accordeon(ident: str, titre: str, corps: str, ouvert: bool = False) -> str:
    """Accordéon <details> ; chaîne vide (ni titre ni cadre) si le contenu est vide."""
    corps = (corps or "").strip()
    if not corps:
        return ""
    ouvert_attr = " open" if ouvert else ""
    return (f'<details id="{ident}"{ouvert_attr}>\n'
            f'<summary><h2 class="acc-titre">{titre}</h2></summary>\n'
            f'<div class="acc-corps">\n{corps}\n</div>\n</details>\n')


def render_block_html(block_value, default_html: str = "") -> str:
    """Convertit un bloc YAML (HTML brut, Markdown ou liste de paragraphes) en HTML."""
    if not block_value:
        return default_html

    if isinstance(block_value, list):
        raw_text = "\n".join(str(item).strip() for item in block_value if str(item).strip())
    else:
        raw_text = str(block_value).strip()

    if not raw_text:
        return default_html

    # Si le module `markdown` est installé, il gère nativement Markdown + HTML intégré
    if _md_lib is not None:
        return _md_lib.markdown(raw_text, extensions=["extra", "sane_lists"])

    return _simple_markdown_to_html(raw_text)


def forcer_adresse_contact(html_texte: str, adresse: str) -> str:
    """Remplace l'adresse de tout lien mailto: par `email_contact` (le sujet du message est conservé).
    N'est appelée que si le .yml définit explicitement `email_contact`."""
    adresse = html.escape(adresse, quote=True)
    return re.sub(r"(mailto:)[^\"'?<>\s]+", lambda m: m.group(1) + adresse, html_texte)


def render_documents_html(raw_docs) -> str:
    """
    Génère les liens de documents à partir du tag YAML `document` (ou `documents`).
    Formats acceptés :
      - Liste d'objets : [{"label": "Doc 1", "url": "..."}, ...]
      - Dictionnaire unique : {"label": "Doc 1", "url": "..."}
      - Chaîne simple (URL directe) : "/docs/..."
    """
    if not raw_docs:
        return ""

    if isinstance(raw_docs, (dict, str)):
        items = [raw_docs]
    elif isinstance(raw_docs, list):
        items = raw_docs
    else:
        return ""

    links = []
    for idx, item in enumerate(items, start=1):
        if isinstance(item, dict):
            url = str(item.get("url") or "").strip()
            label = str(item.get("label") or item.get("titre") or f"Document {idx}").strip()
        elif isinstance(item, str):
            url = item.strip()
            label = Path(url).name or f"Document {idx}"
        else:
            continue

        if not url:
            continue

        links.append(
            f'<p><a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">'
            f"{html.escape(label)}</a></p>"
        )

    return "\n".join(links)


def render_helloasso_activites_html(helloasso: dict) -> str:
    """
    Génère les boutons HelloAsso d'inscription à l'activité.
    Formats acceptés dans `helloasso:` :
      - Nouveau format liste `activites:` :
          activites:
            - formulaire_titre: "Inscription saison 2026-2027"
              activite_url: "https://www.helloasso.com/..."
            - label: "Stage d'été"
              url: "https://www.helloasso.com/..."
      - Ancien format rétrocompatible :
          activite_url: "https://www.helloasso.com/..."
          formulaire_titre: "S'inscrire sur HelloAsso" (optionnel)
    """
    default_label = LIBELLE_HELLOASSO

    raw_activites = helloasso.get("activites")
    entries = []

    if isinstance(raw_activites, list) and raw_activites:
        for item in raw_activites:
            if isinstance(item, dict):
                url = str(item.get("activite_url") or item.get("url") or "").strip()
                label = str(
                    item.get("formulaire_titre")
                    or item.get("label")
                    or item.get("titre")
                    or default_label
                ).strip()
                if url:
                    entries.append((label, url))
            elif isinstance(item, str) and item.strip():
                entries.append((default_label, item.strip()))
    elif isinstance(raw_activites, dict):
        url = str(raw_activites.get("activite_url") or raw_activites.get("url") or "").strip()
        label = str(
            raw_activites.get("formulaire_titre")
            or raw_activites.get("label")
            or raw_activites.get("titre")
            or default_label
        ).strip()
        if url:
            entries.append((label, url))

    # Rétrocompatibilité avec `activite_url` (chaîne ou liste) et `formulaire_titre`
    if not entries:
        legacy_url = helloasso.get("activite_url")
        legacy_label = str(helloasso.get("formulaire_titre") or default_label).strip()
        if isinstance(legacy_url, list):
            for u in legacy_url:
                if isinstance(u, dict):
                    url = str(u.get("activite_url") or u.get("url") or "").strip()
                    lbl = str(u.get("formulaire_titre") or u.get("label") or legacy_label).strip()
                    if url:
                        entries.append((lbl, url))
                elif str(u).strip():
                    entries.append((legacy_label, str(u).strip()))
        elif str(legacy_url or "").strip():
            entries.append((legacy_label, str(legacy_url).strip()))

    # Ancien libellé « Voir les inscriptions… » : remplacé par le libellé courant
    entries = [(LIBELLE_HELLOASSO if "voir les inscriptions" in lbl.lower() else lbl, u) for lbl, u in entries]

    blocks = []
    for label, url in entries:
        blocks.append(
            f'<div class="boutons"><a class="boutonContenu" href="{html.escape(url, quote=True)}" '
            f'target="_blank" rel="noopener noreferrer">{html.escape(label, quote=False)}</a></div>'
        )

    return "\n".join(blocks)


def generate_shtml_from_yaml(
    yaml_path: Path, output_path: Path | None = None, include_brouillons: bool = False
) -> Path | None:
    if yaml_path.name.lower() in FICHIERS_CONFIG:
        return None  # categories.yml décrit les pavés de l'accueil : ce n'est pas une activité

    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}

    if bool(data.get("brouillon", False)) and not include_brouillons:
        return None

    # Le nom du fichier HTML suit le nom du fichier YAML (ex: aviron.yml -> aviron.shtml)
    slug = yaml_path.stem
    if output_path is None:
        output_path = yaml_path.with_suffix(".shtml")

    titre = data.get("titre") or slug.replace("-", " ").title()
    titre_escaped = html.escape(titre)

    meta_description = html.escape(
        data.get("meta_description")
        or f"{titre} : activité de l'association GAMA (GrandAlpe Multi-Activités)."
    )
    accroche_escaped = html.escape(data.get("accroche", ""))

    # Catégorie (sports, culture, loisirs, musique)
    cat_key = str(data.get("categorie", "sports")).strip().lower()
    cat_info = generate_menu_activites.info_categorie(RACINE, cat_key) or CATEGORIES.get(
        cat_key,
        {
            "label": data.get("categorie_label", cat_key.capitalize()),
            "url": data.get("categorie_url", f"{cat_key}.shtml"),
            "css_class": f"cat-{cat_key}",
        },
    )

    bandeau = html.escape(data.get("bandeau", f"/images/{slug}_2000x260.jpg"))
    email_contact = data.get("email_contact", EMAIL_CONTACT_DEFAUT)

    # Blocs de l'accordéon (accepte "infos-pratiques" ou "infos_pratiques")
    blocks = data.get("sections") or data.get("blocks") or data
    descriptif_html = render_block_html(blocks.get("descriptif"))

    raw_docs = data.get("document") if "document" in data else (
        data.get("documents") if "documents" in data else (
            blocks.get("document") or blocks.get("documents")
        )
    )
    documents_html = render_documents_html(raw_docs)

    tarifs_html = render_block_html(blocks.get("tarifs"))
    infos_raw = blocks.get("infos-pratiques") or blocks.get("infos_pratiques")
    infos_pratiques_html = render_block_html(infos_raw)

    subject_contact = quote(f"{titre} - demande d'information")
    default_contact = (
        f"<p>Une question sur <strong>{titre_escaped}</strong> ? Écrivez-nous.</p>\n"
        f'<p><a class="boutonContenu" href="mailto:{html.escape(email_contact)}?subject={subject_contact}">'
        f"Contacter GAMA par e-mail</a></p>"
    )
    contact_html = render_block_html(blocks.get("contact"), default_html=default_contact)
    if data.get("email_contact"):  # imposé seulement si le .yml le demande ; sinon les adresses écrites dans le bloc sont respectées
        contact_html = forcer_adresse_contact(contact_html, email_contact)

    # Section HelloAsso
    helloasso = data.get("helloasso") or {}
    helloasso_adhesion_url = html.escape(
        helloasso.get(
            "adhesion_url",
            "https://www.helloasso.com/associations/ashpg-interce/adhesions/adhesion-2026-2027-1",
        )
    )
    helloasso_activites_html = render_helloasso_activites_html(helloasso)
    if helloasso_activites_html:            # aucune entrée HelloAsso : ni titre ni bouton (la zone reste, vide, pour maj_inscriptions.py)
        helloasso_activites_html = "<h3>2. S'inscrire à l'activité</h3>\n" + helloasso_activites_html

    if data.get("adhesion_enfants_gratuite", False):
        subject_enfant = quote(f"Code adhésion enfant d'adhérent - {titre}")
        info_enfants_helloasso = (
            f'<p class="info-helloasso"><strong>Enfants d\'adhérents :</strong> '
            f"adhésion gratuite sur cette activité. "
            f'<a href="mailto:{html.escape(email_contact)}?subject={subject_enfant}">'
            f"Contactez GAMA</a> pour obtenir le code de réduction ; l'adhésion reste obligatoire (assurance et administratif).</p>"
        )
    else:
        info_enfants_helloasso = ""

    # Accordéons : un bloc sans contenu n'est pas affiché du tout (ni titre ni cadre)
    acc_descriptif = bloc_accordeon("descriptif", "Descriptif", f"{descriptif_html}\n{documents_html}", ouvert=True)
    acc_tarifs = bloc_accordeon("tarifs", "Tarifs", tarifs_html)
    acc_infos = bloc_accordeon("infos-pratiques", "Infos pratiques", infos_pratiques_html)
    acc_contact = bloc_accordeon("contact", "Contact", contact_html)

    rendered = HTML_TEMPLATE.format(
        acc_descriptif=acc_descriptif, acc_tarifs=acc_tarifs, acc_infos=acc_infos, acc_contact=acc_contact,
        meta_description=meta_description,
        titre_escaped=titre_escaped,
        slug=html.escape(slug),
        cat_url=html.escape(cat_info["url"]),
        cat_label=html.escape(cat_info["label"]),
        cat_class=html.escape(cat_info["css_class"]),
        bandeau=bandeau,
        accroche_escaped=accroche_escaped,
        descriptif_html=descriptif_html,
        documents_html=documents_html,
        tarifs_html=tarifs_html,
        infos_pratiques_html=infos_pratiques_html,
        contact_html=contact_html,
        helloasso_adhesion_url=helloasso_adhesion_url,
        helloasso_activites_html=helloasso_activites_html,
        info_enfants_helloasso=info_enfants_helloasso,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    rendered = a11y_tableaux.accessibiliser(rendered)  # légende masquée + scope sur les <th>
    rendered, _ = courriel.masquer_html(rendered)  # aucune adresse e-mail en clair dans la page
    output_path.write_text(rendered, encoding="utf-8")
    return output_path


def main():
    parser = argparse.ArgumentParser(
        description="Génère les pages HTML d'activités GAMA à partir de fichiers YAML."
    )
    parser.add_argument(
        "yaml_files",
        nargs="+",
        type=Path,
        help="Un ou plusieurs fichiers YAML (ex: aviron.yml)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Chemin du fichier HTML de sortie (uniquement si un seul fichier YAML est fourni)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Répertoire de destination des fichiers HTML générés",
    )
    parser.add_argument(
        "--include-brouillons",
        action="store_true",
        help="Génère également les activités marquées `brouillon: true`",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Racine du site (contient activites/ et includes/) ; défaut : dossier parent de scripts/",
    )
    parser.add_argument(
        "--sans-menu",
        action="store_true",
        help="Ne régénère pas includes/activites.shtml (pavés de la page d'accueil)",
    )
    args = parser.parse_args()
    global RACINE
    if args.root:
        RACINE = args.root.resolve()

    if args.output and len(args.yaml_files) > 1:
        parser.error("L'option -o/--output ne peut être utilisée qu'avec un seul fichier YAML.")

    for yml in args.yaml_files:
        if not yml.exists():
            print(f"Fichier introuvable : {yml}", file=sys.stderr)
            continue
        if args.output:
            out = args.output
        elif args.out_dir:
            out = args.out_dir / f"{yml.stem}.shtml"
        else:
            out = yml.with_suffix(".shtml")

        generated = generate_shtml_from_yaml(yml, out, include_brouillons=args.include_brouillons)
        if generated is None:
            print(f"Ignoré (brouillon ou fichier de configuration) : {yml}")
        else:
            print(f"Généré : {generated}")

    # Les pavés de la page d'accueil listent les activités : on les met à jour à chaque génération.
    if not args.sans_menu and (RACINE / generate_menu_activites.CATEGORIES_REL).exists():
        generate_menu_activites.ecrire_include(RACINE)


if __name__ == "__main__":
    main()
