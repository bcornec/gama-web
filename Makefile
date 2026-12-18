# Makefile : génération du site Association GAMA (pages .shtml, include des pavés, plan du site, sitemap.xml)
# Reconstruit uniquement ce dont les sources (.yml, scripts) ont changé.
#
#   make               pages d'activités, fiches partenaires, pages catégories + pavés de l'accueil, plan du site, sitemap.xml
#                      (+ blocs HelloAsso si helloasso.json existe)
#   make formulaires   interroge l'API HelloAsso et met à jour helloasso.json (réseau + identifiants nécessaires)
#   make publish       génère puis publie (scripts/publish_to_OVH)
#   make help          liste des cibles

PYTHON          ?= python3
SITE_ROOT       ?= .
SITE_URL        ?= https://www.assoc-gama.fr

ACTIVITES_DIR   ?= $(SITE_ROOT)/activites
PARTENAIRES_DIR ?= $(SITE_ROOT)/partenaires
GAMA_DIR        ?= $(SITE_ROOT)/gama
INCLUDES_DIR    ?= $(SITE_ROOT)/includes

CATEGORIES_YML  ?= $(ACTIVITES_DIR)/categories.yml
SITEMAP_YML     ?= $(GAMA_DIR)/sitemap.yml
HELLOASSO_JSON  ?= $(SITE_ROOT)/helloasso.json

# Scripts (un changement de script reconstruit les pages concernées)
GEN_ACTIVITE    ?= $(SITE_ROOT)/scripts/generate_activite.py
GEN_PARTENAIRE  ?= $(SITE_ROOT)/scripts/generate_partenaire.py
GEN_CATEGORIES  ?= $(SITE_ROOT)/scripts/generate_categories.py
GEN_MENU        ?= $(SITE_ROOT)/scripts/generate_menu_activites.py
GEN_PLAN        ?= $(SITE_ROOT)/scripts/generate_plan_du_site.py
MAJ_INSCRIPTIONS?= $(SITE_ROOT)/scripts/maj_inscriptions.py
DEPLOY_SITE     ?= $(SITE_ROOT)/scripts/publish_to_OVH
CHECK_YAML      ?= $(SITE_ROOT)/scripts/verifier_yaml.sh

# Sources
ACTIVITES_YML   := $(filter-out $(CATEGORIES_YML), $(wildcard $(ACTIVITES_DIR)/*.yml))
PARTENAIRES_YML := $(wildcard $(PARTENAIRES_DIR)/*.yml)
ALL_YML         := $(CATEGORIES_YML) $(SITEMAP_YML) $(ACTIVITES_YML) $(PARTENAIRES_YML)

# Fiches « brouillon: true » : un seul appel Python pour toutes les fiches (rapide)
BROUILLONS := $(shell $(PYTHON) -c 'import sys, yaml; [print(p) for p in sys.argv[1:] if isinstance((yaml.safe_load(open(p, encoding="utf-8")) or {}), dict) and (yaml.safe_load(open(p, encoding="utf-8")) or {}).get("brouillon")]' $(ACTIVITES_YML) $(PARTENAIRES_YML))
ACTIVITES_ACTIVES   := $(filter-out $(BROUILLONS), $(ACTIVITES_YML))
PARTENAIRES_ACTIFS  := $(filter-out $(BROUILLONS), $(PARTENAIRES_YML))

# Fichiers produits
ACTIVITES_SHTML   := $(patsubst %.yml,%.shtml,$(ACTIVITES_ACTIVES))
PARTENAIRES_SHTML := $(patsubst %.yml,%.shtml,$(PARTENAIRES_ACTIFS))
BONS_PLANS_PAGE   := $(GAMA_DIR)/bons-plans.shtml
INCLUDE_PAVES     := $(INCLUDES_DIR)/activites.shtml
PLAN_SHTML        := $(GAMA_DIR)/plan-du-site.shtml
SITEMAP_XML       := $(SITE_ROOT)/sitemap.xml

# Env file pour formulaires
GAMA_ENV_FILE ?= $(HOME)/prj/HelloAsso-GAMA/.env
export GAMA_ENV_FILE

# Pages écrites à la main (le plan du site les prend en compte)
STATIC_SHTML := $(filter-out $(BONS_PLANS_PAGE) $(PLAN_SHTML), $(wildcard $(SITE_ROOT)/index.shtml $(GAMA_DIR)/*.shtml))

.PHONY: all activites partenaires bons-plans categories index sitemap inscriptions formulaires appliquer \
        purge-brouillons clean check-deps publish help
.DELETE_ON_ERROR:

all: purge-brouillons activites partenaires categories sitemap $(if $(wildcard $(HELLOASSO_JSON)),formulaires) $(if $(wildcard $(HELLOASSO_JSON)),appliquer)

activites: $(ACTIVITES_SHTML)
partenaires bons-plans: $(PARTENAIRES_SHTML) $(BONS_PLANS_PAGE)
categories index: $(INCLUDE_PAVES)
sitemap: $(PLAN_SHTML) $(SITEMAP_XML)

# 1. Page d'activité <- son .yml
$(ACTIVITES_DIR)/%.shtml: $(ACTIVITES_DIR)/%.yml $(CATEGORIES_YML) $(GEN_ACTIVITE) $(GEN_MENU)
	@echo "[GAMA] activité : $< -> $@"
	@$(CHECK_YAML) $<
	@$(PYTHON) $(GEN_ACTIVITE) $< -o $@

# 2. Fiche partenaire <- son .yml (le script remet aussi à jour la page des cartes)
$(PARTENAIRES_DIR)/%.shtml: $(PARTENAIRES_DIR)/%.yml $(GEN_PARTENAIRE)
	@echo "[GAMA] partenaire : $< -> $@"
	@$(CHECK_YAML) $<
	@$(PYTHON) $(GEN_PARTENAIRE) $<

# 3. Page des cartes « Bons plans »
$(BONS_PLANS_PAGE): $(PARTENAIRES_YML) $(GEN_PARTENAIRE)
	@echo "[GAMA] page des bons plans : $@"
	@$(PYTHON) $(GEN_PARTENAIRE) $(PARTENAIRES_ACTIFS)
	@touch $@

# 4. Pages des catégories (activites/<catégorie>.shtml) et pavés de l'accueil (includes/activites.shtml)
#    Le script ne réécrit pas l'include quand rien ne change : « touch » évite de le relancer à chaque make.
$(INCLUDE_PAVES): $(CATEGORIES_YML) $(ACTIVITES_YML) $(GEN_CATEGORIES) $(GEN_MENU)
	@echo "[GAMA] catégories et pavés de l'accueil"
	@$(PYTHON) $(GEN_CATEGORIES) $(SITE_ROOT)
	@touch $@

# 5. Plan du site et sitemap.xml (cibles groupées : une seule exécution)
$(PLAN_SHTML) $(SITEMAP_XML) &: $(ALL_YML) $(ACTIVITES_SHTML) $(PARTENAIRES_SHTML) $(BONS_PLANS_PAGE) $(STATIC_SHTML) $(INCLUDE_PAVES) $(GEN_PLAN)
	@echo "[GAMA] plan du site et sitemap.xml"
	@$(PYTHON) $(GEN_PLAN) --site-root $(SITE_ROOT) --site-url $(SITE_URL) --categories-file $(CATEGORIES_YML) \
		--sitemap-config $(SITEMAP_YML) --output $(PLAN_SHTML) --sitemap-xml $(SITEMAP_XML)

# --- HelloAsso : blocs « S'inscrire » des pages d'activité (à lancer après la génération des pages)
appliquer:
	@echo "[GAMA] application de $(HELLOASSO_JSON) aux pages d'activité"
	@$(PYTHON) $(MAJ_INSCRIPTIONS) appliquer --json $(HELLOASSO_JSON)

formulaires:
	@echo "[GAMA] lecture des formulaires HelloAsso (HELLOASSO_CLIENT_ID / HELLOASSO_CLIENT_SECRET requis)"
	@$(PYTHON) $(MAJ_INSCRIPTIONS) formulaires --json $(HELLOASSO_JSON)

inscriptions: formulaires activites appliquer

# --- Entretien
# Supprime les pages générées d'une fiche passée en « brouillon: true »
purge-brouillons:
	@rm -f $(patsubst %.yml,%.shtml,$(BROUILLONS))

# Supprime les pages générées depuis les .yml (les pages écrites à la main sont conservées)
clean:
	@rm -f $(ACTIVITES_SHTML) $(PARTENAIRES_SHTML) $(BONS_PLANS_PAGE) $(PLAN_SHTML) $(SITEMAP_XML)

check-deps:
	@$(PYTHON) -c "import yaml; print('OK : Python + PyYAML disponibles')"

publish: all
	@echo "[GAMA] publication vers OVH"
	@$(DEPLOY_SITE)

help:
	@echo "Cibles :"
	@echo "  make                 génère ce qui a changé (activités, partenaires, catégories, plan du site, sitemap.xml)"
	@echo "  make activites       pages activites/*.shtml"
	@echo "  make partenaires     fiches partenaires et page des bons plans"
	@echo "  make categories      pages des catégories et pavés de l'accueil"
	@echo "  make sitemap         plan-du-site.shtml et sitemap.xml"
	@echo "  make formulaires     met à jour helloasso.json depuis HelloAsso (réseau + identifiants)"
	@echo "  make appliquer       applique helloasso.json aux pages d'activité"
	@echo "  make inscriptions    formulaires + activites + appliquer"
	@echo "  make clean           supprime les pages générées"
	@echo "  make publish         génère puis publie"
