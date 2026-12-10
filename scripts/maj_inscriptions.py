#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""maj_inscriptions.py : met à jour les inscriptions HelloAsso (billetteries et adhésions,
publiques ou privées) affichées sur les pages d'activité du site GAMA.

  1. python3 scripts/maj_inscriptions.py formulaires
       interroge l'API HelloAsso (variables HELLOASSO_CLIENT_ID / HELLOASSO_CLIENT_SECRET, comme
       l'appli Flask), rattache chaque formulaire à son activité d'après son titre, et met à jour
       helloasso.json (que l'on peut aussi corriger à la main : titre, url, prix, periode).
  2. python3 scripts/maj_inscriptions.py appliquer
       réécrit les blocs « S'inscrire » des pages d'activité (zones entre repères <!-- helloasso:… -->).
       Le reste des pages n'est pas touché ; relancer le script est sans danger.

À lancer APRÈS generate_activite.py (qui régénère les pages avec les valeurs des .yml) :
  - le bloc « adhésion » n'est réécrit que si helloasso.json contient une adhésion générale ;
  - le bloc « activité » n'est réécrit que pour les activités dont helloasso.json connaît des formulaires
    (les autres gardent ce qui est défini dans leur .yml).

Le site est repéré à partir de l'emplacement du script (dossier parent de scripts/) ; --site permet d'en
indiquer un autre. helloasso.json est lu / écrit à la racine du site par défaut.
Format de helloasso.json : voir le fichier fourni avec le site.
"""
import argparse
import glob
import html as _html
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import quote

# Racine du site : dossier parent de scripts/ (indépendante du répertoire courant)
RACINE = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(Path(__file__).resolve().parent))
import courriel  # adresses e-mail masquées contre le spam (data-mel-*, voir scripts/courriel.py)

DEFAULT_ORG_URL = "https://www.helloasso.com/associations/ashpg-interce"


def _e(s):
    return _html.escape(str(s), quote=True)


def org_url(ha):
    return (ha or {}).get("url_organisation") or DEFAULT_ORG_URL


CONTACT_MAIL = "contact_at_assoc-gama.fr"


def contact_mail(ha):
    return (ha or {}).get("contact") or CONTACT_MAIL


def enfants_gratuits(ha, slug):
    return bool(slug) and slug in ((ha or {}).get("enfants_adherents_gratuits") or [])


def mailto_code_enfant(ha, titre=""):
    sujet = "Code adhésion enfant d'adhérent" + (f" - {titre}" if titre else "")
    return f"mailto:{contact_mail(ha)}?subject={quote(sujet)}"


def adhesion_region(ha, slug=None, titre="", enfants_gratuits_force=False):
    """Étape 1 : adhérer à GAMA (formulaire d'adhésion HelloAsso, sinon page de l'association).
    enfants_gratuits_force : garde le message « enfants d'adhérents » déjà présent sur la page (clé du .yml)."""
    url = ((ha or {}).get("adhesion") or {}).get("url") or org_url(ha)
    enfants = ""
    if enfants_gratuits(ha, slug) or enfants_gratuits_force:
        enfants = ('\n<p class="info-helloasso"><strong>Enfants d\'adhérents :</strong> adhésion gratuite sur cette activité. '
                   f'<a href="{_e(mailto_code_enfant(ha, titre))}">Contactez GAMA</a> pour obtenir le code de réduction ; '
                   "l'adhésion reste obligatoire (assurance et administratif).</p>")
    return ("<h3>1. Adhérer à GAMA</h3>\n"
            f'<div class="boutons"><a class="boutonContenu" href="{_e(url)}" target="_blank" '
            f'rel="noopener noreferrer">Adhérer à GAMA sur HelloAsso</a></div>' + enfants + "\n"
            f'<p class="info-helloasso">Besoin d\'en savoir plus ? '
            '<a href="/gama/pourquoi-adherer.shtml">Pourquoi adhérer à l\'association GAMA</a></p>')


def _bouton(url, label, petit=False):
    cls = "boutonContenu petit" if petit else "boutonContenu"
    return (f'<a class="{cls}" href="{_e(url)}" target="_blank" rel="noopener noreferrer">{_e(label)}</a>')


def activity_region(ha, slug, had_cms_registration=False):
    """Étape 2 complète : titre + billetteries ; rien du tout s'il n'y a aucune entrée HelloAsso."""
    corps = _activity_region_corps(ha, slug, had_cms_registration)
    return ("<h3>2. S'inscrire à l'activité</h3>\n" + corps) if corps else ""


def _activity_region_corps(ha, slug, had_cms_registration=False):
    """Étape 2 : billetteries / adhésions HelloAsso de l'activité (ou lien générique si
    l'ancienne inscription passait par le CMS et que le formulaire n'est pas encore connu)."""
    forms = ((ha or {}).get("activites") or {}).get(slug) or []
    if not forms:
        if had_cms_registration:
            return '<div class="boutons">' + _bouton(org_url(ha), "Voir les inscriptions sur HelloAsso") + "</div>"
        return ""

    def label(f):
        return "Adhérer à l'activité sur HelloAsso" if f.get("type") == "adhesion" else "S'inscrire sur HelloAsso"

    def infos(f):
        return " · ".join(x for x in (f.get("prix"), f.get("periode")) if x)

    if len(forms) == 1:
        f = forms[0]
        i = infos(f)
        return ('<div class="ha-formulaire">'
                f'<p><strong>{_e(f.get("titre") or "Inscription")}</strong>'
                + (f'<br><span class="ha-infos">{_e(i)}</span>' if i else "") + "</p>"
                f'<div class="boutons">{_bouton(f.get("url") or org_url(ha), label(f))}</div></div>')
    items = []
    for f in forms:
        i = infos(f)
        items.append('<li><span class="ha-titre">' + _e(f.get("titre") or "Inscription")
                     + (f' <span class="ha-infos">({_e(i)})</span>' if i else "") + "</span> "
                     + _bouton(f.get("url") or org_url(ha), "Adhérer" if f.get("type") == "adhesion" else "S'inscrire", petit=True) + "</li>")
    return '<ul class="ha-liste">\n' + "\n".join(items) + "\n</ul>"


def cta_block(ha):
    """Encadré d'appel à l'action pour les pages d'adhésion."""
    return ('<div class="helloasso-cta">\n<p><strong>Adhésion et inscriptions en ligne sur HelloAsso</strong></p>\n'
            "<p>Les formulaires d'adhésion et d'inscription aux activités de GAMA sont disponibles sur la page "
            "de l'association sur HelloAsso.</p>\n"
            f'<p><a class="boutonContenu" href="{_e(org_url(ha))}" target="_blank" rel="noopener noreferrer">'
            "Adhérer et s'inscrire sur HelloAsso</a></p>\n</div>")


# ==========================================================================
# Script
# ==========================================================================
API = "https://api.helloasso.com"
TYPE_PATH = {"Event": "evenements", "Membership": "adhesions", "Shop": "boutiques",
             "PaymentForm": "paiements", "Crowdfunding": "collectes"}

# activité (nom de la page) -> mots-clés cherchés dans le titre / l'adresse du formulaire
# (le premier qui correspond gagne ; « ski de fond » est testé avant « montagne »).
KEYWORDS = {
    "ski-de-fond": ["ski de fond", "nordique", "skating"],
    "montagne-ski-rando": ["montagne", "ski rando", "raid", "nivologie", "dva", "cycle"],
    "plongee": ["plongee", "fosse", "plongeur"],
    "tennis": ["tennis"], "foot-loisir": ["foot", "football"],
    "spectacles-coups-de-coeur": ["spectacle", "spectacles", "coup de coeur", "coups de coeur"],
    "visites-de-musees": ["musee", "musees"],
    "guitare": ["guitare"], "chant": ["chant", "piano"], "club-orchestre": ["orchestre"],
    "badminton": ["badminton"], "basket-ball": ["basket"], "handball": ["handball", "hand ball"],
    "volley-ball": ["volley"], "quad-rugby": ["quad", "rugby"],
    "karate-do": ["karate"], "yoga": ["yoga"], "tai-chi": ["tai chi", "taichi"],
    "hit-et-forme": ["hit et forme", "hit forme", "hit"], "golf": ["golf"], "voile": ["voile"],
    "escalade": ["escalade"], "couture": ["couture"], "apiculture": ["apiculture", "abeille"],
    "ludotheque": ["ludotheque"], "club-photo-drone": ["photo", "drone"],
    "impression-oasis": ["oasis", "impression"], "athletic-club": ["athletic", "course a pied"],
    "harmonisation-energetique": ["harmonisation", "energetique"], "massage": ["massage"],
    "pret-de-materiel-bricolage": ["bricolage", "pret de materiel"],
    "evenements": ["noel", "speculos", "evenement"],
}


def sans_accents(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def activite_de(titre, slug_formulaire=""):
    texte = " " + sans_accents(titre + " " + slug_formulaire) + " "
    for activite, mots in KEYWORDS.items():
        if any(f" {m} " in texte for m in mots):
            return activite
    return None


# -- API ------------------------------------------------------------------
def jeton(client_id, client_secret):
    import requests
    r = requests.post(f"{API}/oauth2/token",
                      data={"client_id": client_id, "client_secret": client_secret, "grant_type": "client_credentials"},
                      headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30)
    r.raise_for_status()
    return r.json()["access_token"]


def lire_formulaires(org, token):
    """Tous les formulaires de l'association (publics et privés), avec pagination."""
    import requests
    out, params = [], {"pageSize": 100}
    while True:
        r = requests.get(f"{API}/v5/organizations/{org}/forms", params=params,
                         headers={"Authorization": f"Bearer {token}"}, timeout=60)
        r.raise_for_status()
        data = r.json()
        out += data.get("data", [])
        nxt = (data.get("pagination") or {}).get("continuationToken")
        if not data.get("data") or not nxt:
            return out
        params["continuationToken"] = nxt


def url_publique(org, f):
    if f.get("url"):
        return f["url"]
    chemin = TYPE_PATH.get(f.get("formType"))
    return f"https://www.helloasso.com/associations/{org}/{chemin}/{f.get('formSlug')}" if chemin else None


def periode(f):
    def jj(d):
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", d or "")
        return f"{m.group(3)}/{m.group(2)}/{m.group(1)}" if m else None
    a, b = jj(f.get("startDate")), jj(f.get("endDate"))
    return f"du {a} au {b}" if a and b else None


def fusionner(ha, formulaires, org, purger=False):
    """Ajoute / met à jour les formulaires dans ha (sans perdre les prix saisis à la main)."""
    ha.setdefault("organisation", org)
    ha.setdefault("url_organisation", f"https://www.helloasso.com/associations/{org}")
    ha.setdefault("activites", {})
    ha["_non_attribues"] = []
    candidats_adhesion = []
    vus = set()
    for f in formulaires:
        if f.get("state") in ("Draft", "Disabled"):
            continue
        url = url_publique(org, f)
        if not url or f.get("formType") in ("Donation", "Crowdfunding"):
            continue
        vus.add(url)
        titre = f.get("title") or f.get("formSlug")
        activite = activite_de(titre, f.get("formSlug", ""))
        type_ = "adhesion" if f.get("formType") == "Membership" else "evenement"
        if activite is None:
            if type_ == "adhesion":
                candidats_adhesion.append((f.get("startDate") or "", titre, url))
            else:
                ha["_non_attribues"].append({"titre": titre, "type": type_, "url": url})
            continue
        liste = ha["activites"].setdefault(activite, [])
        existant = (next((e for e in liste if e.get("url") == url), None)
                    # entrée saisie à la main sans URL : on la complète au lieu de la dupliquer
                    or next((e for e in liste if not e.get("url") and sans_accents(e.get("titre", "")) == sans_accents(titre)), None))
        if existant is None:
            existant = {}
            liste.append(existant)
        existant.update({"titre": titre, "type": type_, "url": url})
        p = periode(f)
        if p and not existant.get("periode"):
            existant["periode"] = p
    if candidats_adhesion:
        candidats_adhesion.sort(reverse=True)
        _, titre, url = candidats_adhesion[0]
        ha["adhesion"] = {"titre": titre, "url": url}
        if len(candidats_adhesion) > 1:
            ha["_autres_adhesions"] = [{"titre": t, "url": u} for _, t, u in candidats_adhesion[1:]]
    if purger:
        for act, liste in list(ha["activites"].items()):
            ha["activites"][act] = [e for e in liste if not e.get("url") or e["url"] in vus]
            if not ha["activites"][act]:
                del ha["activites"][act]
    return ha


# -- application sur les pages -----------------------------------------------------
def region(texte, nom, contenu):
    rx = re.compile(rf"(<!-- helloasso:{nom}:debut -->\n).*?(\n<!-- helloasso:{nom}:fin -->)", re.S)
    return rx.sub(lambda m: m.group(1) + contenu + m.group(2), texte, count=1)


def lire_region(texte, nom):
    m = re.search(rf"<!-- helloasso:{nom}:debut -->\n(.*?)\n<!-- helloasso:{nom}:fin -->", texte, re.S)
    return m.group(1) if m else ""


def appliquer(ha, racine, simulation=False):
    """Réécrit les zones helloasso des pages activites/*.shtml ; retourne la liste des pages modifiées."""
    modifiees = []
    adhesion_connue = bool((ha.get("adhesion") or {}).get("url"))
    for chemin in sorted(glob.glob(os.path.join(racine, "activites", "*.shtml"))):
        slug = os.path.splitext(os.path.basename(chemin))[0]
        t = open(chemin, encoding="utf-8").read()
        if "<!-- helloasso:activite:debut -->" not in t:
            continue
        h1 = re.search(r"<h1>(.*?)</h1>", t, re.S)
        titre = _html.unescape(re.sub(r"<[^>]+>", "", h1.group(1))).strip() if h1 else ""
        n = t
        if adhesion_connue:
            garde_enfants = "Enfants d'adhérents" in lire_region(t, "adhesion")   # message posé par le .yml
            n = region(n, "adhesion", adhesion_region(ha, slug, titre, garde_enfants))
        if (ha.get("activites") or {}).get(slug):
            n = region(n, "activite", activity_region(ha, slug))
            # formulaire connu : plus de bouton e-mail de secours
            n = re.sub(r'<a class="boutonContenu fallback"[^>]*>.*?</a>', "", n, flags=re.S)
            n = n.replace('<div class="boutons autres"></div>\n', "")
        n, _ = courriel.masquer_html(n)   # aucune adresse e-mail en clair dans la page
        if n != t:
            modifiees.append(slug)
            if not simulation:
                open(chemin, "w", encoding="utf-8").write(n)
    return modifiees


def main():
    p = argparse.ArgumentParser(description="Met à jour les inscriptions HelloAsso des pages d'activité du site GAMA.",
                                epilog="Exemples :\n  python3 scripts/maj_inscriptions.py formulaires\n  python3 scripts/maj_inscriptions.py appliquer --simulation",
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("formulaires", help="lit les formulaires sur HelloAsso et met à jour helloasso.json")
    f.add_argument("--org", default=os.getenv("HELLOASSO_ORGANIZATION_SLUG", "ashpg-interce"))
    f.add_argument("--json", type=Path, default=None, help="défaut : <racine>/helloasso.json")
    f.add_argument("--purger", action="store_true", help="retire du JSON les formulaires qui n'existent plus sur HelloAsso")
    a = sub.add_parser("appliquer", help="réécrit les blocs d'inscription des pages d'après helloasso.json")
    a.add_argument("--json", type=Path, default=None, help="défaut : <site>/helloasso.json")
    a.add_argument("--site", type=Path, default=RACINE, help="racine du site (défaut : dossier parent de scripts/)")
    a.add_argument("--simulation", action="store_true", help="n'écrit rien, liste seulement les pages concernées")
    args = p.parse_args()

    racine = args.site if args.cmd == "appliquer" else RACINE
    args.json = args.json or racine / "helloasso.json"
    ha = json.load(open(args.json, encoding="utf-8")) if os.path.exists(args.json) else {}
    if args.cmd == "formulaires":
        cid, secret = os.getenv("HELLOASSO_CLIENT_ID"), os.getenv("HELLOASSO_CLIENT_SECRET")
        if not (cid and secret):
            sys.exit("Variables HELLOASSO_CLIENT_ID et HELLOASSO_CLIENT_SECRET à renseigner (comme pour l'appli Flask).")
        formulaires = lire_formulaires(args.org, jeton(cid, secret))
        ha = fusionner(ha, formulaires, args.org, args.purger)
        json.dump(ha, open(args.json, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        n = sum(len(v) for v in ha["activites"].values())
        print(f"{len(formulaires)} formulaires lus ; {n} rattachés à {len(ha['activites'])} activités -> {args.json}")
        print("Adhésion générale :", (ha.get("adhesion") or {}).get("url") or "non trouvée (à renseigner à la main)")
        for x in ha.get("_non_attribues", []):
            print("  à rattacher à la main :", x["titre"], "->", x["url"])
        print("Étape suivante : python3 scripts/maj_inscriptions.py appliquer")
    else:
        if not ha:
            sys.exit(f"{args.json} introuvable.")
        mod = appliquer(ha, args.site, args.simulation)
        print(("À modifier" if args.simulation else "Modifiées"), f": {len(mod)} page(s)", ", ".join(mod))


if __name__ == "__main__":
    main()
