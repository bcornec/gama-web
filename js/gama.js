// gama.js : comportements communs à toutes les pages (sans jQuery).
(function () {
    'use strict';

    // Menu : sous-menus ouverts au survol (écran large avec souris) ou au clavier ; au 1er appui sur écran tactile large
    function initialiserMenu() {
        var menus = [].slice.call(document.querySelectorAll('#gama-navbar-menu .has-sub-level'));
        if (!menus.length || !window.matchMedia) return;
        var large = window.matchMedia('(min-width: 1024px)');
        var souris = window.matchMedia('(min-width: 1024px) and (hover: hover)');
        function ouvrir(li, ouvert) {
            li.classList.toggle('is-open', ouvert);
            var lien = li.querySelector(':scope > a');
            if (lien) lien.setAttribute('aria-expanded', ouvert ? 'true' : 'false');
        }
        function toutFermer(sauf) { menus.forEach(function (li) { if (li !== sauf) ouvrir(li, false); }); }
        menus.forEach(function (li) {
            li.addEventListener('mouseenter', function () { if (souris.matches) ouvrir(li, true); });
            li.addEventListener('mouseleave', function () { if (souris.matches) ouvrir(li, false); });
            li.addEventListener('focusin', function () { if (large.matches) { toutFermer(li); ouvrir(li, true); } });
            li.addEventListener('focusout', function (e) { if (large.matches && !li.contains(e.relatedTarget)) ouvrir(li, false); });
            var lien = li.querySelector(':scope > a');
            if (lien) lien.addEventListener('click', function (e) {
                if (large.matches && !souris.matches && !li.classList.contains('is-open')) {   // tactile : le 1er appui ouvre
                    e.preventDefault(); toutFermer(li); ouvrir(li, true);
                }
            });
        });
        document.addEventListener('keydown', function (e) { if (e.key === 'Escape') toutFermer(null); });
        document.addEventListener('click', function (e) { if (!e.target.closest('#gama-navbar-menu')) toutFermer(null); });
    }

    document.addEventListener('DOMContentLoaded', function () {
        initialiserMenu();
    });
})();

// Menu mobile (plein écran) : la touche Échap le referme et rend le focus au bouton « menu »
document.addEventListener('DOMContentLoaded', function () {
    var menu = document.getElementById('gama-navbar-menu-collapse');
    var bouton = document.querySelector('#gama-navbar-menu .navbar-toggler');
    if (!menu || !bouton) return;
    document.addEventListener('keydown', function (e) {
        if (e.key !== 'Escape' || !menu.classList.contains('show')) return;
        if (window.bootstrap && window.bootstrap.Collapse) window.bootstrap.Collapse.getOrCreateInstance(menu, { toggle: false }).hide();
        else bouton.click();
        bouton.focus();
    });
});

// >>> adresses e-mail masquées (scripts/courriel.py)
// <a href="#" data-mel-u="contact" data-mel-d="assoc-gama.fr" data-mel-s="Sujet (facultatif)">…</a>  ->  lien mailto:
document.addEventListener('DOMContentLoaded', function () {
    var liens = document.querySelectorAll('a[data-mel-u][data-mel-d]');
    for (var i = 0; i < liens.length; i++) {
        var a = liens[i];
        var adresse = a.getAttribute('data-mel-u') + '@' + a.getAttribute('data-mel-d');
        var sujet = a.getAttribute('data-mel-s'), q = a.getAttribute('data-mel-q'), params = [];
        if (sujet) params.push('subject=' + encodeURIComponent(sujet));
        if (q) params.push(q);
        a.href = 'mailto:' + adresse + (params.length ? '?' + params.join('&') : '');
        if (!a.textContent.trim()) a.textContent = adresse;   // lien dont le texte est l'adresse elle-même
    }
});
// <<< adresses e-mail masquées
