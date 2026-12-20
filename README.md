# Aide à la simplification du corpus législatif français

Outil de recherche et d’analyse juridique qui rapproche les textes français et européens pour documenter les écarts de mise en œuvre et préparer des propositions de simplification. Le chantier R7 cible la surtransposition des directives et relie l’analyse des obligations au coût des activités administratives.

## Prérequis

- Python 3.11+ et PostgreSQL avec l’extension pgvector pour la recherche sémantique française.
- Archives LEGI de la DILA et EUR-Lex/Formex en français, avec suffisamment d’espace pour les importer.
- Accès à CELLAR pour résoudre les identités européennes et récupérer les métadonnées de transposition.
- Serveur LLM local pour les tâches d’analyse qui génèrent de nouvelles réponses. L’ingestion et la consultation des corpus fonctionnent sans clé LLM.

## Installation

Depuis la racine du dépôt, après avoir créé la base PostgreSQL et installé pgvector sur le serveur :

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Les sources et les variantes d’import sont détaillées dans le [journal du projet](DIARY.md#récupérer-les-données-sources).

## Configuration et déploiement

Renseigner la connexion PostgreSQL et les chemins des archives dans le shell.

```bash
export LEGAL_DSN='postgresql://localhost/legal'
export LEGAL_LEGI_ARCHIVE='/data/Freemium_legi_global_....tar.gz'
export LEGAL_EU_FMX_ZIP='/data/LEG_FR_FMX_....zip'
python build.py all
```

`LEGAL_DSN` est utilisé par le build et Flask. Les scripts de projection, de consolidation et de conclusion privilégient `DATABASE_DSN` lorsqu’il est défini. Pour l’analyse, appliquer les [migrations](migrations/) dans l’ordre après l’initialisation des corpus. La migration 026 ajoute la publication des conclusions du Lot 3 après la migration 025. Les commandes et préconditions propres à chaque lot figurent dans [DIARY.md](DIARY.md).

La couche LLM lit notamment `LEGAL_LLM_PROVIDER`, `LEGAL_LLM_MODEL` et `LEGAL_LLM_BASE_URL`. Le moteur spécialisé cible un fournisseur local par défaut. Les appels distants suivent la configuration et la politique du pipeline qui les exécute. Conserver les secrets dans l’environnement de déploiement.

## Utilisation

```bash
python app.py
```

Ouvrir [l’interface locale](http://127.0.0.1:5000/) pour rechercher dans les corpus et consulter les dispositions. `python build.py nim` enrichit les pistes de rattachement après l’import UE.

Pour préparer un dossier Lot 3, sélectionner les groupes courants UE et FR sur un périmètre documenté, renseigner la comparaison et les deux scénarios, puis simuler :

```bash
PYTHONPATH=. python scripts/legal_conclusions.py build --input dossier.json
```

Le [journal](DIARY.md#construire-un-dossier-r764--lot-3) contient un exemple JSON et les commandes de publication, de consultation et de recette.

Pour activer l’explorateur de développement sur l’instance locale après la migration 026 :

```bash
LEGAL_KNOWLEDGE_UI=1 python app.py
```

Ouvrir [Connaissances](http://127.0.0.1:5000/connaissances/). Les écrans présentent les dossiers, les révisions, leur fraîcheur, les scénarios, les coûts et les preuves. L’accès repose sur la configuration de l’instance. Pour une instance partagée, réserver cette interface à un environnement avec contrôle d’accès.

## Fonctionnalités

- Recherche hybride dans LEGI et recherche plein texte dans EUR-Lex.
- Découverte des mesures françaises notifiées dans CELLAR et appariement exploratoire UE–France.
- Extraction d’obligations candidates, examen par opérations LLM spécialisées et vérification documentaire des citations.
- Assertions et groupes versionnés avec provenance, variantes et contrôle de fraîcheur.
- Dossiers UE–France soumis à revue, avec comparaison de scénarios et fourchette de coût annuel récurrent calculée à partir d’hypothèses renseignées.

## Architecture

PostgreSQL stocke les textes, les résultats dérivés et l’historique. Flask et les scripts d’analyse partagent ces corpus. L’analyse suit le parcours **extraction → examen spécialisé → projection des assertions → consolidation → dossier versionné**. L’appariement UE–France fournit des paires candidates à examiner sur un périmètre donné.

| Composant | Implémentation |
|---|---|
| Ingestion et recherche | [build.py](build.py), [legal/eu](legal/eu/), [legal/ingestion](legal/ingestion/), [legal/retrieval](legal/retrieval/) et [app.py](app.py) |
| Extraction et agents | [cascade.py](legal/obligations/cascade.py) extrait les candidats. [specialized.py](legal/obligations/specialized.py) planifie six opérations : revue de candidat, résolution d’acteurs, contrôle des conditions, qualification de paires, détection de lacunes et repérage de renvois. |
| Exécution et preuves | [constrained_runner.py](legal/obligations/constrained_runner.py) gère l’exécution locale, le budget de contexte, le cache et le journal. [constrained.py](legal/obligations/constrained.py) valide les sorties structurées et les citations. [agent_worker.py](legal/obligations/agent_worker.py) exécute les tâches de la file. |
| Consolidation et conclusions | [assertion_storage.py](legal/obligations/assertion_storage.py) projette les assertions. [consolidation_storage.py](legal/obligations/consolidation_storage.py) publie les groupes. [conclusion_storage.py](legal/obligations/conclusion_storage.py) contrôle leur fraîcheur et conserve les révisions des dossiers. Ces traitements fonctionnent hors ligne. |

Les opérations partagent le même moteur LLM, avec des instructions et un schéma propres à chaque tâche. La correspondance des citations au texte est vérifiée automatiquement. Leur portée et la qualification juridique sont soumises à revue.

## Roadmap et perspectives

| Jalon | État |
|---|---|
| R7.6.4 · Lots 1 à 2.1 | Assertions, consolidation et publication des groupes. Recette fonctionnelle du Lot 2.1 validée sur PostgreSQL. |
| R7.6.4 · Lot 3 | Publication, rejeu et contrôle de fraîcheur validés sur un dossier témoin UE–France. Tester le passage à `STALE` après modification d’une source et étendre la recette à un écart documenté. |
| R7.6.5 | Explorateur Flask des dossiers, révisions et groupes d’assertions, disponible en lecture seule. |
| R7.6.6 | Cohortes reproductibles, benchmark local–Qwen et rejeu des réponses archivées. Recette sur le corpus à lancer. |
| R7.6.7 à R7.6.8 | Industrialisation et campagnes à grande échelle. |

Les décisions, commandes et résultats de recette sont conservés dans le [journal du projet](DIARY.md).

## Évolutions récentes

La R7.6.6 permet désormais de traiter les corpus UE et FR avec le modèle local par lots reprenables. Les tentatives et réponses brutes sont journalisées. Le rejeu v2 récupère certains candidats en convertissant les listes explicitement nulles et en appliquant les contrôles de citation. La publication exploratoire rend ces candidats consultables avec le statut **À relire**. L’onglet **Statistiques** de l’application principale affiche le nombre de candidats en base, avec un total et une ventilation France / Union européenne.

Le parcours d’enrichissement courant utilise le modèle local. Le benchmark Qwen documenté dans le journal reste disponible pour les cohortes de comparaison. [Historique R7.6.6](DIARY.md#r766--campagne-dextraction-et-benchmark-localqwen)

## Ingestion de bout en bout

Le parcours ci-dessous importe les textes, extrait les obligations avec le modèle local, récupère les candidats exploitables et les rend visibles dans le catalogue. Les commandes partent de la racine du dépôt sous Bash ou WSL.

### 1. Importer les corpus et appliquer les migrations

Pour une base neuve, configurer `LEGAL_DSN`, `LEGAL_LEGI_ARCHIVE` et `LEGAL_EU_FMX_ZIP` comme indiqué dans la section [Configuration et déploiement](#configuration-et-déploiement). Après activation de l’environnement Python, importer les textes puis appliquer les migrations dans l’ordre.

```bash
(
  set -e
  export DATABASE_DSN="${LEGAL_DSN:?Renseigner LEGAL_DSN}"
  python build.py all

  for migration in migrations/0[0-9][0-9]_*.sql; do
    case "$migration" in
      migrations/001_*) continue ;;
    esac
    psql "$DATABASE_DSN" -X -v ON_ERROR_STOP=1 -f "$migration"
  done
)
```

L’import UE exécute la migration 001. La boucle applique les migrations suivantes, jusqu’à 030 dans cette version. Sur une base existante, appliquer les migrations manquantes dans l’ordre et reprendre à l’étape voulue. Les mesures de transposition peuvent être enrichies avec `python build.py nim` après l’import UE.

Pour les commandes suivantes, utiliser la même base que l’application et le build :

```bash
export DATABASE_DSN="${LEGAL_DSN:?Renseigner LEGAL_DSN}"
export PYTHONPATH=.
```

### 2. Alimenter la file UE–FR avec le modèle local

Renseigner l’adresse et le modèle effectivement servis. L’exemple ci-dessous reprend la configuration locale du pilote. Adapter les valeurs à ton installation. Pour reprendre un lot déjà créé, conserver l’URL, le modèle, la révision déclarée et le plafond de sortie enregistrés lors de sa création. Le timeout HTTP peut être ajusté au débit de la machine.

```bash
export LEGAL_LLM_LOCAL_URL='http://127.0.0.1:8080/v1'
export LEGAL_LLM_LOCAL_MODEL='bartowski/Llama-3.2-3B-Instruct-GGUF:Q4_K_M'
export LEGAL_LLM_LOCAL_REVISION='llama-3.2-3b-q4km-ctx16k-v1'
export LEGAL_LLM_LOCAL_TIMEOUT=300

# Prévisualiser le prochain lot
python scripts/extraction_benchmark.py queue --limit 30

# Lancer en arrière-plan et journaliser le bilan de chaque lot
mkdir -p logs
queue_log="logs/queue-ue-fr-$(date +%Y%m%d-%H%M%S).log"
nohup .venv/bin/python -u scripts/extraction_benchmark.py queue \
  --limit 30 --max-tokens 2048 --continuous --execute \
  > "$queue_log" 2>&1 < /dev/null &
printf 'PID=%s  Journal=%s\n' "$!" "$queue_log"
```

`--limit` fixe la taille de chaque lot. `--continuous` enchaîne les lots jusqu’à épuisement des sources éligibles, demande d’arrêt ou erreur technique. Une relance reprend le plus ancien lot incomplet. Une tentative locale déjà enregistrée pour la même révision est exclue, même en cas d’échec. La file couvre les textes non vides de 12 000 caractères au maximum. Pour traiter un seul lot, lancer la commande sans `--continuous`.

### 3. Rejouer, publier et indexer

Les extractions réussies écrivent leurs candidats au fil des appels. Pour récupérer aussi les candidats issus des réponses rejetées, rejouer les validations v2, publier les récupérations, puis indexer le catalogue une fois. Le bloc ci-dessous cible toutes les cohortes de la file continue. Il peut être relancé sur les mêmes données et fonctionne sans appel LLM.

```bash
(
  set -e
  export PYTHONPATH=.
  dsn="${DATABASE_DSN:-$LEGAL_DSN}"

  cohorts=$(psql "$dsn" -XAt -v ON_ERROR_STOP=1 -c '
    SELECT cohort_id
    FROM legal_extraction_cohort
    WHERE bulk_queue
    ORDER BY created_at, cohort_id;
  ')

  while IFS= read -r cohort; do
    [[ -n "$cohort" ]] || continue
    .venv/bin/python scripts/extraction_benchmark.py replay \
      --cohort "$cohort" --policy local --execute
    .venv/bin/python scripts/publish_recovered_obligations.py explore \
      --cohort "$cohort" --execute
  done <<< "$cohorts"

  LEGAL_DSN="$dsn" .venv/bin/python scripts/index_obligations.py
)
```

Le rejeu enregistre les validations nécessaires à `explore`. Le résultat de publication indique notamment `INSERTED`, `ALREADY_PUBLISHED` et `STALE_SOURCE`. Le dernier `indexed=…` donne le nombre d’obligations parcourues par l’indexeur. Les fiches sont accessibles dans [Obligations](http://127.0.0.1:5000/obligations) et le total en base dans [Statistiques](http://127.0.0.1:5000/stats).

Pour alimenter aussi l’explorateur **Connaissances**, projeter et consolider les assertions sur une source précise. Utiliser un identifiant de disposition UE ou un UUID de version LEGI selon la juridiction.

```bash
jurisdiction='FR'
source_id='<UUID de version LEGI>'
PYTHONPATH=. python scripts/build_legal_assertions.py \
  --jurisdiction "$jurisdiction" --source-id "$source_id" --recover --execute
PYTHONPATH=. python scripts/consolidate_legal_assertions.py \
  --jurisdiction "$jurisdiction" --source-id "$source_id" --execute
```

## Console d’administration locale

Démarrer [admin.py](admin.py) dans un second terminal avec la même connexion PostgreSQL que le worker.

```bash
cd ~/code
.venv/bin/python admin.py
```

La [console d’administration](http://127.0.0.1:5001/) écoute sur `127.0.0.1:5001`. Elle affiche les compteurs d’obligations, la progression par cohorte, les tentatives récentes, les motifs d’échec et les scripts actifs détectés dans la copie locale du projet sous Linux ou WSL. Les compteurs de campagne portent sur la cohorte sélectionnée. Le total d’obligations porte sur la base entière. La page actualise ses données toutes les cinq secondes et propose de mettre ce rafraîchissement en pause.

Dans **Workers**, le bouton **Stop UE–FR queue** crée `logs/extraction-queue.stop`. Le worker de la commande `queue` termine l’appel en cours, puis s’arrête avant le suivant. Une fois le worker arrêté, supprimer ce fichier et relancer la commande de l’étape 2 pour reprendre. La console lit les données de campagne dans une transaction PostgreSQL en lecture seule. La demande d’arrêt passe par le fichier local.

## Licence

Le dépôt ne déclare actuellement aucune licence pour le code.
