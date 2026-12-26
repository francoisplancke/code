# Journal du projet

Le [README](README.md) présente le projet et les commandes de démarrage. Ce journal conserve les décisions, recettes et résultats par étape.

## R6 → R7 · Recentrage sur la surtransposition

La comparaison obligation par obligation en R6 a mis en évidence le besoin d’étudier les enchaînements administratifs, les délais et le rapport bénéfice/coût. La R7 prend pour point de départ les écarts entre exigences européennes et mise en œuvre française. La procédure sert ensuite d’unité pour comparer les scénarios et chiffrer les activités affectées.

## R7.1 à R7.2 · Socle documentaire

Import LEGI, corpus EUR-Lex/Formex avec résolution CELLAR et découverte des mesures nationales de transposition. Les identifiants, les textes et les métadonnées alimentent la recherche documentaire et les analyses ciblées.

### Récupérer les données sources

#### France — DILA / LEGI

Le stock LEGI est publié par la DILA dans le répertoire Open Data :

`https://echanges.dila.gouv.fr/OPENDATA/LEGI/`

Télécharger un dump global `Freemium_legi_global_YYYYMMDD-HHMMSS.tar.gz`. Il n'est pas nécessaire de le décompresser : l'importeur lit directement l'archive en streaming.

Exemple :

```bash
wget https://echanges.dila.gouv.fr/OPENDATA/LEGI/Freemium_legi_global_YYYYMMDD-HHMMSS.tar.gz
```

#### Union européenne — EUR-Lex Data Dump

Pour le corpus UE complet, utiliser le **Data Dump officiel EUR-Lex**. Le service permet de télécharger en masse les actes juridiques en vigueur du **secteur CELEX 3**, par langue, et nécessite un compte EU Login. Dans Data Dump, créer une demande **Legislation in force**, choisir la langue **FR** et le format **FMX (Formex)**, puis télécharger l'archive `LEG_FR_FMX_...zip`.

Documentation officielle :

- `https://eur-lex.europa.eu/content/help/data-reuse/reuse-contents-eurlex-details.html`
- Data Dump : `https://datadump.publications.europa.eu/`

EUR-Lex recommande Data Dump ou l'accès direct CELLAR pour les grands volumes. Le build utilise ensuite le endpoint SPARQL public CELLAR pour rattacher les UUID CELLAR aux CELEX ; les réponses sont mises en cache sous `artifacts/eu/cache/` afin que le traitement soit reprenable.

Le corpus validé pendant le développement était le dump français FMX `LEG_FR_FMX_20260927_01_00.zip`. Les nombres exacts dépendent du snapshot téléchargé.

### Paramètres d’exploitation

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

#### LLM et services externes optionnels

Le provider d'analyse se sélectionne avec `LEGAL_LLM_PROVIDER=local|openai|deepseek|gemini`. `LEGAL_LLM_MODEL`, `LEGAL_LLM_BASE_URL` et `LEGAL_LLM_TIMEOUT` permettent de surcharger le modèle, l'endpoint et le délai. Pour un endpoint local protégé, utiliser `LEGAL_LLM_API_KEY`.

Les providers cloud exigent uniquement leur propre secret : `OPENAI_API_KEY`, `DEEPSEEK_API_KEY` ou `GEMINI_API_KEY`. Ces secrets doivent rester dans `.env` ou le gestionnaire de secrets de déploiement et ne doivent jamais être commités. Ils ne sont pas requis pour construire les bases.

`JEV_API_KEY` et `JEV_BASE_URL` sont réservés à JEV. **Le code actuel ne consomme pas JEV** : ces variables documentent l'architecture cible d'enrichissement optionnel et ne sont requises par aucune commande de build ou d'exploitation actuelle.

### Construire la base

#### Tout construire

Après avoir défini `LEGAL_LEGI_ARCHIVE`, `LEGAL_EU_FMX_ZIP` et `LEGAL_DSN` :

```bash
python build.py all
```

ou :

```bash
make build
```

#### France uniquement

```bash
python build.py legi
# ou
python build.py legi /data/Freemium_legi_global_....tar.gz
```

L'import crée le schéma LEGI, charge les textes puis vectorise les versions utiles. Pour importer sans vectorisation :

```bash
python build.py legi --no-vectorize
```

#### Union européenne uniquement

```bash
python build.py eu
# ou
python build.py eu /data/LEG_FR_FMX_....zip
```

Le pipeline UE est idempotent côté PostgreSQL et exécute : inventaire FMX → identité offline → résolution CELLAR → normalisation CELEX → identité canonique → extraction des dispositions → normalisation des corrigenda → migration/import PostgreSQL.

Les artefacts et audits sont écrits dans `artifacts/eu/` et ignorés par Git. Ils permettent de reprendre les appels CELLAR et d'auditer les lignes rejetées ou les parents synthétiques.

Sur le snapshot de validation `20260927`, l'import final conservait **121 019 dispositions**, dont **125 nœuds structurels à texte vide**, sans perte de disposition valide. La table `eu_act` contenait 29 974 identités canoniques plus un parent synthétique explicitement audité.

#### Mesures nationales de transposition françaises (optionnel)

La préparation du futur moteur de surtransposition conserve un enrichissement NIM officiel CELLAR, mais il n'est pas requis pour faire fonctionner l'interface actuelle :

```bash
python build.py nim
```

Cette commande doit être lancée après `build.py eu`. Elle découvre les mesures nationales françaises et enrichit leurs métadonnées dans `artifacts/eu/nim/`. Elle ne modifie pas encore le schéma applicatif PostgreSQL.

## R7.4 à R7.6.3 · Candidats et opérations spécialisées

La R7.4 a introduit l’extraction des obligations candidates, la vérification documentaire des citations et l’appariement exploratoire UE–France. La R7.5 a ajouté le catalogue, les contrôles de couverture et la consolidation des candidats. La R7.6.0 à R7.6.3 a ajouté les journaux de tentatives, le cache, l’ontologie d’acteurs, la réconciliation, les opérations spécialisées et la file d’escalade.

### Implémentation de l’exécution

1. **Instantané et plan.** [reconciliation.py](legal/obligations/reconciliation.py) charge le texte, son checksum, les candidats et l’ontologie. [specialized.py](legal/obligations/specialized.py) instancie les tâches. Les rapprochements déjà détectés et les signaux de preuve alimentent la présélection des paires.
2. **Exécution locale.** [run_specialized_agents.py](scripts/run_specialized_agents.py) simule par défaut et lance les tâches locales avec `--execute`. [constrained_runner.py](legal/obligations/constrained_runner.py) contrôle le budget de contexte puis réutilise, si disponible, une tentative compatible avec l’empreinte de la tâche. Cette empreinte inclut notamment le prompt, le schéma, le modèle et sa révision déclarée.
3. **Réponse et validation.** Le moteur journalise la tentative dans `legal_agent_operation_attempt` et conserve la réponse brute avant validation. [constrained.py](legal/obligations/constrained.py) contrôle la structure, les identifiants et les preuves textuelles. Une sortie partielle conserve ses éléments exploitables. La portée juridique des passages reste soumise à revue.
4. **Escalade planifiée.** [plan_agent_escalation.py](scripts/plan_agent_escalation.py) prépare les tâches selon les diagnostics, avec `LOCAL_ONLY` par défaut. [process_agent_queue.py](scripts/process_agent_queue.py) traite la file. [agent_worker.py](legal/obligations/agent_worker.py) vérifie que l’instantané est toujours compatible avant d’exécuter une tâche, avec autorisation et plafonds explicites pour DeepSeek et Gemini.
5. **Projection et consolidation hors ligne.** [assertion_storage.py](legal/obligations/assertion_storage.py) projette les champs extraits et les observations éligibles dans `legal_obligation_assertion`, avec provenance et état documentaire. [assertion_grouping.py](legal/obligations/assertion_grouping.py) regroupe par juridiction, source, checksum, candidat et dimension. [consolidation_storage.py](legal/obligations/consolidation_storage.py) conserve les instantanés et publie les pointeurs des groupes courants. Cette étape fonctionne sans appel LLM.

Pour prévisualiser les tâches de revue d’une version LEGI existante, renseigner `PILOT_FR` et la connexion PostgreSQL, puis lancer depuis la racine du dépôt.

```bash
PYTHONPATH=. python scripts/run_specialized_agents.py \
  --jurisdiction FR --source-id "$PILOT_FR" --operation CANDIDATE_REVIEW --limit 3
```

## R7.6.4 · Lot 1 — Assertions élémentaires

Les candidats et observations éligibles sont projetés en assertions versionnées. Chaque assertion conserve sa valeur, sa provenance et son état documentaire. Le contrôle par checksum et offsets vérifie la citation dans la révision analysée.

## R7.6.4 · Lot 2 — Consolidation multidimensionnelle

Consolidation par juridiction, source, checksum, candidat et dimension. La migration 024 stocke les groupes, leurs membres et leurs relations. L’historique des instantanés permet de comparer les versions du consolidateur.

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

La recette du 4 décembre 2026 a confirmé l’application de la migration 025 et la publication via la CLI sur PostgreSQL. Les 72 tests ciblés passent. Le pilote FR compte 107 assertions, 75 groupes courants et 80 relations. La consolidation globale couvre 2 101 assertions et publie 2 060 groupes courants. Les deux rejeux globaux ont créé zéro groupe et effectué zéro appel LLM. Les compteurs de candidats et d’assertions sources ont été conservés.

Les 80 relations observées proviennent du périmètre FR. Les 1 491 groupes UE publiés n’ont chacun qu’un membre. Les résultats du pilote confirment la conservation des branches d’acteurs et la remontée des incertitudes. La logique juridique des branches et le rattachement des délais restent à examiner. En particulier, le diagnostic `MINIMUM_QUALIFIER_LOSS` peut réagir à « au moins un quotidien », où le minimum porte sur le nombre de journaux. Les essais de concurrence et de fraîcheur après modification des textes restent à couvrir.

```bash
PYTHONPATH=. python -m pytest -q \
  tests/unit/test_r764_lot*.py tests/unit/test_r7632_lot*.py \
  tests/unit/test_r7631*.py tests/unit/test_r763_reconciliation.py
```

## Construire un dossier R7.6.4 · Lot 3

Le Lot 3 publie un dossier soumis à revue. L’opérateur documente le rattachement UE–France, sélectionne les groupes et renseigne les scénarios. La CLI vérifie que chaque groupe appartient à la publication courante et que son checksum correspond au texte en base. Elle conserve le texte, les citations, la provenance, les alternatives et les incertitudes dans chaque révision.

Appliquer [la migration 026](migrations/026_legal_conclusions.sql) après la migration 025. Relever les identifiants des groupes retenus avec `scripts/inspect_assertion_groups.py` pour chaque juridiction. Voici un exemple de structure pour `dossier.json`. Remplacer les deux UUID fictifs, les justifications et les hypothèses par les données du dossier.

```json
{
  "dossier_id": "pilote-publication",
  "as_of": "2026-12-04",
  "scope_reference": "Références UE et FR, lien de transposition et versions examinées",
  "group_ids": ["00000000-0000-0000-0000-000000000001", "00000000-0000-0000-0000-000000000002"],
  "comparison": {
    "classification": "INDETERMINATE",
    "rationale": "Documenter ici le résultat exigé, les exceptions et la marge nationale",
    "eu_groups": ["00000000-0000-0000-0000-000000000001"],
    "fr_groups": ["00000000-0000-0000-0000-000000000002"]
  },
  "benefits_and_risks": "Évaluer le gain de traitement et l’effet sur l’accès à l’information",
  "cost_basis": "EUR 2026. Documenter l’année et le périmètre des données.",
  "current": [{
    "id": "publication",
    "label": "Publier l’avis",
    "actor": "Administration",
    "trigger": "Ouverture de la procédure",
    "after": [],
    "evidence_groups": ["00000000-0000-0000-0000-000000000002"],
    "assumptions": "Données fictives. Documenter population, fréquence, temps, tarif et frais.",
    "cost": {
      "population": [10, 20],
      "frequency": [2, 2],
      "active_minutes": [15, 30],
      "hourly_rate": [40, 50],
      "fee_per_occurrence": [0, 0]
    }
  }],
  "simplified": []
}
```

Un scénario liste les activités dans le périmètre étudié. `after` référence les activités préalables du même scénario. Un identifiant stable permet de relier une activité aux deux scénarios. Une liste simplifiée vide modélise la suppression de toutes les activités du périmètre chiffré. Le calcul annuel par activité multiplie population, fréquence et coût unitaire. Le coût unitaire additionne le travail actif et les frais par occurrence. Les bornes du gain soustraient les bornes opposées des deux scénarios. Les temps d’attente, bénéfices non monétisés et coûts ponctuels peuvent être documentés dans les hypothèses. Le calcul livré porte sur les coûts récurrents.

```bash
psql "${DATABASE_DSN:-$LEGAL_DSN}" -v ON_ERROR_STOP=1 -f migrations/026_legal_conclusions.sql
PYTHONPATH=. python scripts/legal_conclusions.py build --input dossier.json
PYTHONPATH=. python scripts/legal_conclusions.py build --input dossier.json --execute
PYTHONPATH=. python scripts/legal_conclusions.py inspect --dossier-id pilote-publication
```

La commande sans `--execute` est une simulation. La publication repose sur l’empreinte du résultat complet. À données identiques, le rejeu renvoie `inserted=0`. Une modification crée une révision consultable avec `--fingerprint`. La consultation historique signale `STALE` si un groupe a été remplacé ou si son texte a changé. La fraîcheur est évaluée dans l’instantané PostgreSQL de la lecture. Les qualifications fournies par l’opérateur et les valeurs provisoires restent soumises à revue juridique. Les groupes d’acteurs et les délais conservent leurs variantes pour inspection.

### Résultat de la recette du 7 décembre 2026

Le dossier `accessibilite-conservation-5-ans` compare l’article 14, paragraphe 3, de la directive (UE) 2019/882 et l’article D. 412-60, I, du code de la consommation. Les trois groupes retenus comportent des citations exactes. La citation française couvre la conservation des résultats, les cinq ans et le point de départ. Le dossier enregistre la qualification `CORRESPONDENCE` fournie par l’opérateur. Les paramètres fictifs donnent 30 € par scénario et un gain nul.

La première publication a inséré une révision. Le rejeu a conservé la même empreinte avec zéro insertion. La consultation a renvoyé `CURRENT_AT_READ` pour l’empreinte `41fbc0184d51bd5e5f8305d1ae2d3298c4d476278d339da7283baaa7587bbe83`. Le passage à `STALE` après changement d’une source reste à vérifier via la CLI.

L’extraction française a placé la conservation dans `CONDITION` du candidat qui porte sur les preuves de l’évaluation. Ce cas sert de régression pour une extraction séparant l’action de conservation et son délai.

## Tests et vérifications avant commit

```bash
make test
python -m py_compile app.py build.py parse_legi_postgres.py search_interactive.py
```

Sur un clone propre de la révision auditée, la suite complète compte 243 réussites et deux échecs connus. Un test attend `.env.example` et un autre attend que `parse_legi_postgres.py` délègue à `legal.ingestion.legi`.

Vérifier également manuellement : `/`, `/article/...`, `/texte/...`, `/mentions`, `/eu`, `/eu/texte/<CELEX>` et `/eu/texte/<CELEX>/matching`.

## R7.6.5 · Explorateur des connaissances

L’interface Flask de développement est disponible avec `LEGAL_KNOWLEDGE_UI=1 python app.py` sur `/connaissances/`. Elle lit les résultats des migrations 023 à 026 et réutilise le contrôle de fraîcheur du Lot 3. Elle fonctionne en lecture seule, sans appel de modèle, et ne requiert aucune migration supplémentaire.

- Dossiers : recherche par identifiant, dernière révision par dossier et accès aux révisions récentes.
- Révision : qualification soumise à revue, scénarios, fourchettes de coût et citations telles qu’elles ont été enregistrées.
- Groupes : filtres par juridiction, dimension, source ou candidat. La fiche expose les assertions, leur provenance et leurs diagnostics, y compris pour un groupe historique.

Sur une base de recette contenant le dossier `accessibilite-conservation-5-ans`, rechercher ce dossier, suivre une preuve vers son groupe et vérifier que le coût et la fraîcheur correspondent à la CLI. Les pages sont activées par configuration. Sur une instance partagée, prévoir un accès authentifié en amont pour les opérateurs autorisés.

## R7.6.6 · Campagne d’extraction et benchmark local–Qwen

La migration [027](migrations/027_extraction_benchmark.sql) ajoute des cohortes et leurs instantanés, l’archivage des enveloppes fournisseurs et les versions de validation et de sélection. Une tentative est réservée avant chaque appel, une fois par source et fournisseur dans la cohorte. La réponse HTTP est archivée avant validation. Réponse partielle, erreur HTTP, troncature et tentative interrompue restent consultables. Un doublon concurrent ne déclenche pas de deuxième appel. Pour répéter une tentative ou changer la configuration, utiliser une nouvelle cohorte. Une tentative interrompue dont l’enveloppe a été enregistrée peut être relue hors ligne.

### Préparer et traiter une cohorte

Depuis la racine du dépôt avec les corpus chargés et le Lot 3 migré, renseigner la connexion (`DATABASE_DSN` prioritaire).

```bash
psql "${DATABASE_DSN:-$LEGAL_DSN}" -v ON_ERROR_STOP=1 -f migrations/027_extraction_benchmark.sql
PYTHONPATH=. python scripts/extraction_benchmark.py prepare --cohort r766-pilote
PYTHONPATH=. python scripts/extraction_benchmark.py run --cohort r766-pilote --provider local --limit 10
PYTHONPATH=. python scripts/extraction_benchmark.py run --cohort r766-pilote --provider local --limit 10 --execute
```

La cohorte par défaut compte 150 sources par juridiction, dont 30 par juridiction réservées au benchmark. L’échantillon est reproductible à corpus constant et réparti par type de texte et longueur. Les extraits vides ou dépassant 12 000 caractères sont exclus. En France, l’échantillon automatique couvre les versions marquées `VIGUEUR`. Compléter avec `--pins sources.json` pour imposer les cas connus, les paires vérifiées et les secteurs sous-représentés. Le fichier est une liste d’objets avec `jurisdiction`, `source_id` et, facultativement, `stratum`. Les sources imposées passent en tête de leur juridiction dans la limite de l’effectif. L’échantillonnage fournit une diversité contrôlée par type et longueur. La couverture des domaines dépend du choix des sources imposées.

La simulation affiche les sources sans appeler de modèle. Répéter la commande locale par lots. Le chemin local utilise un endpoint loopback configuré. L’extraction sauvegarde ses candidats dans les tables existantes. Pour les rendre visibles dans le catalogue, relancer `PYTHONPATH=. python scripts/index_obligations.py` en utilisant la même base. La sélection hors ligne conserve ses décisions dans une table distincte. Le catalogue peut ainsi continuer à exposer les différentes observations.

### Comparer avec Qwen3.7 Flash

Le transport appelle directement Alibaba Model Studio avec `QWEN_API_KEY`. L’URL par défaut correspond à Singapour. Pour une clé liée à un autre endpoint, régler `LEGAL_LLM_QWEN_URL` sur l’URL compatible OpenAI du workspace. Une cohorte déjà liée à OpenRouter doit être remplacée pour comparer les deux modèles avec ce nouveau transport. Qwen traite uniquement le sous-ensemble benchmark avec le même prompt et le même plafond de sortie par défaut que le local. Vérifier ce plafond si `--max-tokens` a été modifié. Chaque commande payante traite au maximum `--limit` sources. Le journal conserve les compteurs d’usage et le coût tels que renvoyés par le fournisseur. En cas d’erreur technique, la commande arrête le lot et conserve la tentative.

```bash
PYTHONPATH=. python scripts/extraction_benchmark.py run --cohort r766-pilote --provider qwen --limit 5
PYTHONPATH=. python scripts/extraction_benchmark.py run --cohort r766-pilote --provider qwen --limit 5 --execute --allow-paid
PYTHONPATH=. python scripts/extraction_benchmark.py benchmark --cohort r766-pilote > benchmark-aveugle.json
```

Dans `benchmark-aveugle.json`, les réponses sont anonymisées et jumelées par texte. Préparer une grille de référence indépendante. Pour chaque `answer_id`, renseigner `tp`, `fp`, `fn`, `deadline_correct`, `deadline_total` et `review_seconds` comme entiers non négatifs dans un objet JSON indexé par ces identifiants. Le score utilise les paires entièrement relues. La clé séparée donne le modèle, le statut, l’usage et la latence. Consulter cette clé après la revue à l’aveugle.

```bash
PYTHONPATH=. python scripts/extraction_benchmark.py score --cohort r766-pilote --judgments jugements.json
PYTHONPATH=. python scripts/extraction_benchmark.py benchmark --cohort r766-pilote --part key > benchmark-cle.json
```

### Rejouer les décisions sans appel LLM

```bash
for policy in local qwen union; do
  PYTHONPATH=. python scripts/extraction_benchmark.py replay --cohort r766-pilote --policy "$policy" --execute
done
```

Le rejeu applique le validateur aux réponses archivées et au texte gelé, puis conserve une version par empreinte. Les politiques retiennent le local, Qwen ou l’union avec dédoublonnage des valeurs strictement identiques. Chaque décision référence la validation, la tentative, le candidat et son motif. Les motifs de rejet du validateur restent dans la validation. En l’absence de `--execute`, le rejeu simule les écritures. Les politiques ne qualifient pas l’équivalence juridique entre formulations différentes.

### Correctif R7.6.6 · Listes nulles dans les archives

Le validateur de rejeu `r766-validator-v2` convertit les valeurs JSON explicitement nulles de `conditions` et `exceptions` en tableaux vides sur une copie de travail. Les conversions sont enregistrées dans `result.diagnostics.normalizations`, avec l’index d’origine et le champ concerné. Le contrôle des citations et des autres valeurs s’applique à chaque candidat. Les nouvelles validations et décisions sont historisées. Le rejeu utilise les réponses brutes déjà enregistrées, sans appel au modèle. Ce correctif concerne le rejeu hors ligne. Ses candidats figurent dans les résultats de validation et de sélection, sans insertion dans le catalogue d’obligations.

```bash
PYTHONPATH=. python scripts/extraction_benchmark.py replay \
  --cohort r766-pilote --policy local
PYTHONPATH=. python scripts/extraction_benchmark.py replay \
  --cohort r766-pilote --policy local --execute
```

### Publication des candidats récupérés

La migration 028 enregistre la provenance et la note du relecteur pour chaque publication. L’export présente les candidats issus de validations v2 réussies sur des tentatives locales initialement rejetées, avec les conversions de listes nulles et le texte archivé. Dans le JSON, renseigner `reviewer`, passer à `true` le champ `approved` des seuls candidats à intégrer et renseigner leur `note`. Le serveur lit les valeurs candidates depuis la validation enregistrée. Les champs descriptifs du fichier servent à la relecture.

```bash
psql "${DATABASE_DSN:-$LEGAL_DSN}" -v ON_ERROR_STOP=1 -f migrations/028_recovered_publication.sql
PYTHONPATH=. python scripts/publish_recovered_obligations.py export \
  --cohort r766-pilote | python -m json.tool > revue-r766.json
# Relire et modifier revue-r766.json avant les commandes suivantes.
PYTHONPATH=. python scripts/publish_recovered_obligations.py publish --input revue-r766.json
PYTHONPATH=. python scripts/publish_recovered_obligations.py publish --input revue-r766.json --execute
LEGAL_DSN="${DATABASE_DSN:-$LEGAL_DSN}" PYTHONPATH=. python scripts/index_obligations.py
```

La commande de publication simule par défaut. La publication vérifie la révision actuelle et la citation de chaque candidat, puis écrit le lot approuvé dans une transaction. Une obligation identique sur la même révision est réutilisée et reliée à la décision. Les nouvelles obligations sont enregistrées avec le statut `NEEDS_REVIEW`. Le rejeu du même fichier retrouve les publications existantes. L’indexation expose les nouveaux candidats dans l’onglet Obligations. Aucun appel LLM ni modification des réponses brutes n’intervient.

### Publication exploratoire

La migration 029 ajoute la publication en lot pour l’exploration. Les candidats récupérés qui passent la validation technique et dont la source est à jour peuvent être publiés directement. La provenance indique le mode exploratoire et les nouveaux candidats portent le statut `NEEDS_REVIEW`. Le catalogue propose ce statut comme filtre.

```bash
psql "${DATABASE_DSN:-$LEGAL_DSN}" -v ON_ERROR_STOP=1 -f migrations/029_exploratory_publication.sql
PYTHONPATH=. python scripts/publish_recovered_obligations.py explore --cohort r766-pilote --execute \
  && LEGAL_DSN="${DATABASE_DSN:-$LEGAL_DSN}" PYTHONPATH=. python scripts/index_obligations.py
```

Sans `--execute`, la commande prévisualise les opérations. Les candidats déjà publiés sont retrouvés par leur référence. Les sources obsolètes sont signalées.

### File d’extraction UE–FR

Après la migration 030, la commande `queue` sélectionne des sources des deux corpus et alterne UE et FR dans les nouveaux lots tant que les deux côtés disposent de sources. La révision est identifiée par la juridiction, l’identifiant source et le checksum du texte. Toute tentative locale déjà journalisée pour cette révision, y compris un échec, exclut la révision du traitement automatique. Une nouvelle révision du même identifiant reste éligible. Le traitement couvre les textes utilisables par l’extracteur actuel. Les textes vides ou dépassant 12 000 caractères sont exclus.

```bash
psql "${DATABASE_DSN:-$LEGAL_DSN}" -v ON_ERROR_STOP=1 -f migrations/030_extraction_queue.sql
PYTHONPATH=. python scripts/extraction_benchmark.py queue --limit 30
LEGAL_LLM_LOCAL_TIMEOUT=180 PYTHONPATH=. python scripts/extraction_benchmark.py queue \
  --limit 30 --max-tokens 2048 --execute
```

La commande sans exécution prévisualise les volumes par juridiction. Le worker réserve le lot avant les appels. Au lancement suivant, il reprend le plus ancien lot avec des sources en attente. Un timeout ou une erreur technique arrête l’exécution du lot en laissant ses sources restantes disponibles pour la reprise. La configuration du modèle et le plafond doivent rester identiques au sein du lot. Les lots sont visibles comme cohortes `bulk-…` dans la console d’administration. Les échecs restent accessibles dans le journal.

Utiliser l’identifiant `cohort` renvoyé pour le rejeu et la publication exploratoire, puis lancer l’indexation du catalogue. Les extractions réussies sont enregistrées au fil du traitement.

### Traitement continu et arrêt depuis la console

La file accepte `--continuous` pour enchaîner des lots jusqu’à épuisement des sources éligibles, demande d’arrêt ou erreur technique. Elle écrit une ligne JSON par lot. Le bouton **Stop UE–FR queue** de la console locale crée `logs/extraction-queue.stop`. Le worker vérifie ce fichier avant de démarrer et entre les appels. Un appel déjà commencé peut aller jusqu’à sa réponse ou son timeout. Après l’arrêt du worker, supprimer le fichier pour reprendre le plus ancien lot incomplet.

```bash
mkdir -p logs
nohup env LEGAL_LLM_LOCAL_TIMEOUT=180 PYTHONPATH=. .venv/bin/python -u \
  scripts/extraction_benchmark.py queue --limit 30 --max-tokens 2048 \
  --continuous --execute > logs/queue-ue-fr.log 2>&1 < /dev/null &
```

La console actualise les données toutes les cinq secondes. Le signal d’arrêt cible la nouvelle commande `queue`. Les scripts lancés avec `run` gardent leur fonctionnement habituel.

### Synchronisation des cohortes entre machines

Appliquer la migration 031 sur la machine d’extraction et le serveur destinataire. Les deux bases doivent disposer des textes UE et FR et de leurs révisions correspondantes. Garder `admin.py` sur localhost. L’API expose `/api/v1/cohorts`, puis `/<cohorte>/manifest` ou `/<cohorte>/obligations` sous ce même chemin. Le manifeste couvre les obligations d’extraction et les obligations récupérées après rejeu. La synchronisation transmet les obligations et leurs runs. Les réponses brutes et les décisions de revue sont gérées localement. Un candidat nouvellement importé porte le statut `NEEDS_REVIEW`.

Sur la machine d’extraction, appliquer la migration et relancer la console avec la connexion à la base source.

```bash
psql "${DATABASE_DSN:-$LEGAL_DSN}" -v ON_ERROR_STOP=1 -f migrations/031_cohort_sync.sql
.venv/bin/python admin.py
```

Depuis le serveur destinataire, ouvrir un tunnel SSH depuis un terminal et garder cette session active. Remplacer `compte@machine-extraction` par l’adresse SSH de la machine d’extraction.

```bash
ssh -N -o ExitOnForwardFailure=yes \
  -L 127.0.0.1:5501:127.0.0.1:5001 compte@machine-extraction
```

Dans un autre terminal sur le serveur, avec la connexion à sa base PostgreSQL, appliquer la migration et simuler le transfert d’une cohorte existante.

```bash
psql "${DATABASE_DSN:-$LEGAL_DSN}" -v ON_ERROR_STOP=1 -f migrations/031_cohort_sync.sql
PYTHONPATH=. .venv/bin/python scripts/import_cohort_obligations.py \
  --origin extraction-wsl --cohort r766-pilote
```

Ajouter `--execute` pour enregistrer l’import et indexer le catalogue. Retirer `--cohort` pour synchroniser toutes les cohortes. Conserver la même valeur de `--origin` pour les reprises de cette machine. Une cohorte dont l’empreinte est déjà enregistrée est ignorée. Si une publication ajoute des obligations à la cohorte, son empreinte change et la livraison suivante complète la base. Un conflit d’UUID ou de révision annule l’import de la cohorte concernée. Les autres cohortes peuvent être traitées lors de la même commande. Si l’indexation échoue, relancer la même commande pour reprendre l’indexation des imports en attente. La console du serveur présente les derniers imports et leur état d’indexation.

### Synchronisation initiée depuis WSL 2

Appliquer `migrations/031_cohort_sync.sql` aux deux bases si nécessaire. Sur le serveur destinataire, lancer le récepteur avec son DSN PostgreSQL, et configurer le proxy HTTPS du serveur pour transmettre `/api/v1/sync/` vers `127.0.0.1:5501`. Configurer la même valeur de `LEGAL_SYNC_TOKEN` dans les environnements du récepteur et de l’émetteur.

```bash
PYTHONPATH=. .venv/bin/python sync_receiver.py
```

Dans WSL, avec le DSN de la base source, afficher le plan pour une cohorte.

```bash
PYTHONPATH=. .venv/bin/python scripts/push_cohort_obligations.py \
  --url https://serveur.example --origin extraction-wsl --cohort r766-pilote
```

Ajouter `--execute` pour importer et indexer. Retirer `--cohort` pour toutes les cohortes. Le serveur compare les empreintes des cohortes, puis demande uniquement les UUID d’obligation manquants. Il vérifie les révisions des textes avant d’enregistrer chaque cohorte dans une transaction. En cas d’interruption, relancer avec la même valeur de `--origin`. La console `admin.py` reste accessible sur localhost.
