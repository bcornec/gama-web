#!/usr/bin/env python3
"""
Générateur de pages Bons Plans / Partenaires GAMA (1 fiche par partenaire + page index en cartes)
à partir de fichiers YAML (HTML brut ou Markdown), sur le même modèle CSS que les activités.

Usage (depuis n'importe quel répertoire : la racine du site est déduite de l'emplacement du script) :
    python3 scripts/generate_partenaire.py                       # toutes les fiches de partenaires/*.yml + l'index
    python3 scripts/generate_partenaire.py partenaires/horizon-montagne.yml
    python3 scripts/generate_partenaire.py --root /chemin/du/site
    python3 scripts/generate_partenaire.py partenaires/*.yml --out-dir partenaires/ --index gama/bons-plans.shtml

La page index (gama/bons-plans.shtml) reprend toujours TOUS les partenaires du dossier des .yml,
même si une seule fiche est régénérée.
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

# Racine du site (contient partenaires/ et gama/) : déduite de l'emplacement du script (scripts/..),
# donc indépendante du répertoire courant. Modifiable avec --root.
RACINE = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(Path(__file__).resolve().parent))
import courriel  # adresses e-mail masquées contre le spam (data-mel-*, voir scripts/courriel.py)

# Adresse de contact par défaut (clé « email_contact » d'un .yml pour la remplacer)
EMAIL_CONTACT_DEFAUT = "contact_at_assoc-gama.fr"


PARTNER_HTML_TEMPLATE = """<!DOCTYPE html>
<!-- Fichier généré par scripts/generate_partenaire.py à partir de partenaires/*.yml : ne pas modifier à la main. -->
<html lang="fr" class="no-js">
<head>
<!--#include virtual="/includes/head.html" -->
    <meta name="description" content="{meta_description}">
    <title>{titre_escaped} - Bons Plans Association GAMA</title>
    <link rel="canonical" href="https://www.assoc-gama.fr/partenaires/{slug}.shtml">
<!--#include virtual="/includes/style.html" -->
</head>
<body class="activite-page">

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
{action_principale_html}
<button type="button" id="acc-toggle-all" hidden>Tout déplier</button>
</div>
<div class="accordeon">
{acc_descriptif}{acc_avantages}{acc_modalites}{acc_contact}</div>

<section class="activite-inscription" id="offre">
<h2>Profiter de ce bon plan</h2>
<p class="info-helloasso"><strong>Réservé aux adhérents GAMA :</strong> pensez à vous munir de votre carte d'adhérent de l'année en cours ou de votre justificatif employeur selon les modalités du partenaire.</p>
{liens_offre_html}
<div class="boutons autres"><a class="boutonContenu fallback" href="mailto:{email_contact}?subject={subject_contact}">Une question sur ce partenaire ? Contacter GAMA</a></div>
</section>
<p class="activite-retour"><a class="boutonContenu back" href="{retour_url}">&lt; Retour aux Bons Plans</a></p>
</div>
</div>
</div>
</div>
</div>
<!--#include virtual="/includes/footer.html" -->
</body>
</html>
"""


INDEX_CARDS_TEMPLATE = """<!DOCTYPE html>
<!-- Fichier généré par scripts/generate_partenaire.py à partir de partenaires/*.yml : ne pas modifier à la main. -->
<html lang="fr" class="no-js">
<head>
    <meta name="description" content="Bons Plans et avantages partenaires pour les adhérents de l&#x27;association GAMA (GrandAlpe Multi-Activités).">
    <title>Bons Plans - Association GAMA</title>
    <link rel="canonical" href="https://www.assoc-gama.fr/gama/bons-plans.shtml">
<!--#include virtual="/includes/head.html" -->
<!--#include virtual="/includes/style.html" -->
</head>
<body class="activite-page">

<!--#include virtual="/includes/menu.html" -->

<div id="gama-site-body">
<div id="gama-site-container">
<div id="gama-site-content">
<div class="activite cat-association">
<div class="activite-bandeau"><img src="/images/bandeau-tous-les-avantages-2.jpg" alt="" onerror="this.parentNode.className+=' no-img';this.parentNode.removeChild(this)"></div>
<div class="gama-conteneur">
<header class="activite-entete">
<h1>Bons Plans &amp; Partenaires</h1>
<p class="activite-accroche">Découvrez les offres exclusives et remises négociées auprès de nos partenaires pour les adhérents GAMA.</p>
</header>

<div class="partenaires-grille">
{cartes_html}
</div>

<p class="activite-retour"><a class="boutonContenu back" href="/index.shtml">&lt; Retour</a></p>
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
    text = re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)",
        lambda m: f'<a href="{html.escape(m.group(2), quote=True)}">{m.group(1)}</a>',
        text,
    )
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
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

        if re.match(r"^<(p|h[1-6]|ul|ol|li|div|blockquote|table|hr)\b", line, re.I):
            flush_para()
            close_lists()
            out.append(line)
            continue

        m_head = re.match(r"^(#{1,4})\s+(.+)$", line)
        if m_head:
            flush_para()
            close_lists()
            lvl = len(m_head.group(1))
            out.append(f"<h{lvl}>{_inline_markdown(m_head.group(2))}</h{lvl}>")
            continue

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

    if _md_lib is not None:
        return _md_lib.markdown(raw_text, extensions=["extra", "sane_lists"])

    return _simple_markdown_to_html(raw_text)


def render_documents_html(raw_docs) -> str:
    """
    Génère les boutons/liens de documents à partir du tag YAML `document` (ou `documents`).
    Formats acceptés :
      - Liste d'objets : [{"label": "Doc 1", "url": "..."}, ...]
      - Dictionnaire unique : {"label": "Doc 1", "url": "..."}
      - Chaîne simple : "/docs/..."
    """
    if not raw_docs:
        return ""

    if isinstance(raw_docs, (dict, str)):
        items = [raw_docs]
    elif isinstance(raw_docs, list):
        items = raw_docs
    else:
        return ""

    buttons = []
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

        buttons.append(
            f'<a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer" '
            f'class="boutonContenu">{html.escape(label)}</a>'
        )

    if not buttons:
        return ""

    return '<div class="boutons">\n' + "\n".join(buttons) + "\n</div>"


def render_liens_offre_html(data: dict) -> str:
    """
    Génère les boutons principaux vers le site ou les offres du partenaire.
    Accepte :
      - `liens:` ou `offres:` : liste d'objets {label / titre, url}
      - `site_url:` (chaîne) et `site_label:` (optionnel, défaut: "Découvrir le partenaire")
    """
    entries = []
    raw_liens = data.get("liens") or data.get("offres")
    if isinstance(raw_liens, list):
        for item in raw_liens:
            if isinstance(item, dict):
                url = str(item.get("url") or "").strip()
                label = str(item.get("label") or item.get("titre") or "Je découvre").strip()
                if url:
                    entries.append((label, url))
            elif isinstance(item, str) and item.strip():
                entries.append(("Je découvre", item.strip()))

    site_url = str(data.get("site_url") or "").strip()
    if site_url and not any(u == site_url for _, u in entries):
        site_label = str(data.get("site_label") or "Je découvre le site du partenaire").strip()
        entries.insert(0, (site_label, site_url))

    if not entries:
        return ""

    blocks = []
    for label, url in entries:
        blocks.append(
            f'<div class="boutons"><a class="boutonContenu" href="{html.escape(url, quote=True)}" '
            f'target="_blank" rel="noopener noreferrer">{html.escape(label)}</a></div>'
        )
    return "\n".join(blocks)


def parse_partner_yaml(yaml_path: Path) -> dict:
    """Lit et normalise les métadonnées d'un fichier YAML partenaire."""
    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
    slug = yaml_path.stem

    titre = str(data.get("titre") or slug.replace("-", " ").title()).strip()
    domaine = str(data.get("domaine") or data.get("sous_titre") or "").strip()
    remise = str(data.get("remise") or "").strip()
    code_partenaire = str(data.get("code_partenaire") or data.get("code") or "").strip()
    image = str(data.get("image") or f"/images/{slug}_400_x_400.jpg").strip()
    bandeau = str(data.get("bandeau") or "/images/bandeau-tous-les-avantages-2.jpg").strip()
    accroche = str(data.get("accroche") or domaine).strip()
    resume_carte = str(
        data.get("resume")
        or data.get("meta_description")
        or accroche
        or f"Offre partenaire GAMA avec {titre}."
    ).strip()

    return {
        "slug": slug,
        "data": data,
        "titre": titre,
        "domaine": domaine,
        "remise": remise,
        "code_partenaire": code_partenaire,
        "image": image,
        "bandeau": bandeau,
        "accroche": accroche,
        "resume_carte": resume_carte,
        "ordre": int(data.get("ordre", 100)),
        "brouillon": bool(data.get("brouillon", False)),
    }


def generate_partner_shtml(yaml_path: Path, output_path: Path | None = None, retour_url: str = "/gama/bons-plans.shtml") -> tuple[Path, dict]:
    info = parse_partner_yaml(yaml_path)
    data = info["data"]
    slug = info["slug"]

    if output_path is None:
        output_path = yaml_path.with_suffix(".shtml")

    titre = info["titre"]
    titre_escaped = html.escape(titre)

    meta_description = html.escape(
        data.get("meta_description")
        or f"{titre} : bon plan partenaire de l'association GAMA (GrandAlpe Multi-Activités)."
    )
    accroche_escaped = html.escape(info["accroche"])
    cat_class = html.escape(str(data.get("css_class") or "cat-association").strip())
    bandeau = html.escape(info["bandeau"])
    email_contact = str(data.get("email_contact") or EMAIL_CONTACT_DEFAUT).strip()

    blocks = data.get("sections") or data.get("blocks") or data
    descriptif_html = render_block_html(blocks.get("descriptif"))

    # Intégration de l'image partenaire dans le bloc descriptif (comme sur l'actuel bons-plans.shtml)
    if info["image"]:
        descriptif_bloc_html = (
            '<div class="row">\n'
            '<div class="col-md-5 col-lg-4">\n'
            f'<p class="partenaire-visuel"><img src="{html.escape(info["image"], quote=True)}" alt="{titre_escaped}"></p>\n'
            '</div>\n'
            '<div class="col-md-7 col-lg-8">\n'
            f'{descriptif_html}\n'
            '</div>\n'
            '</div>'
        )
    else:
        descriptif_bloc_html = descriptif_html

    raw_docs = data.get("document") if "document" in data else (
        data.get("documents") if "documents" in data else (
            blocks.get("document") or blocks.get("documents")
        )
    )
    documents_html = render_documents_html(raw_docs)

    # Bloc Avantages / Remises
    avantages_parts = []
    if info["remise"]:
        avantages_parts.append(f"<p><strong>Remise :</strong> {html.escape(info['remise'])}</p>")
    if info["code_partenaire"]:
        avantages_parts.append(f"<p><strong>Code / justificatif :</strong> {html.escape(info['code_partenaire'])}</p>")
    avantages_custom = render_block_html(blocks.get("avantages") or blocks.get("remises"))
    if avantages_custom:
        avantages_parts.append(avantages_custom)
    avantages_html = "\n".join(avantages_parts) or "<p>Consultez le descriptif de l'offre ci-dessus.</p>"

    # Bloc Modalités
    modalites_raw = blocks.get("modalites") or blocks.get("conditions")
    modalites_html = render_block_html(
        modalites_raw,
        default_html="<p>Offre réservée aux adhérents GAMA sur présentation de la carte d'adhérent de l'année en cours.</p>",
    )

    # Bloc Contact
    subject_contact = quote(f"Bon plan {titre} - demande d'information")
    default_contact_parts = [f"<p>Une question sur l'offre <strong>{titre_escaped}</strong> ? Écrivez-nous.</p>"]
    if data.get("adresse"):
        default_contact_parts.append(f"<p><strong>Adresse :</strong> {html.escape(str(data['adresse']))}</p>")
    if data.get("telephone"):
        default_contact_parts.append(f"<p><strong>Téléphone :</strong> {html.escape(str(data['telephone']))}</p>")
    default_contact_parts.append(
        f'<p><a class="boutonContenu" href="mailto:{html.escape(email_contact)}?subject={subject_contact}">'
        f"Contacter GAMA par e-mail</a></p>"
    )
    contact_html = render_block_html(blocks.get("contact"), default_html="\n".join(default_contact_parts))

    liens_offre_html = render_liens_offre_html(data)
    site_url = str(data.get("site_url") or "").strip()
    if site_url:
        action_principale_html = (
            f'<a class="lien-ancre" href="{html.escape(site_url, quote=True)}" '
            f'target="_blank" rel="noopener noreferrer">Site du partenaire &nearr;</a>'
        )
    else:
        action_principale_html = '<a class="lien-ancre" href="#offre">Profiter de l\'offre &darr;</a>'

    # Accordéons : un bloc sans contenu n'est pas affiché du tout (ni titre ni cadre)
    acc_descriptif = bloc_accordeon("descriptif", "Descriptif de l'offre", f"{descriptif_bloc_html}\n{documents_html}", ouvert=True)
    acc_avantages = bloc_accordeon("avantages", "Remises &amp; avantages", avantages_html)
    acc_modalites = bloc_accordeon("modalites", "Modalités &amp; conditions", modalites_html)
    acc_contact = bloc_accordeon("contact", "Contact &amp; accès", contact_html)

    rendered = PARTNER_HTML_TEMPLATE.format(
        acc_descriptif=acc_descriptif, acc_avantages=acc_avantages, acc_modalites=acc_modalites, acc_contact=acc_contact,
        meta_description=meta_description,
        titre_escaped=titre_escaped,
        slug=html.escape(slug),
        cat_class=cat_class,
        bandeau=bandeau,
        accroche_escaped=accroche_escaped,
        action_principale_html=action_principale_html,
        descriptif_bloc_html=descriptif_bloc_html,
        documents_html=documents_html,
        avantages_html=avantages_html,
        modalites_html=modalites_html,
        contact_html=contact_html,
        liens_offre_html=liens_offre_html,
        email_contact=html.escape(email_contact),
        subject_contact=subject_contact,
        retour_url=html.escape(retour_url, quote=True),
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    rendered, _ = courriel.masquer_html(rendered)  # aucune adresse e-mail en clair dans la page
    output_path.write_text(rendered, encoding="utf-8")
    return output_path, info


def generate_cards_index_shtml(partners: list[dict], index_path: Path, page_url_prefix: str = "/partenaires/") -> Path:
    """Génère la page index bons-plans.shtml présentant chaque partenaire sous forme de carte."""
    visible_partners = [p for p in partners if not p["brouillon"]]
    visible_partners.sort(key=lambda p: (p["ordre"], p["titre"].lower()))

    cards = []
    for p in visible_partners:
        slug = p["slug"]
        detail_url = f"{page_url_prefix.rstrip('/')}/{slug}.shtml"
        titre_esc = html.escape(p["titre"])
        domaine_esc = html.escape(p["domaine"])
        resume_esc = html.escape(p["resume_carte"])
        img_esc = html.escape(p["image"], quote=True)

        badge_html = (
            f'<span class="partenaire-carte-badge">{html.escape(p["remise"])}</span>'
            if p["remise"]
            else ""
        )
        domaine_html = (
            f'<p class="partenaire-carte-domaine">{domaine_esc}</p>'
            if domaine_esc
            else ""
        )

        card = f"""<article class="partenaire-carte">
<a class="partenaire-carte-visuel" href="{html.escape(detail_url, quote=True)}">
<img src="{img_esc}" alt="{titre_esc}" loading="lazy">
{badge_html}
</a>
<div class="partenaire-carte-corps">
{domaine_html}
<h2><a href="{html.escape(detail_url, quote=True)}">{titre_esc}</a></h2>
<p class="partenaire-carte-resume">{resume_esc}</p>
<div class="partenaire-carte-pied">
<a class="boutonContenu" href="{html.escape(detail_url, quote=True)}">Voir le bon plan</a>
</div>
</div>
</article>"""
        cards.append(card)

    rendered = INDEX_CARDS_TEMPLATE.format(cartes_html="\n".join(cards))
    index_path.parent.mkdir(parents=True, exist_ok=True)
    rendered, _ = courriel.masquer_html(rendered)
    index_path.write_text(rendered, encoding="utf-8")
    return index_path


def main():
    parser = argparse.ArgumentParser(
        description="Génère les fiches Bons Plans partenaires GAMA et la page index en cartes à partir de fichiers YAML."
    )
    parser.add_argument(
        "yaml_files",
        nargs="*",
        type=Path,
        help="Fichiers YAML partenaires (ex: partenaires/*.yml). Sans argument : tous les .yml de <racine>/partenaires/",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Racine du site (contient partenaires/ et gama/) ; défaut : dossier parent de scripts/",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Répertoire de destination des fiches générées (défaut : <racine>/partenaires/)",
    )
    parser.add_argument(
        "--index",
        type=Path,
        default=None,
        help="Page index en cartes à générer (défaut : <racine>/gama/bons-plans.shtml)",
    )
    parser.add_argument(
        "--url-prefix",
        type=str,
        default="/partenaires/",
        help="Préfixe d'URL des fiches partenaires dans les cartes (défaut: /partenaires/)",
    )
    parser.add_argument(
        "--retour-url",
        type=str,
        default="/gama/bons-plans.shtml",
        help="URL du bouton Retour sur chaque fiche partenaire (défaut: /gama/bons-plans.shtml)",
    )
    args = parser.parse_args()

    root = args.root.resolve() if args.root else RACINE
    # Les chemins explicitement donnés restent relatifs au répertoire courant ; les valeurs par défaut,
    # elles, dépendent de la racine du site.
    out_dir = args.out_dir or root / "partenaires"
    index_path = args.index or root / "gama" / "bons-plans.shtml"
    yaml_files = args.yaml_files or sorted((root / "partenaires").glob("*.yml"))
    if not yaml_files:
        sys.exit(f"Aucun fichier .yml à traiter (cherché dans {root / 'partenaires'}).")

    demandes = []
    for yml in yaml_files:
        if not yml.exists():
            print(f"Fichier introuvable : {yml}", file=sys.stderr)
            continue
        out = out_dir / f"{yml.stem}.shtml"
        generated, info = generate_partner_shtml(yml, out, retour_url=args.retour_url)
        demandes.append(yml.resolve())
        print(f"Fiche partenaire générée : {generated}")

    if demandes:
        # L'index liste tous les partenaires du dossier des .yml, pas seulement ceux qui viennent d'être régénérés.
        dossiers = {y.parent for y in demandes}
        partners_meta = [
            parse_partner_yaml(y)
            for d in sorted(dossiers)
            for y in sorted(d.glob("*.yml"))
        ]
        idx_out = generate_cards_index_shtml(partners_meta, index_path, page_url_prefix=args.url_prefix)
        print(f"Page index en cartes générée : {idx_out} ({len([p for p in partners_meta if not p['brouillon']])} partenaires)")


if __name__ == "__main__":
    main()
