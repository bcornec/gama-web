#!/usr/bin/env python3
"""Génère les pages « cartes » des catégories (activites/<categorie>.shtml)
ET l'include des pavés de la page d'accueil (includes/activites.shtml).

Plus rien n'est lu dans index.shtml : tout vient des données.

  activites/categories.yml   les rubriques (pavés) : ordre, libellé, image, couleur, rangée
  activites/<slug>.yml       les activités : categorie, libelle, ordre, menu, accroche

Pour changer le titre, l'image, la couleur ou l'ordre d'un pavé : éditer categories.yml,
puis relancer ce script. Pour ajouter/déplacer une activité : éditer son .yml
(puis generate_activite.py, ou directement ce script).

Les pages produites utilisent les includes communs du site :
  /includes/head.html, /includes/style.html, /includes/menu.html, /includes/footer.html

Usage :  python3 scripts/generate_categories.py [racine_du_site]
"""
import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_menu_activites as ma

PAGE_TEMPLATE = """<!DOCTYPE html>
<!-- Fichier généré par scripts/generate_categories.py à partir de activites/categories.yml et des activites/*.yml : ne pas modifier à la main. -->
<html lang="fr" class="no-js">
<head>
    <!--#include virtual="/includes/head.html" -->
    <meta name="description" content="{meta_description}">
    <title>{label_esc} - Association GAMA</title>
    <link rel="canonical" href="https://www.assoc-gama.fr/activites/{slug}.shtml">
    <!--#include virtual="/includes/style.html" -->
</head>
<body class="activite-page">

<!--#include virtual="/includes/menu.html" -->

<section id="gama-site-body">

<div id="gama-site-container">
<div id="gama-site-content">
<article class="activite cat-{slug}">
<div class="activite-bandeau no-img"></div>
<div class="gama-conteneur">
<header class="activite-entete">
<h1>{label_esc}</h1>
</header>
<div class="cartes">{cartes}</div>
<p class="activite-retour"><a class="boutonContenu back" href="/index.shtml#container-mes-activites">&lt; Retour à l'accueil</a></p>
</div>
</article>
</div>
</div>
</section>
<!--#include virtual="/includes/footer.html" -->
</body>
</html>
"""

CARTE = '<a class="carte" href="{slug}.shtml"><strong>{titre}</strong><span>{accroche}</span><em>Découvrir &rarr;</em></a>'


def main():
    args = sys.argv[1:]
    root = Path(args[0]).resolve() if args else ma.racine_par_defaut()
    cats = ma.charger_categories(root)
    if not cats:
        sys.exit(f"Aucune catégorie : {root / ma.CATEGORIES_REL} est absent ou vide "
                 f"(fichier de données des pavés : slug, label, image, couleur, rangee).")
    groupes = ma.charger_activites(root)

    for c in cats:
        cartes = "".join(
            CARTE.format(slug=html.escape(a["slug"]),
                         titre=html.escape(a["libelle"], quote=False),
                         accroche=html.escape(a["accroche"], quote=False))
            for a in groupes.get(c["slug"], []))
        page = PAGE_TEMPLATE.format(
            slug=html.escape(c["slug"]), label_esc=html.escape(c["label"], quote=False), cartes=cartes,
            meta_description=f"Activités {c['label'].lower()} de l'association GAMA.".replace('"', "&quot;"))
        out = root / "activites" / f"{c['slug']}.shtml"
        out.write_text(page, encoding="utf-8")
        print(f"{out.relative_to(root)} : {len(groupes.get(c['slug'], []))} activités")

    ma.ecrire_include(root)


if __name__ == "__main__":
    main()
