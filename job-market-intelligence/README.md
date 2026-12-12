# Système intelligent d'analyse du marché de l'emploi au Maroc

## Vue d'ensemble
Ce projet couvre les phases 1 à 6 du cahier des charges : collecte d'offres, conservation dans le Data Lake, génération de candidats synthétiques, nettoyage/NLP, préparation de la couche warehouse, modèles ML, API authentifiée et interface web par rôle.

Les phases 1 à 3 constituent le socle de données ; la phase 4 fournit des modèles et commandes de démonstration ; la phase 5 expose les fonctions via FastAPI/JWT/RBAC ; la phase 6 donne trois espaces de travail dédiés au candidat, au recruteur et à l'administrateur.

## Fonctionnement complet et stockage des données

### Parcours des données

1. **Collecte** — `scraping.runner` récupère les offres des sources activées avec `requests` et BeautifulSoup. Chaque annonce brute est écrite en JSON dans `data_lake/raw/<source>/<YYYY-MM-DD>/`. Les offres de démonstration sont marquées comme telles et ne sont pas mélangées aux offres réelles lors d'une collecte normale. Le résumé de la dernière collecte est dans `data_lake/scraping_summary.json`.
2. **Nettoyage et normalisation** — `etl.pipeline` lit les offres du Data Lake, retire les doublons, normalise notamment les titres, villes, contrats et salaires, puis produit `data_lake/processed/offers_clean.json`. Les fonctions d'extraction de compétences, langues, expérience et études sont dans `nlp/`.
3. **Entrepôt décisionnel** — `warehouse.mongo_postgres_etl` charge les offres nettoyées dans PostgreSQL : dimensions Temps, Lieu, Secteur, Entreprise et Compétence, table de faits Offres et table de liaison Offres-Compétences. Les requêtes d'analyse sont dans `warehouse/olap_queries.sql`.
4. **Profils de démonstration et modèles** — `scraping.generate_candidates` crée des profils fictifs dans `data_lake/candidates/synthetic_candidates.json`. `ml.train_models` entraîne les modèles, lance les analyses du marché et écrit les artefacts et le rapport dans `ml/artifacts/`.
5. **API et application web** — FastAPI fournit les comptes, profils, offres, candidatures, matching et indicateurs. L'interface React permet aux candidats, recruteurs et administrateurs d'utiliser ces fonctions. Les offres externes renvoient vers le site source ; les candidatures avec CV sont destinées aux offres publiées dans la plateforme.

### Où les données sont conservées

| Donnée | Stockage local (API JSON) | Stockage avec Docker |
|---|---|---|
| Offres brutes collectées | `data_lake/raw/<source>/<date>/` | Même dossier, monté depuis l'hôte dans le conteneur API |
| Résultat de collecte | `data_lake/scraping_summary.json` | Même dossier monté |
| Offres nettoyées | `data_lake/processed/offers_clean.json` | Même dossier monté ; sert aussi au chargement initial de MongoDB |
| Profils candidats fictifs | `data_lake/candidates/synthetic_candidates.json` | Fichier monté depuis l'hôte |
| Profils candidats enregistrés par les utilisateurs | `data_lake/processed/api_candidate_profiles.json` | Collection MongoDB `candidates` |
| Utilisateurs et empreintes de mots de passe | `data_lake/processed/api_users.json` | Collection MongoDB `users` |
| Offres publiées par les recruteurs | `data_lake/processed/api_recruiter_offers.json` | Collection MongoDB `offers` |
| Candidatures et CV associés | `data_lake/processed/api_applications.json` | Collection MongoDB `applications` |
| Compétences personnalisées et journal d'audit | `data_lake/processed/api_skills.json` et `data_lake/processed/api_audit.json` | Collections MongoDB `skills` et `audit_logs` |
| Données analytiques en étoile | Base PostgreSQL `job_market` : `dim_temps`, `dim_lieu`, `dim_secteur`, `dim_entreprise`, `dim_competence`, `fait_offres`, `offre_competence` | Même base, conservée dans le volume Docker `postgres_data` |
| Modèles entraînés et rapport | `ml/artifacts/*.joblib` et `ml/artifacts/training_report.json` | Modèles montés en lecture seule dans le conteneur API |

En local, l'API utilise les fichiers JSON. Avec Docker Compose, l'API utilise MongoDB : les documents sont dans ses collections et persistent dans le volume `mongo_data`. PostgreSQL est séparé de MongoDB et sert à l'entrepôt décisionnel ; son port hôte par défaut est `5433` (port du conteneur `5432`). Les noms des chemins JSON et la configuration des stockages sont définis dans `api/config.py`, et les services/volumes Docker dans `docker-compose.yml`.

Le CV est actuellement conservé avec sa candidature dans le dépôt configuré (JSON local ou document MongoDB). Pour une mise en production, prévoir un stockage de fichiers sécurisé, le chiffrement, une durée de conservation et un antivirus. Le navigateur conserve le jeton de connexion dans son `localStorage` ; ce jeton n'est pas enregistré dans les fichiers du projet. Les secrets de configuration doivent rester dans le fichier local `.env`, jamais dans le dépôt.

Le score de matching est calculé à la demande et renvoyé par l'API ; les résultats de matching ne sont pas actuellement enregistrés comme historique. La collection MongoDB `matchings` est déclarée mais n'est pas utilisée par le code de persistance.

### Correspondance entre les dossiers et leur rôle

- `scraping/` : récupération des offres, sélecteurs par site, stockage brut et génération de profils fictifs.
- `etl/` et `nlp/` : nettoyage, déduplication, normalisation et extraction de champs utiles depuis les descriptions.
- `warehouse/` : chargement PostgreSQL et requêtes d'analyse décisionnelle.
- `ml/` : classification, régression, clustering, prévision, règles d'association et matching.
- `api/` : routes FastAPI, validation des données, authentification et dépôts JSON/MongoDB.
- `frontend/` : interface React et appels vers l'API.
- `tests/` : tests de la collecte, du nettoyage, du matching et de l'API.
- `notebooks/` : évaluation exploratoire des modèles.
- `ml/artifacts/` : modèles sérialisés et rapport d'entraînement ; ce n'est pas le stockage des offres.

### Ce qui n'est pas automatisé ou distribué dans la version actuelle

Le Data Lake est un dossier de fichiers local, pas HDFS. Les étapes sont lancées par les commandes du `Makefile` ou par une tâche ponctuelle Docker ; aucun ordonnanceur Airflow n'est configuré. Le traitement utilise Pandas dans certaines analyses, mais pas Apache Spark. Le NLP repose principalement sur des règles et un catalogue de compétences ; SentenceTransformers est facultatif et utilise un modèle déjà présent localement. Les modèles et tendances restent exploratoires tant qu'ils ne sont pas évalués sur suffisamment d'offres réelles annotées.

## Structure du projet

```text
job-market-intelligence/
├── .env.example
├── docker-compose.yml
├── Makefile
├── requirements.txt
├── README.md
├── scraping/
│   ├── __init__.py
│   ├── fallback_data.py
│   ├── generate_candidates.py
│   ├── runner.py
│   ├── site_selectors.py
│   └── storage.py
├── etl/
│   ├── __init__.py
│   ├── normalization.py
│   └── pipeline.py
├── nlp/
│   ├── __init__.py
│   ├── extractor.py
│   └── skills_catalog.py
├── ml/
│   ├── association_rules.py
│   ├── cli.py
│   ├── market_analysis.py
│   ├── matching.py
│   └── train_models.py
├── ml/artifacts/
│   ├── job_category_classifier.joblib
│   ├── salary_regressor.joblib
│   └── training_report.json
├── api/
│   ├── config.py
│   ├── main.py
│   ├── repository.py
│   ├── schemas.py
│   └── security.py
├── warehouse/
│   ├── mongo_postgres_etl.py
│   ├── olap_queries.sql
│   └── schema.sql
├── frontend/
│   ├── src/
│   │   ├── App.tsx
│   │   ├── api.ts
│   │   └── styles.css
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
├── notebooks/
│   └── phase4_evaluation.ipynb
├── data_lake/
│   ├── raw/
│   │   └── <source>/<YYYY-MM-DD>/
│   ├── processed/
│   │   ├── offers_clean.json
│   │   ├── api_candidate_profiles.json
│   │   └── api_*.json
│   ├── candidates/
│   │   └── synthetic_candidates.json
│   └── scraping_summary.json
├── tests/
│   ├── test_api.py
│   ├── test_phase4.py
│   ├── test_scraping_phase1.py
│   ├── test_phase2.py
│   └── test_warehouse.py
└── docs/
    └── (à compléter lors des phases 3+)
```

## Phase 1 — objectif
- Collecter des offres d'emploi visant le marché marocain.
- Enregistrer les réponses brutes dans un Data Lake organisé par source et par date.
- Utiliser un hash stable basé notamment sur l'URL pour nommer les fichiers bruts ; cela évite de créer plusieurs fichiers identiques pour une même offre le même jour, mais ne supprime pas la requête HTTP lors d'une nouvelle collecte.
- Respecter des règles de collecte prudentes : user-agent explicite, délais entre requêtes, retries et fallback.
- Générer un jeu de données candidat synthétique sans données personnelles réelles.

## Phase 2 — objectif
- Nettoyer les offres reçues et supprimer les doublons par titre / entreprise / ville.
- Normaliser les villes, régions, diplômes, contrats, salaires et titres d'offres.
- Extraire les compétences, la langue, l'expérience et le niveau d'études à partir des descriptions.
- Produire le dataset consolidé sous `data_lake/processed/offers_clean.json` pour alimentation vers le warehouse et le moteur de matching.

## Phase 3 — objectif
- Préparer le stockage MongoDB pour les documents nettoyés et le schéma PostgreSQL en étoile.
- Couvrir les dimensions `DIM_TEMPS`, `DIM_LIEU`, `DIM_SECTEUR`, `DIM_COMPETENCE`, `DIM_ENTREPRISE` et la table de faits `FAIT_OFFRES`.
- Charger réellement `data_lake/processed/offers_clean.json` dans PostgreSQL, créer le schéma et synchroniser les offres et leurs compétences par upsert transactionnel.

## Phase 4 — modèles et matching
- Classification de catégories métier : comparaison Naive Bayes, SVM, K-NN, arbre et Random Forest par validation croisée F1 macro ; meilleur pipeline sauvegardé en `ml/artifacts/job_category_classifier.joblib`.
- Régression salariale : comparaison Random Forest / Gradient Boosting, MAE en validation croisée et R2 d'entraînement ; modèle sauvegardé en `ml/artifacts/salary_regressor.joblib`.
- Analyse descriptive : compétences et salaires, K-Means (sélection du k par silhouette), DBSCAN, projection PCA 2D et termes dominants par cluster.
- Prévision de demande de compétences par tendance linéaire ; le rapport indique explicitement les limites d'un historique court.
- Règles d'association de compétences avec support, confiance et lift.
- Matching offre-candidat avec score pondéré configurable, détail de chaque critère et compétences requises manquantes.

Le score de matching utilise les poids par défaut suivants : similarité sémantique 20 %, TF-IDF 15 %, compétences obligatoires 25 %, optionnelles 10 %, expérience 10 %, études 8 %, lieu 7 %, langues 5 %. Seuls les critères renseignés des deux côtés sont évalués, puis leurs poids sont normalisés ; le champ `coverage` indique la part des pondérations initiales effectivement évaluée. Quand le modèle sémantique local est absent, la similarité TF-IDF n'est comptée qu'une fois. Les compétences présentes à la fois dans les listes obligatoires et optionnelles sont dédupliquées.
Le profil candidat propose des listes de villes marocaines et de régions liées : choisir une ville renseigne automatiquement sa région.
Le candidat peut aussi importer un CV PDF ou DOCX pour préremplir les champs reconnus, puis les vérifier et les modifier avant de les enregistrer. L'analyse n'utilise pas de service externe et le fichier n'est pas enregistré par cette fonction. Les PDF scannés sans texte sélectionnable doivent être saisis manuellement.

## Démarrage rapide

### 1) Installer les dépendances
```bash
cd job-market-intelligence
python -m venv .venv
source .venv/bin/activate   # Linux/macOS
# ou .venv\Scripts\activate   # Windows PowerShell
pip install -r requirements.txt
```

### 2) Lancer la collecte
```bash
python -m scraping.runner --site all --require-real
```
Le catalogue collecte Dreamjob, le portail officiel Emploi Public et le flux RSS Emplois.co, jusqu'à 50 annonces par source. Emplois.co indique dans sa politique que le contenu public des offres est aussi proposé sous forme de flux aux sites de recherche d'emploi; le collecteur utilise ce flux RSS et n'ouvre pas les pages de candidature. Rekrute et Novojob sont exclus de la collecte par défaut; l'interface ne les signale donc plus comme sources indisponibles. Emploi Public fournit des concours de la fonction publique, présentés comme tels. Les offres sont enregistrées dans `data_lake/raw/`. Aucune donnée de démonstration n'est mélangée à une collecte réelle.

Le catalogue se rafraîchit automatiquement lors de son ouverture (au plus une fois toutes les 30 minutes) et le bouton **Actualiser les offres** force une nouvelle tentative des sources. Le statut indique les annonces actualisées, conservées faute d'accès à une source, ou indisponibles. Les anciennes collectes non présentes dans le dernier catalogue ne sont pas réinjectées par ETL.

Pour tester le pipeline sans réseau, utilisez `python -m scraping.runner --site all --fallback`. Le rapport `data_lake/scraping_summary.json` distingue les annonces réelles des offres de démonstration. Les sites peuvent bloquer ou modifier l'accès automatisé ; une source signalée indisponible ne doit pas être présentée comme actualisée.
Les requêtes HTTPS du collecteur valident les certificats avec le magasin de certificats natif du système. La vérification TLS reste activée; si elle échoue, mettez à jour les certificats racines du système plutôt que de désactiver cette vérification.
Les profils candidats consentis de l'API sont stockés séparément dans `data_lake/processed/api_candidate_profiles.json`; le jeu synthétique `data_lake/candidates/synthetic_candidates.json` peut être régénéré sans remplacer les profils utilisateurs.

### 3) Générer 1000 profils candidats synthétiques
```bash
python -m scraping.generate_candidates --count 1000 --output data_lake/candidates/synthetic_candidates.json
```

### 4) Script Makefile (équivalent CI/commande courte)
```bash
make scrape
make etl
make warehouse
make seed
make train
make test
```

Le matching et la recommandation sont disponibles depuis la racine :
```bash
python -m ml.cli match --offer-id dreamjob-001 --limit 10
python -m ml.cli match --offer-id dreamjob-001 --candidate-id candidate-0001
python -m ml.cli recommend-skills --offer-id dreamjob-001 --candidate-id candidate-0001
python -m ml.cli predict-category --offer-id dreamjob-001
python -m ml.cli predict-salary --offer-id dreamjob-001
```

Le notebook d'évaluation est [notebooks/phase4_evaluation.ipynb](./notebooks/phase4_evaluation.ipynb).

### 5) Démarrer l'API
```powershell
Copy-Item .env.example .env
# Remplacer JWT_SECRET_KEY et changer les mots de passe de démonstration dans .env
.\.venv\Scripts\Activate.ps1
make api
```
Documentation interactive : `http://127.0.0.1:8001/docs` en mode local (`8000` avec Docker). Le mode local utilise les fichiers JSON ; pour MongoDB, définir `STORAGE_BACKEND=mongo` et l'URI correspondante.

Comptes de démonstration définis dans `.env.example` (candidat, recruteur et administrateur) : ils sont destinés uniquement au développement local. L'inscription permet de choisir candidat, recruteur ou administrateur et exige un consentement. La création d'un compte administrateur nécessite aussi le code `ADMIN_INVITE_CODE`, à remplacer par une valeur secrète dans `.env`. Une clé JWT aléatoire temporaire est générée en mode développement si `JWT_SECRET_KEY` est absent ; une clé persistante est obligatoire en production.

Principaux endpoints :
- `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET/DELETE /api/v1/auth/me`
- `GET /api/v1/offers` (filtres et pagination)
- `GET/PUT /api/v1/candidates/me`, `POST /api/v1/candidates/me/extract-cv` (préremplissage depuis un CV PDF/DOCX), `GET /api/v1/candidates/me/applications`
- `POST /api/v1/offers/{id}/apply` (candidature avec CV PDF/DOCX, 5 Mo maximum)
- `GET/POST /api/v1/recruiter/offers`, `GET /api/v1/recruiter/applications`
- `GET /api/v1/recruiter/applications/{id}/cv` (le recruteur propriétaire uniquement)
- `GET /api/v1/candidates/search` (candidats ayant postulé aux offres de ce recruteur)
- `POST /api/v1/matching/offers/{id}/me`, `POST /api/v1/matching/offers/{id}/rank`
- `GET /api/v1/analytics/summary`
- `GET /api/v1/admin/users`, `PATCH /api/v1/admin/users/{id}`, `GET /api/v1/admin/audit`
- `GET /api/v1/skills`, `POST/PATCH /api/v1/admin/skills`

### 6) Charger la couche de stockage en étoile
Configurez les paramètres PostgreSQL dans `.env`. Pour utiliser le conteneur Compose, le port hôte par défaut est `5433`, ce qui évite de remplacer un PostgreSQL local qui écoute déjà sur `5432` :
```bash
docker compose up -d postgres
python -m warehouse.mongo_postgres_etl
```
Le script crée les dimensions, la table de faits et la table de liaison, puis charge les données nettoyées dans une transaction. Il est réexécutable sans dupliquer les offres. Pour utiliser un PostgreSQL déjà installé sur la machine, indiquez son port et ses identifiants dans `.env` (par exemple `POSTGRES_PORT=5432`). Un fichier source absent ou un catalogue vide est refusé pour éviter un effacement involontaire.
La cible `make warehouse` exécute d'abord l'ETL de nettoyage, puis le chargement PostgreSQL.

### 7) Lancer l’interface web en développement
Dans un terminal, démarrez l’API (après avoir configuré `.env`) :
```powershell
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8001 --reload
```
Dans un second terminal :
```powershell
cd frontend
Copy-Item .env.example .env.local
npm ci
npm run dev
```
Ouvrir `http://127.0.0.1:5173`. Le candidat complète son profil, explore les annonces et postule aux offres publiées dans la plateforme avec un CV PDF ou DOCX. Le recruteur publie ses propres offres et consulte les candidatures/CV reçus pour ces annonces seulement. Les annonces collectées depuis des sites externes renvoient à leur page source : la candidature s'y fait auprès du site concerné. L'administrateur gère les comptes et consulte les indicateurs.

### 8) Lancer la stack Docker de démonstration
Après copie et personnalisation de `.env.example` :
```powershell
docker compose up --build -d
```
Interface : `http://localhost:5173` ; API : `http://localhost:8000/docs` ; PostgreSQL du conteneur : `localhost:5433` par défaut. L'API Docker utilise MongoDB; le PostgreSQL sert au Data Warehouse et est chargé séparément avec `python -m warehouse.mongo_postgres_etl` depuis l'hôte. Le service de scraping réel des sources est un profil ponctuel explicite, lancé avec `docker compose --profile jobs run --rm scraper`.

## Vérification / tests

### Test de validation de la phase 1
```bash
python -m pytest -q tests
```

### Validation de la phase 2
```bash
python -m etl.pipeline --lake-root data_lake --output data_lake/processed/offers_clean.json
```

### Validation de la phase 3
```bash
python -m warehouse.mongo_postgres_etl
```

### Validation de la phase 4
```bash
python -m ml.train_models --offers data_lake/processed/offers_clean.json --candidates data_lake/candidates/synthetic_candidates.json
python -m ml.cli match --offer-id dreamjob-001 --limit 10
python -m pytest -q tests/test_phase4.py
```

### Validation de la phase 5
```bash
python -m pytest -q tests/test_api.py
```
L'API répond sur `/health`; l'authentification utilise des jetons HS256 à durée limitée. En production, configurez une clé JWT d'au moins 32 caractères et des origines CORS explicites.

### Validation de la phase 6
```bash
cd frontend
npm ci
npm run build
```
Le build inclut le contrôle TypeScript strict ; `npm run dev` démarre Vite sur le port 5173.

### Vérification manuelle
- Vérifier que les fichiers JSON sont créés dans `data_lake/raw/<source>/<YYYY-MM-DD>/`.
- Vérifier que le fichier `data_lake/candidates/synthetic_candidates.json` contienne 1000 profils.
- Vérifier que le fichier `data_lake/processed/offers_clean.json` contienne des offres nettoyées et dédupliquées.
- Vérifier dans `data_lake/scraping_summary.json` les nombres `real_offers_count` et `fallback_offers_count`.
- Vérifier dans PostgreSQL les comptes de lignes de `dim_temps`, `dim_lieu`, `dim_secteur`, `dim_entreprise`, `dim_competence`, `fait_offres` et `offre_competence`.

## Exemple de sortie
```json
{
  "source_count": 3,
  "offers_count": 6,
  "candidates_count": 1000,
  "generated_at": "2026-11-08T20:00:00Z"
}
```

## Bonnes pratiques de collecte (phase 1)
- Respect des robots.txt et du taux de requêtes raisonnable.
- Pas de collecte de données personnelles de recruteurs ou candidats réels.
- User-Agent explicite et lecture des codes HTTP avec retry/backoff.
- Stockage brut préalable à toute transformation.
- Pas de contournement de protections anti-bot.

## Limites connues
- Les pages HTML réelles des sites marocains peuvent changer de structure, ce qui impose un fichier de sélecteurs dédié par source.
- L'extraction NLP et le jeu d'offres sont orientés démonstration. Le classifieur s'entraîne sur des exemples de rôles synthétiques et quelques offres nettoyées ; son F1 CV ne doit pas être interprété comme une performance sur des offres réelles annotées.
- Le matching utilise le modèle SentenceTransformer multilingue s'il est déjà disponible localement ; sans modèle local, il retombe explicitement sur une similarité TF-IDF et marque cette méthode dans la réponse. Le modèle n'est pas téléchargé automatiquement.
- Les données courantes ne couvrent pas six mois ; la prévision par tendance est exploratoire. La régression est elle aussi limitée par le faible nombre d'offres avec salaires.
- Les règles d'association utilisent mlxtend Apriori ; un moteur local minimal reste disponible si mlxtend n'est pas installé.
- Le dépôt JSON de l'API est prévu pour l'exécution locale mono-processus. Le mode MongoDB crée les index nécessaires et charge les données de démonstration si les collections d'offres/candidats sont vides ; utilisez MongoDB en environnement multi-instance.
- Les fichiers `api_users.json` et `api_audit.json` contiennent les données d'authentification et d'audit locales et sont exclus du contrôle de version.
- Les données de secours sont signalées comme démonstration et ne sont jamais présentées comme des offres réelles. La commande `--require-real` ne les utilise pas.
- Les CV sont stockés avec les candidatures dans le dépôt configuré. En production, utiliser un stockage sécurisé et chiffré, une politique de conservation/suppression et un antivirus de téléversement avant toute mise en service.

## Prochaine étape
Le scraper tente le flux public Emplois.co, les pages Dreamjob et le portail officiel Emploi Public. L'accès aux annonces et leur disponibilité peuvent varier lors d'une actualisation.
