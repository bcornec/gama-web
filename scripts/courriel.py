#!/usr/bin/env python3
"""Adresses e-mail masquées contre le spam, mais cliquables.

Principe : le HTML ne contient JAMAIS d'adresse complète (ni « contact@… », ni « contact_at_… »).
Un lien est écrit ainsi :

    <a href="#" data-mel-u="contact" data-mel-d="assoc-gama.fr" data-mel-s="Sujet facultatif">texte</a>

et une petite fonction de js/gama.js reconstitue le lien mailto: au chargement de la page (si le texte
du lien est vide, elle y met l'adresse). Les robots qui lisent le HTML sans exécuter de JavaScript ne
voient donc aucune adresse ; les visiteurs ont un lien qui fonctionne. Sans JavaScript, une mention
« (contact [arobase] assoc-gama.fr) » reste lisible.

Ce module est utilisé par generate_activite.py, generate_partenaire.py et maj_inscriptions.py (les pages
qu'ils produisent n'ont plus d'adresse en clair), et par fusion_footer.py. Lancé seul, il convertit les
pages écrites à la main :

    python3 scripts/courriel.py --dry-run        # simulation : liste ce qui serait converti
    python3 scripts/courriel.py                  # convertit les .shtml / .html du site
    python3 scripts/courriel.py --root /chemin/du/site

Formes d'adresses reconnues : contact@domaine.fr, contact_at_domaine.fr, contact_atassoc-gama.fr,
contact[at]domaine.fr, contact(at)domaine.fr — dans un lien mailto: ou dans le texte.
"""
import argparse
import html
import re
import sys
from pathlib import Path
from urllib.parse import unquote

RACINE = Path(__file__).resolve().parent.parent

JS_DEBUT = "// >>> adresses e-mail masquées (scripts/courriel.py)"
JS_FIN = "// <<< adresses e-mail masquées"
JS_MEL = """{debut}
// <a href="#" data-mel-u="contact" data-mel-d="assoc-gama.fr" data-mel-s="Sujet (facultatif)">…</a>  ->  lien mailto:
document.addEventListener('DOMContentLoaded', function () {{
    var liens = document.querySelectorAll('a[data-mel-u][data-mel-d]');
    for (var i = 0; i < liens.length; i++) {{
        var a = liens[i];
        var adresse = a.getAttribute('data-mel-u') + '@' + a.getAttribute('data-mel-d');
        var sujet = a.getAttribute('data-mel-s'), q = a.getAttribute('data-mel-q'), params = [];
        if (sujet) params.push('subject=' + encodeURIComponent(sujet));
        if (q) params.push(q);
        a.href = 'mailto:' + adresse + (params.length ? '?' + params.join('&') : '');
        if (!a.textContent.trim()) a.textContent = adresse;   // lien dont le texte est l'adresse elle-même
    }}
}});
{fin}
"""

_DOM = r"[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+"
_UTIL = r"[A-Za-z0-9][A-Za-z0-9._+\-]*?"
# contact@dom | contact_at_dom | contact[at]dom | contact(at)dom | contact_atassoc-gama.fr
RE_ADRESSE = re.compile(
    rf"(?<![\w.+\-])({_UTIL})(?:@|_at_|\[at\]|\(at\)|\[arobase\]|_at(?=assoc-gama\.fr))({_DOM})")
RE_VALIDE = re.compile(rf"^({_UTIL})@({_DOM})$")


def normaliser(adresse: str):
    """'contact_at_assoc-gama.fr' -> ('contact', 'assoc-gama.fr') ; None si ce n'est pas une adresse."""
    adresse = html.unescape(unquote(adresse)).strip()
    m = RE_ADRESSE.fullmatch(adresse)
    return (m.group(1), m.group(2)) if m else None


def _noscript(u, d):
    return f"<noscript> ({u} [arobase] {d})</noscript>"


def lien(adresse: str, texte: str = "", sujet: str = None, requete: str = None, attrs: str = "") -> str:
    """Lien masqué prêt à insérer dans une page (texte vide : l'adresse sera affichée par le JavaScript)."""
    ud = normaliser(adresse)
    if not ud:
        raise ValueError(f"Adresse e-mail non reconnue : {adresse!r}")
    u, d = ud
    a = f'<a{(" " + attrs.strip()) if attrs.strip() else ""} href="#" data-mel-u="{html.escape(u)}" data-mel-d="{html.escape(d)}"'
    if sujet:
        a += f' data-mel-s="{html.escape(sujet)}"'
    if requete:
        a += f' data-mel-q="{html.escape(requete)}"'
    return f"{a}>{texte}</a>{_noscript(u, d)}"


_RE_A = re.compile(
    r"""<a\b((?:[^>"']|"[^"]*"|'[^']*')*?)\bhref=(["'])mailto:([^"']*)\2((?:[^>"']|"[^"]*"|'[^']*')*)>(.*?)</a>(\s*<noscript>.*?</noscript>)?""",
    re.S | re.I)
_RE_JETONS = re.compile(r"(<!--.*?-->|<script\b.*?</script>|<style\b.*?</style>|<noscript\b.*?</noscript>|<a\b.*?</a>|<[^>]+>)", re.S | re.I)


def _anchor(m):
    avant, _, valeur, apres, interieur, deja = m.groups()
    adr, _, query = valeur.partition("?")
    ud = normaliser(adr)
    if not ud:
        return m.group(0)                                  # lien mailto: inconnu : on n'y touche pas
    if deja:                                               # déjà converti (noscript présent) ou presque
        pass
    u, d = ud
    sujet, reste = None, []
    for p in [x for x in html.unescape(query).split("&") if x]:
        k, _, v = p.partition("=")
        if k.lower() == "subject" and sujet is None:
            sujet = unquote(v)
        else:
            reste.append(p)
    txt = re.sub(r"<[^>]+>", "", interieur)
    if RE_ADRESSE.search(txt):                             # le texte du lien est l'adresse : le JS l'affichera
        interieur = ""
    attrs = f'{avant}href="#" data-mel-u="{html.escape(u)}" data-mel-d="{html.escape(d)}"'
    if sujet:
        attrs += f' data-mel-s="{html.escape(sujet)}"'
    if reste:
        attrs += f' data-mel-q="{html.escape("&".join(reste))}"'
    return f"<a {attrs.strip()}{apres}>{interieur}</a>{_noscript(u, d)}"


def masquer_html(texte: str):
    """Remplace dans un fragment/une page HTML toutes les adresses en clair par des liens masqués.
    Retourne (nouveau_texte, nombre_de_conversions). Idempotent."""
    n = 0

    def conv_a(m):
        nonlocal n
        if "data-mel-u" in m.group(1) + m.group(4):
            return m.group(0)
        r = _anchor(m)
        if r != m.group(0):
            n += 1
        return r

    texte = _RE_A.sub(conv_a, texte)

    def conv_texte(m):
        nonlocal n
        n += 1
        u, d = m.group(1), m.group(2)
        return f'<a href="#" data-mel-u="{html.escape(u)}" data-mel-d="{html.escape(d)}"></a>{_noscript(u, d)}'

    morceaux = _RE_JETONS.split(texte)
    for i in range(0, len(morceaux), 2):                   # indices pairs : texte hors balises
        if RE_ADRESSE.search(morceaux[i]):
            morceaux[i] = RE_ADRESSE.sub(conv_texte, morceaux[i])
    return "".join(morceaux), n


def installer_js(js_texte: str) -> str:
    """Ajoute (ou met à jour) la fonction de reconstitution des liens dans le texte de js/gama.js."""
    bloc = JS_MEL.format(debut=JS_DEBUT, fin=JS_FIN)
    m = re.search(r"// >>> adresses e-mail masquées.*?" + re.escape(JS_FIN), js_texte, re.S)
    if m:
        return js_texte[:m.start()] + bloc.rstrip("\n") + js_texte[m.end():]
    return js_texte.rstrip("\n") + "\n\n" + bloc


# --------------------------------------------------------------------------- outil en ligne de commande ----
EXCLUS = {".git", "upload", "build", "inclusions", "js", "css", "scripts", "logs", "favicon", "fonts", "admin", "images"}


def main():
    ap = argparse.ArgumentParser(description="Masque les adresses e-mail des pages .shtml/.html du site.",
                                 epilog=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=RACINE, help="racine du site (défaut : dossier parent de scripts/)")
    ap.add_argument("--dry-run", action="store_true", help="n'écrit rien, liste seulement les conversions")
    args = ap.parse_args()
    root = args.root.resolve()
    total = 0
    for p in sorted(list(root.rglob("*.shtml")) + list(root.rglob("*.html"))):
        rel = p.relative_to(root)
        if rel.parts[0] in EXCLUS or p.name.endswith(".bak"):
            continue
        t = p.read_text(encoding="utf-8")
        nouveau, n = masquer_html(t)
        if n:
            total += n
            print(f"  {n:3} adresse(s)  {rel}")
            if not args.dry_run:
                p.write_text(nouveau, encoding="utf-8")
    js = root / "js" / "gama.js"
    if js.exists():
        t = js.read_text(encoding="utf-8")
        nouveau = installer_js(t)
        if nouveau != t:
            print("  js/gama.js : fonction de reconstitution des liens " + ("à installer" if args.dry_run else "installée"))
            if not args.dry_run:
                js.write_text(nouveau, encoding="utf-8")
    print(f"{total} adresse(s) masquée(s)" + (" (simulation : aucun fichier écrit)" if args.dry_run else ""))
    # contrôle : y a-t-il encore des adresses en clair ?
    restes = []
    for p in sorted(list(root.rglob("*.shtml")) + list(root.rglob("*.html"))):
        rel = p.relative_to(root)
        if rel.parts[0] in EXCLUS or p.name.endswith(".bak"):
            continue
        t = p.read_text(encoding="utf-8") if args.dry_run else p.read_text(encoding="utf-8")
        _, n = masquer_html(t)
        if n and not args.dry_run:
            restes.append(str(rel))
    if restes:
        print("Attention, adresses restantes :", ", ".join(restes))


if __name__ == "__main__":
    main()
