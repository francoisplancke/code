# Aide à la simplification du corpus législatif français

Le projet rapproche les textes français et européens pour repérer les écarts de mise en œuvre, en documenter les preuves et préparer des propositions de simplification. Le chantier **R7** cible d’abord les surtranspositions de directives. Une différence de délai, de fréquence, de population ou de justificatif sert de point de départ à l’analyse de la procédure et de ses coûts.

L’application locale permet d’explorer LEGI et EUR-Lex/Formex avec Flask et PostgreSQL. La recherche française combine pgvector et recherche lexicale. La recherche européenne utilise le plein texte PostgreSQL.

## État du projet

| Étape | État |
|---|---|
| R7.6.4 · Lot 1 | Validé. Projection d’assertions élémentaires à partir des candidats et observations, avec provenance et vérification documentaire. |
| R7.6.4 · Lot 2 | Validé fonctionnellement. Consolidation par source, version du texte, candidat et dimension, avec conservation de l’historique. |
| R7.6.4 · Lot 2.1 | Implémenté, migration 025 incluse. Comparaison des propriétés des acteurs, conservation des groupes AND/OR observés, diagnostics documentaires et publication explicite des groupes courants. Recette PostgreSQL sur le pilote à terminer. |
| R7.6.4 · Lot 3 | À venir. Conclusions versionnées, alternatives, incertitudes et valeurs provisoires. Premier dossier UE–France avec preuves, procédure, scénario de simplification et coût incrémental. |
| R7.6.5 | À venir. Interface de développement et exploration des connaissances juridiques. |
| R7.6.6 à R7.6.8 | À venir. Industrialisation, benchmarks et campagnes à grande échelle. |

Le rapprochement exploratoire UE–France et la consolidation des assertions répondent à deux besoins distincts. [Le script d’appariement](scripts/pair_obligations.py) travaille sur un périmètre français fourni par l’opérateur. La consolidation compare des assertions rattachées à un même candidat. Le rattachement juridique vérifié, la reconstruction de la procédure et le chiffrage de la simplification restent à réunir dans le premier dossier de bout en bout.

## Architecture

| Couche | Fonctionnement |
|---|---|
| Ingestion | LEGI via `build.py legi` et EUR-Lex/Formex avec résolution CELLAR via `build.py eu`. `build.py nim` produit des pistes documentaires sur les mesures nationales françaises. |
| Stockage | PostgreSQL conserve les corpus, les candidats, les tentatives d’analyse et les assertions. Les index et embeddings servent à la recherche. Les journaux, checksums et citations permettent de retracer les résultats dérivés. |
| Consultation | Flask donne accès aux deux corpus. Le matching de l’interface propose des textes LEGI à examiner. |
| Analyse | Des opérations spécialisées extraient et examinent les candidats. Les scripts R7.6.4 projettent et consolident leurs résultats hors ligne. Une citation exacte établit l’emplacement du passage dans la révision analysée. Sa portée juridique reste à examiner. |

Le corpus français repose sur `corpus`, `texte`, `unite`, `version` et `relation_juridique`. Le corpus européen utilise `eu_act` et `eu_provision`, dont le vecteur de recherche est indexé en GIN. La couche [legal/llm/](legal/llm/) reste indépendante de l’ingestion. Les fournisseurs et les conditions d’exécution dépendent du pipeline utilisé. Les trois commandes de build fonctionnent sans clés LLM.

## Prérequis

- Python 3.11+ ;
- PostgreSQL avec l'extension `vector` pour la recherche sémantique française ;
- espace disque suffisant pour les archives et les artefacts de build ;
- accès Internet pendant le build UE pour résoudre les identités CELLAR via le endpoint SPARQL public ;
- GPU CUDA facultatif mais recommandé pour vectoriser LEGI.

Exemple PostgreSQL :

```bash
sudo apt install postgresql postgresql-contrib
sudo -u postgres createdb legal
sudo -u postgres psql -d legal -c 'CREATE EXTENSION IF NOT EXISTS vector;'
```

Installation Python :

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Pour les tests :

```bash
pip install -r requirements-dev.txt
make test
```

## Récupérer les données sources

### France — DILA / LEGI

Le stock LEGI est publié par la DILA dans le répertoire Open Data :

`https://echanges.dila.gouv.fr/OPENDATA/LEGI/`

Télécharger un dump global `Freemium_legi_global_YYYYMMDD-HHMMSS.tar.gz`. Il n'est pas nécessaire de le décompresser : l'importeur lit directement l'archive en streaming.

Exemple :

```bash
wget https://echanges.dila.gouv.fr/OPENDATA/LEGI/Freemium_legi_global_YYYYMMDD-HHMMSS.tar.gz
```

### Union européenne — EUR-Lex Data Dump

Pour le corpus UE complet, utiliser le **Data Dump officiel EUR-Lex**. Le service permet de télécharger en masse les actes juridiques en vigueur du **secteur CELEX 3**, par langue, et nécessite un compte EU Login. Dans Data Dump, créer une demande **Legislation in force**, choisir la langue **FR** et le format **FMX (Formex)**, puis télécharger l'archive `LEG_FR_FMX_...zip`.

Documentation officielle :

- `https://eur-lex.europa.eu/content/help/data-reuse/reuse-contents-eurlex-details.html`
- Data Dump : `https://datadump.publications.europa.eu/`

EUR-Lex recommande Data Dump ou l'accès direct CELLAR pour les grands volumes. Le build utilise ensuite le endpoint SPARQL public CELLAR pour rattacher les UUID CELLAR aux CELEX ; les réponses sont mises en cache sous `artifacts/eu/cache/` afin que le traitement soit reprenable.

Le corpus validé pendant le développement était le dump français FMX `LEG_FR_FMX_20260927_01_00.zip`. Les nombres exacts dépendent du snapshot téléchargé.

## Configuration

Exporter les variables dans le shell, ou créer un fichier local `.env` et le charger avant de lancer les commandes.

```bash
export LEGAL_DSN='postgresql://localhost/legal'
export LEGAL_LEGI_ARCHIVE='/data/Freemium_legi_global_....tar.gz'
export LEGAL_EU_FMX_ZIP='/data/LEG_FR_FMX_....zip'
```

Variables principales :

| Variable | Rôle | Défaut / exemple |
|---|---|---|
| `LEGAL_DSN` | connexion PostgreSQL | `postgresql://localhost/legal` à adapter |
| `LEGAL_LEGI_ARCHIVE` | archive source LEGI | `/data/Freemium_legi_global_....tar.gz` |
| `LEGAL_EU_FMX_ZIP` | dump FMX français EUR-Lex | `/data/LEG_FR_FMX_....zip` |
| `LEGAL_MODEL` | modèle SentenceTransformer France | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` |
| `LEGAL_DEVICE` | calcul embeddings | `cuda` ou `cpu` |
| `LEGAL_ETAT` | versions françaises recherchées | `VIGUEUR` |
| `LEGAL_SEARCH_K` | résultats par défaut | `10` |
| `LEGAL_LEXICAL_WEIGHT` | poids lexical recherche FR | `0.25` |
| `LEGAL_QUERY_LOG_RETENTION_DAYS` | rétention journal des requêtes | `30` |
| `LEGAL_OPERATOR_NAME` | mentions légales | à renseigner |
| `LEGAL_PRIVACY_CONTACT` | contact confidentialité | à renseigner |
| `LEGAL_EU_DATA_DATE` | date du snapshot UE affichée | à renseigner |

Les scripts du Lot 2.1 utilisent `DATABASE_DSN` en priorité, puis `LEGAL_DSN`. L’application et le build lisent `LEGAL_DSN`.

### LLM et services externes optionnels

Le provider d'analyse se sélectionne avec `LEGAL_LLM_PROVIDER=local|openai|deepseek|gemini`. `LEGAL_LLM_MODEL`, `LEGAL_LLM_BASE_URL` et `LEGAL_LLM_TIMEOUT` permettent de surcharger le modèle, l'endpoint et le délai. Pour un endpoint local protégé, utiliser `LEGAL_LLM_API_KEY`.

Les providers cloud exigent uniquement leur propre secret : `OPENAI_API_KEY`, `DEEPSEEK_API_KEY` ou `GEMINI_API_KEY`. Ces secrets doivent rester dans `.env` ou le gestionnaire de secrets de déploiement et ne doivent jamais être commités. Ils ne sont pas requis pour construire les bases.

`JEV_API_KEY` et `JEV_BASE_URL` sont réservés à JEV. **Le code actuel ne consomme pas JEV** : ces variables documentent l'architecture cible d'enrichissement optionnel et ne sont requises par aucune commande de build ou d'exploitation actuelle.


## Construire la base

### Tout construire

Après avoir défini `LEGAL_LEGI_ARCHIVE`, `LEGAL_EU_FMX_ZIP` et `LEGAL_DSN` :

```bash
python build.py all
```

ou :

```bash
make build
```

### France uniquement

```bash
python build.py legi
# ou
python build.py legi /data/Freemium_legi_global_....tar.gz
```

L'import crée le schéma LEGI, charge les textes puis vectorise les versions utiles. Pour importer sans vectorisation :

```bash
python build.py legi --no-vectorize
```

### Union européenne uniquement

```bash
python build.py eu
# ou
python build.py eu /data/LEG_FR_FMX_....zip
```

Le pipeline UE est idempotent côté PostgreSQL et exécute : inventaire FMX → identité offline → résolution CELLAR → normalisation CELEX → identité canonique → extraction des dispositions → normalisation des corrigenda → migration/import PostgreSQL.

Les artefacts et audits sont écrits dans `artifacts/eu/` et ignorés par Git. Ils permettent de reprendre les appels CELLAR et d'auditer les lignes rejetées ou les parents synthétiques.

Sur le snapshot de validation `20260927`, l'import final conservait **121 019 dispositions**, dont **125 nœuds structurels à texte vide**, sans perte de disposition valide. La table `eu_act` contenait 29 974 identités canoniques plus un parent synthétique explicitement audité.

### Mesures nationales de transposition françaises (optionnel)

La préparation du futur moteur de surtransposition conserve un enrichissement NIM officiel CELLAR, mais il n'est pas requis pour faire fonctionner l'interface actuelle :

```bash
python build.py nim
```

Cette commande doit être lancée après `build.py eu`. Elle découvre les mesures nationales françaises et enrichit leurs métadonnées dans `artifacts/eu/nim/`. Elle ne modifie pas encore le schéma applicatif PostgreSQL.

## Lancer l'application

```bash
python app.py
# ou
make run
```

Par défaut : `http://127.0.0.1:5000/`.

- **France** est le corpus sélectionné au premier affichage ;
- **Union européenne** utilise directement `eu_act` / `eu_provision` dans le même PostgreSQL ;
- `/eu/texte/<CELEX>` affiche les dispositions d'un acte ;
- le bouton de matching propose des résultats LEGI sans enregistrer automatiquement de relation juridique.

La recherche française utilise pgvector + un signal lexical PostgreSQL. Le score est un score de classement, pas une probabilité de validité juridique.

## Recetter R7.6.4 · Lot 2.1

Sur une base de test déjà migrée jusqu’à 024 et contenant les assertions du Lot 2, appliquer [la migration 025](migrations/025_assertion_current.sql). Renseigner `PILOT_FR` avec l’identifiant d’une version LEGI du pilote et vérifier la connexion effective avant la publication.

```bash
psql "${DATABASE_DSN:-$LEGAL_DSN}" -v ON_ERROR_STOP=1 -f migrations/025_assertion_current.sql

PYTHONPATH=. python scripts/consolidate_legal_assertions.py \
  --jurisdiction FR --source-id "$PILOT_FR"

PYTHONPATH=. python scripts/consolidate_legal_assertions.py \
  --jurisdiction FR --source-id "$PILOT_FR" --execute

PYTHONPATH=. python scripts/inspect_assertion_groups.py \
  --jurisdiction FR --source-id "$PILOT_FR" --dimension ACTOR
```

La première consolidation est une simulation. La seconde publie les groupes courants hors ligne, sans appel LLM. La consultation cible ces groupes par défaut. Ajouter `--history` pour explorer les anciens instantanés. La vue `legal_assertion_group_current` expose la dernière publication réussie. Après modification d’un texte source, relancer la consolidation et vérifier la révision avant d’utiliser un groupe dans une conclusion.

La recette doit couvrir les acteurs collectifs, les accords et enrichissements, les preuves insuffisantes, le rejeu sans nouvel instantané à données constantes et la publication concurrente. Lors de l’audit de `60d866e`, les **72 tests ciblés** ont réussi et les migrations 001 à 025 ont été appliquées sur PostgreSQL 16 en mode mono-utilisateur. La publication via la CLI, la concurrence et les résultats métier du pilote restent à vérifier.

```bash
PYTHONPATH=. python -m pytest -q \
  tests/unit/test_r764_lot*.py tests/unit/test_r7632_lot*.py \
  tests/unit/test_r7631*.py tests/unit/test_r763_reconciliation.py
```

## Tests et vérifications avant commit

```bash
make test
python -m py_compile app.py build.py parse_legi_postgres.py search_interactive.py
```

Sur un clone propre de la révision auditée, la suite complète compte 243 réussites et deux échecs connus. Un test attend `.env.example` et un autre attend que `parse_legi_postgres.py` délègue à `legal.ingestion.legi`.

Vérifier également manuellement : `/`, `/article/...`, `/texte/...`, `/mentions`, `/eu`, `/eu/texte/<CELEX>` et `/eu/texte/<CELEX>/matching`.

## Données non versionnées

`.gitignore` exclut les archives DILA/EUR-Lex, `artifacts/`, caches CELLAR, bases SQLite historiques, embeddings/index locaux, logs, environnements virtuels et secrets `.env`.

Le dépôt doit donc contenir le **code permettant de reconstruire la base**, jamais les dizaines de gigaoctets de données sources ou dérivées.

## Provenance et prudence juridique

Les données françaises proviennent de la DILA/Légifrance. Les données européennes proviennent d'EUR-Lex/CELLAR, gérés par l'Office des publications de l'Union européenne. CELLAR est le dépôt de contenu et de métadonnées utilisé par EUR-Lex ; les documents peuvent notamment être récupérés en Formex et les métadonnées interrogées via SPARQL.

Le projet fournit des éléments de recherche et d’analyse à soumettre à une revue juridique. Les résultats algorithmiques peuvent être incomplets ou mal classés et doivent être vérifiés dans les sources officielles avant toute décision juridique.
